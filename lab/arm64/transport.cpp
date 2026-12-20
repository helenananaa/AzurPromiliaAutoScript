// A single fixed response channel owned by this test application. No inbound commands.
#include <sys/socket.h>
#include <sys/un.h>
#include <unistd.h>
#include <stddef.h>
#include <string.h>

static int open_listener() {
    const char name[] = "io.local.apas.contract.snapshot";
    sockaddr_un address{};
    address.sun_family = AF_UNIX;
    memcpy(address.sun_path + 1, name, sizeof(name) - 1);
    int fd = socket(AF_UNIX, SOCK_STREAM | SOCK_CLOEXEC | SOCK_NONBLOCK, 0);
    if (fd < 0) return -1;
    if (bind(fd, reinterpret_cast<sockaddr*>(&address),
             offsetof(sockaddr_un, sun_path) + sizeof(name)) || listen(fd, 2)) {
        close(fd);
        return -1;
    }
    return fd;
}

extern "C" __attribute__((visibility("default"))) int accept_request() {
    static const int fd = open_listener();
    if (fd < 0) return -1;
    int peer = accept4(fd, nullptr, nullptr, SOCK_NONBLOCK | SOCK_CLOEXEC);
    if (peer < 0) return -1;
    ucred cred{};
    socklen_t len = sizeof(cred);
    if (!getsockopt(peer, SOL_SOCKET, SO_PEERCRED, &cred, &len) &&
        (cred.uid == 2000 || cred.uid == 0)) return peer;
    close(peer);
    return -1;
}

extern "C" __attribute__((visibility("default"))) void reply(int peer, const char* text) {
    if (text && strlen(text) < 4096) send(peer, text, strlen(text), MSG_NOSIGNAL);
    close(peer);
}
