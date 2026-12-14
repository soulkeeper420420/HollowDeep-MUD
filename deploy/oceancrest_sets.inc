/* Match saved loot keys independently of affixes and display names. */
#include <string.h>
struct oc_piece { const char *key, *grade; int slot; };
struct oc_group { const char *name; struct oc_piece pieces[3]; };
static const struct oc_group oc_groups[] = {
    {"Wharfguard", {{"cap","trail",HEAD},{"mitts","trail",HANDS},{"shellguard","signature",BODY}}},
    {"Reefwalker", {{"boots","trail",FEET},{"sleeves","trail",ARMS},{"charm","signature",NECK}}},
    {"Stormwatch", {{"hood","trail",HEAD},{"mantle","rare",BODY},{"pendant","rare",NECK}}},
    {"Tidewarden", {{"mail","trail",BODY},{"band","rare",FINGER},{"crown","signature",HEAD}}}
};
#define OC_GROUPS (sizeof oc_groups / sizeof oc_groups[0])

static int oc_matches(const object *o, const struct oc_piece *part)
{
    return o && o->type == ARMOR && o->wearflag == part->slot &&
        !strncmp(o->key[2],"oceancrest",sizeof o->key[2]) &&
        !strncmp(o->key[1],part->grade,sizeof o->key[1]) &&
        !strncmp(o->key[0],part->key,sizeof o->key[0]) &&
        hi_mask(o) != HI_INVALID && !(hi_mask(o) & HI_SET);
}

static int oc_worn(const creature *p, const struct oc_group *group)
{
    int i,j,n=0;
    for (i=0;i<3;i++) {
        const struct oc_piece *part = &group->pieces[i];
        int last = part->slot == FINGER ? FINGER8 : part->slot == NECK ? NECK2 : part->slot;
        for (j=part->slot-1;j<last;j++) {
            const object *o = p->ready[j];
            if (o && o->shotscur > 0 && oc_matches(o,part)) {
                n++;
                break;
            }
        }
    }
    return n;
}

static int oc_best(const creature *p)
{
    unsigned i;
    int best=hi_armor(p);
    for (i=0;i<OC_GROUPS;i++) {
        int bonus=oc_worn(p,&oc_groups[i])-1;
        if (bonus>best) best=bonus;
    }
    return best;
}

#ifdef OC_SET_ID
static void oc_set_detail(creature *p, const object *item)
{
    unsigned i,j;
    for (i=0;i<OC_GROUPS;i++) {
        const struct oc_group *g=&oc_groups[i];
        for (j=0;j<3;j++) if (oc_matches(item,&g->pieces[j])) {
            print(p->fd,"Set: %s (%d/3 worn)   %s, %s, %s\n",g->name,oc_worn(p,g),
                  g->pieces[0].key,g->pieces[1].key,g->pieces[2].key);
            print(p->fd,"2 pieces: +1 AC   3 pieces: +2 AC   Best set bonus: +%d AC\n",oc_best(p));
            return;
        }
    }
}
#endif
