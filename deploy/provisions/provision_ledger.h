#ifndef HD_PROVISION_LEDGER_H
#define HD_PROVISION_LEDGER_H
#include "../treasure-transactions/hdtr4_core.h"
#include "provisions.h"
/* Separate original receipt; never overlaps the treasure-hunt checkpoint. */
#define HD_PROVISION_RECEIPT "5df8b3169647f02d0c9c892b88a71341"
int hd_provision_ledger_get(const hdtr4_book *,char out[65]);
/* Caller holds the native player writer lock. Zero committed to the book,
 * one idempotent readback, negative conflict or invalid transition. */
int hd_provision_ledger_cas(hdtr4_book *,const char *expected,const char *next);
#endif
