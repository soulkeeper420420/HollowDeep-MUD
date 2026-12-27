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
    return o && (!F_ISSET(o,OINVIS) || F_ISSET(p,PDINVI));
}

static void hd_compare_summary(creature *p, const object *o)
{
    int lo,hi;
    print(p->fd,"  Protection: %d | Modifier: %+d | Weight: %d lb\n",
          (int)o->armor,(int)o->adjustment,(int)o->weight);
    if (hd_compare_condition(o))
        print(p->fd,"  Condition: %d/%d%s\n",(int)o->shotscur,(int)o->shotsmax,
              o->shotscur <= 0 ? " (broken)" : "");
    else if (o->type == WAND || o->type == LIGHTSOURCE || o->type == KEY)
        print(p->fd,"  Uses: %d/%d\n",(int)o->shotscur,(int)o->shotsmax);
    if (hd_compare_weapon(o)) {
        print(p->fd,"  Damage dice: %dd%d%+d\n",(int)o->ndice,(int)o->sdice,(int)o->pdice);
        if (hd_compare_roll(o,&lo,&hi))
            print(p->fd,"  Base dice roll: %d to %d (before combat modifiers)\n",lo,hi);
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
    if (hd_compare_roll(old,&old_lo,&old_hi) && hd_compare_roll(item,&new_lo,&new_hi))
        print(p->fd,"  Base roll change: minimum %+d | maximum %+d\n",new_lo-old_lo,new_hi-old_hi);
    /* Show raw dice, not estimated DPS/THAC0; stats, proficiency, stance,
     * curses, set bonuses and combat circumstances are not simulated. */
    if (F_ISSET(old,OCURSE)) print(p->fd,"  Equipped item is cursed; removal may be blocked.\n");
}

int hd_compare(creature *p, cmd *command)
{
    char verb[25], keyword[25], selection_text[25], extra, *end;
    char name[sizeof(((object *)0)->name)+1], current_name[sizeof name];
    long selection=1;
    int count, slot, first, last, vacant=0, already=0;
    object *item, *current;
    if (!p || !command || p->type != PLAYER || p->fd < 0 || p->fd >= PMAX ||
        !p->parent_rom || F_ISSET(p,PALIAS)) return 0;
    if (strnlen(command->fullstr,sizeof command->fullstr) == sizeof command->fullstr) goto usage;
    count=sscanf(command->fullstr,"%24s %24s %24s %c",verb,keyword,selection_text,&extra);
    if (count != 2 && count != 3) goto usage;
    if (!*keyword || strlen(keyword) >= sizeof(((object *)0)->key[0])) goto usage;
    if (count==3) {
        if (strspn(selection_text,"0123456789") != strlen(selection_text)) goto usage;
        errno=0;
        selection=strtol(selection_text,&end,10);
        if (errno || *end || selection < 1 || selection > 10000) goto usage;
    }
    for (end=keyword; *end; ++end) *end=(char)tolower((unsigned char)*end);
    if (F_ISSET(p,PBLIND)) { print(p->fd,"You're blind!\n"); return 0; }
    item=owned_item(p,keyword,selection);
    if (!item) {
        print(p->fd,"You aren't carrying or wearing a visible item by that name.\n"); return 0;
    }
    if ((unsigned char)item->type > MISC || !showid_name(name,item) ||
        !hd_compare_range((unsigned char)item->wearflag,&first,&last)) {
        print(p->fd,"That item has no supported equipment slot to compare. Use id privately.\n"); return 0;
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
    print(p->fd,"Use compare <item keyword> [number] (your own equipment only).\n");
    return 0;
}
