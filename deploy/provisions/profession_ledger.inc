#include "profession_ledger.h"
#include <inttypes.h>
#include <stdio.h>
#include <string.h>

unsigned hd_profession_level(uint32_t actions)
{
    unsigned level=1;
    while(level<HD_PROFESSION_MAX_LEVEL && actions>=5U*level*(level+1U)/2U)++level;
    return level;
}
unsigned hd_profession_next_threshold(unsigned level)
{
    return level>=1U&&level<HD_PROFESSION_MAX_LEVEL?5U*level*(level+1U)/2U:0U;
}
static int profession_valid(const hd_profession_state *s)
{
    return s&&s->provision_revision&&s->last_action>=1&&s->last_action<=3&&
        s->count[s->last_action-1]&&
        (uint64_t)s->count[0]+s->count[1]+s->count[2]<s->provision_revision;
}
int hd_profession_encode(const hd_profession_state *s,char out[65])
{
    char tmp[65];int n;
    if(!out||!profession_valid(s))return 0;
    n=snprintf(tmp,sizeof tmp,"01%016" PRIx64 "%08" PRIx32 "%08" PRIx32 "%08" PRIx32 "%02x00000000000000000000",
        s->provision_revision,s->count[0],s->count[1],s->count[2],s->last_action);
    if(n!=64)return 0;
    memcpy(out,tmp,65);return 1;
}
static int profession_hex(char c)
{return c>='0'&&c<='9'?c-'0':c>='a'&&c<='f'?c-'a'+10:-1;}
static uint64_t profession_number(const char *s,unsigned n)
{unsigned i;uint64_t x=0;for(i=0;i<n;++i)x=x*16U+(unsigned)profession_hex(s[i]);return x;}
int hd_profession_decode(const char *wire,hd_profession_state *out)
{
    hd_profession_state n;unsigned i;
    if(!wire||!out)return 0;
    for(i=0;i<64U;++i)if(!wire[i]||profession_hex(wire[i])<0)return 0;
    if(wire[64]||wire[0]!='0'||wire[1]!='1')return 0;
    for(i=44;i<64U;++i)if(wire[i]!='0')return 0;
    memset(&n,0,sizeof n);n.provision_revision=profession_number(wire+2,16);
    for(i=0;i<3;++i)n.count[i]=(uint32_t)profession_number(wire+18+i*8,8);
    n.last_action=(unsigned)profession_number(wire+42,2);
    if(!profession_valid(&n))return 0;
    *out=n;return 1;
}
int hd_profession_get(const hdtr4_book *book,char out[65])
{
    size_t i;hd_profession_state s;
    if(!out||!hdtr4_valid(book))return -1;
    for(i=0;i<book->count;++i)if(!strcmp(book->entries[i].claim,HD_PROFESSION_RECEIPT)){
        if(!hd_profession_decode(book->entries[i].digest,&s))return -1;
        memcpy(out,book->entries[i].digest,65);return 1;
    }
    out[0]=0;return 0;
}
int hd_profession_next(const char *old_provision,const char *next_provision,
                      const char *old_profession,unsigned action,char out[65])
{
    hd_provision_state before,after;
    hd_profession_state p={0};
    char canonical[65];
    if(!out||!old_profession||action<1||action>3||
       !hd_provision_decode(old_provision,&before)||!hd_provision_decode(next_provision,&after)||
       before.scale!=HD_PROVISION_SCALE_CURRENT)return 0;
    if(*old_profession&&(!hd_profession_decode(old_profession,&p)||p.provision_revision>before.revision))return 0;
    if(action==HD_PROFESSION_COOK){
        if(!hd_provision_pack(&before))return 0;
    }else if(!hd_provision_gather(&before))return 0;
    if(!hd_provision_encode(&before,canonical)||strcmp(canonical,next_provision)||before.revision!=after.revision)return 0;
    if(p.count[action-1]!=UINT32_MAX)++p.count[action-1];
    p.last_action=action;p.provision_revision=after.revision;
    return hd_profession_encode(&p,out);
}
int hd_profession_cas(hdtr4_book *book,const char *old_provision,const char *next_provision,
                      const char *old_profession,const char *next_profession,unsigned action)
{
    hdtr4_book staged;char before[65],actual[65],expected[65];int found;size_t i;
    if(!book||!next_profession||!hd_profession_next(old_provision,next_provision,old_profession,action,expected)||
       strcmp(expected,next_profession)||hd_provision_ledger_get(book,before)!=1||
       (found=hd_profession_get(book,actual))<0)return -1;
    if(!strcmp(before,next_provision)&&found==1&&!strcmp(actual,next_profession))return 1;
    if(strcmp(before,old_provision)||strcmp(actual,old_profession))return -1;
    staged=*book;
    if(hd_provision_ledger_cas(&staged,old_provision,next_provision)!=0)return -1;
    if(!found){
        if(hdtr4_add(&staged,HD_PROFESSION_RECEIPT,next_profession))return -1;
    }else{
        for(i=0;i<staged.count;++i)if(!strcmp(staged.entries[i].claim,HD_PROFESSION_RECEIPT)){
            memcpy(staged.entries[i].digest,next_profession,65);break;
        }
        if(i==staged.count)return -1;
    }
    *book=staged;return 0;
}
