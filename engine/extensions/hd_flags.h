#ifndef HD_FLAGS_H
#define HD_FLAGS_H
/* Separate versioned banks. Never append fields to the native disk structs.
 * O/M keys are template IDs, P character names, R room IDs, X room-direction.
 * No per-instance ownership or transient combat state belongs here. */
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <errno.h>
#include <sys/stat.h>
#include <fcntl.h>
#include <unistd.h>
#ifndef HOLLOWDEEP_DATA_DIR
#define HOLLOWDEEP_DATA_DIR "hollowdeep-data"
#endif
#define HD_FLAG_ROOT HOLLOWDEEP_DATA_DIR "/flags-v1"
#define HD_MUTE_BONUS 1
#define HD_MUTE_BOUNTY_PROGRESS 2
/* Independent monster-template bank (M), not a native creature flag. */
#define HD_MONSTER_NO_ELITE 1
#define HD_MONSTER_ELITE_FREQUENT 2
#define HD_MONSTER_BOSS 3
#define HD_ROOM_NO_ENTRY 1
#define HD_ROOM_SANCTUARY 2
#define HD_ROOM_NO_MOUNTS 3
#define HD_EXIT_NO_PASSAGE 1
#define HD_EXIT_NO_MOUNTS 2
typedef struct { unsigned char bits[32]; } hd_bank;

static inline int hd_bit(const hd_bank *b, unsigned n)
{
    return n && n <= 256 && (b->bits[(n-1)/8] & (1u << ((n-1)%8)));
}
static inline int hd_flag_path(char path[256], char type, const char *key)
{
    size_t n = strnlen(key, 80);
    if (!type || !strchr("OMPRX", type) || !n || n == 80 ||
        strspn(key, "abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789_-") != n) return 0;
    return snprintf(path, 256, HD_FLAG_ROOT "/%c-%s", type, key) < 256;
}
static inline int hd_directory(const char *path, int create)
{
    struct stat st;
    if (create && mkdir(path, 0700) && errno != EEXIST) return -1;
    if (lstat(path, &st)) return errno == ENOENT ? 0 : -1;
    return S_ISDIR(st.st_mode) ? 1 : -1;
}
static inline int hd_bank_read(hd_bank *b, char type, const char *key)
{
    char path[256];
    unsigned char raw[38];
    struct stat st;
    int fd, dir;
    ssize_t n;
    memset(b, 0, sizeof *b);
    if (!hd_flag_path(path, type, key)) return 0;
    dir = hd_directory(HOLLOWDEEP_DATA_DIR, 0);
    if (dir == 1) dir = hd_directory(HD_FLAG_ROOT, 0);
    if (dir != 1) return dir == 0;
    fd = open(path, O_RDONLY|O_NOFOLLOW|O_NONBLOCK);
    if (fd < 0) return errno == ENOENT;
    n = !fstat(fd, &st) && S_ISREG(st.st_mode) && st.st_size == 37 ? read(fd, raw, sizeof raw) : -1;
    if (close(fd) || n != 37 || memcmp(raw, "HDF1", 4) || raw[4] != (unsigned char)type) return 0;
    memcpy(b->bits, raw+5, sizeof b->bits);
    return 1;
}
/* The game loop is the single writer. Never replace an unreadable record. */
static inline int hd_bank_update(char type, const char *key, unsigned n, int value)
{
    hd_bank b;
    char path[256], temp[] = HD_FLAG_ROOT "/.new-XXXXXX";
    unsigned char raw[37] = "HDF1";
    int fd, ok;
    if (!n || n > 256 || !hd_flag_path(path, type, key) ||
        !hd_bank_read(&b, type, key) || hd_directory(HOLLOWDEEP_DATA_DIR, 1) != 1 ||
        hd_directory(HD_FLAG_ROOT, 1) != 1) return 0;
    if (value) b.bits[(n-1)/8] |= 1u << ((n-1)%8);
    else b.bits[(n-1)/8] &= ~(1u << ((n-1)%8));
    raw[4] = type;
    memcpy(raw+5, b.bits, sizeof b.bits);
    fd = mkstemp(temp);
    if (fd < 0) return 0;
    ok = write(fd, raw, sizeof raw) == sizeof raw && !fsync(fd);
    if (close(fd) || !ok || rename(temp, path)) { unlink(temp); return 0; }
    return 1;
}

/* Stable world-side policy keys. Unsupported named exits retain native
 * behavior; their destination room policy still applies. */
static inline int hd_room_key(char key[80], int room_id)
{
    return room_id > 0 && snprintf(key, 80, "%d", room_id) < 80;
}

static inline int hd_exit_key(char key[80], int room_id, const char *name, size_t capacity)
{
    char folded[32];
    size_t i, n = strnlen(name, capacity);
    if (room_id <= 0 || !n || n == capacity || n >= sizeof folded) return 0;
    for (i = 0; i < n; ++i) {
        unsigned char ch = (unsigned char)name[i];
        if (ch >= 'A' && ch <= 'Z') ch = (unsigned char)(ch - 'A' + 'a');
        if (!((ch >= 'a' && ch <= 'z') || (ch >= '0' && ch <= '9') ||
              ch == '_' || ch == '-')) return 0;
        folded[i] = (char)ch;
    }
    folded[n] = 0;
    return snprintf(key, 80, "%d-%s", room_id, folded) < 80;
}

/* A missing room policy retains native rules. An unreadable policy
 * fails closed for the reviewed combat paths. */
static inline int hd_sanctuary_status(int room_id)
{
    char key[80];
    hd_bank bank;
    if (!hd_room_key(key, room_id)) return -1;
    if (!hd_bank_read(&bank, 'R', key)) return -1;
    return hd_bit(&bank, HD_ROOM_SANCTUARY) ? 1 : 0;
}

static inline const char *hd_sanctuary_message(int status)
{
    return status > 0 ? "Sanctuary prevents hostile combat here." :
        "Room combat policy unavailable. Ask a DM to review this room.";
}

enum hd_route_result {
    HD_ROUTE_OPEN = 1, HD_ROUTE_ROOM_CLOSED = 0,
    HD_ROUTE_EXIT_CLOSED = -1, HD_ROUTE_UNAVAILABLE = -2,
    HD_ROUTE_MOUNT_CLOSED = -3
};

/* A mount-aware native caller supplies its authoritative read-only riding
 * probe. Portable worlds have no native mount subsystem and use NULL.
 * Do not consult character storage on an unrestricted route. */
typedef int (*hd_mount_probe)(void *context);

static inline int hd_route_checked(int from, const char *name, size_t capacity, int to,
                                   hd_mount_probe probe, void *context)
{
    char key[80];
    hd_bank bank;
    int restricted = 0;
    if (hd_exit_key(key, from, name, capacity)) {
        if (!hd_bank_read(&bank, 'X', key)) return HD_ROUTE_UNAVAILABLE;
        if (hd_bit(&bank, HD_EXIT_NO_PASSAGE)) return HD_ROUTE_EXIT_CLOSED;
        restricted = hd_bit(&bank, HD_EXIT_NO_MOUNTS);
    }
    if (hd_room_key(key, to)) {
        if (!hd_bank_read(&bank, 'R', key)) return HD_ROUTE_UNAVAILABLE;
        if (hd_bit(&bank, HD_ROOM_NO_ENTRY)) return HD_ROUTE_ROOM_CLOSED;
        restricted = restricted || hd_bit(&bank, HD_ROOM_NO_MOUNTS);
    }
    if (restricted && probe) {
        int mounted = probe(context);
        if (mounted < 0) return HD_ROUTE_UNAVAILABLE;
        if (mounted > 0) return HD_ROUTE_MOUNT_CLOSED;
    }
    return HD_ROUTE_OPEN;
}

static inline int hd_route_status(int from, const char *name, size_t capacity, int to)
{
    return hd_route_checked(from, name, capacity, to, NULL, NULL);
}

static inline const char *hd_route_message(int result)
{
    if (result == HD_ROUTE_ROOM_CLOSED) return "That room is closed to ordinary entry.";
    if (result == HD_ROUTE_EXIT_CLOSED) return "That exit is closed to ordinary travel.";
    if (result == HD_ROUTE_MOUNT_CLOSED) return "Dismount before travelling along this route.";
    return "Travel policy unavailable. Ask a DM to review this route.";
}
#endif
