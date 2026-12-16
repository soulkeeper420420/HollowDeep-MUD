/* Conservative numeric template editing. Included only by hollowdeep_help.c.
 * Native load_crt/load_obj return owned copies of cached templates. Update only
 * the scalar bytes explicitly edited, never replace a cached struct or mutate
 * existing creatures/objects. The caller checks native DM + owner authority. */
#ifndef HD_DM_EDIT_H
#define HD_DM_EDIT_H
#include <stddef.h>
#include <stdlib.h>
#include <limits.h>

extern csparse Crt[];
extern osparse Obj[];

struct hd_dm_field {
    const char *name, *code;
    size_t offset, width, mirror;
    long low, high;
};
#define HD_DM_FIELD(T,F,C,L,H) {#F,C,offsetof(T,F),sizeof(((T *)0)->F),0,L,H}
#define HD_DM_PAIR(T,F,G,N,C,L,H) {N,C,offsetof(T,F),sizeof(((T *)0)->F),offsetof(T,G),L,H}
static const struct hd_dm_field hd_monster_fields[]={
    HD_DM_PAIR(creature,hpmax,hpcur,"hp","h",1,2000),
    HD_DM_PAIR(creature,mpmax,mpcur,"mp","m",0,2000),
    HD_DM_FIELD(creature,level,"l",1,25),
    HD_DM_FIELD(creature,experience,"e",0,50000),
    HD_DM_FIELD(creature,gold,"g",0,50000),
    HD_DM_FIELD(creature,armor,"a",0,100),
    HD_DM_FIELD(creature,thaco,"t",1,30),
    HD_DM_FIELD(creature,ndice,"n",1,20),
    HD_DM_FIELD(creature,sdice,"s",1,100),
    HD_DM_FIELD(creature,pdice,"d",0,100),
    HD_DM_FIELD(creature,numwander,"w",1,5)
};
static const struct hd_dm_field hd_object_fields[]={
    HD_DM_FIELD(object,value,"v",0,1000000),
    HD_DM_FIELD(object,weight,"w",0,2000),
    HD_DM_FIELD(object,armor,"a",0,100),
    HD_DM_FIELD(object,ndice,"n",0,20),
    HD_DM_FIELD(object,sdice,"s",0,100),
    HD_DM_FIELD(object,pdice,"d",0,100),
    HD_DM_FIELD(object,adjustment,"j",0,10)
};
/* Additional editor fields are intentionally separate from the Phase 6
 * basic-copy field set; old template copies retain their original semantics. */
static const struct hd_dm_field hd_monster_attributes[]={
    HD_DM_FIELD(creature,strength,"st",3,18),
    HD_DM_FIELD(creature,dexterity,"dx",3,18),
    HD_DM_FIELD(creature,constitution,"co",3,18),
    HD_DM_FIELD(creature,intelligence,"in",3,18),
    HD_DM_FIELD(creature,piety,"pi",3,18)
};
static const struct hd_dm_field hd_object_durability[]={
    HD_DM_PAIR(object,shotsmax,shotscur,"durability","du",1,1000)
};
#undef HD_DM_FIELD
#undef HD_DM_PAIR

static int hd_dm_stat_number(const char *text,long limit,long *out)
{
    long value=0;
    if (!*text || strlen(text)>7) return 0;
    for (;*text;text++) {
        if (*text<'0' || *text>'9') return 0;
        value=value*10+(*text-'0');
        if (value>limit) return 0;
    }
    *out=value;
    return 1;
}

static long hd_dm_scalar(const void *record,size_t off,size_t width)
{
    const unsigned char *p=(const unsigned char *)record+off;
    signed char c;
    short h;
    long l;
    if (width==sizeof c) { memcpy(&c,p,width); return c; }
    if (width==sizeof h) { memcpy(&h,p,width); return h; }
    memcpy(&l,p,sizeof l); return l;
}
static void hd_dm_put(void *record,size_t off,size_t width,long value)
{
    unsigned char *p=(unsigned char *)record+off;
    signed char c=(signed char)value;
    short h=(short)value;
    if (width==sizeof c) memcpy(p,&c,width);
    else if (width==sizeof h) memcpy(p,&h,width);
    else memcpy(p,&value,sizeof value);
}
static int hd_dm_same_file(const struct stat *a,const struct stat *b)
{
    return a->st_dev==b->st_dev && a->st_ino==b->st_ino &&
           a->st_size==b->st_size && a->st_mtim.tv_sec==b->st_mtim.tv_sec &&
           a->st_mtim.tv_nsec==b->st_mtim.tv_nsec &&
           a->st_ctim.tv_sec==b->st_ctim.tv_sec && a->st_ctim.tv_nsec==b->st_ctim.tv_nsec;
}
static int hd_dm_read_all(int fd,unsigned char *buf,size_t size)
{
    size_t off=0;
    while (off<size) {
        ssize_t n=pread(fd,buf+off,size-off,(off_t)off);
        if (n<0 && errno==EINTR) continue;
        if (n<=0) return 0;
        off+=(size_t)n;
    }
    return 1;
}
static int hd_dm_write_all(int fd,const unsigned char *buf,size_t size)
{
    size_t off=0;
    while (off<size) {
        ssize_t n=write(fd,buf+off,size-off);
        if (n<0 && errno==EINTR) continue;
        if (n<=0) return 0;
        off+=(size_t)n;
    }
    return 1;
}

/* Result: 0 unchanged, 1 replaced and synced, 2 replaced but directory fsync
 * failed. All pre-rename failures leave the original table intact. No new
 * shards, arbitrary paths, special files, links, or malformed lengths. */
static int hd_dm_replace_record(int monster,unsigned id,const void *before,const void *after)
{
    const char *path=monster?MONPATH:OBJPATH;
    size_t width=monster?sizeof(creature):sizeof(object);
    unsigned slots=monster?MFILESIZE:OFILESIZE;
    size_t size,offset=(id%slots)*width;
    char shard[32],temp[64]={0};
    struct stat d,original,current;
    unsigned char *buf=NULL;
    int dir=-1,source=-1,target=-1,result=0,created=0,i;
    dir=open(path,O_RDONLY|O_DIRECTORY|O_NOFOLLOW);
    if (dir<0 || fstat(dir,&d) || d.st_uid!=geteuid() ||
        (d.st_mode&(S_IWGRP|S_IWOTH))) goto done;
    snprintf(shard,sizeof shard,"%c%02u",monster?'m':'o',id/slots);
    source=openat(dir,shard,O_RDONLY|O_NOFOLLOW|O_NONBLOCK);
    if (source<0 || fstat(source,&original) || !S_ISREG(original.st_mode) ||
        original.st_uid!=geteuid() || original.st_nlink!=1 ||
        (original.st_mode&(S_IWGRP|S_IWOTH)) ||
        original.st_size<0 || original.st_size>(off_t)(slots*width) ||
        original.st_size%(off_t)width || original.st_size<(off_t)(offset+width)) goto done;
    size=(size_t)original.st_size;
    buf=malloc(size);
    if (!buf || !hd_dm_read_all(source,buf,size) || memcmp(buf+offset,before,width)) goto done;
    memcpy(buf+offset,after,width);
    for (i=0;i<32;i++) {
        snprintf(temp,sizeof temp,".hd-template-%ld-%d",(long)getpid(),i);
        target=openat(dir,temp,O_WRONLY|O_CREAT|O_EXCL|O_NOFOLLOW,0600);
        if (target>=0) { created=1; break; }
        if (errno!=EEXIST) goto done;
    }
    if (target<0 || fchmod(target,original.st_mode&0777) ||
        !hd_dm_write_all(target,buf,size) || fsync(target)) goto done;
    if (close(target)) { target=-1; goto done; }
    target=-1;
    if (fstat(source,&current) || !hd_dm_same_file(&original,&current) ||
        fstatat(dir,shard,&current,AT_SYMLINK_NOFOLLOW) ||
        !hd_dm_same_file(&original,&current)) goto done;
    if (renameat(dir,temp,dir,shard)) goto done;
    created=0;
    result=fsync(dir)==0?1:2;
done:
    if (target>=0) close(target);
    if (created) unlinkat(dir,temp,0);
    if (source>=0) close(source);
    if (dir>=0) close(dir);
    free(buf);
    return result;
}

static int hd_dm_edit_template(creature *player,int count,char token[5][32])
{
    int monster=!strcmp(token[0],"*mset"),apply=0,result;
    const struct hd_dm_field *fields=monster?hd_monster_fields:hd_object_fields,*field=NULL;
    size_t n=monster?sizeof hd_monster_fields/sizeof *fields:sizeof hd_object_fields/sizeof *fields;
    const struct hd_dm_field *extra=monster?hd_monster_attributes:hd_object_durability;
    size_t extra_n=monster?sizeof hd_monster_attributes/sizeof *extra:sizeof hd_object_durability/sizeof *extra;
    size_t i,width;
    unsigned id;
    long value,old;
    union { creature m; object o; } before,after;
    unsigned char *cache=NULL,*a=(unsigned char *)&before,*b=(unsigned char *)&after;
    const char *name,*cached_name=NULL;
    char audit[32];
    if (player->class<DM || hd_staff_rank(hd_staff_role(player))<hd_staff_rank(HD_ROLE_ADMIN)) {
        print(player->fd,"Native DM and admin or owner role required for template editing.\n"); return 0;
    }
    if (count==1) {
        print(player->fd,"%s fields (preview by default; append apply to save):\n",token[0]);
        for (i=0;i<n;i++) print(player->fd,"  %s: %ld-%ld\n",fields[i].name,fields[i].low,fields[i].high);
        for (i=0;i<extra_n;i++) print(player->fd,"  %s: %ld-%ld\n",extra[i].name,extra[i].low,extra[i].high);
        return 0;
    }
    if ((count!=4 && count!=5) || (count==5 && strcmp(token[4],"apply")) ||
        !hd_dm_number(token[1],monster?CMAX-1:OMAX-1,&id) || !id) goto usage;
    apply=count==5;
    if (monster && !strcmp(token[2],"xp")) strcpy(token[2],"experience");
    if (monster && !strcmp(token[2],"pack")) strcpy(token[2],"numwander");
    for (i=0;i<n;i++) if (!strcmp(token[2],fields[i].name)) { field=fields+i; break; }
    if (!field) for (i=0;i<extra_n;i++) if (!strcmp(token[2],extra[i].name)) { field=extra+i; break; }
    if (!field || !hd_dm_stat_number(token[3],field->high,&value) || value<field->low) goto usage;
    if (monster) {
        if (!hd_dm_monster_template(id,&before.m)) goto missing;
        width=sizeof(creature); name=before.m.name;
        if (Crt[id].crt) { cache=(unsigned char *)Crt[id].crt; cached_name=Crt[id].crt->name; }
    } else {
        if (!hd_dm_object_template(id,&before.o)) goto missing;
        if (!strcmp(field->name,"durability")) {
            object ordinary;
            if (!hd_dm_ordinary_gear(id,&ordinary) || memcmp(&ordinary,&before.o,sizeof ordinary)) {
                print(player->fd,"Durability edits require verified ordinary equipment.\n"); return 0;
            }
        }
        width=sizeof(object); name=before.o.name;
        if (Obj[id].obj) { cache=(unsigned char *)Obj[id].obj; cached_name=Obj[id].obj->name; }
    }
    memcpy(b,a,width);
    old=hd_dm_scalar(a,field->offset,field->width);
    hd_dm_put(b,field->offset,field->width,value);
    if (field->mirror) hd_dm_put(b,field->mirror,field->width,value);
    if ((!strcmp(field->name,"ndice") || !strcmp(field->name,"sdice")) &&
        (monster ? (after.m.ndice>0 && after.m.sdice<1) : (after.o.ndice>0 && after.o.sdice<1))) {
        print(player->fd,"Positive damage dice require at least one side. Edit refused.\n"); return 0;
    }
    if (!memcmp(a,b,width)) { print(player->fd,"Template stat already set; unchanged.\n"); return 0; }
    print(player->fd,"%s template %u: %.79s | %s %ld -> %ld\n",
        monster?"Monster":"Object",id,name,field->name,old,value);
    if (!apply) { print(player->fd,"PREVIEW ONLY. Append apply to save this stat.\n"); return 0; }
    if (cache) {
        if (memcmp(name,cached_name,80) ||
            memcmp(cache+field->offset,a+field->offset,field->width) ||
            (field->mirror && memcmp(cache+field->mirror,a+field->mirror,field->width))) goto drift;
    }
    snprintf(audit,sizeof audit,"%c%s:%u:%ld",monster?'m':'o',field->code,id,value);
    if (!hd_staff_authorize_action(player,HD_ROLE_ADMIN,"buildtry",player->name,audit)) return 0;
    result=hd_dm_replace_record(monster,id,a,b);
    if (!result) { print(player->fd,"Template save refused; original table unchanged.\n"); return 0; }
    if (cache) {
        memcpy(cache+field->offset,b+field->offset,field->width);
        if (field->mirror) memcpy(cache+field->mirror,b+field->mirror,field->width);
    }
    print(player->fd,"Template stat saved. Existing creatures and objects are unchanged.\n");
    if (result==2) print(player->fd,"Warning: directory sync failed; verify durability before restart.\n");
    return 0;
drift:
    print(player->fd,"Cached template differs from saved base; edit refused.\n"); return 0;
missing:
    print(player->fd,"Template unavailable or invalid.\n"); return 0;
usage:
    print(player->fd,"Use %s <template id> <field> <value> [apply]. Type %s for limits.\n",token[0],token[0]); return 0;
}
#endif
