// Optional, bounded Vulkan draw timing trial. The default observer is unchanged.
// One Vulkan device only. Preserve all work other than these four draw commands.
#include <atomic>
#include <sys/system_properties.h>
namespace render_window {
std::atomic<uint64_t> draws{}, skipped{}, dispatches{}, copies{}, errors{};
std::atomic<bool> suppress{};
PFN_vkCmdDraw draw;
PFN_vkCmdDrawIndexed indexed;
PFN_vkCmdDrawIndirect indirect;
PFN_vkCmdDrawIndexedIndirect indexed_indirect;
PFN_vkCmdDispatch dispatch;
PFN_vkCmdCopyImageToBuffer copy;
bool omit() {
    ++draws;
    if (!suppress.load()) return false;
    ++skipped;
    return true;
}
void VKAPI_CALL Draw(VkCommandBuffer cb, uint32_t a, uint32_t b, uint32_t c, uint32_t d) {
    if (!omit()) draw(cb,a,b,c,d);
}
void VKAPI_CALL Indexed(VkCommandBuffer cb, uint32_t a, uint32_t b, uint32_t c, int32_t d, uint32_t e) {
    if (!omit()) indexed(cb,a,b,c,d,e);
}
void VKAPI_CALL Indirect(VkCommandBuffer cb, VkBuffer b, VkDeviceSize o, uint32_t n, uint32_t s) {
    if (!omit()) indirect(cb,b,o,n,s);
}
void VKAPI_CALL IndexedIndirect(VkCommandBuffer cb, VkBuffer b, VkDeviceSize o, uint32_t n, uint32_t s) {
    if (!omit()) indexed_indirect(cb,b,o,n,s);
}
void VKAPI_CALL Dispatch(VkCommandBuffer cb, uint32_t x, uint32_t y, uint32_t z) {
    ++dispatches;
    dispatch(cb,x,y,z);
}
void VKAPI_CALL Copy(VkCommandBuffer cb, VkImage im, VkImageLayout layout, VkBuffer b,
                     uint32_t n, const VkBufferImageCopy* regions) {
    ++copies;
    copy(cb,im,layout,b,n,regions);
}
void setup(VkDevice device, PFN_vkGetDeviceProcAddr next) {
    draw = (PFN_vkCmdDraw)next(device,"vkCmdDraw");
    indexed = (PFN_vkCmdDrawIndexed)next(device,"vkCmdDrawIndexed");
    indirect = (PFN_vkCmdDrawIndirect)next(device,"vkCmdDrawIndirect");
    indexed_indirect = (PFN_vkCmdDrawIndexedIndirect)next(device,"vkCmdDrawIndexedIndirect");
    dispatch = (PFN_vkCmdDispatch)next(device,"vkCmdDispatch");
    copy = (PFN_vkCmdCopyImageToBuffer)next(device,"vkCmdCopyImageToBuffer");
}
PFN_vkVoidFunction resolve(const char* name) {
    if (!strcmp(name, "vkCmdDraw")) return (PFN_vkVoidFunction)Draw;
    if (!strcmp(name, "vkCmdDrawIndexed")) return (PFN_vkVoidFunction)Indexed;
    if (!strcmp(name, "vkCmdDrawIndirect")) return (PFN_vkVoidFunction)Indirect;
    if (!strcmp(name, "vkCmdDrawIndexedIndirect")) return (PFN_vkVoidFunction)IndexedIndirect;
    if (!strcmp(name, "vkCmdDispatch")) return (PFN_vkVoidFunction)Dispatch;
    if (!strcmp(name, "vkCmdCopyImageToBuffer")) return (PFN_vkVoidFunction)Copy;
    return nullptr;
}
// Use an absolute device-uptime deadline so a disconnected host cannot leave
// subsequent frames blank indefinitely. Re-evaluate before every new frame.
void tick(bool safe) {
    char value[PROP_VALUE_MAX] = {};
    __system_property_get("debug.apas.trial",value);
    timespec ts{};
    clock_gettime(CLOCK_BOOTTIME, &ts);
    int pid = 0;
    long end = 0;
    bool valid = sscanf(value, "%d:%ld", &pid, &end) == 2 && pid == getpid()
              && end > ts.tv_sec && end <= ts.tv_sec + 60;
    suppress = safe && valid && draws > 0 && !errors;
}
void append(std::string& output) {
    char text[320];
    snprintf(text,sizeof(text),
        ",\"render\":{\"skip\":%s,\"draws\":%llu,\"skipped\":%llu,\"dispatch\":%llu,"
        "\"image_to_buffer\":%llu,\"present_errors\":%llu}}",
        suppress ? "true":"false", (unsigned long long)draws.load(),
        (unsigned long long)skipped.load(), (unsigned long long)dispatches.load(),
        (unsigned long long)copies.load(), (unsigned long long)errors.load());
    output.pop_back();
    output.append(text);
}
}
