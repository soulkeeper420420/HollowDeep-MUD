#ifndef HD_TREASURE_GOLD_POLICY_H
#define HD_TREASURE_GOLD_POLICY_H
#include <stdint.h>
#include <stddef.h>
#include <string.h>
#include <limits.h>

/* Isolated, one-map pilot. No live loot configuration is shipped.
 * The receipt ID belongs to the map forever, independently of its payout.
 * The digest identifies the exact approved manifest. Changing any manifest
 * bytes after a claim fails closed, instead of creating a second claim. */
#define HDGP_MAX_GOLD 1000L
#define HDGP_MAX_FILE 160U
struct hdgp_manifest {
    char map[33], claim[33], digest[65];
    long gold;
    unsigned item_id;
    char item_digest[65];
};

/* SHA-256, for stable receipt identities and manifest digests only. */
static uint32_t hdgp_ror(uint32_t n, unsigned int s) {
    return (n >> s) | (n << (32U-s));
}
static void hdgp_sha256(const unsigned char *input, size_t len, unsigned char out[32]) {
    static const uint32_t k[64] = {
        0x428a2f98U,0x71374491U,0xb5c0fbcfU,0xe9b5dba5U,0x3956c25bU,0x59f111f1U,0x923f82a4U,0xab1c5ed5U,
        0xd807aa98U,0x12835b01U,0x243185beU,0x550c7dc3U,0x72be5d74U,0x80deb1feU,0x9bdc06a7U,0xc19bf174U,
        0xe49b69c1U,0xefbe4786U,0x0fc19dc6U,0x240ca1ccU,0x2de92c6fU,0x4a7484aaU,0x5cb0a9dcU,0x76f988daU,
        0x983e5152U,0xa831c66dU,0xb00327c8U,0xbf597fc7U,0xc6e00bf3U,0xd5a79147U,0x06ca6351U,0x14292967U,
        0x27b70a85U,0x2e1b2138U,0x4d2c6dfcU,0x53380d13U,0x650a7354U,0x766a0abbU,0x81c2c92eU,0x92722c85U,
        0xa2bfe8a1U,0xa81a664bU,0xc24b8b70U,0xc76c51a3U,0xd192e819U,0xd6990624U,0xf40e3585U,0x106aa070U,
        0x19a4c116U,0x1e376c08U,0x2748774cU,0x34b0bcb5U,0x391c0cb3U,0x4ed8aa4aU,0x5b9cca4fU,0x682e6ff3U,
        0x748f82eeU,0x78a5636fU,0x84c87814U,0x8cc70208U,0x90befffaU,0xa4506cebU,0xbef9a3f7U,0xc67178f2U};
    uint32_t h[8]={0x6a09e667U,0xbb67ae85U,0x3c6ef372U,0xa54ff53aU,0x510e527fU,0x9b05688cU,0x1f83d9abU,0x5be0cd19U};
    uint64_t bits=(uint64_t)len*8U;
    size_t blocks=len/64U+1U+((len%64U)>55U), block,i,j,pos;
    for(block=0;block<blocks;++block) {
        uint32_t w[64], a,b,c,d,e,f,g,z,t1,t2,x,y;
        unsigned char chunk[64];
        for(i=0;i<64U;++i) {
            pos=block*64U+i;
            chunk[i]=pos<len ? input[pos] : pos==len ? 0x80U : 0U;
            if(block+1U==blocks && i>=56U)
                chunk[i]=(unsigned char)(bits>>(8U*(63U-i)));
        }
        for(i=0;i<16U;++i) {
            j=4U*i;
            w[i]=(uint32_t)chunk[j]<<24|(uint32_t)chunk[j+1]<<16|
                (uint32_t)chunk[j+2]<<8|(uint32_t)chunk[j+3];
        }
        for(i=16;i<64U;++i) {
            x=w[i-15];y=w[i-2];
            w[i]=w[i-16]+(hdgp_ror(x,7)^hdgp_ror(x,18)^(x>>3))+
                w[i-7]+(hdgp_ror(y,17)^hdgp_ror(y,19)^(y>>10));
        }
        a=h[0];b=h[1];c=h[2];d=h[3];e=h[4];f=h[5];g=h[6];z=h[7];
        for(i=0;i<64U;++i) {
            t1=z+(hdgp_ror(e,6)^hdgp_ror(e,11)^hdgp_ror(e,25))+
                ((e&f)^((~e)&g))+k[i]+w[i];
            t2=(hdgp_ror(a,2)^hdgp_ror(a,13)^hdgp_ror(a,22))+
                ((a&b)^(a&c)^(b&c));
            z=g;g=f;f=e;e=d+t1;d=c;c=b;b=a;a=t1+t2;
        }
        h[0]+=a;h[1]+=b;h[2]+=c;h[3]+=d;h[4]+=e;h[5]+=f;h[6]+=g;h[7]+=z;
    }
    for(i=0;i<32U;++i) out[i]=(unsigned char)(h[i/4U]>>(24U-8U*(i%4U)));
}
static void hdgp_hex(const unsigned char *p, size_t n, char *out) {
    static const char digits[]="0123456789abcdef";
    size_t i;
    for(i=0;i<n;++i) { out[2U*i]=digits[p[i]>>4];out[2U*i+1U]=digits[p[i]&15U]; }
    out[2U*n]=0;
}
static int hdgp_map_char(unsigned char c) {
    return (c>='0'&&c<='9')||(c>='A'&&c<='Z')||(c>='a'&&c<='z')||c=='-'||c=='_';
}
/* Exact single-row manifest: HDGOLD1\n<map>\t<1..1000>\n.
 * Strict byte parsing; no default payout, duplicate rows or partial parsing. */
static int hdgp_parse(const char *bytes, size_t n, struct hdgp_manifest *out) {
    static const char header[]="HDGOLD1\n";
    static const char domain[]="hollowdeep/treasure/gold-claim/v1:";
    struct hdgp_manifest parsed;
    unsigned char hash[32], identity[sizeof domain+32];
    size_t i=sizeof header-1U, start=i, maplen, digitstart;
    long gold=0;
    if(!bytes||!out||n<14U||n>HDGP_MAX_FILE||
        memcmp(bytes,header,sizeof header-1U)||bytes[n-1U]!='\n') return 0;
    memset(&parsed,0,sizeof parsed);
    while(i<n&&bytes[i]!='\t') {
        if(!hdgp_map_char((unsigned char)bytes[i])||i-start>=32U)return 0;
        ++i;
    }
    maplen=i-start;
    if(maplen<3U||i>=n||bytes[i]!='\t')return 0;
    memcpy(parsed.map,bytes+start,maplen);
    digitstart=++i;
    if(i>=n-1U||bytes[i]=='0')return 0;
    while(i<n-1U) {
        if(bytes[i]<'0'||bytes[i]>'9'||i-digitstart>=4U)return 0;
        gold=gold*10L+(bytes[i]-'0');
        if(gold>HDGP_MAX_GOLD)return 0;
        ++i;
    }
    if(gold<1L)return 0;
    parsed.gold=gold;
    memcpy(identity,domain,sizeof domain-1U);
    memcpy(identity+sizeof domain-1U,parsed.map,maplen);
    hdgp_sha256(identity,sizeof domain-1U+maplen,hash);
    hdgp_hex(hash,16U,parsed.claim);
    hdgp_sha256((const unsigned char*)bytes,n,hash);
    hdgp_hex(hash,32U,parsed.digest);
    *out=parsed;
    return 1;
}

/* Optional item reward, still one immutable claim per map.
 * HDITEM1\n<map>\t<gold>\t<1..9999>\t<64 lowercase hex>\n.
 * Digest pins the exact native template bytes. No client-provided selection.
 * The map claim identity remains the same as the legacy gold-only pilot. */
static int hdgp_parse_manifest(const char *bytes,size_t n,struct hdgp_manifest *out) {
    struct hdgp_manifest m;
    char gold[96];
    unsigned char hash[32];
    size_t a=8U,b,c,i;
    unsigned id=0;
    if(!bytes||!out||n>HDGP_MAX_FILE)return 0;
    if(n<8U||memcmp(bytes,"HDITEM1\n",8U))return hdgp_parse(bytes,n,out);
    if(bytes[n-1U]!='\n')return 0;
    while(a<n&&bytes[a]!='\t')++a;
    if(a==n)return 0;
    b=a+1U;
    while(b<n&&bytes[b]!='\t')++b;
    if(b==n||b>=sizeof gold-1U)return 0;
    memcpy(gold,"HDGOLD1\n",8U);
    memcpy(gold+8U,bytes+8U,b-8U);gold[b]='\n';
    if(!hdgp_parse(gold,b+1U,&m))return 0;
    c=b+1U;
    if(c>=n||bytes[c]=='0')return 0;
    for(i=c;i<n&&bytes[i]!='\t';++i) {
        if(i-c>=4U||bytes[i]<'0'||bytes[i]>'9')return 0;
        id=id*10U+(unsigned)(bytes[i]-'0');
    }
    if(!id||i>=n||n-i!=66U)return 0;
    for(c=0;c<64U;++c) {
        unsigned char ch=(unsigned char)bytes[i+1U+c];
        if(!((ch>='0'&&ch<='9')||(ch>='a'&&ch<='f')))return 0;
        m.item_digest[c]=(char)ch;
    }
    m.item_id=id;
    hdgp_sha256((const unsigned char*)bytes,n,hash);
    hdgp_hex(hash,32U,m.digest);
    *out=m;return 1;
}

/* Contract matches native store semantics: -2 means the rename HAS occurred
 * but the directory sync failed. The live amount must follow a known rename,
 * even if the post-commit receipt read fails; fence further claims in that
 * case and never announce unverified success. */
enum hdgp_read { HDGP_READ_BAD=-1, HDGP_READ_MISSING=0, HDGP_READ_PRESENT=1 };
enum hdgp_save { HDGP_SAVE_FAILED=-1, HDGP_SAVE_RENAMED_UNCERTAIN=-2, HDGP_SAVE_OK=0, HDGP_SAVE_ALREADY=1 };
enum hdgp_result { HDGP_DENIED, HDGP_ALREADY, HDGP_DELIVERED, HDGP_FENCE };
struct hdgp_io {
    void *context;
    int (*read)(void *);
    int (*commit)(void *,long);
    void (*apply)(void *,long);
};
static enum hdgp_result hdgp_claim(const struct hdgp_manifest *m,long current,const struct hdgp_io *io) {
    int r;
    long updated;
    if(!m||!io||!io->read||!io->commit||!io->apply||
       m->gold<1L||m->gold>HDGP_MAX_GOLD||current<0||current>LONG_MAX-m->gold)
        return HDGP_DENIED;
    r=io->read(io->context);
    if(r==HDGP_READ_PRESENT)return HDGP_ALREADY;
    if(r!=HDGP_READ_MISSING)return HDGP_DENIED;
    updated=current+m->gold;
    r=io->commit(io->context,updated);
    if(r==HDGP_SAVE_ALREADY)
        return io->read(io->context)==HDGP_READ_PRESENT?HDGP_ALREADY:HDGP_FENCE;
    if(r!=HDGP_SAVE_OK&&r!=HDGP_SAVE_RENAMED_UNCERTAIN)return HDGP_DENIED;
    io->apply(io->context,updated);
    if(io->read(io->context)!=HDGP_READ_PRESENT||r==HDGP_SAVE_RENAMED_UNCERTAIN)return HDGP_FENCE;
    return HDGP_DELIVERED;
}
#endif
