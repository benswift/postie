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

enum { OTHER, REGULAR, DIRECTORY };

// The room that a file's name can take, with a zero byte after it. Linux allows 256 bytes
// and macOS 1024, and a longer name than that is passed over.
enum { LONGEST = 1024 };

// What src/files.cinch reads: a kind, a size in bytes, when the file or its name, owner or
// permissions last changed, and when its content says it did. Both are in nanoseconds
// since 1970.
struct details {
    int64_t kind, size, changed, written;
};

static int64_t nanoseconds(struct timespec time) { return time.tv_sec * INT64_C(1000000000) + time.tv_nsec; }

static int describe(int parent, const char *path, struct details *details) {
    struct stat found;
    if (fstatat(parent, path, &found, 0) != 0) return -1;
    details->kind = S_ISREG(found.st_mode) ? REGULAR : S_ISDIR(found.st_mode) ? DIRECTORY : OTHER;
    details->size = found.st_size;
    details->changed = nanoseconds(found.CHANGED);
    details->written = nanoseconds(found.WRITTEN);
    return 0;
}

// The result is 0, or 1 if nothing is there, or -1 if there's no telling.
int postie_details(const char *path, struct details *details) {
    if (describe(AT_FDCWD, path, details) == 0) return 0;
    return errno == ENOENT || errno == ENOTDIR ? 1 : -1;
}

// Reads the next entry of an open directory. Its name goes to `name`, which has room for
// the longest, and the result is the name's length, 0 after the last entry, or -1 if the
// directory can't be read any further. An entry that leads nowhere, such as a broken
// link, is of the kind OTHER.
int64_t postie_next_entry(DIR *directory, char *name, struct details *details) {
    struct dirent *entry;
    do {
        errno = 0;
        entry = readdir(directory);
        if (entry == NULL) return errno == 0 ? 0 : -1;
    } while (strcmp(entry->d_name, ".") == 0 || strcmp(entry->d_name, "..") == 0 || strlen(entry->d_name) >= LONGEST);
    if (describe(dirfd(directory), entry->d_name, details) != 0) *details = (struct details){OTHER, 0, 0, 0};
    size_t length = strlen(entry->d_name);
    memcpy(name, entry->d_name, length);
    return (int64_t)length;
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

// Reads up to `size` bytes from the start of a file, and returns how many there were or -1.
int64_t postie_head(const char *path, char *buffer, int64_t size) {
    int file = open(path, O_RDONLY | O_CLOEXEC);
    if (file < 0) return -1;
    ssize_t length = read(file, buffer, (size_t)size);
    close(file);
    return length;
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
