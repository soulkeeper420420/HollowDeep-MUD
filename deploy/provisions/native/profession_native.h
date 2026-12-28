#ifndef HD_PROFESSION_NATIVE_H
#define HD_PROFESSION_NATIVE_H
#include "profession_ledger.h"
/* Private native store integration: both receipts plus exact inventory delta
 * are saved once with the existing writer lock and durable intent.
 * Return semantics match the existing hd_store_save_provision API. */
int hd_store_read_profession(const char *name,char out[65]);
int hd_store_save_profession(const char *name,creature *snapshot,
                            const char *old_provision,const char *next_provision,
                            const char *old_profession,const char *next_profession,
                            unsigned action);
#endif
