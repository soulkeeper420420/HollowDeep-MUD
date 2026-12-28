#include "targets.h"
#include <stdio.h>
#include <string.h>

static int ascii_alpha(unsigned char c)
{ return (c>='A'&&c<='Z')||(c>='a'&&c<='z'); }
static int ascii_digit(unsigned char c) { return c>='0'&&c<='9'; }
static int wordchar(unsigned char c)
{ return ascii_alpha(c)||ascii_digit(c)||c=='-'||c=='\''; }
static unsigned char fold(unsigned char c)
{ return c>='A'&&c<='Z' ? (unsigned char)(c+('a'-'A')) : c; }
static int prefix(const char *word,size_t n,const char *token,size_t len)
{
    size_t i;
    if(n<len)return 0;
    for(i=0;i<len;i++) if(fold((unsigned char)word[i])!=fold((unsigned char)token[i]))return 0;
    return 1;
}
static int field_valid(const char *field,size_t n,int optional)
{
    size_t i;
    for(i=0;i<n;i++){
        unsigned char c=(unsigned char)field[i];
        if(!c)return optional||i>0;
        if(c<32u||c>126u)return 0;
    }
    return 0;
}
static int eligible_snapshot(const hd_corpse_target *e,size_t count)
{
    size_t i,j,k;
    if(count>HD_CORPSE_TARGET_MAX||(!e&&count))return 0;
    for(i=0;i<count;i++){
        if(!e[i].id||e[i].visible>1u||e[i].monster_corpse>1u||e[i].eligible>1u||
           (e[i].eligible&&!e[i].monster_corpse))return 0;
        for(j=0;j<i;j++)if(e[j].id==e[i].id)return 0;
        if(!e[i].visible)continue;
        if(!field_valid(e[i].origin_name,sizeof e[i].origin_name,0))return 0;
        for(k=0;k<3;k++)if(!field_valid(e[i].keys[k],sizeof e[i].keys[k],1))return 0;
    }
    return 1;
}
/* Match individual whole words, not arbitrary substrings; return 2 for
 * exact and 1 for prefix. Multiple fields on the same corpse count once. */
static int field_match(const char *field,const char *token,size_t len)
{
    const char *p=field,*start;
    int best=0;
    while(*p){
        while(*p&&!wordchar((unsigned char)*p))p++;
        start=p;
        while(*p&&wordchar((unsigned char)*p))p++;
        if(p!=start&&prefix(start,(size_t)(p-start),token,len)){
            if((size_t)(p-start)==len)return 2;
            best=1;
        }
    }
    return best;
}
int hd_corpse_resolve_shortcut(const hd_corpse_target *e,size_t count,
                               const char *token,uint64_t *id_out)
{
    size_t len=0,i,k,matched=0,chosen=0;
    int rank=0,generic=0,digits=1;
    if(!token||!id_out||!eligible_snapshot(e,count))return HD_CORPSE_BAD_INPUT;
    while(len<=HD_CORPSE_TOKEN_MAX&&token[len]){
        if(!ascii_digit((unsigned char)token[len]))digits=0;
        len++;
    }
    if(!len||len>HD_CORPSE_TOKEN_MAX)return HD_CORPSE_BAD_INPUT;
    if(digits)return HD_CORPSE_LEGACY;
    if(!ascii_alpha((unsigned char)token[0]))return HD_CORPSE_BAD_INPUT;
    for(i=0;i<len;i++)if(!wordchar((unsigned char)token[i]))return HD_CORPSE_BAD_INPUT;
    if(prefix("corpse",6,token,len)){
        if(len==6)return HD_CORPSE_LEGACY;
        generic=1;
    }
    for(i=0;i<count;i++){
        int match;
        if(!e[i].visible)continue;
        if(generic)match=1;
        else{
            match=field_match(e[i].origin_name,token,len);
            for(k=0;k<3;k++){
                int next=field_match(e[i].keys[k],token,len);
                if(next>match)match=next;
            }
        }
        if(!match||match<rank)continue;
        if(match>rank){rank=match;matched=0;}
        matched++;chosen=i;
    }
    if(!matched)return HD_CORPSE_NO_MATCH;
    if(matched!=1)return HD_CORPSE_AMBIGUOUS;
    if(!e[chosen].monster_corpse||!e[chosen].eligible)return HD_CORPSE_PROTECTED;
    *id_out=e[chosen].id;
    return HD_CORPSE_SELECTED;
}

int hd_corpse_compact_summary(const hd_corpse_target *e,size_t count,
                               char *out,size_t capacity)
{
    size_t i,j,total=0,used=0,groups=0;
    size_t first[HD_CORPSE_TARGET_MAX],copies[HD_CORPSE_TARGET_MAX];
    char summary[4096],fallback[64];
    int n;
    if(!out||!eligible_snapshot(e,count))return 0;
    for(i=0;i<count;i++){
        if(!e[i].visible||!e[i].monster_corpse)continue;
        total++;
        for(j=0;j<groups;j++)if(!strcmp(e[i].origin_name,e[first[j]].origin_name))break;
        if(j==groups){first[groups]=i;copies[groups]=0;groups++;}
        copies[j]++;
    }
    if(total<2)return 0;
    n=snprintf(fallback,sizeof fallback,"Corpses (%zu).",total);
    if(n<0||(size_t)n>=sizeof fallback||capacity<=(size_t)n)return 0;
    n=snprintf(summary,sizeof summary,"Corpses (%zu): ",total);
    if(n<0||(size_t)n>=sizeof summary)return 0;
    used=(size_t)n;
    for(j=0;j<groups;j++){
        if(copies[j]>1)n=snprintf(summary+used,sizeof summary-used,"%s%s x%zu",
                                  j?", ":"",e[first[j]].origin_name,copies[j]);
        else n=snprintf(summary+used,sizeof summary-used,"%s%s",
                         j?", ":"",e[first[j]].origin_name);
        if(n<0||(size_t)n>=sizeof summary-used)goto compact;
        used+=(size_t)n;
    }
    if(used+2>sizeof summary||used+2>capacity)goto compact;
    summary[used++]='.';summary[used]='\0';
    memcpy(out,summary,used+1);
    return 1;
compact:
    memcpy(out,fallback,strlen(fallback)+1);
    return 1;
}
