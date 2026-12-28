/* Actual public HDTR4 native wrapper + actual provision/profession/audit
 * codecs, synthetic legacy ABI only. No private files or player ABI. */
#include "treasure_receipt.h"
#include <assert.h>
#include <stdio.h>
#include <string.h>
static int hd_legacy_receipt_lookup(const hd_receipt_set *s,const char *claim,const char *digest)
{
    return strcmp(s->claim,claim)?0:strcmp(s->digest,digest)?-1:1;
}
static int hd_legacy_receipt_decode(const unsigned char *raw,size_t used,size_t native,hd_receipt_set *set)
{
    hd_receipt_set candidate={0};size_t n=used-native;
    if(native>used||!raw||!set)return -1;
    /* Synthetic fixture legacy format, never claim actual HDTR3 layout. */
    if(n){
        if(n!=101||memcmp(raw+native,"HDTR3",5))return -1;
        memcpy(candidate.claim,raw+native+5,32);
        memcpy(candidate.digest,raw+native+37,64);
    }
    *set=candidate;return 0;
}
static int hd_legacy_receipt_encode(unsigned char *raw,size_t cap,size_t native,const hd_receipt_set *set,size_t *used)
{
    if(native>cap||!set)return -1;
    if(!set->claim[0]){*used=native;return 0;}
    if(cap-native<101)return -1;
    memcpy(raw+native,"HDTR3",5);memcpy(raw+native+5,set->claim,32);
    memcpy(raw+native+37,set->digest,64);*used=native+101;return 0;
}
#include "../treasure-transactions/hdtr4_native.inc"
#include "provision_ledger.inc"
#include "profession_ledger.inc"
#include "profession_capacity.inc"
#include "native/profession_capacity_native.inc"

static hd_profession_capacity classify(const unsigned char *raw,size_t n,size_t native)
{
    hd_profession_capacity audit;hd_profession_capacity_init(&audit,1);
    hd_profession_capacity_native(&audit,raw,n,native);return audit;
}
int main(void)
{
    unsigned char raw[HDTR4_OVERHEAD+128U]={1,2,3},before[sizeof raw];
    hd_receipt_set set={0};hd_provision_state p;hd_profession_capacity audit;
    char wire[65];size_t n,encoded;
    /* Validated-body boundary given by the test caller, not found by scan. */
    audit=classify(raw,3,3);assert(audit.no_provision==1&&hd_profession_capacity_pass(&audit));
    hd_provision_init(&p);assert(hd_provision_encode(&p,wire));
    assert(!hdtr4_add(&set.treasure,HD_PROVISION_RECEIPT,wire));
    assert(!hd_receipt_encode(raw,sizeof raw,3,&set,&n));
    memcpy(before,raw,sizeof raw);
    audit=classify(raw,n,3);assert(audit.unenrolled==1&&!audit.no_provision&&hd_profession_capacity_pass(&audit));
    assert(!memcmp(raw,before,sizeof raw));
    raw[n-1]^=1;audit=classify(raw,n,3);assert(audit.invalid==1);raw[n-1]^=1;
    assert(classify(raw,n,0).invalid==1&&classify(raw,n,n+1).invalid==1);
    assert(classify(raw,n,2).invalid==1);
    /* Valid envelope carrying an invalid embedded legacy record. */
    assert(!hdtr4_encode((const unsigned char *)"HDTR3x",6,&set.treasure,
                        raw+3,sizeof raw-3,&encoded));
    assert(classify(raw,encoded+3,3).invalid==1);
    /* Legacy-only reserved claim collision even without an HDTR4 entry. */
    memset(&set,0,sizeof set);strcpy(set.claim,HD_PROFESSION_RECEIPT);
    memset(set.digest,'0',64);set.digest[64]=0;
    assert(!hd_receipt_encode(raw,sizeof raw,3,&set,&n));
    assert(classify(raw,n,3).invalid==1);
    strcpy(set.claim,HD_PROVISION_RECEIPT);strcpy(set.digest,wire);
    assert(!hd_receipt_encode(raw,sizeof raw,3,&set,&n));
    assert(classify(raw,n,3).invalid==1);
    puts("HOLLOWDEEP_NATIVE_PROFESSION_CAPACITY_ADAPTER_FIXTURE_OK");return 0;
}
