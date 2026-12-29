#ifndef HD_PROFESSION_NATIVE_H
#define HD_PROFESSION_NATIVE_H
#include "profession_ledger.h"
/* The private store owns the opaque immutable persisted preimage; the caller
 * never receives raw save bytes. Prepare checks the exact old provision
 * receipt in the same read as the profession receipt. Free on every outcome.
 * The writer validates the authenticated live pre-action creature and staged
 * delta under the existing lock, then commits the two receipts with the one
 * full native save. Return semantics match hd_store_save_provision. */
struct hd_profession_context;
int hd_profession_session_owns(creature *prior);
int hd_store_read_profession(const char *name,char out[65]);
int hd_store_prepare_profession(const char *name,const char *old_provision,
                                struct hd_profession_context **context,char old_profession[65]);
void hd_store_dispose_profession(struct hd_profession_context *context);
int hd_store_save_profession_checked(const char *name,creature *prior,creature *snapshot,
                                    const char *old_provision,const char *next_provision,
                                    const char *old_profession,const char *next_profession,
                                    unsigned action,const struct hd_profession_context *context);
#endif
