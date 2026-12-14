/* Only naturally rolled trail wanderers are promoted. No template or room edits. */
#include <string.h>
struct oc_hunter {
    int level;
    const char *base, *keyword, *name, *alias, *description, *move;
};
static const struct oc_hunter oc_hunters[] = {
    {3,"Shoreline crawler","crawler","Shalehide","shalehide",
     "A crawler with overlapping slate plates braces against the surf.",
     "Shalehide locks its plates together. Its armor hardens!"},
    {6,"Reef serpent","serpent","Foamcoil","foamcoil",
     "A pale serpent weaves through a ribbon of luminous sea foam.",
     "Foamcoil drinks from the tide and recovers some health!"},
    {9,"Stormfang wolf","wolf","Galehowl","galehowl",
     "A silver wolf with sparks in its fur watches the ridge.",
     "Galehowl calls down a squall. Its strikes grow stronger!"}
};

static int oc_hunter_id(const creature *m, const room *r, int promoted)
{
    int i;
    const struct oc_hunter *h;
    if (!r || r->rom_num < 8922 || r->rom_num > 8928 || !m ||
        m->type != MONSTER || m->level != r->rom_num-8919 || m->level%3 ||
        F_ISSET(m,MPERMT) || F_ISSET(m,MDMFOL) || F_ISSET(m,MCHARM) || F_ISSET(m,MTRADE))
        return -1;
    i=m->level/3-1;
    h=&oc_hunters[i];
    if (strcmp(m->key[0],h->keyword) || strcmp(m->name,promoted ? h->name : h->base) ||
        (promoted && strcmp(m->key[1],h->alias))) return -1;
    return i;
}

#ifdef OC_HUNT_SPAWN
static void oc_promote(creature *m, room *r)
{
    int i=oc_hunter_id(m,r,0);
    const ctag *tag;
    const struct oc_hunter *h;
    if (i<0 || mrand(1,100)>5) return;
    h=&oc_hunters[i];
    for (tag=r->first_mon; tag; tag=tag->next_tag)
        if (tag->crt && !strcmp(tag->crt->name,h->name)) return;
    strcpy(m->name,h->name);
    strcpy(m->key[1],h->alias);
    strcpy(m->description,h->description);
    F_SET(m,MNOPRE);
    m->daily[9].cur=1; /* One charge on this temporary monster only. */
}

static void oc_special(creature *m)
{
    int i;
    if (!m->first_enm || m->hpcur<=0 || 2*m->hpcur>m->hpmax || !m->daily[9].cur) return;
    i=oc_hunter_id(m,m->parent_rom,1);
    if (i<0) return;
    m->daily[9].cur=0;
    if (i==0) m->armor-=3;
    else if (i==1) m->hpcur+=m->hpmax/8;
    else m->pdice++;
    broadcast_rom(-1,m->parent_rom->rom_num,"%s",oc_hunters[i].move);
}
#endif
