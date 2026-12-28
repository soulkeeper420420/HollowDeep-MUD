#ifndef HD_PROFESSION_CAPACITY_H
#define HD_PROFESSION_CAPACITY_H
#include "profession_ledger.h"
/* Offline aggregate audit. Independently enumerate the protected snapshot,
 * validate every complete player save with the real decoder and pass exactly
 * one book or NULL per expected save. Never opens files or changes receipts. */
typedef struct hd_profession_capacity {
    uint64_t expected, observed, valid, invalid;
    uint64_t no_provision, legacy_provision, enrolled, unenrolled;
    uint64_t full_enrolled, full_unenrolled, one_free, exact_fit;
    uint64_t blocked_slots, blocked_revision;
    unsigned initialized, overrun;
} hd_profession_capacity;
void hd_profession_capacity_init(hd_profession_capacity *,uint64_t expected);
void hd_profession_capacity_observe(hd_profession_capacity *,const hdtr4_book *);
int hd_profession_capacity_pass(const hd_profession_capacity *);
/* Aggregate counts only. Insufficient destination leaves it unchanged.
 * A capacity pass alone is NOT native activation readiness. */
#define HD_PROFESSION_CAPACITY_REPORT_MAX 1024U
int hd_profession_capacity_report(const hd_profession_capacity *,char *,size_t);
#endif
