// Experimental Android Vulkan layer for the owned APAS ARM64 sample only.
// Loads inside the app process, chains Vulkan calls, and logs load / instance /
// device / present milestones plus an in-memory IL2CPP ELF allowlist probe.
#include <vulkan/vulkan.h>

#include <android/log.h>
#include <elf.h>
#include <stdint.h>
#include <stdio.h>
#include <string.h>
#include <unistd.h>
#include <sys/prctl.h>
#include <sys/syscall.h>

#define TAG "APAS_VKPROBE"
#define LOGI(...) __android_log_print(ANDROID_LOG_INFO, TAG, __VA_ARGS__)

extern "C" {

enum VkNegotiateLayerStructTypeApas {
    APAS_LAYER_NEGOTIATE_INTERFACE_STRUCT = 1,
};

typedef PFN_vkVoidFunction(VKAPI_PTR *ApasPFNGetPhysicalDeviceProcAddr)(VkInstance instance,
                                                                       const char *pName);

typedef struct ApasNegotiateLayerInterface {
    VkNegotiateLayerStructTypeApas sType;
    void *pNext;
    uint32_t loaderLayerInterfaceVersion;
    PFN_vkGetInstanceProcAddr pfnGetInstanceProcAddr;
    PFN_vkGetDeviceProcAddr pfnGetDeviceProcAddr;
    ApasPFNGetPhysicalDeviceProcAddr pfnGetPhysicalDeviceProcAddr;
} ApasNegotiateLayerInterface;

enum ApasLayerFunction {
    APAS_LAYER_LINK_INFO = 0,
};

typedef struct ApasLayerInstanceLink {
    struct ApasLayerInstanceLink *pNext;
    PFN_vkGetInstanceProcAddr pfnNextGetInstanceProcAddr;
    ApasPFNGetPhysicalDeviceProcAddr pfnNextGetPhysicalDeviceProcAddr;
} ApasLayerInstanceLink;

typedef struct ApasLayerInstanceCreateInfo {
    VkStructureType sType;
    const void *pNext;
    ApasLayerFunction function;
    union {
        ApasLayerInstanceLink *pLayerInfo;
        void *pOther;
    } u;
} ApasLayerInstanceCreateInfo;

typedef struct ApasLayerDeviceLink {
    struct ApasLayerDeviceLink *pNext;
    PFN_vkGetInstanceProcAddr pfnNextGetInstanceProcAddr;
    PFN_vkGetDeviceProcAddr pfnNextGetDeviceProcAddr;
} ApasLayerDeviceLink;

typedef struct ApasLayerDeviceCreateInfo {
    VkStructureType sType;
    const void *pNext;
    ApasLayerFunction function;
    union {
        ApasLayerDeviceLink *pLayerInfo;
        void *pOther;
    } u;
} ApasLayerDeviceCreateInfo;

}  // extern "C"

namespace {

constexpr char kLayerName[] = "VK_LAYER_APAS_probe";
constexpr int kMaxAllowlist = 20;
const char *const kAllowlist[kMaxAllowlist] = {
    "il2cpp_domain_get",
    "il2cpp_thread_current",
    "il2cpp_thread_attach",
    "il2cpp_domain_get_assemblies",
    "il2cpp_assembly_get_image",
    "il2cpp_class_from_name",
    "il2cpp_class_get_method_from_name",
    "il2cpp_class_get_field_from_name",
    "il2cpp_field_get_value",
    "il2cpp_field_static_get_value",
    "il2cpp_runtime_invoke",
    "il2cpp_object_new",
    "il2cpp_string_new",
    "il2cpp_string_length",
    "il2cpp_string_chars",
    "il2cpp_unity_liveness_allocate_struct",
    "il2cpp_unity_liveness_calculation_from_statics",
    "il2cpp_unity_liveness_finalize",
    "il2cpp_unity_liveness_free_struct",
    "il2cpp_resolve_icall",
};

struct InstanceEntry {
    VkInstance instance;
    PFN_vkGetInstanceProcAddr next_gipa;
};

struct DeviceEntry {
    VkDevice device;
    PFN_vkGetDeviceProcAddr next_gdpa;
};

InstanceEntry g_instances[4] = {};
int g_instance_count = 0;
DeviceEntry g_devices[4] = {};
int g_device_count = 0;
VkInstance g_last_instance = VK_NULL_HANDLE;
PFN_vkGetInstanceProcAddr g_last_gipa = nullptr;
PFN_vkQueuePresentKHR g_next_present = nullptr;
unsigned long long g_present_count = 0;
void *g_il2cpp_symbols[kMaxAllowlist] = {};
int g_il2cpp_resolved = 0;
int g_il2cpp_probe_ran = 0;
int g_il2cpp_call_probed = 0;

long CurrentTid() { return syscall(__NR_gettid); }

void ThreadName(char *out, size_t size) {
    memset(out, 0, size);
    prctl(PR_GET_NAME, out, 0, 0, 0);
}

uintptr_t FindLibraryBase(const char *name) {
    FILE *maps = fopen("/proc/self/maps", "r");
    if (!maps) return 0;
    char line[1024];
    uintptr_t found = 0;
    while (fgets(line, sizeof(line), maps)) {
        if (!strstr(line, name)) continue;
        unsigned long start = 0;
        unsigned long offset = 0;
        char perms[8] = {};
        if (sscanf(line, "%lx-%*lx %7s %lx", &start, perms, &offset) == 3 && offset == 0) {
            found = static_cast<uintptr_t>(start);
            break;
        }
    }
    fclose(maps);
    return found;
}

void ResolveIl2Cpp() {
    uintptr_t base = FindLibraryBase("libil2cpp.so");
    if (!base) {
        LOGI("il2cpp probe: libil2cpp.so not mapped");
        return;
    }
    const Elf64_Ehdr *ehdr = reinterpret_cast<const Elf64_Ehdr *>(base);
    if (memcmp(ehdr->e_ident, ELFMAG, SELFMAG) != 0 || ehdr->e_ident[EI_CLASS] != ELFCLASS64 ||
        ehdr->e_machine != EM_AARCH64) {
        LOGI("il2cpp probe: unexpected ELF header base=%p", reinterpret_cast<void *>(base));
        return;
    }
    const Elf64_Phdr *phdr = reinterpret_cast<const Elf64_Phdr *>(base + ehdr->e_phoff);
    uintptr_t load_bias = base;
    const Elf64_Dyn *dyn = nullptr;
    size_t dynamic_count = 0;
    for (int i = 0; i < ehdr->e_phnum; ++i) {
        if (phdr[i].p_type == PT_LOAD) {
            load_bias = base - phdr[i].p_vaddr;
            break;
        }
    }
    for (int i = 0; i < ehdr->e_phnum; ++i) {
        if (phdr[i].p_type == PT_DYNAMIC) {
            dyn = reinterpret_cast<const Elf64_Dyn *>(load_bias + phdr[i].p_vaddr);
            dynamic_count = phdr[i].p_memsz / sizeof(Elf64_Dyn);
            break;
        }
    }
    if (!dyn) {
        LOGI("il2cpp probe: no PT_DYNAMIC base=%p", reinterpret_cast<void *>(base));
        return;
    }
    uintptr_t symtab = 0;
    uintptr_t strtab = 0;
    uintptr_t sysv_hash = 0;
    uint64_t strsz = 0;
    for (size_t i = 0; i < dynamic_count && dyn[i].d_tag != DT_NULL; ++i) {
        switch (dyn[i].d_tag) {
            case DT_SYMTAB:
                symtab = load_bias + dyn[i].d_un.d_ptr;
                break;
            case DT_STRTAB:
                strtab = load_bias + dyn[i].d_un.d_ptr;
                break;
            case DT_HASH:
                sysv_hash = load_bias + dyn[i].d_un.d_ptr;
                break;
            case DT_STRSZ:
                strsz = dyn[i].d_un.d_val;
                break;
            default:
                break;
        }
    }
    if (!symtab || !strtab || !sysv_hash || !strsz) {
        LOGI("il2cpp probe: missing dynamic tables symtab=%p strtab=%p hash=%p strsz=%llu",
             reinterpret_cast<void *>(symtab), reinterpret_cast<void *>(strtab),
             reinterpret_cast<void *>(sysv_hash), static_cast<unsigned long long>(strsz));
        return;
    }
    const uint32_t *hash = reinterpret_cast<const uint32_t *>(sysv_hash);
    const uint32_t nchain = hash[1];
    if (nchain > 100000) {
        LOGI("il2cpp probe: implausible nchain=%u", nchain);
        return;
    }
    const Elf64_Sym *symbols = reinterpret_cast<const Elf64_Sym *>(symtab);
    const char *strings = reinterpret_cast<const char *>(strtab);
    for (uint32_t i = 1; i < nchain; ++i) {
        const Elf64_Sym &sym = symbols[i];
        if (sym.st_shndx == SHN_UNDEF || sym.st_name == 0 || sym.st_name >= strsz) continue;
        const char *name = strings + sym.st_name;
        if (memchr(name, '\0', strsz - sym.st_name) == nullptr) continue;
        for (int k = 0; k < kMaxAllowlist; ++k) {
            if (kAllowlist[k] && strcmp(name, kAllowlist[k]) == 0) {
                g_il2cpp_symbols[k] =
                    reinterpret_cast<void *>(load_bias + sym.st_value);
                ++g_il2cpp_resolved;
            }
        }
    }
    LOGI("il2cpp probe: base=%p bias=%p nchain=%u resolved=%d/%d domain_get=%p thread_current=%p "
         "liveness=%p/%p/%p/%p",
         reinterpret_cast<void *>(base), reinterpret_cast<void *>(load_bias), nchain,
         g_il2cpp_resolved, kMaxAllowlist, g_il2cpp_symbols[0], g_il2cpp_symbols[1],
         g_il2cpp_symbols[15], g_il2cpp_symbols[16], g_il2cpp_symbols[17], g_il2cpp_symbols[18]);
}

PFN_vkGetInstanceProcAddr LookupGipa(VkInstance instance) {
    for (int i = 0; i < g_instance_count; ++i) {
        if (g_instances[i].instance == instance) return g_instances[i].next_gipa;
    }
    return g_last_gipa;
}

PFN_vkGetDeviceProcAddr LookupGdpa(VkDevice device) {
    for (int i = 0; i < g_device_count; ++i) {
        if (g_devices[i].device == device) return g_devices[i].next_gdpa;
    }
    return nullptr;
}

void RememberInstance(VkInstance instance, PFN_vkGetInstanceProcAddr gipa) {
    if (g_instance_count < 4) g_instances[g_instance_count++] = {instance, gipa};
    g_last_instance = instance;
    g_last_gipa = gipa;
}

void RememberDevice(VkDevice device, PFN_vkGetDeviceProcAddr gdpa) {
    if (g_device_count < 4) g_devices[g_device_count++] = {device, gdpa};
}

VkResult VKAPI_CALL HookCreateInstance(const VkInstanceCreateInfo *create_info,
                                       const VkAllocationCallbacks *allocator,
                                       VkInstance *instance);
VkResult VKAPI_CALL HookCreateDevice(VkPhysicalDevice physical_device,
                                     const VkDeviceCreateInfo *create_info,
                                     const VkAllocationCallbacks *allocator, VkDevice *device);
VkResult VKAPI_CALL HookQueuePresentKHR(VkQueue queue, const VkPresentInfoKHR *present_info);
VkResult VKAPI_CALL HookEnumerateDeviceLayerProperties(VkPhysicalDevice physical_device,
                                                       uint32_t *count,
                                                       VkLayerProperties *properties);

void FillLayerProperties(VkLayerProperties *properties) {
    memset(properties, 0, sizeof(*properties));
    strncpy(properties->layerName, kLayerName, sizeof(properties->layerName) - 1);
    properties->specVersion = VK_MAKE_VERSION(1, 1, 0);
    properties->implementationVersion = 1;
    strncpy(properties->description, "APAS probe layer (owned sample only)",
            sizeof(properties->description) - 1);
}

}  // namespace

extern "C" {

__attribute__((constructor)) static void OnLayerLoad() {
    char name[16];
    ThreadName(name, sizeof(name));
    LOGI("constructor pid=%d tid=%ld name=%s", getpid(), CurrentTid(), name);
}

VKAPI_ATTR VkResult VKAPI_CALL vkNegotiateLoaderLayerInterfaceVersion(
    ApasNegotiateLayerInterface *version) {
    if (!version || version->sType != APAS_LAYER_NEGOTIATE_INTERFACE_STRUCT) {
        return VK_ERROR_INITIALIZATION_FAILED;
    }
    if (version->loaderLayerInterfaceVersion > 2) version->loaderLayerInterfaceVersion = 2;
    version->pfnGetInstanceProcAddr = vkGetInstanceProcAddr;
    version->pfnGetDeviceProcAddr = vkGetDeviceProcAddr;
    version->pfnGetPhysicalDeviceProcAddr = nullptr;
    LOGI("negotiate version=%u pid=%d tid=%ld", version->loaderLayerInterfaceVersion, getpid(),
         CurrentTid());
    return VK_SUCCESS;
}

VKAPI_ATTR VkResult VKAPI_CALL vkEnumerateInstanceLayerProperties(
    uint32_t *property_count, VkLayerProperties *properties) {
    char name[16];
    ThreadName(name, sizeof(name));
    LOGI("enumerate instance layers count_only=%d pid=%d tid=%ld name=%s", properties == nullptr,
         getpid(), CurrentTid(), name);
    if (!property_count) return VK_ERROR_INITIALIZATION_FAILED;
    if (!properties) {
        *property_count = 1;
        return VK_SUCCESS;
    }
    if (*property_count < 1) {
        *property_count = 1;
        return VK_INCOMPLETE;
    }
    *property_count = 1;
    FillLayerProperties(properties);
    return VK_SUCCESS;
}

VKAPI_ATTR VkResult VKAPI_CALL vkEnumerateDeviceLayerProperties(
    VkPhysicalDevice physical_device, uint32_t *property_count,
    VkLayerProperties *properties) {
    return HookEnumerateDeviceLayerProperties(physical_device, property_count, properties);
}

VKAPI_ATTR VkResult VKAPI_CALL vkEnumerateInstanceExtensionProperties(
    const char *layer_name, uint32_t *property_count, VkExtensionProperties *properties) {
    (void)properties;
    if (!property_count) return VK_ERROR_INITIALIZATION_FAILED;
    if (layer_name && strcmp(layer_name, kLayerName) != 0) {
        return VK_ERROR_LAYER_NOT_PRESENT;
    }
    *property_count = 0;
    return VK_SUCCESS;
}

VKAPI_ATTR PFN_vkVoidFunction VKAPI_CALL vkGetInstanceProcAddr(VkInstance instance,
                                                               const char *name) {
    if (!name) return nullptr;
    if (strcmp(name, "vkGetInstanceProcAddr") == 0) {
        return reinterpret_cast<PFN_vkVoidFunction>(vkGetInstanceProcAddr);
    }
    if (strcmp(name, "vkGetDeviceProcAddr") == 0) {
        return reinterpret_cast<PFN_vkVoidFunction>(vkGetDeviceProcAddr);
    }
    if (strcmp(name, "vkCreateInstance") == 0) {
        return reinterpret_cast<PFN_vkVoidFunction>(HookCreateInstance);
    }
    if (strcmp(name, "vkCreateDevice") == 0) {
        return reinterpret_cast<PFN_vkVoidFunction>(HookCreateDevice);
    }
    if (strcmp(name, "vkQueuePresentKHR") == 0) {
        return reinterpret_cast<PFN_vkVoidFunction>(HookQueuePresentKHR);
    }
    PFN_vkGetInstanceProcAddr next = LookupGipa(instance);
    return next ? next(instance, name) : nullptr;
}

VKAPI_ATTR PFN_vkVoidFunction VKAPI_CALL vkGetDeviceProcAddr(VkDevice device, const char *name) {
    if (!name) return nullptr;
    if (strcmp(name, "vkGetDeviceProcAddr") == 0) {
        return reinterpret_cast<PFN_vkVoidFunction>(vkGetDeviceProcAddr);
    }
    PFN_vkGetDeviceProcAddr next = LookupGdpa(device);
    if (strcmp(name, "vkQueuePresentKHR") == 0) {
        if (!g_next_present && next) {
            g_next_present = reinterpret_cast<PFN_vkQueuePresentKHR>(next(device, name));
        }
        return reinterpret_cast<PFN_vkVoidFunction>(HookQueuePresentKHR);
    }
    return next ? next(device, name) : nullptr;
}

}  // extern "C"

namespace {

VkResult VKAPI_CALL HookCreateInstance(const VkInstanceCreateInfo *create_info,
                                       const VkAllocationCallbacks *allocator,
                                       VkInstance *instance) {
    const ApasLayerInstanceCreateInfo *chain = nullptr;
    for (const auto *node = reinterpret_cast<const VkBaseInStructure *>(create_info->pNext); node;
         node = node->pNext) {
        if (node->sType == VK_STRUCTURE_TYPE_LOADER_INSTANCE_CREATE_INFO) {
            const auto *candidate = reinterpret_cast<const ApasLayerInstanceCreateInfo *>(node);
            if (candidate->function == APAS_LAYER_LINK_INFO &&
                candidate->u.pLayerInfo != nullptr) {
                chain = candidate;
                break;
            }
        }
    }
    if (!chain) return VK_ERROR_INITIALIZATION_FAILED;
    PFN_vkGetInstanceProcAddr next_gipa = chain->u.pLayerInfo->pfnNextGetInstanceProcAddr;
    auto next_create =
        reinterpret_cast<PFN_vkCreateInstance>(next_gipa(nullptr, "vkCreateInstance"));
    if (!next_create) return VK_ERROR_INITIALIZATION_FAILED;
    const_cast<ApasLayerInstanceCreateInfo *>(chain)->u.pLayerInfo = chain->u.pLayerInfo->pNext;
    VkResult result = next_create(create_info, allocator, instance);
    char name[16];
    ThreadName(name, sizeof(name));
    LOGI("CreateInstance result=%d instance=%p pid=%d tid=%ld name=%s",
         static_cast<int>(result), result == VK_SUCCESS ? *instance : nullptr, getpid(),
         CurrentTid(), name);
    if (result == VK_SUCCESS) RememberInstance(*instance, next_gipa);
    return result;
}

VkResult VKAPI_CALL HookCreateDevice(VkPhysicalDevice physical_device,
                                     const VkDeviceCreateInfo *create_info,
                                     const VkAllocationCallbacks *allocator, VkDevice *device) {
    const ApasLayerDeviceCreateInfo *chain = nullptr;
    for (const auto *node = reinterpret_cast<const VkBaseInStructure *>(create_info->pNext); node;
         node = node->pNext) {
        if (node->sType == VK_STRUCTURE_TYPE_LOADER_DEVICE_CREATE_INFO) {
            const auto *candidate = reinterpret_cast<const ApasLayerDeviceCreateInfo *>(node);
            if (candidate->function == APAS_LAYER_LINK_INFO &&
                candidate->u.pLayerInfo != nullptr) {
                chain = candidate;
                break;
            }
        }
    }
    if (!chain) return VK_ERROR_INITIALIZATION_FAILED;
    PFN_vkGetInstanceProcAddr next_gipa = chain->u.pLayerInfo->pfnNextGetInstanceProcAddr;
    PFN_vkGetDeviceProcAddr next_gdpa = chain->u.pLayerInfo->pfnNextGetDeviceProcAddr;
    auto next_create =
        reinterpret_cast<PFN_vkCreateDevice>(next_gipa(g_last_instance, "vkCreateDevice"));
    if (!next_create) return VK_ERROR_INITIALIZATION_FAILED;
    const_cast<ApasLayerDeviceCreateInfo *>(chain)->u.pLayerInfo = chain->u.pLayerInfo->pNext;
    VkResult result = next_create(physical_device, create_info, allocator, device);
    char name[16];
    ThreadName(name, sizeof(name));
    LOGI("CreateDevice result=%d device=%p pid=%d tid=%ld name=%s", static_cast<int>(result),
         result == VK_SUCCESS ? *device : nullptr, getpid(), CurrentTid(), name);
    if (result == VK_SUCCESS) RememberDevice(*device, next_gdpa);
    return result;
}

VkResult VKAPI_CALL HookQueuePresentKHR(VkQueue queue, const VkPresentInfoKHR *present_info) {
    const unsigned long long n = ++g_present_count;
    if (n == 1) {
        if (!g_il2cpp_probe_ran) {
            g_il2cpp_probe_ran = 1;
            ResolveIl2Cpp();
        }
    }
    if (n <= 3 || n == 5 || n == 30 || n == 90 || n % 600 == 0) {
        char name[16];
        ThreadName(name, sizeof(name));
        LOGI("Present n=%llu pid=%d tid=%ld name=%s", n, getpid(), CurrentTid(), name);
    }
    if (n == 60 && !g_il2cpp_call_probed) {
        g_il2cpp_call_probed = 1;
        void *domain = nullptr;
        void *thread = nullptr;
        if (g_il2cpp_resolved >= kMaxAllowlist && g_il2cpp_symbols[0] && g_il2cpp_symbols[1]) {
            auto domain_get = reinterpret_cast<void *(*)()>(g_il2cpp_symbols[0]);
            auto thread_current = reinterpret_cast<void *(*)()>(g_il2cpp_symbols[1]);
            domain = domain_get();
            if (domain) thread = thread_current();
        }
        char name[16];
        ThreadName(name, sizeof(name));
        LOGI("il2cpp call probe n=%llu tid=%ld name=%s domain=%p il2cpp_thread=%p", n,
             CurrentTid(), name, domain, thread);
    }
    if (!g_next_present) return VK_ERROR_DEVICE_LOST;
    return g_next_present(queue, present_info);
}

VkResult VKAPI_CALL HookEnumerateDeviceLayerProperties(VkPhysicalDevice physical_device,
                                                       uint32_t *property_count,
                                                       VkLayerProperties *properties) {
    (void)physical_device;
    if (!property_count) return VK_ERROR_INITIALIZATION_FAILED;
    if (!properties) {
        *property_count = 1;
        return VK_SUCCESS;
    }
    if (*property_count < 1) {
        *property_count = 1;
        return VK_INCOMPLETE;
    }
    *property_count = 1;
    FillLayerProperties(properties);
    return VK_SUCCESS;
}

}  // namespace
