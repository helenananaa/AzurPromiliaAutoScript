// Unity native plug-in compiled into the owned contract player only.
#include <atomic>
#include <cstring>
#include <unistd.h>
#include "IUnityGraphics.h"
#include "IUnityGraphicsVulkan.h"
#ifdef APAS_SAMPLE_OBSERVER
#include "../vulkan_layer/observer_layer.cpp"
#endif

namespace {
IUnityInterfaces* interfaces;
std::atomic<int> seen{}, dropped{}, presents{}, failed{}, present_tid{}, installed{}, skip{};
std::atomic<int> staged{}, published{};
bool omit() {
    ++seen;
    if (!skip.load()) return false;
    ++dropped;
    return true;
}

PFN_vkCmdDraw draw;
PFN_vkCmdDrawIndexed indexed;
PFN_vkCmdDrawIndirect indirect;
PFN_vkCmdDrawIndexedIndirect indexedIndirect;
PFN_vkQueuePresentKHR present;
void VKAPI_CALL onDraw(VkCommandBuffer c, uint32_t a, uint32_t b, uint32_t d, uint32_t e) {
    if (!omit()) draw(c,a,b,d,e);
}
void VKAPI_CALL onIndexed(VkCommandBuffer c, uint32_t a, uint32_t b, uint32_t d, int32_t e, uint32_t f) {
    if (!omit()) indexed(c,a,b,d,e,f);
}
void VKAPI_CALL onIndirect(VkCommandBuffer c, VkBuffer b, VkDeviceSize o, uint32_t n, uint32_t s) {
    if (!omit()) indirect(c,b,o,n,s);
}
void VKAPI_CALL onIndexedIndirect(VkCommandBuffer c, VkBuffer b, VkDeviceSize o, uint32_t n, uint32_t s) {
    if (!omit()) indexedIndirect(c,b,o,n,s);
}
VkResult VKAPI_CALL onPresent(VkQueue queue, const VkPresentInfoKHR* info) {
    present_tid = gettid();
#ifdef APAS_SAMPLE_OBSERVER
    VkResult result = HookQueuePresentKHR(queue,info);
#else
    VkResult result = present(queue,info);
#endif
    if (result != VK_SUCCESS && result != VK_SUBOPTIMAL_KHR) ++failed;
    else if (++presents % 30 == 0) published = staged.load();
    return result;
}

// This Unity build exposes the four drawing commands via InterceptVulkanAPI,
// but its swapchain functions are resolved earlier, during initialization.
PFN_vkGetInstanceProcAddr nextInstance;
PFN_vkGetDeviceProcAddr nextDevice;
PFN_vkVoidFunction wrapPresent(const char* name, PFN_vkVoidFunction fn) {
    if (fn && !strcmp(name, "vkQueuePresentKHR")) {
        present = (PFN_vkQueuePresentKHR)fn;
#ifdef APAS_SAMPLE_OBSERVER
        g_next_present = present;
#endif
        return (PFN_vkVoidFunction)onPresent;
    }
    return fn;
}
PFN_vkVoidFunction VKAPI_CALL deviceProc(VkDevice device, const char* name) {
    return wrapPresent(name, nextDevice(device, name));
}
PFN_vkVoidFunction VKAPI_CALL instanceProc(VkInstance instance, const char* name) {
    auto fn = nextInstance(instance, name);
    if (fn && !strcmp(name, "vkGetDeviceProcAddr")) {
        nextDevice = (PFN_vkGetDeviceProcAddr)fn;
        return (PFN_vkVoidFunction)deviceProc;
    }
    return wrapPresent(name, fn);
}
PFN_vkGetInstanceProcAddr UNITY_INTERFACE_API init(PFN_vkGetInstanceProcAddr fn, void*) {
    nextInstance = fn;
    return instanceProc;
}
void UNITY_INTERFACE_API deviceEvent(UnityGfxDeviceEventType event) {
    if (event != kUnityGfxDeviceEventInitialize) return;
    auto vk = interfaces->Get<IUnityGraphicsVulkan>();
    if (!vk) return;
    auto bind = vk->InterceptVulkanAPI;
    draw = (PFN_vkCmdDraw)bind("vkCmdDraw", (PFN_vkVoidFunction)onDraw);
    indexed = (PFN_vkCmdDrawIndexed)bind("vkCmdDrawIndexed", (PFN_vkVoidFunction)onIndexed);
    indirect = (PFN_vkCmdDrawIndirect)bind("vkCmdDrawIndirect", (PFN_vkVoidFunction)onIndirect);
    indexedIndirect = (PFN_vkCmdDrawIndexedIndirect)bind("vkCmdDrawIndexedIndirect", (PFN_vkVoidFunction)onIndexedIndirect);
    installed = (draw ? 1 : 0) | (indexed ? 2 : 0) | (indirect ? 4 : 0)
                | (indexedIndirect ? 8 : 0);
}
}
extern "C" void UNITY_INTERFACE_EXPORT UNITY_INTERFACE_API UnityPluginLoad(IUnityInterfaces* api) {
    interfaces = api;
    auto vk = api->Get<IUnityGraphicsVulkan>();
    if (vk) vk->InterceptInitialization(init, nullptr);
    api->Get<IUnityGraphics>()->RegisterDeviceEventCallback(deviceEvent);
}
extern "C" void UNITY_INTERFACE_EXPORT UNITY_INTERFACE_API UnityPluginUnload() {
    interfaces->Get<IUnityGraphics>()->UnregisterDeviceEventCallback(deviceEvent);
}
extern "C" UNITY_INTERFACE_EXPORT void trial_tick(int mode, int frame) {
    staged = frame;
    skip = mode == 1 && installed == 15 && presents > 0;
}
extern "C" UNITY_INTERFACE_EXPORT int trial_stat(int i) {
    switch (i) {
        case 0: return installed | (presents > 0 ? 16 : 0);
        case 1: return seen;
        case 2: return dropped;
        case 3: return presents;
        case 4: return failed;
        case 5: return present_tid;
        case 6: return published;
        default: return gettid();
    }
}
