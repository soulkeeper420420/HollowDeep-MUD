#include "profession_capacity_native.h"
#include "treasure_receipt.h"
#include <string.h>
void hd_profession_capacity_native(hd_profession_capacity *audit,const unsigned char *raw,
                                   size_t raw_used,size_t native_used)
{
    hd_receipt_set set;
    char provision[65],profession[65],empty_digest[65];
    int p,s;
    memset(&set,0,sizeof set);
    memset(empty_digest,'0',64);empty_digest[64]=0;
    if(!raw||!native_used||native_used>raw_used||
       hd_receipt_decode(raw,raw_used,native_used,&set)||
       (p=hd_provision_ledger_get(&set.treasure,provision))<0||
       (s=hd_profession_get(&set.treasure,profession))<0||
       /* Check the entire native set, including legacy reserved-ID collisions. */
       hd_receipt_lookup(&set,HD_PROVISION_RECEIPT,p?provision:empty_digest)!=p||
       hd_receipt_lookup(&set,HD_PROFESSION_RECEIPT,s?profession:empty_digest)!=s){
        hd_profession_capacity_observe(audit,NULL);return;
    }
    hd_profession_capacity_observe(audit,&set.treasure);
}
