#ifndef HD_PERM_NATIVE_SAVE_H
#define HD_PERM_NATIVE_SAVE_H
#include "native_types.h"

/* Detached native save preview. No writer or live object is changed.
 * The private adapter must supply a trusted classifier (not a name or
 * player-supplied flag). Unknown objects stop the entire snapshot. */
enum hd_perm_native_kind { HD_NATIVE_ORDINARY, HD_NATIVE_TEMPORARY, HD_NATIVE_UNKNOWN };
typedef enum hd_perm_native_kind (*hd_perm_native_classify)(const object *, void *);
#define HD_NATIVE_SAVE_LIMIT 256u
#define HD_NATIVE_SAVE_DEPTH 16u
#define HD_NATIVE_SAVE_ROOTS 80u
/* Stay below the legacy 100000-byte writer buffer; exact private capacity
 * and compression framing still require independent verification. */
#define HD_NATIVE_SAVE_BYTES 95000u
typedef struct {
    creature player;
    object objects[HD_NATIVE_SAVE_LIMIT];
    otag tags[HD_NATIVE_SAVE_LIMIT];
    const object *seen[HD_NATIVE_SAVE_LIMIT];
    unsigned nodes, retained, roots, omitted;
} hd_perm_native_snapshot;
/* Output must be a detached allocation, not aliased to live state.
 * On failure it is cleared; caller must not serialize anything.
 * Preconditions: native player already normalized for save (worn items
 * in inventory with native wear flags), authoritative engine lock held,
 * no persisted derived stats from temporary equipment. */
int hd_perm_native_snapshot_build(const creature *, hd_perm_native_snapshot *,
                                  hd_perm_native_classify, void *);
/* Reject any temporary or unknown object for actual transfer/storage.
 * Strict tree, bounded depth and size, no mutation. */
int hd_perm_native_storage_allowed(const object *, hd_perm_native_classify, void *);
#endif
