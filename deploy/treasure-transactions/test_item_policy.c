#include "treasure_gold_policy.h"
#include <assert.h>
#include <stdio.h>
struct fixture {int before,after,mode,reads,commits,applies;long live,disk;};
static int rd(void *p){struct fixture *f=p;return f->reads++?f->after:f->before;}
static int wr(void *p,long n){struct fixture *f=p;++f->commits;if(f->mode==HDGP_SAVE_OK||f->mode==HDGP_SAVE_RENAMED_UNCERTAIN)f->disk=n;return f->mode;}
static void apply(void *p,long n){struct fixture *f=p;++f->applies;f->live=n;}
static struct hdgp_manifest parse(const char *s){struct hdgp_manifest m;assert(hdgp_parse_manifest(s,strlen(s),&m));return m;}
static void reject(const char *s){struct hdgp_manifest m;memset(&m,0x66,sizeof m);struct hdgp_manifest before=m;assert(!hdgp_parse_manifest(s,strlen(s),&m));assert(!memcmp(&before,&m,sizeof m));}
static void sha(const char *s,const char *want){unsigned char h[32];char out[65];hdgp_sha256((const unsigned char*)s,strlen(s),h);hdgp_hex(h,32,out);assert(!strcmp(out,want));}
static void case_(struct hdgp_manifest *m,int before,int after,int mode,long start,enum hdgp_result want,int commits,int applies){
    struct fixture f={before,after,mode,0,0,0,start,start};
    struct hdgp_io io={&f,rd,wr,apply};
    assert(hdgp_claim(m,start,&io)==want);
    assert(f.commits==commits&&f.applies==applies);
    assert(f.live==start+(applies?m->gold:0));
    if(applies)assert(f.disk==f.live);
}
int main(void){
    struct hdgp_manifest m,change,other;
    sha("","e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855");
    sha("abc","ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad");
    sha("abcdbcdecdefdefgefghfghighijhijkijkljklmklmnlmnomnopnopq","248d6a61d20638b8e5c026930c3e6039a33ce45964ff2167f6ecedd419db06c1");
    m=parse("HDGOLD1\nfixture-map\t25\n");
    change=parse("HDGOLD1\nfixture-map\t26\n");
    other=parse("HDGOLD1\nother-map\t25\n");
    assert(m.gold==25&&!strcmp(m.map,"fixture-map"));
    assert(!strcmp(m.claim,change.claim)&&strcmp(m.digest,change.digest)&&strcmp(m.claim,other.claim));
    printf("MANIFEST %s %s\n",m.claim,m.digest);
    reject("");reject("HDGOLD1\nxx\t25\n");reject("HDGOLD1\nfixture-map\t0\n");
    reject("HDGOLD1\nfixture-map\t025\n");reject("HDGOLD1\nfixture-map\t1001\n");
    reject("HDGOLD1\nfixture-map\t25");reject("HDGOLD1\nfixture-map\t25\n\n");
    reject("HDGOLD1\nfixture-map\t25\nother-map\t10\n");reject("HDGOLD1\nfixture-map\t+25\n");
    reject("HDGOLD1\nfixture map\t25\n");reject("HDGOLD1\nfixture-map\t-25\n");
    reject("HDGOLD1\nfixture-map\t25\r\n");
    assert(parse("HDGOLD1\nmax-map\t1000\n").gold==1000);
    case_(&m,0,1,0,50,HDGP_DELIVERED,1,1);
    case_(&m,1,1,0,50,HDGP_ALREADY,0,0);
    case_(&m,-1,1,0,50,HDGP_DENIED,0,0);
    case_(&m,0,0,-1,50,HDGP_DENIED,1,0);
    case_(&m,0,1,1,50,HDGP_ALREADY,1,0);
    case_(&m,0,-1,1,50,HDGP_FENCE,1,0);
    case_(&m,0,1,-2,50,HDGP_FENCE,1,1);
    case_(&m,0,-1,-2,50,HDGP_FENCE,1,1);
    case_(&m,0,0,0,50,HDGP_FENCE,1,1);
    case_(&m,0,1,0,LONG_MAX-24,HDGP_DENIED,0,0);
    case_(&m,0,1,0,LONG_MAX-25,HDGP_DELIVERED,1,1);
    case_(&m,0,1,0,-1,HDGP_DENIED,0,0);
    {const char *token="0123456789abcdef0123456789abcdef0123456789abcdef0123456789abcdef";
    char manifest[160];struct hdgp_manifest item,changed;
    snprintf(manifest,sizeof manifest,"HDITEM1\nfixture-map\t25\t911\t%s\n",token);
    item=parse(manifest);assert(item.item_id==911&&!strcmp(item.item_digest,token));
    assert(!strcmp(item.claim,m.claim)&&strcmp(item.digest,m.digest));
    manifest[strlen(manifest)-2U]='0';changed=parse(manifest);
    assert(!strcmp(changed.claim,item.claim)&&strcmp(changed.digest,item.digest));
    snprintf(manifest,sizeof manifest,"HDITEM1\nfixture-map\t25\t0911\t%s\n",token);reject(manifest);
    snprintf(manifest,sizeof manifest,"HDITEM1\nfixture-map\t25\t0\t%s\n",token);reject(manifest);
    snprintf(manifest,sizeof manifest,"HDITEM1\nfixture-map\t25\t10000\t%s\n",token);reject(manifest);
    snprintf(manifest,sizeof manifest,"HDITEM1\nfixture-map\t25\t911\t%s\n",token);
    manifest[strlen(manifest)-2U]='G';reject(manifest);
    reject("HDITEM1\nfixture-map\t25\t911\t123\n");}
    puts("TREASURE_ITEM_AND_GOLD_POLICY_TESTS_OK");return 0;
}
