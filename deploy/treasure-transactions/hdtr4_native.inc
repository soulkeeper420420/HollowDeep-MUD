/* Appended to the original private receipt codec by a pinned stage adapter.
 * Legacy wire format stays untouched when there are no new treasure claims. */
#include <stdlib.h>
#include "hdtr4_core.inc"

static int hdtr4_no_cross_duplicates(const hd_receipt_set *set) {
    size_t i;
    if(!set||!hdtr4_valid(&set->treasure))return 0;
    for(i=0;i<set->treasure.count;++i)
        if(hd_legacy_receipt_lookup(set,set->treasure.entries[i].claim,
                                    set->treasure.entries[i].digest)!=0)return 0;
    return 1;
}
int hd_receipt_lookup(const hd_receipt_set *set,const char *claim,const char *digest) {
    int a,b;
    if(!set)return -1;
    a=hd_legacy_receipt_lookup(set,claim,digest);
    b=hdtr4_lookup(&set->treasure,claim,digest);
    if(a<0||b<0||(a==1&&b==1))return -1;
    return a==1||b==1;
}
int hd_treasure_receipt_add(hd_receipt_set *set,const char *claim,const char *digest) {
    int seen=hd_receipt_lookup(set,claim,digest);
    if(seen<0)return -1;
    if(seen==1)return 0;
    return hdtr4_add(&set->treasure,claim,digest);
}
int hd_receipt_encode(unsigned char *raw,size_t capacity,size_t native_used,
                      const hd_receipt_set *set,size_t *total_used) {
    unsigned char *legacy;
    size_t legacy_len=0,encoded=0;
    int result;
    if(!raw||!total_used||native_used>capacity||!hdtr4_no_cross_duplicates(set))return -1;
    if(!set->treasure.count)return hd_legacy_receipt_encode(raw,capacity,native_used,set,total_used);
    legacy=malloc(HD_LEGACY_RECEIPT_TRAILER_MAX);
    if(!legacy)return -1;
    result=hd_legacy_receipt_encode(legacy,HD_LEGACY_RECEIPT_TRAILER_MAX,0,set,&legacy_len);
    if(!result)result=hdtr4_encode(legacy,legacy_len,&set->treasure,
                                   raw+native_used,capacity-native_used,&encoded);
    free(legacy);
    if(result)return -1;
    *total_used=native_used+encoded;
    return 0;
}
int hd_receipt_decode(const unsigned char *raw,size_t raw_used,size_t native_used,hd_receipt_set *set) {
    hd_receipt_set parsed;
    hdtr4_book book;
    const unsigned char *legacy;
    size_t legacy_len;
    if(!raw||!set||native_used>raw_used)return -1;
    if(raw_used-native_used<5U||memcmp(raw+native_used,"HDTR4",5U))
        return hd_legacy_receipt_decode(raw,raw_used,native_used,set);
    if(hdtr4_decode(raw+native_used,raw_used-native_used,&legacy,&legacy_len,&book))return -1;
    if(legacy_len>HD_LEGACY_RECEIPT_TRAILER_MAX||
       hd_legacy_receipt_decode(legacy,legacy_len,0,&parsed))return -1;
    parsed.treasure=book;
    if(!hdtr4_no_cross_duplicates(&parsed))return -1;
    *set=parsed;
    return 0;
}
