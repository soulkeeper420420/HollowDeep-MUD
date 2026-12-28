#include "session.h"
#include <string.h>

void hdsm_cancel(hdsm_pending *p)
{
    if (p) memset(p,0,sizeof *p);
}
static int valid_binding(hdsm_binding b)
{
    return b.actor != 0 && b.generation != 0 && b.trainer != 0;
}
static int same_binding(hdsm_binding a, hdsm_binding b)
{
    return a.actor == b.actor && a.generation == b.generation && a.trainer == b.trainer;
}
static int valid_token(const uint8_t *token)
{
    unsigned i, value = 0;
    if (!token) return 0;
    for (i=0;i<HDSM_TOKEN_BYTES;i++) value |= token[i];
    return value != 0;
}
static int same_token(const uint8_t *a,const uint8_t *b)
{
    unsigned i, diff = 0;
    if (!a || !b) return 0;
    for(i=0;i<HDSM_TOKEN_BYTES;i++) diff |= (unsigned)(a[i]^b[i]);
    return diff == 0;
}

int hdsm_issue(hdsm_pending *p,const hdsm_ledger *ledger,
               const hdsm_context *ctx,hdsm_binding binding,
               uint64_t now,const uint8_t token[HDSM_TOKEN_BYTES])
{
    hdsm_pending next;
    int status;
    if (!p) return HDSM_INVALID;
    /* Clear older authorization even if the new request is rejected. */
    memset(&next,0,sizeof next);
    if (!valid_binding(binding) || !valid_token(token)) {
        hdsm_cancel(p);
        return HDSM_INVALID;
    }
    if (p->active == 1 && same_token(p->token,token)) {
        hdsm_cancel(p); /* adapter must supply a fresh unpredictable token */
        return HDSM_BAD_TOKEN;
    }
    status=hdsm_quote_darkvision(ledger,ctx,&next.quote);
    if (status!=HDSM_OK) {
        hdsm_cancel(p);
        return status;
    }
    next.binding=binding;
    next.issued_at=now;
    memcpy(next.token,token,HDSM_TOKEN_BYTES);
    next.active=1;
    *p=next;
    return HDSM_OK;
}

int hdsm_confirm(hdsm_pending *p,const hdsm_ledger *ledger,
                 const hdsm_context *ctx,hdsm_binding binding,
                 uint64_t now,const uint8_t token[HDSM_TOKEN_BYTES],
                 hdsm_purchase *out)
{
    hdsm_pending previous;
    /* Consume first on EVERY confirmation attempt. Never retry a stale token. */
    if (!p) return HDSM_INVALID;
    previous=*p;
    hdsm_cancel(p);
    if (!out) return HDSM_INVALID;
    if (previous.active != 1) return HDSM_NO_QUOTE;
    if (!valid_binding(binding) || !same_binding(previous.binding,binding))
        return HDSM_WRONG_SESSION;
    /* Subtraction avoids deadline overflow. Rollback is invalid as well. */
    if (now < previous.issued_at || now - previous.issued_at >= HDSM_CONFIRM_TTL)
        return HDSM_EXPIRED;
    if (!valid_token(token) || !same_token(previous.token,token)) return HDSM_BAD_TOKEN;
    return hdsm_stage_darkvision(ledger,ctx,&previous.quote,out);
}
