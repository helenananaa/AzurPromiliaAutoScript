// Read-only Vulkan layer observer for the owned APAS sample and authorized
// test environment. It chains Vulkan calls unchanged, samples typed Unity UI
// state only on the verified UnityMain present thread, and serves the latest
// snapshot over an abstract local socket. No input or mutation API exists.
#include <vulkan/vulkan.h>

#include <android/log.h>
#include <elf.h>
#include <errno.h>
#include <pthread.h>
#include <stddef.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <unistd.h>
#include <sys/prctl.h>
#include <sys/socket.h>
#include <sys/syscall.h>
#include <sys/types.h>
#include <sys/un.h>
#include <time.h>

#include <string>
#ifdef APAS_NAV_READ
#include <vector>
#endif
#ifdef APAS_NULL_TRIAL
#include "null_trial.inc"
#endif
#ifdef APAS_RENDER_WINDOW
#include "render_window.inc"
#endif

#define TAG "APAS_OBSERVER"
#define LOGI(...) __android_log_print(ANDROID_LOG_INFO, TAG, __VA_ARGS__)

// ---------------------------------------------------------------------------
// Vulkan loader layer interface types (subset of include/vulkan/vk_layer.h)
// ---------------------------------------------------------------------------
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

enum ApasLayerFunction { APAS_LAYER_LINK_INFO = 0 };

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

constexpr char kLayerName[] = "VK_LAYER_APAS_observer";
constexpr char kSchema[] = "apas.observer/v1";

// ---------------------------------------------------------------------------
// Fixed IL2CPP export allowlist
// ---------------------------------------------------------------------------
enum SymIndex {
    SYM_DOMAIN_GET = 0,
    SYM_THREAD_CURRENT,
    SYM_THREAD_ATTACH,
    SYM_DOMAIN_GET_ASSEMBLIES,
    SYM_ASSEMBLY_GET_IMAGE,
    SYM_IMAGE_GET_NAME,
    SYM_CLASS_FROM_NAME,
    SYM_CLASS_GET_PARENT,
    SYM_CLASS_GET_TYPE,
    SYM_TYPE_GET_OBJECT,
    SYM_CLASS_GET_METHOD_FROM_NAME,
    SYM_RUNTIME_INVOKE,
    SYM_OBJECT_UNBOX,
    SYM_ARRAY_LENGTH,
    SYM_STRING_LENGTH,
    SYM_STRING_CHARS,
#ifdef APAS_HOME_READ
    SYM_OBJECT_CLASS,
    SYM_CLASS_NAME,
    SYM_FIND_FIELD,
    SYM_BOX_FIELD,
    SYM_METHOD_FLAGS,
#endif
    SYM_COUNT
};

const char *const kAllowlist[SYM_COUNT] = {
    "il2cpp_domain_get",
    "il2cpp_thread_current",
    "il2cpp_thread_attach",
    "il2cpp_domain_get_assemblies",
    "il2cpp_assembly_get_image",
    "il2cpp_image_get_name",
    "il2cpp_class_from_name",
    "il2cpp_class_get_parent",
    "il2cpp_class_get_type",
    "il2cpp_type_get_object",
    "il2cpp_class_get_method_from_name",
    "il2cpp_runtime_invoke",
    "il2cpp_object_unbox",
    "il2cpp_array_length",
    "il2cpp_string_length",
    "il2cpp_string_chars",
#ifdef APAS_HOME_READ
    "il2cpp_object_get_class",
    "il2cpp_class_get_name",
    "il2cpp_class_get_field_from_name",
    "il2cpp_field_get_value_object",
    "il2cpp_method_get_flags",
#endif
};

using DomainGetFn = void *(*)();
using ThreadCurrentFn = void *(*)();
using ThreadAttachFn = void *(*)(const void *);
using DomainGetAssembliesFn = const void **(*)(const void *, size_t *);
using AssemblyGetImageFn = const void *(*)(const void *);
using ImageGetNameFn = const char *(*)(const void *);
using ClassFromNameFn = void *(*)(const void *, const char *, const char *);
using ClassGetParentFn = void *(*)(void *);
using ClassGetTypeFn = const void *(*)(void *);
using TypeGetObjectFn = void *(*)(const void *);
using ClassGetMethodFromNameFn = const void *(*)(void *, const char *, int);
using RuntimeInvokeFn = void *(*)(const void *, void *, void **, void **);
using ObjectUnboxFn = void *(*)(void *);
using ArrayLengthFn = uintptr_t (*)(void *);
using StringLengthFn = int32_t (*)(void *);
using StringCharsFn = const uint16_t *(*)(void *);

struct Il2CppApi {
    bool symbols_ready = false;
    bool classes_ready = false;
    bool init_failure_logged = false;
    void *symbols[SYM_COUNT] = {};

    DomainGetFn domain_get = nullptr;
    ThreadCurrentFn thread_current = nullptr;
    DomainGetAssembliesFn domain_get_assemblies = nullptr;
    AssemblyGetImageFn assembly_get_image = nullptr;
    ImageGetNameFn image_get_name = nullptr;
    ClassFromNameFn class_from_name = nullptr;
    ClassGetParentFn class_get_parent = nullptr;
    ClassGetTypeFn class_get_type = nullptr;
    TypeGetObjectFn type_get_object = nullptr;
    ClassGetMethodFromNameFn class_get_method_from_name = nullptr;
    RuntimeInvokeFn runtime_invoke = nullptr;
    ObjectUnboxFn object_unbox = nullptr;
    ArrayLengthFn array_length = nullptr;
    StringLengthFn string_length = nullptr;
    StringCharsFn string_chars = nullptr;

    void *core_image = nullptr;
    void *ui_image = nullptr;
    void *button_class = nullptr;
    void *text_class = nullptr;
    void *game_object_class = nullptr;
    void *transform_class = nullptr;
    void *button_type_object = nullptr;
    void *text_type_object = nullptr;
    const void *find_objects_of_type_all = nullptr;
    const void *button_active = nullptr;
    const void *button_interactable = nullptr;
    const void *button_game_object = nullptr;
    const void *text_active = nullptr;
    const void *text_text = nullptr;
    const void *text_game_object = nullptr;
    const void *get_name = nullptr;
    const void *get_active_in_hierarchy = nullptr;
    const void *get_transform = nullptr;
    const void *get_instance_id = nullptr;
    const void *get_parent = nullptr;

    void *tmp_class = nullptr;
    void *tmp_type_object = nullptr;
    const void *tmp_active = nullptr;
    const void *tmp_text = nullptr;
    const void *tmp_game_object = nullptr;
    void *graphic_class = nullptr;
    void *graphic_type_object = nullptr;
    const void *graphic_active = nullptr;
    const void *graphic_game_object = nullptr;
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
Il2CppApi g_api;

// Snapshot state shared with the socket thread.
pthread_mutex_t g_snapshot_mutex = PTHREAD_MUTEX_INITIALIZER;
std::string g_snapshot_json;
bool g_server_started = false;
bool g_first_present_seen = false;
long g_present_tid = 0;
char g_present_thread_name[16] = {};
bool g_main_thread_rejected = false;
unsigned long long g_generation = 0;
char g_last_status[160] = "no sample yet";

// ---------------------------------------------------------------------------
// Small helpers
// ---------------------------------------------------------------------------
long CurrentTid() { return syscall(__NR_gettid); }

void ThreadName(char *out, size_t size) {
    memset(out, 0, size);
    prctl(PR_GET_NAME, out, 0, 0, 0);
}

uint64_t MonotonicMs() {
    timespec ts{};
    clock_gettime(CLOCK_MONOTONIC, &ts);
    return static_cast<uint64_t>(ts.tv_sec) * 1000ull +
           static_cast<uint64_t>(ts.tv_nsec) / 1000000ull;
}

void PublishStatusLocked(const char *reason) {
    if (strcmp(reason, g_last_status) == 0) return;
    snprintf(g_last_status, sizeof(g_last_status), "%s", reason);
    char buf[512];
    snprintf(buf, sizeof(buf),
             "{\"schema\":\"%s\",\"ready\":false,\"pid\":%d,\"reason\":\"%s\"}", kSchema,
             getpid(), reason);
    pthread_mutex_lock(&g_snapshot_mutex);
    g_snapshot_json = buf;
    pthread_mutex_unlock(&g_snapshot_mutex);
}

void PublishStatus(const char *reason) { PublishStatusLocked(reason); }

// ---------------------------------------------------------------------------
// In-memory ELF allowlist resolution
// ---------------------------------------------------------------------------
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

bool ResolveIl2CppSymbols() {
    if (g_api.symbols_ready) return true;
    uintptr_t base = FindLibraryBase("libil2cpp.so");
    if (!base) return false;
    const Elf64_Ehdr *ehdr = reinterpret_cast<const Elf64_Ehdr *>(base);
    if (memcmp(ehdr->e_ident, ELFMAG, SELFMAG) != 0 || ehdr->e_ident[EI_CLASS] != ELFCLASS64 ||
        ehdr->e_machine != EM_AARCH64) {
        return false;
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
    if (!dyn) return false;
    uintptr_t symtab = 0, strtab = 0, sysv_hash = 0;
    uint64_t strsz = 0;
    for (size_t i = 0; i < dynamic_count && dyn[i].d_tag != DT_NULL; ++i) {
        switch (dyn[i].d_tag) {
            case DT_SYMTAB: symtab = load_bias + dyn[i].d_un.d_ptr; break;
            case DT_STRTAB: strtab = load_bias + dyn[i].d_un.d_ptr; break;
            case DT_HASH: sysv_hash = load_bias + dyn[i].d_un.d_ptr; break;
            case DT_STRSZ: strsz = dyn[i].d_un.d_val; break;
            default: break;
        }
    }
    if (!symtab || !strtab || !sysv_hash || !strsz) return false;
    const uint32_t *hash = reinterpret_cast<const uint32_t *>(sysv_hash);
    const uint32_t nchain = hash[1];
    if (nchain == 0 || nchain > 100000) return false;
    const Elf64_Sym *symbols = reinterpret_cast<const Elf64_Sym *>(symtab);
    const char *strings = reinterpret_cast<const char *>(strtab);
    int resolved = 0;
    for (int k = 0; k < SYM_COUNT; ++k) g_api.symbols[k] = nullptr;
    for (uint32_t i = 1; i < nchain; ++i) {
        const Elf64_Sym &sym = symbols[i];
        if (sym.st_shndx == SHN_UNDEF || sym.st_name == 0 || sym.st_name >= strsz) continue;
        const char *name = strings + sym.st_name;
        if (memchr(name, '\0', strsz - sym.st_name) == nullptr) continue;
        for (int k = 0; k < SYM_COUNT; ++k) {
            if (kAllowlist[k] && strcmp(name, kAllowlist[k]) == 0) {
                g_api.symbols[k] = reinterpret_cast<void *>(load_bias + sym.st_value);
                ++resolved;
            }
        }
    }
    if (resolved < SYM_COUNT) {
        LOGI("il2cpp symbols incomplete resolved=%d/%d base=%p nchain=%u", resolved, SYM_COUNT,
             reinterpret_cast<void *>(base), nchain);
        return false;
    }
    g_api.domain_get = reinterpret_cast<DomainGetFn>(g_api.symbols[SYM_DOMAIN_GET]);
    g_api.thread_current = reinterpret_cast<ThreadCurrentFn>(g_api.symbols[SYM_THREAD_CURRENT]);
    g_api.domain_get_assemblies =
        reinterpret_cast<DomainGetAssembliesFn>(g_api.symbols[SYM_DOMAIN_GET_ASSEMBLIES]);
    g_api.assembly_get_image =
        reinterpret_cast<AssemblyGetImageFn>(g_api.symbols[SYM_ASSEMBLY_GET_IMAGE]);
    g_api.image_get_name = reinterpret_cast<ImageGetNameFn>(g_api.symbols[SYM_IMAGE_GET_NAME]);
    g_api.class_from_name = reinterpret_cast<ClassFromNameFn>(g_api.symbols[SYM_CLASS_FROM_NAME]);
    g_api.class_get_parent =
        reinterpret_cast<ClassGetParentFn>(g_api.symbols[SYM_CLASS_GET_PARENT]);
    g_api.class_get_type = reinterpret_cast<ClassGetTypeFn>(g_api.symbols[SYM_CLASS_GET_TYPE]);
    g_api.type_get_object = reinterpret_cast<TypeGetObjectFn>(g_api.symbols[SYM_TYPE_GET_OBJECT]);
    g_api.class_get_method_from_name = reinterpret_cast<ClassGetMethodFromNameFn>(
        g_api.symbols[SYM_CLASS_GET_METHOD_FROM_NAME]);
    g_api.runtime_invoke = reinterpret_cast<RuntimeInvokeFn>(g_api.symbols[SYM_RUNTIME_INVOKE]);
    g_api.object_unbox = reinterpret_cast<ObjectUnboxFn>(g_api.symbols[SYM_OBJECT_UNBOX]);
    g_api.array_length = reinterpret_cast<ArrayLengthFn>(g_api.symbols[SYM_ARRAY_LENGTH]);
    g_api.string_length = reinterpret_cast<StringLengthFn>(g_api.symbols[SYM_STRING_LENGTH]);
    g_api.string_chars = reinterpret_cast<StringCharsFn>(g_api.symbols[SYM_STRING_CHARS]);
    g_api.symbols_ready = true;
    LOGI("il2cpp symbols resolved=%d/%d base=%p bias=%p nchain=%u", resolved, SYM_COUNT,
         reinterpret_cast<void *>(base), reinterpret_cast<void *>(load_bias), nchain);
    return true;
}

// ---------------------------------------------------------------------------
// IL2CPP typed API setup
// ---------------------------------------------------------------------------
const void *FindMethodInHierarchy(Il2CppApi &api, void *klass, const char *name,
                                  int parameter_count = 0) {
    for (int depth = 0; klass != nullptr && depth < 12; ++depth) {
        const void *method = api.class_get_method_from_name(klass, name, parameter_count);
        if (method != nullptr) return method;
        klass = api.class_get_parent(klass);
    }
    return nullptr;
}

bool InitTypedClasses() {
    if (g_api.classes_ready) return true;
    if (!g_api.symbols_ready) return false;
    void *domain = g_api.domain_get();
    if (!domain) return false;
    size_t assembly_count = 0;
    const void **assemblies = g_api.domain_get_assemblies(domain, &assembly_count);
    if (!assemblies || assembly_count == 0 || assembly_count > 512) return false;
    void *core_image = nullptr;
    void *ui_image = nullptr;
    void *tmp_image = nullptr;
    for (size_t i = 0; i < assembly_count; ++i) {
        const void *assembly = assemblies[i];
        const void *image = assembly ? g_api.assembly_get_image(assembly) : nullptr;
        const char *name = image ? g_api.image_get_name(image) : nullptr;
        if (!name) continue;
        if (strcmp(name, "UnityEngine.CoreModule") == 0 ||
            strcmp(name, "UnityEngine.CoreModule.dll") == 0) {
            core_image = const_cast<void *>(image);
        } else if (strcmp(name, "UnityEngine.UI") == 0 ||
                   strcmp(name, "UnityEngine.UI.dll") == 0) {
            ui_image = const_cast<void *>(image);
        } else if (strcmp(name, "Unity.TextMeshPro") == 0 ||
                   strcmp(name, "Unity.TextMeshPro.dll") == 0) {
            tmp_image = const_cast<void *>(image);
        }
    }
    if (!core_image || !ui_image) {
        if (!g_api.init_failure_logged) {
            g_api.init_failure_logged = true;
            LOGI("init classes: missing images assemblies=%zu core=%d ui=%d", assembly_count,
                 core_image != nullptr, ui_image != nullptr);
        }
        return false;
    }
    void *resources_class =
        g_api.class_from_name(core_image, "UnityEngine", "Resources");
    void *game_object_class =
        g_api.class_from_name(core_image, "UnityEngine", "GameObject");
    void *transform_class =
        g_api.class_from_name(core_image, "UnityEngine", "Transform");
    void *button_class = g_api.class_from_name(ui_image, "UnityEngine.UI", "Button");
    void *text_class = g_api.class_from_name(ui_image, "UnityEngine.UI", "Text");
    if (!resources_class || !game_object_class || !transform_class || !button_class ||
        !text_class) {
        if (!g_api.init_failure_logged) {
            g_api.init_failure_logged = true;
            LOGI("init classes: missing classes resources=%d go=%d tr=%d btn=%d txt=%d",
                 resources_class != nullptr, game_object_class != nullptr,
                 transform_class != nullptr, button_class != nullptr, text_class != nullptr);
        }
        return false;
    }
    const void *find_objects =
        FindMethodInHierarchy(g_api, resources_class, "FindObjectsOfTypeAll", 1);
    const void *button_active =
        FindMethodInHierarchy(g_api, button_class, "get_isActiveAndEnabled", 0);
    const void *button_interactable =
        FindMethodInHierarchy(g_api, button_class, "get_interactable", 0);
    const void *button_go = FindMethodInHierarchy(g_api, button_class, "get_gameObject", 0);
    const void *text_active =
        FindMethodInHierarchy(g_api, text_class, "get_isActiveAndEnabled", 0);
    const void *text_text = FindMethodInHierarchy(g_api, text_class, "get_text", 0);
    const void *text_go = FindMethodInHierarchy(g_api, text_class, "get_gameObject", 0);
    const void *get_name = FindMethodInHierarchy(g_api, game_object_class, "get_name", 0);
    const void *get_active_in_hierarchy =
        FindMethodInHierarchy(g_api, game_object_class, "get_activeInHierarchy", 0);
    const void *get_transform =
        FindMethodInHierarchy(g_api, game_object_class, "get_transform", 0);
    const void *get_instance_id =
        FindMethodInHierarchy(g_api, game_object_class, "GetInstanceID", 0);
    const void *get_parent = FindMethodInHierarchy(g_api, transform_class, "get_parent", 0);
    if (!find_objects || !button_active || !button_interactable || !button_go ||
        !text_active || !text_text || !text_go || !get_name || !get_active_in_hierarchy ||
        !get_transform || !get_instance_id || !get_parent) {
        if (!g_api.init_failure_logged) {
            g_api.init_failure_logged = true;
            LOGI("init classes: missing methods fo=%d ba=%d bi=%d bg=%d ta=%d tt=%d tg=%d "
                 "gn=%d ah=%d gt=%d gi=%d gp=%d",
                 find_objects != nullptr, button_active != nullptr, button_interactable != nullptr,
                 button_go != nullptr, text_active != nullptr, text_text != nullptr,
                 text_go != nullptr, get_name != nullptr, get_active_in_hierarchy != nullptr,
                 get_transform != nullptr, get_instance_id != nullptr, get_parent != nullptr);
        }
        return false;
    }
    const void *button_type = g_api.class_get_type(button_class);
    const void *text_type = g_api.class_get_type(text_class);
    void *button_type_object = button_type ? g_api.type_get_object(button_type) : nullptr;
    void *text_type_object = text_type ? g_api.type_get_object(text_type) : nullptr;
    if (!button_type_object || !text_type_object) return false;
    g_api.core_image = core_image;
    g_api.ui_image = ui_image;
    g_api.button_class = button_class;
    g_api.text_class = text_class;
    g_api.game_object_class = game_object_class;
    g_api.transform_class = transform_class;
    g_api.button_type_object = button_type_object;
    g_api.text_type_object = text_type_object;
    g_api.find_objects_of_type_all = find_objects;
    g_api.button_active = button_active;
    g_api.button_interactable = button_interactable;
    g_api.button_game_object = button_go;
    g_api.text_active = text_active;
    g_api.text_text = text_text;
    g_api.text_game_object = text_go;
    g_api.get_name = get_name;
    g_api.get_active_in_hierarchy = get_active_in_hierarchy;
    g_api.get_transform = get_transform;
    g_api.get_instance_id = get_instance_id;
    g_api.get_parent = get_parent;

    // Optional typed sources: TextMeshProUGUI and the generic UI Graphic base.
    void *tmp_class = tmp_image ? g_api.class_from_name(tmp_image, "TMPro", "TextMeshProUGUI")
                                : nullptr;
    if (tmp_class) {
        const void *tmp_type = g_api.class_get_type(tmp_class);
        void *tmp_type_object = tmp_type ? g_api.type_get_object(tmp_type) : nullptr;
        const void *tmp_active =
            FindMethodInHierarchy(g_api, tmp_class, "get_isActiveAndEnabled", 0);
        const void *tmp_text = FindMethodInHierarchy(g_api, tmp_class, "get_text", 0);
        const void *tmp_go = FindMethodInHierarchy(g_api, tmp_class, "get_gameObject", 0);
        if (tmp_type_object && tmp_active && tmp_text && tmp_go) {
            g_api.tmp_class = tmp_class;
            g_api.tmp_type_object = tmp_type_object;
            g_api.tmp_active = tmp_active;
            g_api.tmp_text = tmp_text;
            g_api.tmp_game_object = tmp_go;
        }
    }
    void *graphic_class = g_api.class_from_name(ui_image, "UnityEngine.UI", "Graphic");
    if (graphic_class) {
        const void *graphic_type = g_api.class_get_type(graphic_class);
        void *graphic_type_object = graphic_type ? g_api.type_get_object(graphic_type) : nullptr;
        const void *graphic_active =
            FindMethodInHierarchy(g_api, graphic_class, "get_isActiveAndEnabled", 0);
        const void *graphic_go =
            FindMethodInHierarchy(g_api, graphic_class, "get_gameObject", 0);
        if (graphic_type_object && graphic_active && graphic_go) {
            g_api.graphic_class = graphic_class;
            g_api.graphic_type_object = graphic_type_object;
            g_api.graphic_active = graphic_active;
            g_api.graphic_game_object = graphic_go;
        }
    }
    g_api.classes_ready = true;
    LOGI("typed classes ready assemblies=%zu tmp=%d graphic=%d", assembly_count,
         g_api.tmp_class != nullptr, g_api.graphic_class != nullptr);
    return true;
}

// ---------------------------------------------------------------------------
// Typed invocation helpers (UnityMain thread only)
// ---------------------------------------------------------------------------
void *InvokeObject(const void *method, void *instance, void **arguments = nullptr) {
    if (!method) return nullptr;
    void *exception = nullptr;
    void *value = g_api.runtime_invoke(method, instance, arguments, &exception);
    return exception == nullptr ? value : nullptr;
}

bool InvokeBool(const void *method, void *instance, bool *value) {
    void *boxed = InvokeObject(method, instance);
    if (!boxed) return false;
    void *raw = g_api.object_unbox(boxed);
    if (!raw) return false;
    uint8_t byte = 0;
    memcpy(&byte, raw, sizeof(byte));
    *value = byte != 0;
    return true;
}

bool InvokeInt(const void *method, void *instance, int32_t *value) {
    void *boxed = InvokeObject(method, instance);
    if (!boxed) return false;
    void *raw = g_api.object_unbox(boxed);
    if (!raw) return false;
    memcpy(value, raw, sizeof(*value));
    return true;
}

void AppendJsonStringFromUtf16(std::string &out, const uint16_t *chars, int32_t length,
                               int32_t max_units) {
    out.push_back('"');
    int32_t limit = length;
    bool cut = false;
    if (limit < 0) limit = 0;
    if (limit > max_units) {
        limit = max_units;
        cut = true;
    }
    char escape[8];
    for (int32_t i = 0; i < limit; ++i) {
        const uint16_t c = chars[i];
        if (c >= 0x20 && c < 0x7f && c != '"' && c != '\\') {
            out.push_back(static_cast<char>(c));
        } else if (c == '"' || c == '\\') {
            out.push_back('\\');
            out.push_back(static_cast<char>(c));
        } else {
            snprintf(escape, sizeof(escape), "\\u%04x", static_cast<unsigned>(c));
            out.append(escape);
        }
    }
    if (cut) out.append("\\u2026");
    out.push_back('"');
}

void AppendStringObject(std::string &out, void *string_object, int32_t max_units) {
    if (!string_object) {
        out.append("null");
        return;
    }
    const int32_t length = g_api.string_length(string_object);
    const uint16_t *chars = g_api.string_chars(string_object);
    if (length < 0 || length > 4096 || !chars) {
        out.append("\"\"");
        return;
    }
    AppendJsonStringFromUtf16(out, chars, length, max_units);
}

void AppendObjectName(std::string &out, void *unity_object, int32_t max_units) {
    if (!unity_object) {
        out.append("null");
        return;
    }
    AppendStringObject(out, InvokeObject(g_api.get_name, unity_object), max_units);
}

struct PathBuffer {
    uint16_t units[192];
    int length = 0;
    bool truncated = false;
};

void BuildTransformPath(void *transform, PathBuffer *path) {
    uint16_t parts[20][48];
    int part_lengths[20] = {};
    int count = 0;
    void *current = transform;
    while (current && count < 20) {
        void *name_object = InvokeObject(g_api.get_name, current);
        if (!name_object) break;
        const int32_t length = g_api.string_length(name_object);
        const uint16_t *chars = g_api.string_chars(name_object);
        if (length <= 0 || !chars) break;
        int32_t copy = length < 48 ? length : 48;
        memcpy(parts[count], chars, static_cast<size_t>(copy) * sizeof(uint16_t));
        part_lengths[count] = copy;
        ++count;
        current = InvokeObject(g_api.get_parent, current);
    }
    int position = 0;
    for (int i = count - 1; i >= 0; --i) {
        if (position > 0) {
            if (position < static_cast<int>(sizeof(path->units) / sizeof(path->units[0]))) {
                path->units[position++] = u'/';
            } else {
                path->truncated = true;
            }
        }
        for (int j = 0; j < part_lengths[i]; ++j) {
            if (position < static_cast<int>(sizeof(path->units) / sizeof(path->units[0]))) {
                path->units[position++] = parts[i][j];
            } else {
                path->truncated = true;
            }
        }
    }
    path->length = position;
}

void AppendTransformPath(std::string &out, void *transform) {
    if (!transform) {
        out.append("\"\"");
        return;
    }
    PathBuffer path;
    BuildTransformPath(transform, &path);
    AppendJsonStringFromUtf16(out, path.units, path.length, 192);
}

uintptr_t CollectLoadedInstances(void *type_object, void **dest, size_t capacity) {
    if (!type_object || !dest || capacity == 0) return 0;
    void *arguments[1] = {type_object};
    void *array = InvokeObject(g_api.find_objects_of_type_all, nullptr, arguments);
    if (!array) return 0;
    const uintptr_t length = g_api.array_length(array);
    if (length == 0) return 0;
    const uintptr_t header_length = reinterpret_cast<const uintptr_t *>(array)[3];
    if (header_length != length) return 0;
    const size_t copy_count = length < capacity ? static_cast<size_t>(length) : capacity;
    const auto *elements = reinterpret_cast<void *const *>(
        reinterpret_cast<const uint8_t *>(array) + 4 * sizeof(void *));
    for (size_t i = 0; i < copy_count; ++i) dest[i] = elements[i];
    return length;
}

constexpr size_t kButtonScan = 1024;
constexpr size_t kButtonEmit = 128;
constexpr size_t kTextScan = 2048;
#ifdef APAS_HOME_READ
constexpr size_t kTextEmit = 160;
#else
constexpr size_t kTextEmit = 64;
#endif
#ifdef APAS_NAV_READ
// The active HUD can be beyond ten thousand inactive/cached graphics.
constexpr size_t kGraphicScan = 32768;
constexpr size_t kGraphicEmit = 640;
#else
constexpr size_t kGraphicScan = 1024;
constexpr size_t kGraphicEmit = 48;
#endif
constexpr size_t kMaxSnapshotBytes = 180000;

struct SnapshotCounts {
    uintptr_t buttons_loaded = 0;
    size_t buttons_emitted = 0;
    size_t active_buttons = 0;
    size_t interactable_buttons = 0;
    bool buttons_truncated = false;
    uintptr_t texts_loaded = 0;
    size_t texts_emitted = 0;
    bool texts_truncated = false;
    uintptr_t tmp_texts_loaded = 0;
    size_t tmp_texts_emitted = 0;
    bool tmp_texts_truncated = false;
    uintptr_t graphics_loaded = 0;
    size_t graphics_emitted = 0;
    bool graphics_truncated = false;
    size_t errors = 0;
};

void AppendCommonField(std::string &out, void *unity_object, void *transform) {
    AppendObjectName(out, unity_object, 64);
    out.append(",\"path\":");
    AppendTransformPath(out, transform);
}

#ifdef APAS_HOME_READ
namespace home_read { void addPoint(std::string&, void*, void*); }
#endif
bool BuildSnapshot(unsigned long long frame, std::string &out, SnapshotCounts *counts) {
    if (!ResolveIl2CppSymbols()) {
        PublishStatus("il2cpp_symbols_unavailable");
        return false;
    }
    if (!g_api.thread_current || g_api.thread_current() == nullptr) {
        PublishStatus("main_thread_not_attached_to_il2cpp");
        return false;
    }
    if (!InitTypedClasses()) {
        PublishStatus("typed_classes_not_ready");
        return false;
    }
    void *button_objects[kButtonScan] = {};
    void *text_objects[kTextScan] = {};
    void *tmp_text_objects[kTextScan] = {};
#ifdef APAS_NAV_READ
    std::vector<void *> graphic_storage(kGraphicScan);
    void **graphic_objects = graphic_storage.data();
#else
    void *graphic_objects[kGraphicScan] = {};
#endif
    counts->buttons_loaded =
        CollectLoadedInstances(g_api.button_type_object, button_objects, kButtonScan);
    counts->texts_loaded =
        CollectLoadedInstances(g_api.text_type_object, text_objects, kTextScan);
    if (g_api.tmp_type_object) {
        counts->tmp_texts_loaded =
            CollectLoadedInstances(g_api.tmp_type_object, tmp_text_objects, kTextScan);
    }
    if (g_api.graphic_type_object) {
        counts->graphics_loaded =
            CollectLoadedInstances(g_api.graphic_type_object, graphic_objects, kGraphicScan);
    }
    if (counts->buttons_loaded == 0 && counts->texts_loaded == 0) {
        // Could be an early loading frame. Still publish a coherent empty result.
    }

    out.clear();
    out.reserve(16384);
    char head[512];
    const uint64_t now_ms = MonotonicMs();
    snprintf(head, sizeof(head),
             "{\"schema\":\"%s\",\"ready\":true,\"pid\":%d,\"sampled_tid\":%ld,"
             "\"thread_name\":\"%s\",\"main_thread\":true,\"generation\":%llu,"
             "\"frame\":%llu,\"monotonic_ms\":%llu,\"unity_frame\":%d,",
             kSchema, getpid(), CurrentTid(), g_present_thread_name,
             static_cast<unsigned long long>(g_generation + 1),
             static_cast<unsigned long long>(frame), static_cast<unsigned long long>(now_ms),
             -1);
    out.append(head);

    // Buttons
    out.append("\"buttons\":[");
    bool first = true;
    const size_t button_copy = counts->buttons_loaded < kButtonScan
                                   ? static_cast<size_t>(counts->buttons_loaded)
                                   : kButtonScan;
    if (counts->buttons_loaded > kButtonScan) counts->buttons_truncated = true;
    for (size_t i = 0; i < button_copy; ++i) {
        if (counts->buttons_emitted >= kButtonEmit) {
            counts->buttons_truncated = true;
            break;
        }
        void *button = button_objects[i];
        if (!button) continue;
        bool active = false;
        bool interactable = false;
        if (!InvokeBool(g_api.button_active, button, &active) ||
            !InvokeBool(g_api.button_interactable, button, &interactable)) {
            ++counts->errors;
            continue;
        }
        void *game_object = InvokeObject(g_api.button_game_object, button);
        if (!game_object) {
            ++counts->errors;
            continue;
        }
        bool active_in_hierarchy = false;
        if (!InvokeBool(g_api.get_active_in_hierarchy, game_object, &active_in_hierarchy)) {
            ++counts->errors;
            continue;
        }
        if (!active_in_hierarchy) continue;
        if (out.size() > kMaxSnapshotBytes - 1536) {
            counts->buttons_truncated = true;
            break;
        }
        void *transform = InvokeObject(g_api.get_transform, game_object);
        int32_t instance_id = 0;
        InvokeInt(g_api.get_instance_id, game_object, &instance_id);
        if (!first) out.push_back(',');
        first = false;
        out.append("{\"name\":");
        AppendCommonField(out, game_object, transform);
        char tail[160];
        snprintf(tail, sizeof(tail),
                 ",\"instance_id\":%d,\"active\":%s,\"interactable\":%s,\"hierarchy\":true}",
                 instance_id, active ? "true" : "false", interactable ? "true" : "false");
        out.append(tail);
        ++counts->buttons_emitted;
        if (active) ++counts->active_buttons;
        if (interactable) ++counts->interactable_buttons;
    }
    out.append("],\"buttons_loaded\":");
    char nums[256];
    snprintf(nums, sizeof(nums),
             "%llu,\"buttons_truncated\":%s,\"active_button_count\":%zu,"
             "\"interactable_button_count\":%zu,\"texts\":[",
             static_cast<unsigned long long>(counts->buttons_loaded),
             counts->buttons_truncated ? "true" : "false", counts->active_buttons,
             counts->interactable_buttons);
    out.append(nums);

    // Texts
    first = true;
    const size_t text_copy =
        counts->texts_loaded < kTextScan ? static_cast<size_t>(counts->texts_loaded) : kTextScan;
    if (counts->texts_loaded > kTextScan) counts->texts_truncated = true;
    for (size_t i = 0; i < text_copy; ++i) {
        if (counts->texts_emitted >= kTextEmit) {
            counts->texts_truncated = true;
            break;
        }
        void *text = text_objects[i];
        if (!text) continue;
        bool active = false;
        if (!InvokeBool(g_api.text_active, text, &active)) {
            ++counts->errors;
            continue;
        }
        void *game_object = InvokeObject(g_api.text_game_object, text);
        if (!game_object) {
            ++counts->errors;
            continue;
        }
        bool active_in_hierarchy = false;
        if (!InvokeBool(g_api.get_active_in_hierarchy, game_object, &active_in_hierarchy)) {
            ++counts->errors;
            continue;
        }
        if (!active_in_hierarchy) continue;
        void *text_string = InvokeObject(g_api.text_text, text);
        if (!text_string) continue;
        const int32_t text_length = g_api.string_length(text_string);
        if (text_length <= 0) continue;
        if (out.size() > kMaxSnapshotBytes - 2048) {
            counts->texts_truncated = true;
            break;
        }
        void *transform = InvokeObject(g_api.get_transform, game_object);
        int32_t instance_id = 0;
        InvokeInt(g_api.get_instance_id, game_object, &instance_id);
        if (!first) out.push_back(',');
        first = false;
        out.append("{\"name\":");
        AppendCommonField(out, game_object, transform);
        out.append(",\"text\":");
        AppendStringObject(out, text_string, 80);
        snprintf(nums, sizeof(nums), ",\"instance_id\":%d,\"active\":%s,\"hierarchy\":true}",
                 instance_id, active ? "true" : "false");
        out.append(nums);
        ++counts->texts_emitted;
    }
    snprintf(nums, sizeof(nums),
             "],\"texts_loaded\":%llu,\"texts_truncated\":%s,\"tmp_texts\":[",
             static_cast<unsigned long long>(counts->texts_loaded),
             counts->texts_truncated ? "true" : "false");
    out.append(nums);

    // TextMeshProUGUI texts (when Unity.TextMeshPro is present)
    first = true;
    const size_t tmp_copy = counts->tmp_texts_loaded < kTextScan
                                ? static_cast<size_t>(counts->tmp_texts_loaded)
                                : kTextScan;
    if (counts->tmp_texts_loaded > kTextScan) counts->tmp_texts_truncated = true;
    for (size_t i = 0; i < tmp_copy; ++i) {
        if (counts->tmp_texts_emitted >= kTextEmit) {
            counts->tmp_texts_truncated = true;
            break;
        }
        void *text = tmp_text_objects[i];
        if (!text) continue;
        bool active = false;
        if (!InvokeBool(g_api.tmp_active, text, &active)) {
            ++counts->errors;
            continue;
        }
        void *game_object = InvokeObject(g_api.tmp_game_object, text);
        if (!game_object) {
            ++counts->errors;
            continue;
        }
        bool active_in_hierarchy = false;
        if (!InvokeBool(g_api.get_active_in_hierarchy, game_object, &active_in_hierarchy)) {
            ++counts->errors;
            continue;
        }
        if (!active_in_hierarchy) continue;
        void *text_string = InvokeObject(g_api.tmp_text, text);
        if (!text_string) continue;
        const int32_t text_length = g_api.string_length(text_string);
        if (text_length <= 0) continue;
        if (out.size() > kMaxSnapshotBytes - 2048) {
            counts->tmp_texts_truncated = true;
            break;
        }
        void *transform = InvokeObject(g_api.get_transform, game_object);
        int32_t instance_id = 0;
        InvokeInt(g_api.get_instance_id, game_object, &instance_id);
        if (!first) out.push_back(',');
        first = false;
        out.append("{\"name\":");
        AppendCommonField(out, game_object, transform);
#ifdef APAS_HOME_READ
        home_read::addPoint(out,text,transform);
#endif
        out.append(",\"text\":");
        AppendStringObject(out, text_string, 80);
        snprintf(nums, sizeof(nums), ",\"instance_id\":%d,\"active\":%s,\"hierarchy\":true}",
                 instance_id, active ? "true" : "false");
        out.append(nums);
        ++counts->tmp_texts_emitted;
    }
    snprintf(nums, sizeof(nums),
             "],\"tmp_texts_loaded\":%llu,\"tmp_texts_truncated\":%s,\"graphics\":[",
             static_cast<unsigned long long>(counts->tmp_texts_loaded),
             counts->tmp_texts_truncated ? "true" : "false");
    out.append(nums);

    // Active UnityEngine.UI.Graphic components (diagnostic names/paths only)
    first = true;
    const size_t graphic_copy = counts->graphics_loaded < kGraphicScan
                                    ? static_cast<size_t>(counts->graphics_loaded)
                                    : kGraphicScan;
    if (counts->graphics_loaded > kGraphicScan) counts->graphics_truncated = true;
    for (size_t i = 0; i < graphic_copy; ++i) {
        if (counts->graphics_emitted >= kGraphicEmit) {
            counts->graphics_truncated = true;
            break;
        }
        void *graphic = graphic_objects[i];
        if (!graphic) continue;
        bool active = false;
        if (!InvokeBool(g_api.graphic_active, graphic, &active)) {
            ++counts->errors;
            continue;
        }
        void *game_object = InvokeObject(g_api.graphic_game_object, graphic);
        if (!game_object) {
            ++counts->errors;
            continue;
        }
        bool active_in_hierarchy = false;
        if (!InvokeBool(g_api.get_active_in_hierarchy, game_object, &active_in_hierarchy)) {
            ++counts->errors;
            continue;
        }
        if (!active_in_hierarchy) continue;
        if (out.size() > kMaxSnapshotBytes - 1024) {
            counts->graphics_truncated = true;
            break;
        }
        void *transform = InvokeObject(g_api.get_transform, game_object);
        int32_t instance_id = 0;
        InvokeInt(g_api.get_instance_id, game_object, &instance_id);
        if (!first) out.push_back(',');
        first = false;
        out.append("{\"name\":");
        AppendCommonField(out, game_object, transform);
#if defined(APAS_NAV_READ) && defined(APAS_HOME_READ)
        home_read::addPoint(out,graphic,transform);
#endif
        snprintf(nums, sizeof(nums), ",\"instance_id\":%d,\"active\":%s}", instance_id,
                 active ? "true" : "false");
        out.append(nums);
        ++counts->graphics_emitted;
    }
    snprintf(nums, sizeof(nums),
             "],\"graphics_loaded\":%llu,\"graphics_truncated\":%s,\"error_count\":%zu}",
             static_cast<unsigned long long>(counts->graphics_loaded),
             counts->graphics_truncated ? "true" : "false", counts->errors);
    out.append(nums);
    return true;
}

#ifdef APAS_HOME_READ
#include "home_read.inc"
#endif

void PublishSnapshot(std::string &json) {
    ++g_generation;
    pthread_mutex_lock(&g_snapshot_mutex);
    g_snapshot_json.swap(json);
    pthread_mutex_unlock(&g_snapshot_mutex);
}

// ---------------------------------------------------------------------------
// Local socket server
// ---------------------------------------------------------------------------
bool SendAll(int socket, const char *data, size_t size) {
    while (size > 0) {
        const ssize_t sent = send(socket, data, size, MSG_NOSIGNAL);
        if (sent <= 0) return false;
        data += sent;
        size -= static_cast<size_t>(sent);
    }
    return true;
}

void *ServerThread(void *) {
    int fd = socket(AF_UNIX, SOCK_STREAM | SOCK_CLOEXEC, 0);
    if (fd < 0) {
        LOGI("observer socket create failed errno=%d", errno);
        return nullptr;
    }
    sockaddr_un address{};
    address.sun_family = AF_UNIX;
    char name[64];
    snprintf(name, sizeof(name), "apas.observer.%d", getpid());
    const size_t name_length = strlen(name);
    memcpy(address.sun_path + 1, name, name_length);
    const socklen_t address_length =
        static_cast<socklen_t>(offsetof(sockaddr_un, sun_path) + 1 + name_length);
    if (bind(fd, reinterpret_cast<sockaddr *>(&address), address_length) != 0 ||
        listen(fd, 8) != 0) {
        LOGI("observer socket bind/listen failed errno=%d", errno);
        close(fd);
        return nullptr;
    }
    LOGI("observer socket ready name=%s pid=%d", name, getpid());
    for (;;) {
        int client = accept4(fd, nullptr, nullptr, SOCK_CLOEXEC);
        if (client < 0) continue;
        ucred credentials{};
        socklen_t credentials_length = sizeof(credentials);
        if (getsockopt(client, SOL_SOCKET, SO_PEERCRED, &credentials, &credentials_length) != 0 ||
            (credentials.uid != 0 && credentials.uid != 2000 &&
             credentials.uid != static_cast<uid_t>(getuid()))) {
            close(client);
            continue;
        }
        timeval timeout{};
        timeout.tv_sec = 2;
        setsockopt(client, SOL_SOCKET, SO_RCVTIMEO, &timeout, sizeof(timeout));
        char request[96] = {};
        const ssize_t received = recv(client, request, sizeof(request) - 1, 0);
        bool valid = false;
        if (received > 0) {
            const size_t length = static_cast<size_t>(received);
            const char *get_line = "GET /v1/snapshot";
            const size_t get_length = strlen(get_line);
            if (length >= get_length && memcmp(request, get_line, get_length) == 0) {
                const char *rest = request + get_length;
                const size_t rest_length = length - get_length;
                valid = (rest_length == 1 && rest[0] == '\n') ||
                        (rest_length == 2 && rest[0] == '\r' && rest[1] == '\n');
            }
        }
        if (valid) {
            pthread_mutex_lock(&g_snapshot_mutex);
            std::string response = g_snapshot_json;
            pthread_mutex_unlock(&g_snapshot_mutex);
            if (response.empty()) {
                response = std::string("{\"schema\":\"") + kSchema +
                           "\",\"ready\":false,\"reason\":\"no_snapshot\"}\n";
            } else if (response.back() != '\n') {
                response.push_back('\n');
            }
            SendAll(client, response.data(), response.size());
        } else {
            const char *bad = "{\"schema\":\"apas.observer/v1\",\"ready\":false,"
                              "\"reason\":\"bad_request\"}\n";
            SendAll(client, bad, strlen(bad));
        }
        close(client);
    }
    return nullptr;
}

void StartServerOnce() {
    if (g_server_started) return;
    g_server_started = true;
    pthread_t thread;
    if (pthread_create(&thread, nullptr, ServerThread, nullptr) == 0) {
        pthread_detach(thread);
    } else {
        LOGI("observer socket thread create failed");
    }
}

// ---------------------------------------------------------------------------
// Vulkan layer hooks
// ---------------------------------------------------------------------------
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
    strncpy(properties->description, "APAS read-only observer layer (authorized test only)",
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
    return VK_SUCCESS;
}

VKAPI_ATTR VkResult VKAPI_CALL vkEnumerateInstanceLayerProperties(
    uint32_t *property_count, VkLayerProperties *properties) {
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
#ifdef APAS_NULL_TRIAL
    if (instance) {
        if (auto fn = null_trial::resolve(name)) return fn;
    }
#endif
#ifdef APAS_RENDER_WINDOW
    if (instance) {
        if (auto fn = render_window::resolve(name)) return fn;
    }
#endif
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
#ifdef APAS_NULL_TRIAL
    if (next && g_device_count == 1) {
        if (auto fn = null_trial::resolve(name)) return fn;
    }
#endif
#ifdef APAS_RENDER_WINDOW
    if (next && g_device_count == 1) {
        if (auto fn = render_window::resolve(name)) return fn;
    }
#endif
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
    if (result == VK_SUCCESS) {
        RememberInstance(*instance, next_gipa);
        LOGI("CreateInstance ok instance=%p tid=%ld", *instance, CurrentTid());
    }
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
    if (result == VK_SUCCESS) {
        RememberDevice(*device, next_gdpa);
#ifdef APAS_NULL_TRIAL
        null_trial::gpu = *device;
        null_trial::proc = next_gdpa;
        null_trial::family = create_info->pQueueCreateInfos[0].queueFamilyIndex;
#endif
#ifdef APAS_RENDER_WINDOW
        if (g_device_count == 1) render_window::setup(*device, next_gdpa);
#endif
        LOGI("CreateDevice ok device=%p tid=%ld", *device, CurrentTid());
    }
    return result;
}

VkResult VKAPI_CALL HookQueuePresentKHR(VkQueue queue, const VkPresentInfoKHR *present_info) {
    const unsigned long long n = ++g_present_count;
    if (!g_first_present_seen) {
        g_first_present_seen = true;
        g_present_tid = CurrentTid();
        ThreadName(g_present_thread_name, sizeof(g_present_thread_name));
        StartServerOnce();
        LOGI("first Present tid=%ld name=%s pid=%d", g_present_tid, g_present_thread_name,
             getpid());
        if (strcmp(g_present_thread_name, "UnityMain") != 0) {
            g_main_thread_rejected = true;
            PublishStatus("present_thread_not_unity_main");
            LOGI("sampling disabled: Present not on UnityMain (use -force-gfx-st)");
        }
    }
    if (!g_main_thread_rejected && g_present_tid == CurrentTid() &&
        strcmp(g_present_thread_name, "UnityMain") == 0) {
        if (!g_api.symbols_ready && (n == 1 || n % 30 == 0)) ResolveIl2CppSymbols();
        if (g_api.symbols_ready && !g_api.classes_ready && n % 15 == 0) InitTypedClasses();
        bool due = n % 30 == 0;
#ifdef APAS_NULL_TRIAL
        static uint64_t previous = 0;
        due = MonotonicMs() >= previous + 900;
        if (due) previous = MonotonicMs();
#endif
        if (g_api.symbols_ready && g_api.classes_ready && due) {
            static std::string scratch;
            SnapshotCounts counts;
            if (BuildSnapshot(n, scratch, &counts)) {
#ifdef APAS_HOME_READ
                home_read::append(scratch);
#endif
#ifdef APAS_NULL_TRIAL
                null_trial::append(scratch);
#endif
#ifdef APAS_RENDER_WINDOW
                render_window::append(scratch);
#endif
                const size_t size = scratch.size();
                PublishSnapshot(scratch);
                if (g_generation <= 3 || g_generation % 20 == 0) {
                    LOGI("snapshot generation=%llu frame=%llu buttons=%zu/%llu texts=%zu/%llu "
                         "errors=%zu bytes=%zu",
                         static_cast<unsigned long long>(g_generation), static_cast<unsigned long long>(n),
                         counts.buttons_emitted,
                         static_cast<unsigned long long>(counts.buttons_loaded),
                         counts.texts_emitted, static_cast<unsigned long long>(counts.texts_loaded),
                         counts.errors, size);
                }
            }
        }
    }
    if (!g_next_present) return VK_ERROR_DEVICE_LOST;
#ifdef APAS_NULL_TRIAL
    VkResult rc = null_trial::show(g_next_present,queue,present_info);
    null_trial::pace();
    return rc;
#else
#ifdef APAS_RENDER_WINDOW
    VkResult result = g_next_present(queue, present_info);
    if (result != VK_SUCCESS && result != VK_SUBOPTIMAL_KHR) ++render_window::errors;
    render_window::tick(!g_main_thread_rejected && g_present_tid == CurrentTid()
                        && g_device_count == 1 && g_generation > 1);
    return result;
#else
    return g_next_present(queue, present_info);
#endif
#endif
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
