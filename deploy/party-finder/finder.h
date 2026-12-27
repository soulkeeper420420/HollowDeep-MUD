#ifndef HD_PARTY_FINDER_H
#define HD_PARTY_FINDER_H

#include <stddef.h>
#include <stdint.h>

#define HD_FINDER_CAPACITY 64U
#define HD_FINDER_NAME_BYTES 20U
#define HD_FINDER_LIFETIME 900U
#define HD_FINDER_REFRESH 30U
#define HD_FINDER_PAGE_SIZE 10U

/* Session is a nonzero, process-unique generation, never a socket/FD or pointer.
 * eligible means currently connected, playable, alive, unmuted, and visible in
 * the public WHO view. The native bridge owns all authentication and visibility. */
struct hd_finder_player {
    char name[HD_FINDER_NAME_BYTES];
    uint64_t session;
    unsigned int level;
    int eligible;
};
struct hd_finder_offer {
    char name[HD_FINDER_NAME_BYTES];
    uint64_t session, posted;
    unsigned int activity, region;
};
struct hd_finder_board {
    uint64_t clock;
    int initialized;
    struct hd_finder_offer offers[HD_FINDER_CAPACITY];
};
/* Return 1 only for the exact current character; otherwise return 0. The
 * snapshot must be safe for every ordinary player to discover through WHO. */
typedef int (*hd_finder_lookup)(void *, const char *, struct hd_finder_player *);
typedef void (*hd_finder_output)(void *, const char *);
void hd_finder_init(struct hd_finder_board *);
void hd_finder_depart(struct hd_finder_board *, uint64_t session);
/* Returns 0 for unrelated commands; returns 1 for handled finder commands.
 * The caller dispatches unrelated hparty/group commands normally. Input must
 * be a complete bounded, NUL-terminated native command string. now is monotonic
 * seconds from a process-lifetime clock, not wall time. */
int hd_finder_command(struct hd_finder_board *, const struct hd_finder_player *,
                      const char *, size_t, uint64_t, hd_finder_lookup,
                      void *, hd_finder_output, void *);
#endif
