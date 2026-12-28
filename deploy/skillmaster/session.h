#ifndef HD_SKILLMASTER_SESSION_H
#define HD_SKILLMASTER_SESSION_H

#include "skillmaster.h"

#define HDSM_CONFIRM_TTL 90u
#define HDSM_TOKEN_BYTES 16u

enum hdsm_session_result {
    HDSM_NO_QUOTE = 100, HDSM_EXPIRED, HDSM_WRONG_SESSION, HDSM_BAD_TOKEN
};

/* Opaque authenticated identifiers from the trusted native adapter.
 * Never accept actor, generation, or trainer identity from player input. */
typedef struct {
    uint64_t actor, generation, trainer;
} hdsm_binding;

typedef struct {
    int active;
    hdsm_binding binding;
    uint64_t issued_at;
    uint8_t token[HDSM_TOKEN_BYTES];
    hdsm_quote quote;
} hdsm_pending;

/* Memory-only one-use authorization. Caller must hold the character/session
 * lock through confirm and the actual CAS/atomic player-store transaction. */
void hdsm_cancel(hdsm_pending *pending);
int hdsm_issue(hdsm_pending *pending, const hdsm_ledger *ledger,
               const hdsm_context *context, hdsm_binding binding,
               uint64_t now, const uint8_t token[HDSM_TOKEN_BYTES]);
int hdsm_confirm(hdsm_pending *pending, const hdsm_ledger *ledger,
                 const hdsm_context *context, hdsm_binding binding,
                 uint64_t now, const uint8_t token[HDSM_TOKEN_BYTES],
                 hdsm_purchase *out);

#endif
