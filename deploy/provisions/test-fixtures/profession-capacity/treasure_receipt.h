/* Test-only ABI shim. The actual private legacy decoder is not public. */
#ifndef HD_CAPACITY_FIXTURE_RECEIPT_H
#define HD_CAPACITY_FIXTURE_RECEIPT_H
#include "hdtr4_core.h"
#define HD_LEGACY_RECEIPT_TRAILER_MAX 102U
typedef struct hd_receipt_set {
    hdtr4_book treasure;
    char claim[33],digest[65];
} hd_receipt_set;
int hd_receipt_decode(const unsigned char *,size_t,size_t,hd_receipt_set *);
int hd_receipt_lookup(const hd_receipt_set *,const char *,const char *);
#endif
