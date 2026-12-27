#include "hunt_catalog.h"
#include "treasure_gold_policy.h"
#include <string.h>
static int hdc_num(const char *s,unsigned max,unsigned *v) {
    unsigned x=0,d;size_t i;if(!s||!*s||(s[0]=='0'&&s[1]))return 0;
    for(i=0;s[i];++i){if(s[i]<'0'||s[i]>'9')return 0;d=(unsigned)(s[i]-'0');if(d>max||x>(max-d)/10U)return 0;x=x*10U+d;}
    *v=x;return 1;
}
static int hdc_text(const char *s,size_t cap) {
    size_t i,n=strlen(s);if(!n||n>=cap||s[0]==' '||s[n-1]==' ')return 0;
    for(i=0;i<n;++i)if((unsigned char)s[i]<32U||(unsigned char)s[i]>126U||s[i]=='%')return 0;
    return 1;
}
static int hdc_digest(const char *s) {
    size_t i;if(strlen(s)!=64U)return 0;
    for(i=0;i<64U;++i)if(!((s[i]>='0'&&s[i]<='9')||(s[i]>='a'&&s[i]<='f')))return 0;
    return 1;
}
const struct hd_hunt_site *hd_hunt_site(const struct hd_hunt_catalog *c,unsigned room) {
    unsigned i;if(!c)return NULL;
    for(i=0;i<c->count;++i)if(c->sites[i].room==room)return &c->sites[i];
    return NULL;
}
const struct hd_hunt_reward *hd_hunt_reward(const struct hd_hunt_catalog *c,unsigned code) {
    unsigned i;if(!c)return NULL;
    for(i=0;i<c->rewards;++i)if(c->loot[i].code==code)return &c->loot[i];
    return NULL;
}
/* One strict, fully validated server-owned catalog. Every tier must have
 * a level-appropriate site and exactly one material/equipment/unique row. */
int hd_hunt_catalog_parse(const char *bytes,size_t n,struct hd_hunt_catalog *out) {
    struct hd_hunt_catalog c;char line[512],*f[7],hex[65];unsigned char hash[32];
    size_t at=9U,end,j;unsigned k,t,kind,id,level,room,seen[5]={0};
    if(!bytes||!out||n<=9U||n>HD_HUNT_CATALOG_MAX||memcmp(bytes,"HDHUNTS1\n",9U)||bytes[n-1]!='\n')return -1;
    memset(&c,0,sizeof c);
    while(at<n) {
        end=at;while(end<n&&bytes[end]!='\n'){if(!bytes[end]||bytes[end]=='\r'||end-at>=sizeof line-1U)return -1;++end;}
        if(end==n||end==at)return -1;
        memcpy(line,bytes+at,end-at);line[end-at]=0;at=end+1U;
        k=1;f[0]=line;
        /* Split without strtok: no empty or extra fields accepted. */
        {size_t length=strlen(line);for(j=0;j<length;++j)if(line[j]=='\t'){
            if(k==7U)return -1;
            line[j]=0;f[k++]=line+j+1U;
        }}
        if(!strcmp(f[0],"S")) {
            struct hd_hunt_site *s;
            if(k!=7U||c.count>=HD_HUNT_SITE_MAX||!hdc_num(f[1],32767U,&room)||!room||
               !hdc_num(f[2],4U,&t)||!hdc_num(f[3],25U,&level)||!level||
               level<t*3U+1U||level>(t==4U?25U:t*3U+3U)||hd_hunt_site(&c,room)||
               !hdc_text(f[4],80)||!hdc_text(f[5],80)||!hdc_text(f[6],160))return -1;
            s=&c.sites[c.count++];s->room=room;s->tier=t;s->level=level;if(level==t*3U+1U)seen[t]=1;
            strcpy(s->guardian,f[4]);strcpy(s->place,f[5]);strcpy(s->clue,f[6]);
        } else if(!strcmp(f[0],"R")) {
            struct hd_hunt_reward *r;unsigned code;
            if(k!=6U||c.rewards>=HD_HUNT_REWARD_MAX||!hdc_num(f[1],4U,&t)||
               !hdc_num(f[2],3U,&kind)||!kind||!hdc_num(f[3],9999U,&id)||!id||
               !hdc_digest(f[4])||(kind!=2U?!hdc_text(f[5],64):strcmp(f[5],"-")))return -1;
            code=t*3U+kind;if(hd_hunt_reward(&c,code))return -1;
            r=&c.loot[c.rewards++];r->code=code;r->tier=t;r->kind=kind;r->template_id=id;
            strcpy(r->digest,f[4]);if(kind!=2U)strcpy(r->variant_name,f[5]);
        } else return -1;
    }
    if(c.rewards!=HD_HUNT_REWARD_MAX)return -1;
    for(t=0;t<5U;++t)if(!seen[t])return -1;
    hdgp_sha256((const unsigned char *)bytes,n,hash);hdgp_hex(hash,32U,hex);
    memcpy(c.fingerprint,hex,28);*out=c;return 0;
}
