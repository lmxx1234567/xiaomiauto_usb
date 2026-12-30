// Isolated synthetic binary frame writer. No networking, queue or persistence.
#include <arpa/inet.h>
#include <cerrno>
#include <cstdint>
#include <cstring>
#include <fcntl.h>
#include <stdexcept>
#include <string>
#include <unistd.h>
#include <vector>

static void write_all(const void* p, size_t n) {
    auto q = static_cast<const char*>(p);
    while (n) {
        auto k = write(STDOUT_FILENO, q, n);
        if (k < 0 && errno == EINTR) continue;
        if (k <= 0) throw std::runtime_error("short pipe write");
        q += k;
        n -= k;
    }
}

int main(int argc, char** argv) {
    if (argc != 5) return 2;
    std::string manifest = argv[2], mode = argv[4];
    auto width = std::stoul(argv[3]);
    if ((width != 1048576 && width != 4194304) ||
        (mode != "packed" && mode != "segmented") ||
        manifest.find_first_not_of("ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789+/=") != std::string::npos)
        return 2;
    int fd = open(argv[1], O_RDONLY);
    if (fd < 0) return 1;
    std::vector<char> buffer(width);
    uint64_t offset = 0;
    for (;;) {
        size_t n = 0;
        while (n < width) {
            auto k = read(fd, buffer.data() + n, width - n);
            if (k < 0 && errno == EINTR) continue;
            if (k < 0) throw std::runtime_error("read");
            if (!k) break;
            n += k;
        }
        if (!n) break;
        std::string header = "{\"op\":\"put\",\"manifest\":\"" + manifest +
            "\",\"name\":\"clip.mp4\",\"offset\":" + std::to_string(offset) + "}";
        char prefix[13];
        memcpy(prefix, "XUB1\n", 5);
        auto hl = htonl(header.size()), pl = htonl(n);
        memcpy(prefix + 5, &hl, 4);
        memcpy(prefix + 9, &pl, 4);
        if (mode == "packed") {
            std::vector<char> frame;
            frame.reserve(13 + header.size() + n);
            frame.insert(frame.end(), prefix, prefix + 13);
            frame.insert(frame.end(), header.begin(), header.end());
            frame.insert(frame.end(), buffer.begin(), buffer.begin() + n);
            write_all(frame.data(), frame.size());
        } else {
            write_all(prefix, 13);
            write_all(header.data(), header.size());
            write_all(buffer.data(), n);
        }
        offset += n;
    }
    close(fd);
}
