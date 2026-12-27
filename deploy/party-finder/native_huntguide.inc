/* Public offline route reference. Only inspect the requesting player's
 * current loaded room and its visible documented entrance; never load
 * another room, query spawn records, or move the character. */
struct hd_guide_area {
    const char *key, *label;
    int entry;
    const char *entry_name, *exit_name, *walk;
    int first, low, high;
};
struct hd_guide_room {
    int number, level, area;
    const char *name, *mob;
};
#include "native_huntguide_data.inc"
#define GUIDE_AREA_COUNT (sizeof GUIDE_AREAS / sizeof GUIDE_AREAS[0])
#define GUIDE_ROOM_COUNT (sizeof GUIDE_ROOMS / sizeof GUIDE_ROOMS[0])

static int hd_guide_here(const creature *p,int number,const char *name)
{
    return !F_ISSET(p,PBLIND) && p->parent_rom && p->rom_num == number && p->parent_rom->rom_num == number &&
        strnlen(p->parent_rom->name,sizeof p->parent_rom->name) < sizeof p->parent_rom->name &&
        !strcmp(p->parent_rom->name,name);
}

static int hd_guide_entry_visible(const creature *p,const struct hd_guide_area *a)
{
    const xtag *x;
    int scanned=0, matches=0, exact=0;
    if (!hd_guide_here(p,a->entry,a->entry_name) || F_ISSET(p,PBLIND)) return 0;
    for (x=p->parent_rom->first_ext;x && scanned++<128;x=x->next_tag) {
        if (!x->ext || strnlen(x->ext->name,sizeof x->ext->name)==sizeof x->ext->name ||
            strcmp(x->ext->name,a->exit_name)) continue;
        if (F_ISSET(x->ext,XSECRT) || F_ISSET(x->ext,XINVIS) || F_ISSET(x->ext,XNOSEE)) continue;
        matches++;
        if (x->ext->room==a->first) exact++;
    }
    return !x && matches==1 && exact==1;
}

static void hd_guide_print_area(const creature *p,const struct hd_guide_area *a,int detailed)
{
    size_t i;
    print(p->fd,"  %s | recommended L%d-%d\n",a->label,a->low,a->high);
    print(p->fd,"    From Memorial Fountain: %s; go %s.\n",a->walk,a->exit_name);
    if (hd_guide_here(p,a->entry,a->entry_name)) {
        if (hd_guide_entry_visible(p,a))
            print(p->fd,"    Documented entrance visible here: go %s.\n",a->exit_name);
        else print(p->fd,"    Documented entrance not verified here; use look.\n");
    }
    if (!detailed) return;
    print(p->fd,"    City entrance: %s (#%d).\n",a->entry_name,a->entry);
    if (p->level<a->low) print(p->fd,"    Above your current level; start with easier encounters.\n");
    else if (p->level>a->high) print(p->fd,"    Below your current level; use journal and bounties for other goals.\n");
    if (!strcmp(a->key,"trail")) print(p->fd,"    East: harder | West: easier | out: fountain.\n");
    else print(p->fd,"    go deeper | go back | out: city entrance.\n");
    for (i=0;i<GUIDE_ROOM_COUNT;i++) {
        const struct hd_guide_room *r=&GUIDE_ROOMS[i];
        if (r->area >= (int)GUIDE_AREA_COUNT || &GUIDE_AREAS[r->area] != a) continue;
        print(p->fd,"    L%d %s - %s%s (#%d)\n",r->level,r->name,r->mob,
              p->level==r->level ? " [your level]" : "",r->number);
    }
}

static void hd_guide_streets(const creature *p,int all)
{
    size_t i;
    int count=0;
    print(p->fd,all ? "CITY STREET ENCOUNTERS (reference)\n" : "CITY STREETS AT YOUR LEVEL (reference)\n");
    for (i=0;i<GUIDE_ROOM_COUNT;i++) {
        const struct hd_guide_room *r=&GUIDE_ROOMS[i];
        if (r->area!=(int)GUIDE_AREA_COUNT || (!all && r->level!=p->level)) continue;
        print(p->fd,"  L%d %s - %s (#%d)\n",r->level,r->name,r->mob,r->number);
        if (hd_guide_here(p,r->number,r->name)) print(p->fd,"    You are at this documented street.\n");
        count++;
    }
    if (!count) print(p->fd,"  No listed street encounter at your level.\n");
}

static void hd_guide_current(const creature *p)
{
    size_t i;
    for (i=0;i<GUIDE_AREA_COUNT;i++)
        if (hd_guide_here(p,GUIDE_AREAS[i].entry,GUIDE_AREAS[i].entry_name)) {
            hd_guide_print_area(p,&GUIDE_AREAS[i],0); return;
        }
    for (i=0;i<GUIDE_ROOM_COUNT;i++) {
        const struct hd_guide_room *r=&GUIDE_ROOMS[i];
        if (!hd_guide_here(p,r->number,r->name)) continue;
        print(p->fd,"  Documented location: %s | recommended L%d (#%d)\n",r->name,r->level,r->number);
        print(p->fd,"  Reference encounter: %s (not a live spawn report).\n",r->mob);
        if (r->area<(int)GUIDE_AREA_COUNT)
            print(p->fd,"  Area guide: huntguide %s\n",GUIDE_AREAS[r->area].key);
        return;
    }
    print(p->fd,"Your current room is not a verified guide location. Use look.\n");
}

int hd_huntguide(creature *p,cmd *command)
{
    char token[5][32];
    int count,found=0;
    size_t i;
    const char *topic;
    if (!p || !command || p->type!=PLAYER || p->fd<0 || p->fd>=PMAX ||
        p->level<1 || F_ISSET(p,PALIAS)) return 0;
    count=words(command,token);
    if (count<1 || count>2) goto usage;
    topic=count==2 ? token[1] : "recommended";
    if (strcmp(topic,"all") && strcmp(topic,"recommended") && strcmp(topic,"streets") && strcmp(topic,"here")) {
        for(i=0;i<GUIDE_AREA_COUNT;i++) if(!strcmp(topic,GUIDE_AREAS[i].key)) break;
        if(i==GUIDE_AREA_COUNT) goto usage;
        print(p->fd,"OCEANCREST HUNTING GUIDE | Your level %d\n",p->level);
        hd_guide_print_area(p,&GUIDE_AREAS[i],1);
    } else {
        print(p->fd,"OCEANCREST HUNTING GUIDE | Your level %d\n",p->level);
        if(!strcmp(topic,"here")) hd_guide_current(p);
        else if(!strcmp(topic,"streets")) hd_guide_streets(p,1);
        else {
            for(i=0;i<GUIDE_AREA_COUNT;i++) {
                const struct hd_guide_area *a=&GUIDE_AREAS[i];
                if (!strcmp(topic,"all") || (p->level>=a->low && p->level<=a->high)) {
                    hd_guide_print_area(p,a,0); found++;
                }
            }
            if (!found) print(p->fd,"No listed Oceancrest district matches your level (guide covers 1-15).\n");
            if (!strcmp(topic,"recommended")) hd_guide_streets(p,0);
        }
    }
    print(p->fd,"Recommendations, not access rules or live spawn reports. Check look and health.\n");
    print(p->fd,"Other goals: journal available | bounty | hclass trainer | hparty finder\n");
    print(p->fd,"huntguide all | here | streets | trail | dunes | piers | marsh | ruins\n");
    return 0;
usage:
    print(p->fd,"Use huntguide [all|here|streets|trail|dunes|piers|marsh|ruins].\n");
    return 0;
}
