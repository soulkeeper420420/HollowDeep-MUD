/* Descriptions and restricted native carry-slot editing. Included only by
 * hollowdeep_help.c, after the atomic template editing helpers. */
#ifndef HD_DM_DETAIL_H
#define HD_DM_DETAIL_H

static int hd_dm_zero_bytes(const void *data,size_t n)
{
    const unsigned char *p=data;
    size_t i;
    for (i=0;i<n;i++) if (p[i]) return 0;
    return 1;
}

/* Keep scripted, marked, rare/set and high-value equipment out of this
 * ordinary-gear editor. This is a conservative eligibility filter, not a
 * rarity classifier; the separate native rarity hooks are not changed. */
static int hd_dm_ordinary_gear(unsigned id,object *o)
{
    if (!hd_dm_object_template(id,o) || o->special || o->questnum ||
        o->magicpower || o->magicrealm || o->first_obj || o->parent_obj ||
        o->parent_rom || o->parent_crt || o->value<0 || o->value>100 ||
        o->weight<0 || o->weight>100 || o->adjustment<0 || o->adjustment>1 ||
        o->armor<0 || o->armor>5 || o->ndice<0 || o->ndice>2 ||
        o->sdice<0 || o->sdice>6 || o->pdice<0 || o->pdice>1 ||
        (o->ndice && !o->sdice) || o->shotsmax<1 || o->shotsmax>30000 ||
        !hd_dm_zero_bytes(o->key[1],sizeof o->key[1]) ||
        !hd_dm_zero_bytes(o->key[2],sizeof o->key[2]) ||
        !hd_dm_zero_bytes(o->flags,sizeof o->flags) ||
        !hd_dm_zero_bytes(o->use_output,sizeof o->use_output)) return 0;
    if (o->type==SHARP) return o->wearflag==WIELD && o->ndice>0 && o->sdice>0;
    return o->type==ARMOR && o->wearflag>0 && o->wearflag<=MAXWEAR &&
           o->wearflag!=WIELD && o->wearflag!=HELD;
}

static int hd_dm_basic_carry(const creature *m)
{
    creature permitted={0};
    size_t i;
    /* No shop, exchange, script, quest, flee, permanent or special
     * monster behavior may repurpose these native fields. */
    F_SET(&permitted,MNRGLD); F_SET(&permitted,MNOPRE); F_SET(&permitted,MAGGRE);
    if (m->special || m->questnum || m->first_tlk ||
        !hd_dm_zero_bytes(m->talk,sizeof m->talk) ||
        !hd_dm_zero_bytes(m->key[1],sizeof m->key[1]) ||
        !hd_dm_zero_bytes(m->key[2],sizeof m->key[2])) return 0;
    for (i=0;i<sizeof m->flags;i++)
        if ((unsigned char)m->flags[i] & ~(unsigned char)permitted.flags[i]) return 0;
    return 1;
}

/* Copy only the one edited field into the native cache, never the record
 * pointers or unrelated fields. Refuse cache drift before disk mutation. */
static int hd_dm_commit_detail(creature *player,int monster,unsigned id,
    const void *before,const void *after,size_t offset,size_t length,const char *audit)
{
    const unsigned char *a=before,*b=after;
    unsigned char *cache=monster?(unsigned char *)Crt[id].crt:(unsigned char *)Obj[id].obj;
    int result;
    if (cache && (memcmp(cache,a,80) || memcmp(cache+offset,a+offset,length))) {
        print(player->fd,"Cached template differs from saved base; edit refused.\n"); return 0;
    }
    if (!hd_staff_authorize_action(player,HD_ROLE_OWNER,"buildtry",player->name,audit)) return 0;
    result=hd_dm_replace_record(monster,id,before,after);
    if (!result) {
        print(player->fd,"Template save refused; original table unchanged.\n"); return 0;
    }
    if (cache) memcpy(cache+offset,b+offset,length);
    print(player->fd,"Template detail saved. Existing instances unchanged.\n");
    if (result==2) print(player->fd,"Warning: directory sync failed; verify durability before restart.\n");
    return 0;
}

static int hd_dm_loot(creature *player,int count,char token[5][32])
{
    creature before,after;
    object item;
    unsigned id,slot,target,i;
    char audit[32];
    if (player->class<DM || hd_staff_role(player)!=HD_ROLE_OWNER) {
        print(player->fd,"Native DM and owner role required for loot editing.\n"); return 0;
    }
    if ((count!=2 && count!=4 && count!=5) ||
        !hd_dm_number(token[1],CMAX-1,&id) || !id) goto usage;
    if (!hd_dm_monster_template(id,&before)) {
        print(player->fd,"Monster template unavailable or invalid.\n"); return 0;
    }
    if (count==2) {
        print(player->fd,"NATIVE CARRY TABLE #%u: %.79s\n",id,before.name);
        print(player->fd,"Slot 1 is protected (may encode fleeing behavior).\n");
        for (i=0;i<10;i++) {
            if (before.carry[i]>0 && hd_dm_object_template((unsigned)before.carry[i],&item))
                print(player->fd,"  Slot %u: %d %.79s%s\n",i+1,before.carry[i],item.name,
                      i==0?" [protected]":"");
            else print(player->fd,"  Slot %u: %d%s\n",i+1,before.carry[i],
                       i==0?" [protected]":"");
        }
        print(player->fd,"Native carry selection is not a percentage drop table.\n"); return 0;
    }
    if ((count==5 && strcmp(token[4],"apply")) ||
        !hd_dm_number(token[2],10,&slot) || slot<2 ||
        !hd_dm_number(token[3],OMAX-1,&target)) goto usage;
    if (!hd_dm_basic_carry(&before)) {
        print(player->fd,"Only basic non-scripted monsters support carry edits.\n"); return 0;
    }
    if (before.carry[slot-1]<0 || (before.carry[slot-1] &&
        !hd_dm_ordinary_gear((unsigned)before.carry[slot-1],&item))) {
        print(player->fd,"Existing carry entry is protected or unverified.\n"); return 0;
    }
    if (target && !hd_dm_ordinary_gear(target,&item)) {
        print(player->fd,"Choose eligible ordinary gear; marked or special loot is protected.\n"); return 0;
    }
    if (before.carry[slot-1]==(short)target) {
        print(player->fd,"Carry slot already set; unchanged.\n"); return 0;
    }
    if (target) for (i=0;i<10;i++) if (before.carry[i]==(short)target) {
        print(player->fd,"Duplicate loot IDs are not allowed by this editor.\n"); return 0;
    }
    after=before; after.carry[slot-1]=(short)target;
    print(player->fd,"Monster %u carry slot %u: %d -> %u\n",id,slot,before.carry[slot-1],target);
    if (count!=5) {
        print(player->fd,"PREVIEW ONLY. Append apply to save this carry slot.\n"); return 0;
    }
    snprintf(audit,sizeof audit,"ml:%u:%u:%u",id,slot,target);
    return hd_dm_commit_detail(player,1,id,&before,&after,
        offsetof(creature,carry)+(slot-1)*sizeof before.carry[0],sizeof before.carry[0],audit);
usage:
    print(player->fd,"Use *mloot <monster-id> [slot 2-10 <ordinary-object-id|0> [apply]].\n");
    return 0;
}

static int hd_dm_description_command(const cmd *command)
{
    const char *p=command->fullstr;
    if (strnlen(p,sizeof command->fullstr)==sizeof command->fullstr) return 0;
    while (*p==' ') p++;
    return (!strncasecmp(p,"*mdescribe",10) || !strncasecmp(p,"*odescribe",10)) &&
           (!p[10] || p[10]==' ');
}

/* Split the fixed prefix but preserve the capitalization and spacing of
 * the remaining literal text. Explicit preview/apply comes before prose. */
static int hd_dm_description(creature *player,const cmd *command)
{
    char buffer[sizeof command->fullstr],*p,*verb,*idtext,*mode=NULL,*description=NULL;
    char *old,*next,audit[32];
    unsigned id;
    int monster,apply=0;
    size_t n,i,offset;
    unsigned long digest=2166136261UL;
    union { creature m; object o; } before,after;
    if (player->class<DM || hd_staff_role(player)!=HD_ROLE_OWNER) {
        print(player->fd,"Native DM and owner role required for description editing.\n"); return 0;
    }
    n=strnlen(command->fullstr,sizeof command->fullstr);
    if (n>=sizeof buffer) return 0;
    memcpy(buffer,command->fullstr,n+1);
    p=buffer;
    while (*p==' ') p++;
    verb=p; p=strchr(p,' '); if (!p) goto usage;
    *p++=0; while (*p==' ') p++;
    monster=!strcasecmp(verb,"*mdescribe");
    idtext=p; p=strchr(p,' ');
    if (p) { *p++=0; while (*p==' ') p++; }
    if (!hd_dm_number(idtext,monster?CMAX-1:OMAX-1,&id) || !id) goto usage;
    if (p && *p) {
        mode=p; p=strchr(p,' '); if (!p) goto usage;
        *p++=0; while (*p==' ') p++;
        description=p; n=strlen(description);
        while (n && description[n-1]==' ') description[--n]=0;
        if (!strcasecmp(mode,"apply")) apply=1;
        else if (strcasecmp(mode,"preview")) goto usage;
        if (!n || n>79) goto usage;
        for (i=0;i<n;i++) {
            unsigned char c=(unsigned char)description[i];
            if (!((c>='a' && c<='z') || (c>='A' && c<='Z') ||
                  (c>='0' && c<='9') || strchr(" .,!?;:'-()",c))) goto usage;
            digest=(digest^c)*16777619UL;
        }
    }
    if (monster) {
        if (!hd_dm_monster_template(id,&before.m)) goto missing;
        after.m=before.m; old=before.m.description; next=after.m.description;
        offset=offsetof(creature,description);
        if (description && (before.m.special || before.m.questnum ||
            F_ISSET(&before.m,MTALKS) || F_ISSET(&before.m,MROBOT) ||
            F_ISSET(&before.m,MDEATH))) goto protected_record;
    } else {
        if (!hd_dm_object_template(id,&before.o)) goto missing;
        after.o=before.o; old=before.o.description; next=after.o.description;
        offset=offsetof(object,description);
        if (description && (before.o.special || before.o.questnum)) goto protected_record;
    }
    if (old[0] && !hd_dm_template_text(old,80)) {
        print(player->fd,"Existing description is not safe printable text; edit refused.\n"); return 0;
    }
    print(player->fd,"Saved description #%u: %s\n",id,*old?old:"(empty)");
    if (!description) return 0;
    memset(next,0,80); memcpy(next,description,strlen(description));
    if (!memcmp(old,next,80)) { print(player->fd,"Description already set; unchanged.\n"); return 0; }
    print(player->fd,"Proposed description: %s\n",next);
    if (!apply) {
        print(player->fd,"PREVIEW ONLY. Use apply before the description to save.\n"); return 0;
    }
    snprintf(audit,sizeof audit,"%cd:%u:%08lx",monster?'m':'o',id,digest);
    return hd_dm_commit_detail(player,monster,id,&before,&after,offset,80,audit);
protected_record:
    print(player->fd,"Special or scripted template description is protected.\n"); return 0;
missing:
    print(player->fd,"Template unavailable or invalid.\n"); return 0;
usage:
    print(player->fd,"Use *mdescribe or *odescribe <id> [preview|apply <1-79 printable letters, numbers or basic punctuation>].\n"); return 0;
}
#endif
