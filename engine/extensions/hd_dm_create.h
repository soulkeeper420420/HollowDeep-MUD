/* Create or copy a basic native template into an explicitly empty record.
 * Included after hd_dm_edit.h. No native runtime pointers, flags, scripts,
 * quest hooks, loot entries or special item metadata are copied. */
#ifndef HD_DM_CREATE_H
#define HD_DM_CREATE_H

static int hd_dm_new_name(const char *input,char name[80],char key[20])
{
    size_t i,n=strlen(input),first=0;
    int word_start=1;
    if (n<3 || n>31) return 0;
    for (i=0;i<n;i++) {
        char c=input[i];
        if (c=='-') {
            if (word_start || i+1==n) return 0;
            name[i]=' '; word_start=1; continue;
        }
        if (c<'a' || c>'z') return 0;
        name[i]=c; word_start=0;
    }
    name[n]=0;
    while (first<n && input[first]!='-') first++;
    if (first<2 || first>=20) return 0;
    memcpy(key,input,first); key[first]=0;
    return 1;
}

/* Never infer vacancy from a failed normal template load: missing files,
 * partial records, unknown formats and malformed occupied records are NOT
 * vacant. Only an existing all-zero slot in a complete table is accepted. */
static int hd_dm_vacant(int monster,unsigned id)
{
    unsigned slots=monster?MFILESIZE:OFILESIZE;
    size_t width=monster?sizeof(creature):sizeof(object),i;
    unsigned char bytes[sizeof(creature)>sizeof(object)?sizeof(creature):sizeof(object)];
    struct stat st;
    char shard[32];
    int dir,fd,ok=0;
    ssize_t n;
    off_t offset;
    if (sizeof(void*)!=4 || sizeof(long)!=4 || sizeof(creature)!=1184 ||
        sizeof(object)!=352 || MFILESIZE!=100 || OFILESIZE!=100 ||
        !id || id>=(unsigned)(monster?CMAX:OMAX)) return 0;
    if (monster?Crt[id].crt!=NULL:Obj[id].obj!=NULL) return 0;
    dir=open(monster?MONPATH:OBJPATH,O_RDONLY|O_DIRECTORY|O_NOFOLLOW);
    if (dir<0) return 0;
    snprintf(shard,sizeof shard,"%c%02u",monster?'m':'o',id/slots);
    fd=openat(dir,shard,O_RDONLY|O_NOFOLLOW|O_NONBLOCK);
    close(dir);
    if (fd<0) return 0;
    offset=(off_t)(id%slots)*width;
    if (!fstat(fd,&st) && S_ISREG(st.st_mode) &&
        st.st_size>=(off_t)(offset+width) && st.st_size<=(off_t)(slots*width) &&
        !(st.st_size%(off_t)width)) {
        do { n=pread(fd,bytes,width,offset); } while (n<0 && errno==EINTR);
        if (n==(ssize_t)width) {
            ok=1;
            for (i=0;i<width;i++) if (bytes[i]) { ok=0; break; }
        }
    }
    close(fd); return ok;
}

static void hd_dm_basic_monster(creature *m)
{
    memset(m,0,sizeof *m);
    m->type=MONSTER; m->fd=-1; m->level=1;
    m->hpcur=m->hpmax=12; m->experience=5; m->gold=1;
    m->ndice=1; m->sdice=2; m->thaco=20; m->numwander=1;
    m->strength=m->dexterity=m->constitution=m->intelligence=m->piety=10;
    F_SET(m,MNRGLD);
}
static void hd_dm_basic_object(object *o,int armor)
{
    memset(o,0,sizeof *o);
    o->type=armor?ARMOR:SHARP; o->wearflag=armor?BODY:WIELD;
    o->value=1; o->weight=1; o->shotsmax=o->shotscur=20;
    if (armor) o->armor=1;
    else { o->ndice=1; o->sdice=2; }
}
static int hd_dm_copy_stats(void *dest,const void *source,
                            const struct hd_dm_field *fields,size_t count)
{
    size_t i;
    for (i=0;i<count;i++) {
        const struct hd_dm_field *f=fields+i;
        long value=hd_dm_scalar(source,f->offset,f->width);
        if (value<f->low || value>f->high) return 0;
        hd_dm_put(dest,f->offset,f->width,value);
        if (f->mirror) hd_dm_put(dest,f->mirror,f->width,value);
    }
    return 1;
}
static int hd_dm_create_template(creature *player,int count,char token[5][32])
{
    int monster=token[0][1]=='m',copy=strstr(token[0],"copy")!=NULL;
    int apply=0,base=monster&&!copy?3:4,result,armor=0;
    unsigned id,source_id=0;
    const char *input;
    char audit[32];
    union { creature m; object o; } before,after,source;
    if (player->class<DM || hd_staff_rank(hd_staff_role(player))<hd_staff_rank(HD_ROLE_ADMIN)) {
        print(player->fd,"Native DM and admin or owner role required for template creation.\n"); return 0;
    }
    if (count==base+1 && !strcmp(token[base],"apply")) apply=1;
    else if (count!=base) goto usage;
    if (copy) {
        if (!hd_dm_number(token[1],monster?CMAX-1:OMAX-1,&source_id) || !source_id ||
            !hd_dm_number(token[2],monster?CMAX-1:OMAX-1,&id) || !id || id==source_id) goto usage;
        input=token[3];
    } else {
        if (!hd_dm_number(token[1],monster?CMAX-1:OMAX-1,&id) || !id) goto usage;
        input=token[monster?2:3];
        if (!monster) {
            if (strcmp(token[2],"weapon") && strcmp(token[2],"armor")) goto usage;
            armor=!strcmp(token[2],"armor");
        }
    }
    if (!hd_dm_vacant(monster,id)) {
        print(player->fd,"Destination is not a verified empty, uncached native slot.\n"); return 0;
    }
    memset(&before,0,sizeof before); memset(&after,0,sizeof after);
    if (monster) {
        hd_dm_basic_monster(&after.m);
        if (copy) {
            if (!hd_dm_monster_template(source_id,&source.m) ||
                !hd_dm_copy_stats(&after.m,&source.m,hd_monster_fields,
                                  sizeof hd_monster_fields/sizeof *hd_monster_fields)) goto bad_source;
        }
        if (!hd_dm_new_name(input,after.m.name,after.m.key[0])) goto usage;
        if (copy && !strcasecmp(after.m.name,source.m.name)) goto rename_required;
        if (after.m.ndice<1 || after.m.sdice<1) goto bad_source;
        print(player->fd,"Monster template %u: %s | L%d | HP %d | XP %ld | Gold %ld\n",
              id,after.m.name,(int)after.m.level,after.m.hpmax,after.m.experience,after.m.gold);
    } else {
        if (copy) {
            if (!hd_dm_object_template(source_id,&source.o)) goto bad_source;
            armor=source.o.type==ARMOR;
            if (!(armor || (source.o.type==SHARP && source.o.wearflag==WIELD)) ||
                (armor && (source.o.wearflag<1 || source.o.wearflag>MAXWEAR ||
                           source.o.wearflag==WIELD))) goto bad_source;
        }
        hd_dm_basic_object(&after.o,armor);
        if (copy) {
            if (!hd_dm_copy_stats(&after.o,&source.o,hd_object_fields,
                                  sizeof hd_object_fields/sizeof *hd_object_fields) ||
                source.o.shotsmax<1 || source.o.shotsmax>30000) goto bad_source;
            after.o.wearflag=source.o.wearflag;
            after.o.shotscur=after.o.shotsmax=source.o.shotsmax;
        }
        if (!hd_dm_new_name(input,after.o.name,after.o.key[0])) goto usage;
        if (copy && !strcasecmp(after.o.name,source.o.name)) goto rename_required;
        if (after.o.ndice>0 && after.o.sdice<1) goto bad_source;
        print(player->fd,"Object template %u: %s | %s | Value %ld\n",
              id,after.o.name,armor?"armor":"weapon",after.o.value);
    }
    if (copy) print(player->fd,"Base stats only; no special flags, loot, or scripts copied.\n");
    if (!apply) {
        print(player->fd,"PREVIEW ONLY. Verify the ID is unreferenced; append apply to save.\n"); return 0;
    }
    snprintf(audit,sizeof audit,"%c%c:%u:%u",monster?'m':'o',copy?'p':'c',id,source_id);
    if (!hd_staff_authorize_action(player,HD_ROLE_ADMIN,"buildtry",player->name,audit)) return 0;
    /* Recheck vacancy before the compare-and-replace. No cache entry is created. */
    if (!hd_dm_vacant(monster,id)) {
        print(player->fd,"Destination changed; creation refused.\n"); return 0;
    }
    result=hd_dm_replace_record(monster,id,&before,&after);
    if (!result) { print(player->fd,"Template save refused; original table unchanged.\n"); return 0; }
    print(player->fd,"Template %u created and saved. No live instance created.\n",id);
    if (result==2) print(player->fd,"Warning: directory sync failed; verify durability before restart.\n");
    return 0;
bad_source:
    print(player->fd,"Source is unavailable or outside supported basic copy fields.\n"); return 0;
rename_required:
    print(player->fd,"Choose a different name for the new template.\n"); return 0;
usage:
    print(player->fd,"*mcreate <id> <hyphenated-name> [apply]\n"
                     "*ocreate <id> <weapon|armor> <hyphenated-name> [apply]\n"
                     "*mcopy|*ocopy <source-id> <new-id> <hyphenated-name> [apply]\n");
    return 0;
}
#endif
