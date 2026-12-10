#ifndef HOLLOWDEEP_REMORT_STORE_H
#define HOLLOWDEEP_REMORT_STORE_H

#include "hollowdeep_remort.h"

/* The saved character/life no longer matches the caller's preview. The
 * caller must disconnect without saving its stale in-memory character. */
#define HD_REMORT_STORE_CONFLICT (-4)

enum hd_remort_block {
    HD_REMORT_BLOCK_NONE = 0,
    HD_REMORT_BLOCK_UNVERIFIED,
    HD_REMORT_BLOCK_ARCHETYPE,
    HD_REMORT_BLOCK_MOUNT,
    HD_REMORT_BLOCK_COMPANION,
    HD_REMORT_BLOCK_TRANSITION
};

typedef struct hd_remort_record {
    int remorts;
    int blocked;
} hd_remort_record;

/* Read one complete existing record. A valid but unverified legacy life is
 * reported as blocked, not confused with a corrupt or unreadable save.
 * No file is created or changed; output is untouched on read failure. */
int hd_store_remort_read(const char *name, hd_remort_record *out);

/* Commit one new life in the existing native character transaction.
 *
 * No input object or inventory list is changed. Only HD_STORE_OK and
 * HD_STORE_UNCERTAIN populate staged_out. Both require the caller to discard
 * its old live state and reconnect without another save; an uncertain result
 * must never be announced as a confirmed remort. A definite failure leaves
 * staged_out untouched. Unverified legacy lives are rejected, not migrated.
 *
 * The native store includes this interface after its creature definitions.
 */
int hd_store_remort(const char *name, const struct creature *live,
                    const hd_remort_choice *choice, int expected_remorts,
                    struct creature *staged_out);

#endif
