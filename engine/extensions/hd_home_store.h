#ifndef HD_HOME_STORE_H
#define HD_HOME_STORE_H

#include "hd_home_record.h"

struct creature;
struct object;

#define HD_HOME_OK 0
#define HD_HOME_NONE 1
#define HD_HOME_FAILURE (-1)
#define HD_HOME_UNCERTAIN (-2)
#define HD_HOME_CONFLICT (-4)

#define HD_HOME_PRICE 100000L
#define HD_HOME_PURCHASE_LEVEL 5U
#define HD_HOME_PLOT_COUNT 64U
#define HD_HOME_REGISTRY_ROOM 8500U
#define HD_HOME_FIRST_ROOM 8501U
#define HD_HOME_STORAGE_NODES 20U
#define HD_HOME_STORAGE_DEPTH 8U
#define HD_HOME_NATIVE_INVENTORY_MAX 80U
#define HD_HOME_SCAN_ENTRIES 8192U
#define HD_HOME_SCAN_PLAYERS 4096U
#define HD_HOME_SCAN_BYTES (128U * 1024U * 1024U)

typedef struct hd_home_item {
    char name[80];
    unsigned nodes;
    long weight;
} hd_home_item;

/* Reads do not create files or alter a character. NONE means a valid saved
 * character has no home, or a plot is unowned. Other read failures fail closed.
 * Outputs change only on OK. Directory output has one canonical owner name per
 * plot; a zero-filled name marks a free plot. Positive owner lookups are cached
 * and checked against that owner's current record; unowned results rescan.
 */
int hd_home_read(const char *name, hd_home_record *out);
int hd_home_owner(unsigned plot, char out[HD_HOME_NAME_BYTES]);
int hd_home_directory(char out[HD_HOME_PLOT_COUNT][HD_HOME_NAME_BYTES]);
int hd_home_vault_list(const hd_home_record *record,
                       hd_home_item out[HD_HOME_STORAGE_NODES], unsigned *total_nodes);
/* Receipt-backed entry check: no active companion, riding state, or pending
 * mount placement/recovery. An unmounted mount outside the home may remain
 * outside. Native following/charm/combat/session conditions remain runtime
 * checks. Necromancer and Warlock identity alone does not prohibit a home.
 */
int hd_home_travel_ready(const struct creature *player);

/* Vault wire: repeated [subtree_size:u32 big-endian][native object subtree].
 * Each subtree is the exact write_obj_to_mem(..., 0) stream. The transaction
 * validates exact framing, strings, nodes, depth, object policy and capacity.
 * Slots are one-based. Nested contents count toward the total 20-object limit.
 * Serialized native pointers are ignored and rebuilt when withdrawing.
 */

/* Mutations are serialized under the native PLAYERPATH directory lock and
 * commit the owner's normalized character + all receipts/roster + home in one
 * atomic replacement. Expected revision is a compare-and-swap guard.
 * Purchase requires a quoted plot still free and no existing owner home.
 * Guest changes may be made anywhere; item movement requires the owner's room.
 *
 * Before OK, the live creature and all inventory links remain untouched. All
 * allocation required for a withdrawal occurs before commit. On OK, the store
 * applies the exact gold/item change in memory without allocating. On UNCERTAIN
 * or CONFLICT, the caller MUST disconnect with its no-save reload fence; stale
 * live state is never safe to save. FAILURE leaves live state and output alone.
 * out changes only on OK or UNCERTAIN, to the attempted next home record.
 */
int hd_home_purchase(struct creature *player, unsigned quoted_plot, hd_home_record *out);
int hd_home_guest_change(struct creature *player, uint32_t expected_revision,
                          const char *guest, int allow, hd_home_record *out);
int hd_home_deposit(struct creature *player, uint32_t expected_revision,
                    struct object *item, hd_home_record *out);
int hd_home_withdraw(struct creature *player, uint32_t expected_revision,
                     unsigned slot, hd_home_record *out);

#endif
