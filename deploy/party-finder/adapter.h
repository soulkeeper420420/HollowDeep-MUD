#ifndef HD_PARTY_FINDER_ADAPTER_H
#define HD_PARTY_FINDER_ADAPTER_H
#include "finder.h"
#define HD_FINDER_SESSIONS 512U
/* Native callback must read current authenticated connection state, not a cached
 * WHO export. Return 1 for an authenticated active slot matching exact name;
 * set level and eligible using the current public WHO / life / mute rules. */
typedef int (*hd_finder_read_slot)(void *, unsigned int, const char *, unsigned int *, int *);
struct hd_finder_session { char name[HD_FINDER_NAME_BYTES]; uint64_t generation; };
struct hd_finder_adapter {
    struct hd_finder_board board;
    struct hd_finder_session slots[HD_FINDER_SESSIONS];
    uint64_t sequence;
    hd_finder_read_slot read_slot;
    void *native_ctx;
};
void hd_finder_adapter_init(struct hd_finder_adapter *, hd_finder_read_slot, void *);
/* Invoke after successful native authentication and before any gameplay input.
 * New authentication automatically retires the prior occupant, even same name. */
int hd_finder_adapter_login(struct hd_finder_adapter *, unsigned int, const char *, size_t);
/* Invoke before native disconnect, character replacement, or teardown. */
void hd_finder_adapter_logout(struct hd_finder_adapter *, unsigned int);
/* Optional immediate withdrawal on death, invisibility, mute or other loss of
 * public WHO eligibility. Retains authentication; a new offer must be explicit. */
void hd_finder_adapter_withdraw(struct hd_finder_adapter *, unsigned int);
int hd_finder_adapter_command(struct hd_finder_adapter *, unsigned int, const char *, size_t,
                              uint64_t, hd_finder_output, void *);
#endif
