// Compiled into our HeadlessContract sample only. Called from its own Update.
// The button is retained by the sample scene and its UnityAction for the entire run.
#include <sys/socket.h>
#include <sys/un.h>
#include <unistd.h>
#include <cstdio>
#include <cstring>
#include <string>

namespace ContractReadout {
static Button_t6786514A57F7AFDEE5431112FEA0CAB24F5AE098* sampleButton = nullptr;

// Only the sample's fixed ASCII labels are eligible for publication.
static std::string label(String_t* value) {
    if (!value || value->____stringLength < 0 || value->____stringLength > 192) return "";
    std::string s;
    for (int i = 0; i < value->____stringLength; i++) {
        auto c = (&value->____firstChar)[i];
        if (c < 32 || c > 126 || c == '"' || c == '\\') return "";
        s.push_back(static_cast<char>(c));
    }
    return s;
}

static int listener() {
    const char name[] = "io.github.alasheadless.unitycontract.apas.v1";
    sockaddr_un addr{};
    addr.sun_family = AF_UNIX;
    memcpy(addr.sun_path + 1, name, sizeof(name) - 1);
    int fd = socket(AF_UNIX, SOCK_STREAM | SOCK_CLOEXEC | SOCK_NONBLOCK, 0);
    if (fd < 0) return -1;
    if (bind(fd, reinterpret_cast<sockaddr*>(&addr),
             offsetof(sockaddr_un, sun_path) + sizeof(name)) || listen(fd, 2)) {
        close(fd);
        return -1;
    }
    return fd;
}

static void tick(HeadlessContractProbe_t1FFB8CFCD65733CFB291089933AFC807ED193A0D* sample) {
    static const int fd = listener();
    if (fd < 0 || !sampleButton || !sample->___animatedRect ||
        !sample->___buttonMarker || !sample->___statusText) return;
    int peer = accept4(fd, nullptr, nullptr, SOCK_NONBLOCK | SOCK_CLOEXEC);
    if (peer < 0) return;
    ucred creds{};
    socklen_t len = sizeof(creds);
    if (!getsockopt(peer, SOL_SOCKET, SO_PEERCRED, &creds, &len) &&
            (creds.uid == 2000 || creds.uid == 0)) {
        auto scene = SceneManager_GetActiveScene_m0B320EC4302F51A71495D1CCD1A0FF9C2ED1FDC8(nullptr);
        auto sceneName = label(Scene_get_name_m3C818DFA663E159274DAD823B780C7616C5E2A8C(&scene, nullptr));
        auto position = RectTransform_get_anchoredPosition_m38F25A4253B0905BB058BE73DBF43C7172CE0680(
            sample->___animatedRect, nullptr);
        auto text = label(sample->___statusText->___m_Text);
        auto marker = label(sample->___buttonMarker->___semanticId);
        char reply[1024];
        int n = snprintf(reply, sizeof(reply),
            "{\"schema\":1,\"source\":\"ALAS.HeadlessContract\",\"pid\":%d,"
            "\"update\":%d,\"end_of_frame\":%d,\"api\":%d,\"size\":[%d,%d],"
            "\"scene\":\"%s\",\"panel\":[%.3f,%.3f],\"text\":\"%s\","
            "\"button\":{\"marker\":\"%s\",\"generation\":%d,\"interactable\":%s}}\n",
            getpid(), sample->___updateCount, sample->___endOfFrameCount,
            SystemInfo_get_graphicsDeviceType_m2D54A0B94D138727041B29B127D8837165686545(nullptr),
            Screen_get_width_mF608FF3252213E7EFA1F0D2F744C28110E9E5AC9(nullptr),
            Screen_get_height_m01A3102DE71EE1FBEA51D09D6B0261CF864FE8F9(nullptr),
            sceneName.c_str(), position.___x, position.___y, text.c_str(), marker.c_str(),
            sample->___buttonMarker->___generation, sampleButton->___m_Interactable ? "true" : "false");
        if (n > 0 && n < static_cast<int>(sizeof(reply))) send(peer, reply, n, MSG_NOSIGNAL);
    }
    close(peer);
}
}
