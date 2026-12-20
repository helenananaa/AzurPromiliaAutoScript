// Closed-world Android/Vulkan 1.x test for the Unity 2022.3 ARM64 player.
// Not a general Vulkan implementation. One graphics/present queue, one device.
// Preserve native command-buffer handles. Model fences and WSI locally.
// Application commands, graphics and compute pipelines never reach the GPU.
#include <atomic>
#include <mutex>
#include <vector>
#include <unordered_map>
#include <unordered_set>
#include <sys/mman.h>
#include <sys/system_properties.h>

namespace null_trial {
using Counter = std::atomic<uint64_t>;
Counter commands{}, draws{}, dispatches{}, readbacks{}, removed{}, submissions{}, faults{};
Counter pipelines{}, bytes{}, mapped{}, clears{}, presents{}, queries{}, unexpected{};
std::atomic<uintptr_t> serial{0x10000};
VkDevice gpu;
PFN_vkGetDeviceProcAddr proc;
uint32_t family;
uint64_t next_tick;
int limit = 0;

// Memory consumed only when mapped and touched by the CPU. No simulated
// allocation is handed to a native vkBind*, descriptor update, or queue.
struct Block { VkDeviceSize size; void* base; };
std::mutex lock;
std::unordered_map<VkDeviceMemory, Block> blocks;
template<class H> H id() { return reinterpret_cast<H>(serial.fetch_add(16)); }
VkResult VKAPI_CALL allocate(VkDevice, const VkMemoryAllocateInfo* info,
                             const VkAllocationCallbacks*, VkDeviceMemory* out) {
    if (!info->allocationSize || info->allocationSize > (1ull<<34)) {
        ++faults;
        return VK_ERROR_OUT_OF_DEVICE_MEMORY;
    }
    std::lock_guard<std::mutex> guard(lock);
    *out = id<VkDeviceMemory>();
    blocks.emplace(*out, Block{info->allocationSize, nullptr});
    bytes += info->allocationSize;
    return VK_SUCCESS;
}
void VKAPI_CALL release(VkDevice, VkDeviceMemory mem, const VkAllocationCallbacks*) {
    if (!mem) return;
    std::lock_guard<std::mutex> guard(lock);
    auto it = blocks.find(mem);
    if (it == blocks.end()) { ++faults; return; }
    if (it->second.base) {
        munmap(it->second.base, it->second.size);
        mapped -= it->second.size;
    }
    bytes -= it->second.size;
    blocks.erase(it);
}
VkResult VKAPI_CALL map(VkDevice, VkDeviceMemory mem, VkDeviceSize offset,
                        VkDeviceSize size, VkMemoryMapFlags, void** out) {
    std::lock_guard<std::mutex> guard(lock);
    auto it = blocks.find(mem);
    if (it == blocks.end() || offset >= it->second.size ||
        (size != VK_WHOLE_SIZE && size > it->second.size - offset)) {
        ++faults;
        return VK_ERROR_MEMORY_MAP_FAILED;
    }
    auto& block = it->second;
    if (!block.base) {
        auto ptr = mmap(nullptr, block.size, PROT_READ | PROT_WRITE,
                        MAP_PRIVATE | MAP_ANONYMOUS, -1, 0);
        if (ptr == MAP_FAILED) { ++faults; return VK_ERROR_MEMORY_MAP_FAILED; }
        block.base = ptr;
        mapped += block.size;
    }
    *out = static_cast<char*>(block.base) + offset;
    return VK_SUCCESS;
}
void VKAPI_CALL commitment(VkDevice, VkDeviceMemory, VkDeviceSize* out) { *out = 0; }
template<class F> struct Noop;
template<class... Args> struct Noop<void(*)(Args...)> {
    static void VKAPI_CALL discard(Args...) {}
    static void VKAPI_CALL cmd(Args...) { ++commands; }
    static void VKAPI_CALL draw(Args...) { ++commands; ++draws; }
    static void VKAPI_CALL dispatch(Args...) { ++commands; ++dispatches; }
    static void VKAPI_CALL readback(Args...) { ++commands; ++readbacks; }
};
template<class... Args> struct Noop<VkResult(*)(Args...)> {
    static VkResult VKAPI_CALL success(Args...) { return VK_SUCCESS; }
};
template<class Info, class Handle>
VkResult VKAPI_CALL object(VkDevice, const Info*, const VkAllocationCallbacks*, Handle* out) {
    *out = id<Handle>();
    return VK_SUCCESS;
}
template<class Info>
VkResult VKAPI_CALL pipeline(VkDevice, VkPipelineCache, uint32_t n, const Info*,
                            const VkAllocationCallbacks*, VkPipeline* out) {
    for (uint32_t i=0; i<n; ++i) out[i]=id<VkPipeline>();
    pipelines += n;
    return VK_SUCCESS;
}
VkResult VKAPI_CALL query(VkDevice, VkQueryPool, uint32_t, uint32_t n, size_t size,
                          void* data, VkDeviceSize stride, VkQueryResultFlags flags) {
    ++queries;
    memset(data, 0, size);
    if (flags & VK_QUERY_RESULT_WITH_AVAILABILITY_BIT) {
        size_t width = flags & VK_QUERY_RESULT_64_BIT ? 8 : 4;
        for (uint32_t i=0; i<n; ++i) {
            if (i*stride + 2*width <= size) static_cast<uint8_t*>(data)[i*stride + width] = 1;
        }
    }
    return VK_SUCCESS;
}

// No native swapchain or GPU submissions. Synchronous completion is only
// meaningful for this player with all graphics and compute commands dropped.
std::unordered_set<VkFence> signaled;
VkResult VKAPI_CALL fenceCreate(VkDevice, const VkFenceCreateInfo* ci, const VkAllocationCallbacks*, VkFence* out) {
    std::lock_guard<std::mutex> guard(lock);
    *out = id<VkFence>();
    if (ci->flags & VK_FENCE_CREATE_SIGNALED_BIT) signaled.insert(*out);
    return VK_SUCCESS;
}
void VKAPI_CALL fenceDestroy(VkDevice, VkFence f, const VkAllocationCallbacks*) {
    std::lock_guard<std::mutex> guard(lock);
    signaled.erase(f);
}
VkResult VKAPI_CALL fenceReset(VkDevice, uint32_t n, const VkFence* fences) {
    std::lock_guard<std::mutex> guard(lock);
    for (uint32_t i=0; i<n; ++i) signaled.erase(fences[i]);
    return VK_SUCCESS;
}
VkResult VKAPI_CALL fenceStatus(VkDevice, VkFence f) {
    std::lock_guard<std::mutex> guard(lock);
    return signaled.count(f) ? VK_SUCCESS : VK_NOT_READY;
}
VkResult VKAPI_CALL fenceWait(VkDevice, uint32_t n, const VkFence* fences, VkBool32 all, uint64_t) {
    std::lock_guard<std::mutex> guard(lock);
    uint32_t done=0;
    for (uint32_t i=0;i<n;++i) done+=signaled.count(fences[i]);
    return (all ? done==n : done!=0) ? VK_SUCCESS : VK_TIMEOUT;
}
VkResult VKAPI_CALL submit(VkQueue, uint32_t n, const VkSubmitInfo* in, VkFence fence) {
    ++submissions;
    for (uint32_t i=0; i<n; ++i) removed += in[i].commandBufferCount;
    if (fence) {
        std::lock_guard<std::mutex> guard(lock);
        signaled.insert(fence);
    }
    return VK_SUCCESS;
}
struct Chain {
    VkImage images[8];
    uint32_t count=0, index=0;
};
std::unordered_map<VkSwapchainKHR,Chain> chains;
VkResult VKAPI_CALL swapchain(VkDevice, const VkSwapchainCreateInfoKHR* info,
                              const VkAllocationCallbacks*, VkSwapchainKHR* out) {
    if (info->minImageCount > 8 || !info->minImageCount) {
        ++faults; return VK_ERROR_INITIALIZATION_FAILED;
    }
    std::lock_guard<std::mutex> guard(lock);
    *out=id<VkSwapchainKHR>();
    auto& c=chains[*out];
    c.count=info->minImageCount;
    for (uint32_t i=0; i<c.count; ++i) c.images[i]=id<VkImage>();
    return VK_SUCCESS;
}
void VKAPI_CALL destroyChain(VkDevice,VkSwapchainKHR chain,const VkAllocationCallbacks*) {
    std::lock_guard<std::mutex> guard(lock);
    chains.erase(chain);
}
VkResult VKAPI_CALL images(VkDevice,VkSwapchainKHR chain,uint32_t* count,VkImage* out) {
    std::lock_guard<std::mutex> guard(lock);
    auto it=chains.find(chain);
    if (it==chains.end()) { ++faults; return VK_ERROR_OUT_OF_DATE_KHR; }
    auto& c=it->second;
    if (!out) { *count=c.count; return VK_SUCCESS; }
    *count=std::min(*count,c.count);
    for (uint32_t i=0; i<*count; ++i) out[i]=c.images[i];
    return *count==c.count ? VK_SUCCESS : VK_INCOMPLETE;
}
VkResult VKAPI_CALL acquire(VkDevice,VkSwapchainKHR chain,uint64_t,VkSemaphore,VkFence f,uint32_t* idx) {
    std::lock_guard<std::mutex> guard(lock);
    auto it=chains.find(chain);
    if (it==chains.end()) { ++faults; return VK_ERROR_OUT_OF_DATE_KHR; }
    auto& c=it->second;
    *idx=c.index++ % c.count;
    if (f) signaled.insert(f);
    return VK_SUCCESS;
}
VkResult show(PFN_vkQueuePresentKHR, VkQueue, const VkPresentInfoKHR* info) {
    std::lock_guard<std::mutex> guard(lock);
    for (uint32_t i=0;i<info->swapchainCount;++i) {
        auto it=chains.find(info->pSwapchains[i]);
        if (it==chains.end() || info->pImageIndices[i]>=it->second.count) {
            ++faults; return VK_ERROR_OUT_OF_DATE_KHR;
        }
        if (info->pResults) info->pResults[i]=VK_SUCCESS;
    }
    ++presents;
    return VK_SUCCESS;
}
void pace() {
    char s[PROP_VALUE_MAX]{};
    __system_property_get("debug.apas.fps",s);
    int pid=0, fps=0;
    if (sscanf(s,"%d:%d",&pid,&fps)!=2 || pid!=getpid() || fps<5 || fps>60) fps=30;
    limit=fps;
    if (!fps) { next_tick=0; return; }
    timespec ts{};
    clock_gettime(CLOCK_MONOTONIC,&ts);
    auto now=uint64_t(ts.tv_sec)*1000000000ull+ts.tv_nsec;
    if (next_tick>now && next_tick-now<=200000000) {
        ts.tv_sec=next_tick/1000000000;
        ts.tv_nsec=next_tick%1000000000;
        clock_nanosleep(CLOCK_MONOTONIC,TIMER_ABSTIME,&ts,nullptr);
    } else next_tick=now;
    next_tick+=1000000000/fps;
}

void append(std::string& out) {
    out.pop_back();
    out += ",\"render\":{\"backend\":\"null_trial\",\"skip\":true";
    auto field = [&](const char* name,uint64_t v) {
        out += ",\""; out += name; out += "\":"; out += std::to_string(v);
    };
    field("fps_limit",limit);
    field("draws",draws); field("skipped",draws); field("dispatch",dispatches);
    field("commands",commands); field("image_to_buffer",readbacks);
    field("submits",submissions); field("removed_buffers",removed);
    field("requested_bytes_live",bytes); field("mapped_address_bytes",mapped);
    field("pipelines",pipelines); field("queries",queries); field("initial_clears",clears);
    field("present_errors",faults); field("unknown_cmd",unexpected);
    out += "}}";
}

PFN_vkVoidFunction resolve(const char* name) {
#define FN(fn, value) if (!strcmp(name,#fn)) return (PFN_vkVoidFunction)static_cast<PFN_##fn>(value)
#define NO(fn, type) FN(fn, Noop<PFN_##fn>::type)
#define CMD(name) NO(vkCmd##name,cmd)
    FN(vkAllocateMemory,allocate); FN(vkFreeMemory,release); FN(vkMapMemory,map);
    FN(vkGetDeviceMemoryCommitment,commitment);
    NO(vkUnmapMemory,discard); NO(vkFlushMappedMemoryRanges,success);
    NO(vkInvalidateMappedMemoryRanges,success);
    NO(vkBindBufferMemory,success); NO(vkBindBufferMemory2,success); NO(vkBindBufferMemory2KHR,success);
    NO(vkBindImageMemory,success); NO(vkBindImageMemory2,success); NO(vkBindImageMemory2KHR,success);
    NO(vkBeginCommandBuffer,success); NO(vkEndCommandBuffer,success);
    FN(vkQueueSubmit,submit); FN(vkGetQueryPoolResults,query);
    FN(vkCreateSwapchainKHR,swapchain);
    FN(vkGetSwapchainImagesKHR,images); FN(vkAcquireNextImageKHR,acquire);
    FN(vkDestroySwapchainKHR,destroyChain);
    FN(vkCreateFence,fenceCreate); FN(vkDestroyFence,fenceDestroy);
    FN(vkGetFenceStatus,fenceStatus); FN(vkResetFences,fenceReset); FN(vkWaitForFences,fenceWait);
    FN(vkCreateGraphicsPipelines,pipeline); FN(vkCreateComputePipelines,pipeline);
    NO(vkDestroyPipeline,discard);
    FN(vkCreateFramebuffer,object); NO(vkDestroyFramebuffer,discard);
    FN(vkCreateImageView,object); NO(vkDestroyImageView,discard);
    FN(vkCreateBufferView,object); NO(vkDestroyBufferView,discard);
    FN(vkCreateShaderModule,object); NO(vkDestroyShaderModule,discard);
    NO(vkUpdateDescriptorSets,discard); NO(vkUpdateDescriptorSetWithTemplate,discard);
    NO(vkUpdateDescriptorSetWithTemplateKHR,discard);
    NO(vkCmdDraw,draw); NO(vkCmdDrawIndexed,draw); NO(vkCmdDrawIndirect,draw);
    NO(vkCmdDrawIndexedIndirect,draw); NO(vkCmdDispatch,dispatch);
    NO(vkCmdDispatchIndirect,dispatch); NO(vkCmdCopyImageToBuffer,readback);
    CMD(BeginQuery); CMD(BeginRenderPass); CMD(BeginRenderPass2KHR); CMD(BeginRenderPass2);
    CMD(BindDescriptorSets); CMD(BindIndexBuffer); CMD(BindPipeline); CMD(BindVertexBuffers);
    CMD(BlitImage); CMD(ClearAttachments); CMD(ClearColorImage); CMD(ClearDepthStencilImage);
    CMD(CopyBuffer); CMD(CopyBufferToImage); CMD(CopyImage); CMD(CopyQueryPoolResults);
    CMD(EndQuery); CMD(EndRenderPass); CMD(EndRenderPass2KHR); CMD(EndRenderPass2);
    CMD(ExecuteCommands); CMD(FillBuffer); CMD(NextSubpass); CMD(NextSubpass2KHR); CMD(NextSubpass2);
    CMD(PipelineBarrier); CMD(PushConstants); CMD(ResetEvent); CMD(ResetQueryPool);
    CMD(ResolveImage); CMD(SetBlendConstants); CMD(SetDepthBias); CMD(SetDepthBounds);
    CMD(SetEvent); CMD(SetFragmentShadingRateKHR); CMD(SetLineWidth); CMD(SetScissor);
    CMD(SetStencilCompareMask); CMD(SetStencilReference); CMD(SetStencilWriteMask);
    CMD(SetViewport); CMD(UpdateBuffer); CMD(WaitEvents); CMD(WriteTimestamp);
    if (!strncmp(name,"vkCmd",5)) ++unexpected;
#undef CMD
#undef NO
#undef FN
    return nullptr;
}
}
