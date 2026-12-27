#include "hdtr4_core.h"
#include <string.h>
static int hdtr4_hex(const char *s,size_t n) {
    size_t i;
    if(!s)return 0;
    for(i=0;i<n;++i)if(!((s[i]>='0'&&s[i]<='9')||(s[i]>='a'&&s[i]<='f')))return 0;
    return s[n]=='\0';
}
int hdtr4_valid(const hdtr4_book *b) {
    size_t i,j;
    if(!b||b->count>HDTR4_TREASURE_MAX)return 0;
    for(i=0;i<b->count;++i) {
        if(!hdtr4_hex(b->entries[i].claim,HDTR4_CLAIM_LEN)||
           !hdtr4_hex(b->entries[i].digest,HDTR4_DIGEST_LEN))return 0;
        for(j=0;j<i;++j)if(!strcmp(b->entries[i].claim,b->entries[j].claim))return 0;
    }
    return 1;
}
int hdtr4_lookup(const hdtr4_book *b,const char *claim,const char *digest) {
    size_t i;
    if(!hdtr4_valid(b)||!hdtr4_hex(claim,HDTR4_CLAIM_LEN)||!hdtr4_hex(digest,HDTR4_DIGEST_LEN))return -1;
    for(i=0;i<b->count;++i)if(!strcmp(b->entries[i].claim,claim))
        return strcmp(b->entries[i].digest,digest)?-1:1;
    return 0;
}
int hdtr4_add(hdtr4_book *b,const char *claim,const char *digest) {
    int r=hdtr4_lookup(b,claim,digest);
    hdtr4_entry *e;
    if(r<0)return -1;
    if(r==1)return 0;
    if(b->count>=HDTR4_TREASURE_MAX)return -1;
    e=&b->entries[b->count];
    memcpy(e->claim,claim,HDTR4_CLAIM_LEN+1U);
    memcpy(e->digest,digest,HDTR4_DIGEST_LEN+1U);
    ++b->count;
    return 0;
}
static uint32_t hdtr4_crc(const unsigned char *p,size_t n) {
    uint32_t c=UINT32_C(0xffffffff);
    size_t i;unsigned j;
    for(i=0;i<n;++i) {c^=p[i];for(j=0;j<8U;++j)c=(c>>1)^((c&1U)?UINT32_C(0xedb88320):0U);}
    return ~c;
}
static void hdtr4_put32(unsigned char *b,uint32_t n) {
    b[0]=(unsigned char)(n>>24);b[1]=(unsigned char)(n>>16);
    b[2]=(unsigned char)(n>>8);b[3]=(unsigned char)n;
}
static uint32_t hdtr4_get32(const unsigned char *b) {
    return ((uint32_t)b[0]<<24)|((uint32_t)b[1]<<16)|((uint32_t)b[2]<<8)|b[3];
}
static int hdtr4_legacy_kind(const unsigned char *p,size_t n) {
    return !n||(p&&n>=6U&&!memcmp(p,"HDTR",4U)&&p[4]>='1'&&p[4]<='3');
}
int hdtr4_encode(const unsigned char *legacy,size_t legacy_len,const hdtr4_book *b,
                 unsigned char *dst,size_t cap,size_t *written) {
    size_t i,off,required,entries;
    if(!dst||!written||!hdtr4_valid(b)||!b->count||!hdtr4_legacy_kind(legacy,legacy_len)||
       legacy_len>UINT32_MAX)return -1;
    entries=b->count*HDTR4_ENTRY_BYTES;
    if(cap<HDTR4_HEADER_BYTES+HDTR4_CRC_BYTES+entries||
       legacy_len>cap-HDTR4_HEADER_BYTES-HDTR4_CRC_BYTES-entries)return -1;
    required=HDTR4_HEADER_BYTES+legacy_len+entries+HDTR4_CRC_BYTES;
    /* Native wrapper uses a separate legacy scratch buffer. */
    memcpy(dst,"HDTR4",5U);hdtr4_put32(dst+5U,(uint32_t)legacy_len);
    dst[9]=(unsigned char)(b->count>>8);dst[10]=(unsigned char)b->count;
    off=HDTR4_HEADER_BYTES;
    if(legacy_len){memcpy(dst+off,legacy,legacy_len);off+=legacy_len;}
    for(i=0;i<b->count;++i) {
        memcpy(dst+off,b->entries[i].claim,HDTR4_CLAIM_LEN);off+=HDTR4_CLAIM_LEN;
        memcpy(dst+off,b->entries[i].digest,HDTR4_DIGEST_LEN);off+=HDTR4_DIGEST_LEN;
    }
    hdtr4_put32(dst+off,hdtr4_crc(dst,off));
    *written=required;return 0;
}
int hdtr4_decode(const unsigned char *src,size_t n,const unsigned char **legacy,
                 size_t *legacy_len,hdtr4_book *b) {
    hdtr4_book parsed;
    size_t len,count,entries,off,i;
    if(!src||!legacy||!legacy_len||!b||n<HDTR4_HEADER_BYTES+HDTR4_CRC_BYTES||
       memcmp(src,"HDTR4",5U))return -1;
    len=(size_t)hdtr4_get32(src+5U);count=((size_t)src[9]<<8)|src[10];
    if(!count||count>HDTR4_TREASURE_MAX)return -1;
    entries=count*HDTR4_ENTRY_BYTES;
    if(n<HDTR4_HEADER_BYTES+HDTR4_CRC_BYTES+entries||
       len!=n-HDTR4_HEADER_BYTES-HDTR4_CRC_BYTES-entries||
       !hdtr4_legacy_kind(src+HDTR4_HEADER_BYTES,len)||
       hdtr4_get32(src+n-HDTR4_CRC_BYTES)!=hdtr4_crc(src,n-HDTR4_CRC_BYTES))return -1;
    memset(&parsed,0,sizeof parsed);parsed.count=count;off=HDTR4_HEADER_BYTES+len;
    for(i=0;i<count;++i) {
        memcpy(parsed.entries[i].claim,src+off,HDTR4_CLAIM_LEN);off+=HDTR4_CLAIM_LEN;
        memcpy(parsed.entries[i].digest,src+off,HDTR4_DIGEST_LEN);off+=HDTR4_DIGEST_LEN;
    }
    if(!hdtr4_valid(&parsed))return -1;
    *legacy=src+HDTR4_HEADER_BYTES;*legacy_len=len;*b=parsed;return 0;
}
