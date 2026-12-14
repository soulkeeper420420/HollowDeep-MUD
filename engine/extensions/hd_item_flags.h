#ifndef HD_ITEM_FLAGS_H
#define HD_ITEM_FLAGS_H
#include <string.h>
#include <strings.h>
/* Native saves, inventory and vaults copy object by value. The last 32
 * bytes of use_output are reserved only after explicit opt-in and only
 * when unused. Never shorten the visible message or change the disk ABI.
 * HDO1, mask LE16, set byte, owner[20], 4 reserved, check byte. */
enum {
    HI_BOUND=1, HI_BIND=2, HI_DROP=4, HI_SELL=8, HI_TRADE=16,
    HI_QUEST=32, HI_SET=64, HI_SALVAGE=128, HI_UNIQUE=256, HI_KEEP=512
};
#define HI_LOCK (HI_BOUND|HI_QUEST)
#define HI_TRANSFER (HI_LOCK|HI_TRADE)
#define HI_FLOOR (HI_TRANSFER|HI_DROP)
#define HI_CONTAINER (HI_FLOOR|HI_SELL)
#define HI_DEATH (HI_FLOOR|HI_KEEP)
#define HI_INVALID 65535u
static inline const unsigned char *hi_record(const object *o)
{
    return (const unsigned char *)o->use_output + 48;
}
static inline unsigned char hi_check(const unsigned char *r)
{
    unsigned char v=173;
    int i;
    for (i=0;i<31;i++) v=(unsigned char)(v*31u+r[i]);
    return v;
}
static inline unsigned hi_mask(const object *o)
{
    const unsigned char *r;
    unsigned m;
    if (!o) return 0;
    r=hi_record(o);
    if (memcmp(r,"HDO1",4) || !memchr(o->use_output,0,48)) return 0;
    m=r[4]+256u*r[5];
    /* A checksum alone does not make an impossible record valid. */
    if (hi_check(r)!=r[31] || !m || m>1023 || !memchr(r+7,0,20) ||
        r[6]>99 || r[27] || r[28] || r[29] || r[30] ||
        (m&(HI_BOUND|HI_BIND))==(HI_BOUND|HI_BIND) ||
        !!(m&HI_BOUND)!=!!r[7] || !!(m&HI_SET)!=!!r[6]) return HI_INVALID;
    return m;
}
static inline int hi_write(object *o,unsigned m,unsigned set,const char *owner)
{
    unsigned char buf[32]={0};
    size_t len=strnlen(owner,20);
    if (len>=20 || set>99 || m>1023 || hi_mask(o)==HI_INVALID ||
        (m&(HI_BOUND|HI_BIND))==(HI_BOUND|HI_BIND) ||
        !memchr(o->use_output,0,48) || (!hi_mask(o) && memcmp(hi_record(o),buf,32)) ||
        !!(m&HI_SET)!=!!set || !!(m&HI_BOUND)!=!!len) return 0;
    if (m) {
        memcpy(buf,"HDO1",4);
        buf[4]=m&255; buf[5]=m>>8; buf[6]=set;
        memcpy(buf+7,owner,len);
        buf[31]=hi_check(buf);
    }
    memcpy(o->use_output+48,buf,32);
    return 1;
}
static inline int hi_can_equip(const creature *p,const object *o,int automatic)
{
    unsigned m=hi_mask(o);
    int i;
    if (m==HI_INVALID || (automatic && (m&HI_BIND)) ||
        ((m&HI_BOUND) && strncasecmp(p->name,(const char *)hi_record(o)+7,20))) return 0;
    for (i=0;i<MAXWEAR;i++) {
        const object *w=p->ready[i];
        if (w && ((m|hi_mask(w))&HI_UNIQUE) && !strncasecmp(w->name,o->name,sizeof o->name)) return 0;
    }
    return 1;
}
static inline int hi_equip(creature *p,object *o)
{
    unsigned m=hi_mask(o);
    if (!hi_can_equip(p,o,0)) return 0;
    return !(m&HI_BIND) || (p->type==PLAYER && !F_ISSET(p,PALIAS) &&
        hi_write(o,(m&~HI_BIND)|HI_BOUND,hi_record(o)[6],p->name));
}
/* Distinct armor pieces. Two give two points, four give five total.
 * Only the strongest set contributes. Never mutate the base armor. */
static inline int hi_pieces(const creature *p,unsigned set)
{
    int i,j,count=0;
    for (i=0;i<MAXWEAR;i++) {
        const object *a=p->ready[i];
        if (!(hi_mask(a)&HI_SET) || hi_mask(a)==HI_INVALID || hi_record(a)[6]!=set) continue;
        for (j=0;j<i;j++) {
            const object *b=p->ready[j];
            if ((hi_mask(b)&HI_SET) && hi_mask(b)!=HI_INVALID && hi_record(b)[6]==set &&
                !strncasecmp(a->name,b->name,sizeof a->name)) break;
        }
        if (j==i) count++;
    }
    return count;
}
static inline int hi_armor(const creature *p)
{
    int i,best=0;
    for (i=0;i<MAXWEAR;i++) {
        object *o=p->ready[i];
        if ((hi_mask(o)&HI_SET) && hi_mask(o)!=HI_INVALID) {
            int n=hi_pieces(p,hi_record(o)[6]);
            if (n>=4) return 5;
            if (n>=2) best=2;
        }
    }
    return best;
}
#endif
