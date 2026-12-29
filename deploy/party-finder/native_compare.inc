/* Own gear only, actual currently-readied slots. No equip/remove simulation:
 * native code may bind/consume/drop objects or persist character state. */
static int hd_compare_range(unsigned slot, int *first, int *last)
{
    switch (slot) {
    case NECK: *first=NECK1; *last=NECK2; return 1;
    case FINGER: *first=FINGER1; *last=FINGER8; return 1;
    case BODY: case ARMS: case LEGS: case HANDS: case HEAD: case FEET:
    case HELD: case SHIELD: case FACE: case WIELD:
        *first=*last=(int)slot; return 1;
    default: return 0;
    }
}

static int hd_compare_weapon(const object *o)
{
    return (unsigned char)o->type <= MISSILE;
}

/* Native dice(n,s,p) adds n rolls from 1..s to p. Bounded shorts
 * fit the native 32-bit int range, including endpoint differences. */
static int hd_compare_roll(const object *o,int *lo,int *hi)
{
    if (!hd_compare_weapon(o) || o->ndice < 0 || (o->ndice && o->sdice < 1)) return 0;
    *lo=(int)o->ndice+(int)o->pdice;
    *hi=(int)o->ndice*(int)o->sdice+(int)o->pdice;
    return 1;
}

static int hd_compare_condition(const object *o)
{
    return hd_compare_weapon(o) || o->type == ARMOR;
}

static int hd_compare_visible(const creature *p, const object *o)
{
    return o && !F_ISSET(o,OHIDDN) && !F_ISSET(o,OSCENE) &&
        (!F_ISSET(o,OINVIS) || F_ISSET(p,PDINVI));
}

/* Match only directly owned visible items, preserving the id ordering.
 * Bounded traversal never follows containers, rooms or other characters. */
static object *hd_compare_owned(creature *p,const char *keyword,long selection)
{
    otag *entry;int slot;unsigned count=0;
    for(entry=p->first_obj;entry;entry=entry->next_tag)if(++count>4096 || !entry->obj)return NULL;
    for(entry=p->first_obj;entry;entry=entry->next_tag)
        if(hd_compare_visible(p,entry->obj) && EQUAL(entry->obj,keyword) && --selection==0)return entry->obj;
    for(slot=0;slot<MAXWEAR;slot++)
        if(hd_compare_visible(p,p->ready[slot]) && EQUAL(p->ready[slot],keyword) && --selection==0)return p->ready[slot];
    return NULL;
}

static int hd_compare_pct(const object *o)
{
    if(!hd_compare_condition(o)||o->shotsmax<=0||o->shotscur<0||o->shotscur>o->shotsmax)return -1;
    return (int)o->shotscur*100/o->shotsmax;
}
static int hd_compare_value(const object *o)
{
    return o->value>=0 && o->value<=2147483647L;
}
/* Exact arithmetic in half-points. Native dice may contain a signed bonus. */
static void hd_compare_half(creature *p,const char *label,int twice,int change)
{
    int magnitude=twice<0?-twice:twice;
    print(p->fd,"  %s: %s%d.%d\n",label,twice<0?"-":change?"+":"",magnitude/2,(magnitude%2)*5);
}

static void hd_compare_summary(creature *p, const object *o)
{
    int lo,hi;
    print(p->fd,"  Protection: %d | Modifier: %+d | Weight: %d lb\n",
          (int)o->armor,(int)o->adjustment,(int)o->weight);
    if (hd_compare_value(o))print(p->fd,"  Base value: %ld gold\n",o->value);
    else print(p->fd,"  Base value unavailable.\n");
    if (hd_compare_condition(o))
        print(p->fd,"  Condition: %d/%d%s\n",(int)o->shotscur,(int)o->shotsmax,
              o->shotscur <= 0 ? " (broken)" : "");
    else if (o->type == WAND || o->type == LIGHTSOURCE || o->type == KEY)
        print(p->fd,"  Uses: %d/%d\n",(int)o->shotscur,(int)o->shotsmax);
    if (hd_compare_condition(o)&&hd_compare_pct(o)>=0)
        print(p->fd,"  Condition percentage: %d%%\n",hd_compare_pct(o));
    if (hd_compare_weapon(o)) {
        print(p->fd,"  Damage dice: %dd%d%+d\n",(int)o->ndice,(int)o->sdice,(int)o->pdice);
        if (hd_compare_roll(o,&lo,&hi)) {
            print(p->fd,"  Base dice roll: %d to %d (before combat modifiers)\n",lo,hi);
            hd_compare_half(p,"Base roll average",lo+hi,0);
        }
        else print(p->fd,"  Base dice roll unavailable.\n");
    }
}

static void hd_compare_delta(creature *p, const object *old, const object *item)
{
    int old_lo,old_hi,new_lo,new_hi;
    print(p->fd,"  Change: protection %+d | modifier %+d | weight %+d lb\n",
          (int)item->armor-(int)old->armor,(int)item->adjustment-(int)old->adjustment,
          (int)item->weight-(int)old->weight);
    if (hd_compare_condition(old) && hd_compare_condition(item))
        print(p->fd,"  Condition change: current %+d | maximum %+d\n",
              (int)item->shotscur-(int)old->shotscur,(int)item->shotsmax-(int)old->shotsmax);
    if(hd_compare_pct(old)>=0 && hd_compare_pct(item)>=0)
        print(p->fd,"  Condition percentage change: %+d points\n",hd_compare_pct(item)-hd_compare_pct(old));
    if(hd_compare_value(old)&&hd_compare_value(item))
        print(p->fd,"  Base value change: %+ld gold\n",item->value-old->value);
    if (hd_compare_roll(old,&old_lo,&old_hi) && hd_compare_roll(item,&new_lo,&new_hi)) {
        print(p->fd,"  Base roll change: minimum %+d | maximum %+d\n",new_lo-old_lo,new_hi-old_hi);
        hd_compare_half(p,"Base roll average change",(new_lo+new_hi)-(old_lo+old_hi),1);
    }
    /* Show raw dice, not estimated DPS/THAC0; stats, proficiency, stance,
     * curses, set bonuses and combat circumstances are not simulated. */
    if (F_ISSET(old,OCURSE)) {
        int i;for(i=0;i<MAXWEAR;i++)if(p->ready[i]==old)break;
        print(p->fd,i<MAXWEAR?"  Equipped item is cursed; removal may be blocked.\n":"  Reference item is cursed; use id privately.\n");
    }
}

/* A literal separator extends the legacy syntax without reinterpreting
 * invalid old selectors. Each keyword and numeric selection is bounded. */
static int hd_compare_selector(const char *text,long *selection)
{
    char *end;long n;
    if(!*text||strlen(text)>5||strspn(text,"0123456789")!=strlen(text))return 0;
    errno=0;n=strtol(text,&end,10);
    if(errno||*end||n<1||n>10000)return 0;
    *selection=n;return 1;
}
static int hd_compare_keyword(char *keyword)
{
    char *p;
    if(!*keyword||strlen(keyword)>=sizeof(((object *)0)->key[0]))return 0;
    for(p=keyword;*p;p++) {
        if((unsigned char)*p<33||(unsigned char)*p>126)return 0;
        *p=(char)tolower((unsigned char)*p);
    }
    return 1;
}
int hd_compare(creature *p, cmd *command)
{
    char line[sizeof(command->fullstr)],*words[6],*cursor,*save=NULL;
    char name[sizeof(((object *)0)->name)+1], current_name[sizeof name];
    long selection=1,reference_selection=1;
    int count=0,at=2,slot,first,last,ref_first,ref_last,vacant=0,already=0;
    char *keyword,*reference=NULL;
    object *item,*current;
    if (!p || !command || p->type != PLAYER || p->fd < 0 || p->fd >= PMAX ||
        !p->parent_rom || F_ISSET(p,PALIAS)) return 0;
    if(strnlen(command->fullstr,sizeof command->fullstr)==sizeof command->fullstr)goto usage;
    memcpy(line,command->fullstr,strlen(command->fullstr)+1);
    for(cursor=strtok_r(line," \t",&save);cursor;cursor=strtok_r(NULL," \t",&save)) {
        if(count==6||strlen(cursor)>24)goto usage;
        words[count++]=cursor;
    }
    if(count<2)goto usage;
    keyword=words[1];
    if(!hd_compare_keyword(keyword))goto usage;
    if(at<count && strcasecmp(words[at],"with")) {
        if(!hd_compare_selector(words[at++],&selection))goto usage;
    }
    if(at<count) {
        if(strcasecmp(words[at++],"with")||at>=count)goto usage;
        reference=words[at++];
        if(!hd_compare_keyword(reference))goto usage;
        if(at<count && !hd_compare_selector(words[at++],&reference_selection))goto usage;
        if(at!=count)goto usage;
    }
    if (F_ISSET(p,PBLIND)) { print(p->fd,"You're blind!\n"); return 0; }
    item=hd_compare_owned(p,keyword,selection);
    if (!item) {
        print(p->fd,"You aren't carrying or wearing a visible item by that name.\n"); return 0;
    }
    if ((unsigned char)item->type > MISC || !showid_name(name,item) ||
        !hd_compare_range((unsigned char)item->wearflag,&first,&last)) {
        print(p->fd,"That item has no supported equipment slot to compare. Use id privately.\n"); return 0;
    }
    if(reference) {
        current=hd_compare_owned(p,reference,reference_selection);
        if(!current) {print(p->fd,"You aren't carrying or wearing a visible reference item by that name.\n");return 0;}
        if(current==item) {print(p->fd,"Choose two different owned items to compare.\n");return 0;}
        if((unsigned char)current->type>MISC||!showid_name(current_name,current)||
            !hd_compare_range((unsigned char)current->wearflag,&ref_first,&ref_last)||
            ref_first!=first||ref_last!=last) {
            print(p->fd,"Choose two visible owned items with the same equipment slot.\n");return 0;
        }
        print(p->fd,"EQUIPMENT COMPARISON (read-only)\n");
        print(p->fd,"Candidate: %s [%s]\n",name,wear_slot(first));hd_compare_summary(p,item);
        print(p->fd,"Reference: %s [%s]\n",current_name,wear_slot(ref_first));hd_compare_summary(p,current);
        hd_compare_delta(p,current,item);
        print(p->fd,"Raw item stats only: no final AC, DPS, set bonus or eligibility prediction.\n");
        print(p->fd,"No equipment was changed. Use id for restrictions.\n");return 0;
    }
    print(p->fd,"EQUIPMENT COMPARISON (read-only)\n");
    print(p->fd,"Candidate: %s [%s]\n",name,wear_slot(first));
    hd_compare_summary(p,item);
    for (slot=first;slot<=last;slot++) {
        current=p->ready[slot-1];
        print(p->fd,"Slot %s",wear_slot(slot));
        if (first!=last) print(p->fd," %d",slot-first+1);
        if (!current) { vacant++; print(p->fd,": empty\n"); continue; }
        if (current==item) { already++; print(p->fd,": already equipped\n"); continue; }
        if (!hd_compare_visible(p,current) || !showid_name(current_name,current) ||
            (unsigned char)current->type > MISC) {
            print(p->fd,": occupied (details unavailable)\n"); continue;
        }
        print(p->fd,": %s\n",current_name);
        hd_compare_summary(p,current);
        hd_compare_delta(p,current,item);
    }
    if (vacant) print(p->fd,"%d empty matching slot(s); normal equip rules still apply.\n",vacant);
    if (already) print(p->fd,"This item is already equipped. No changes made.\n");
    print(p->fd,"Raw item stats only: no final AC, DPS, set bonus or eligibility prediction.\n");
    print(p->fd,"Use id for item restrictions; wear, wield or hold only when ready.\n");
    return 0;
usage:
    print(p->fd,"Use compare <item keyword> [number] or compare <item> [number] with <reference> [number] (own gear only).\n");
    return 0;
}
