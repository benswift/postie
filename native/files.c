// What Linux and macOS do differently with files: `struct dirent`, and `struct stat` with
// its times. The rest is here because it takes numbers that differ between them.
#define _GNU_SOURCE
#include <dirent.h>
#include <errno.h>
#include <fcntl.h>
#include <stdint.h>
#include <string.h>
#include <sys/file.h>
#include <sys/stat.h>
#include <unistd.h>

#ifdef __APPLE__
#define CHANGED st_ctimespec
#define WRITTEN st_mtimespec
#else
#define CHANGED st_ctim
#define WRITTEN st_mtim
#endif

// The room that a file's name can take, with a zero byte after it. Linux allows 256 bytes
// and macOS 1024, and a longer name than that is passed over.
enum { LONGEST = 1024 };

// What src/files.cinch reads: whether it's a folder, a size in bytes, when the file or its
// name, owner or permissions last changed, and when its content says it did. Both are in
// nanoseconds since 1970.
struct details {
    int64_t folder, size, changed, written;
};

static int64_t nanoseconds(struct timespec time) { return time.tv_sec * INT64_C(1000000000) + time.tv_nsec; }

// The result is 0, or 1 if nothing is there, or -1 if there's no telling.
int postie_details(const char *path, struct details *details) {
    struct stat found;
    if (stat(path, &found) != 0) return errno == ENOENT || errno == ENOTDIR ? 1 : -1;
    *details = (struct details){S_ISDIR(found.st_mode), found.st_size, nanoseconds(found.CHANGED), nanoseconds(found.WRITTEN)};
    return 0;
}

// Finds the next folder in an open directory, or link to one, unless it's hidden. Its name
// goes to `name`, which has room for the longest, and the result is the name's length, 0
// after the last folder, or -1 if the directory can't be read any further.
int64_t postie_next_folder(DIR *directory, char *name) {
    for (;;) {
        errno = 0;
        struct dirent *entry = readdir(directory);
        if (entry == NULL) return errno == 0 ? 0 : -1;
        size_t length = strlen(entry->d_name);
        struct stat found;
        if (entry->d_name[0] == '.' || length >= LONGEST) continue;
        if (fstatat(dirfd(directory), entry->d_name, &found, 0) != 0 || !S_ISDIR(found.st_mode)) continue;
        memcpy(name, entry->d_name, length);
        return (int64_t)length;
    }
}

// Fills a buffer with names from an open directory, each with a zero byte after it, and
// returns how many bytes that took. It's 0 after the last name, or -1 if the directory
// can't be read any further. Names that start with a dot are left out, and so is what's
// known not to be a file. `size` has to be that of the longest name or more.
int64_t postie_names(DIR *directory, char *names, int64_t size) {
    int64_t used = 0;
    while (used + LONGEST <= size) {
        errno = 0;
        struct dirent *entry = readdir(directory);
        if (entry == NULL) return errno == 0 ? used : -1;
        if (entry->d_name[0] == '.' || (entry->d_type != DT_REG && entry->d_type != DT_UNKNOWN && entry->d_type != DT_LNK)) continue;
        size_t length = strlen(entry->d_name) + 1;
        if (length > LONGEST) continue;
        memcpy(names + used, entry->d_name, length);
        used += (int64_t)length;
    }
    return used;
}

// Takes the lock on a file, which is made if it isn't there. If another process holds it,
// this waits, or returns -2 if it shouldn't. The result is otherwise what `postie_unlock`
// takes, or -1.
int postie_lock(const char *path, int waits) {
    int file = open(path, O_RDWR | O_CREAT | O_CLOEXEC, 0600);
    if (file < 0) return -1;
    while (flock(file, waits ? LOCK_EX : LOCK_EX | LOCK_NB) != 0) {
        if (errno != EINTR) {
            int busy = errno == EWOULDBLOCK;
            close(file);
            return busy ? -2 : -1;
        }
    }
    return file;
}

void postie_unlock(int file) { close(file); }

// Why the last call failed, in words.
const char *postie_reason(void) { return strerror(errno); }
