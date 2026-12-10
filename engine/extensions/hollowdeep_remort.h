/* Include mstruct.h first. Native character and item layouts are unchanged. */
#ifndef HOLLOWDEEP_REMORT_H
#define HOLLOWDEEP_REMORT_H

#define HD_REMORT_LEVEL 60
#define HD_REMORT_STAT_TOTAL 65U
#define HD_REMORT_STAT_COUNT 5U
#define HD_REMORT_CONFIRM_SECONDS 120L
#define HD_REMORT_START_ROOM 1

typedef struct hd_remort_choice {
    unsigned class_id;
    unsigned stats[HD_REMORT_STAT_COUNT]; /* Before the existing racial adjustments. */
} hd_remort_choice;

/* Return 0 only for a valid complete reset. No I/O and no live mutations.
 * On rejection, staged is untouched. Inventory and runtime links are retained
 * for normal disconnect cleanup; the saved next-life room is the start room. */
int hd_remort_build_reset(const creature *live, const hd_remort_choice *choice,
                         creature *staged);

int hd_remort(creature *player, cmd *command);
int hd_remort_progress(creature *player, cmd *command);

/* A committed, uncertain or conflicting remort must reload its saved record.
 * Native disconnect still detaches/frees the creature, but does not persist
 * stale memory or invoke checkpoint callbacks on this connection. */
int hd_remort_pending_reload(const creature *player);
int hd_remort_blocks_save(const char *name);
void hd_remort_forget(int fd);

#endif
