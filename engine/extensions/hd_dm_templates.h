/* Read one stock-native monster or object template without involving the live caches.
 * The file/table layout is the same as the pinned Oceancrest world compiler.
 * Serialized pointers are never dereferenced or passed to runtime routines. */
#ifndef HD_DM_TEMPLATES_H
#define HD_DM_TEMPLATES_H
#include <errno.h>
#include <fcntl.h>
#include <stdio.h>
#include <string.h>
#include <sys/stat.h>
#include <unistd.h>

static inline int hd_dm_number(const char *text, unsigned max, unsigned *out)
{
    unsigned n=0;
    if (!*text || strlen(text)>5) return 0;
    for (;*text;text++) {
        if (*text<'0' || *text>'9') return 0;
        n=n*10+(unsigned)(*text-'0');
        if (n>max) return 0;
    }
    *out=n;
    return 1;
}

static inline int hd_dm_template_text(const char *text, size_t size)
{
    size_t i;
    for (i=0;i<size;i++) {
        unsigned char c=(unsigned char)text[i];
        if (!c) return i>0;
        if (c<32 || c>126) return 0;
    }
    return 0;
}

static inline int hd_dm_monster_template(unsigned id, creature *out)
{
    char name[32];
    struct stat st;
    int dir,fd;
    ssize_t n;
    off_t offset;
    if (!id || id>=CMAX || id>32767u || sizeof(void*)!=4 || sizeof(long)!=4 ||
        sizeof(creature)!=1184 || MFILESIZE!=100) return 0;
    dir=open(MONPATH,O_RDONLY|O_DIRECTORY|O_NOFOLLOW);
    if (dir<0) return 0;
    snprintf(name,sizeof name,"m%02u",id/MFILESIZE);
    fd=openat(dir,name,O_RDONLY|O_NOFOLLOW|O_NONBLOCK);
    close(dir);
    if (fd<0) return 0;
    offset=(off_t)(id%MFILESIZE)*sizeof *out;
    if (fstat(fd,&st) || !S_ISREG(st.st_mode) || st.st_size<offset+(off_t)sizeof *out) {
        close(fd); return 0;
    }
    do { n=pread(fd,out,sizeof *out,offset); } while (n<0 && errno==EINTR);
    close(fd);
    return n==(ssize_t)sizeof *out && out->type==MONSTER &&
           out->level>0 && out->hpmax>0 &&
           hd_dm_template_text(out->name,sizeof out->name) &&
           hd_dm_template_text(out->key[0],sizeof out->key[0]);
}
static inline int hd_dm_object_template(unsigned id, object *out)
{
    char name[32];
    struct stat st;
    int dir,fd;
    ssize_t n;
    off_t offset;
    if (!id || id>=OMAX || sizeof(void*)!=4 || sizeof(long)!=4 ||
        sizeof(object)!=352 || OFILESIZE!=100) return 0;
    dir=open(OBJPATH,O_RDONLY|O_DIRECTORY|O_NOFOLLOW);
    if (dir<0) return 0;
    snprintf(name,sizeof name,"o%02u",id/OFILESIZE);
    fd=openat(dir,name,O_RDONLY|O_NOFOLLOW|O_NONBLOCK);
    close(dir);
    if (fd<0) return 0;
    offset=(off_t)(id%OFILESIZE)*sizeof *out;
    if (fstat(fd,&st) || !S_ISREG(st.st_mode) || st.st_size<offset+(off_t)sizeof *out) {
        close(fd); return 0;
    }
    do { n=pread(fd,out,sizeof *out,offset); } while (n<0 && errno==EINTR);
    close(fd);
    return n==(ssize_t)sizeof *out &&
           hd_dm_template_text(out->name,sizeof out->name) &&
           hd_dm_template_text(out->key[0],sizeof out->key[0]);
}
static inline int hd_dm_zero_bytes(const void *data,size_t n)
{
    const unsigned char *p=data;
    size_t i;
    for (i=0;i<n;i++) if (p[i]) return 0;
    return 1;
}

/* Keep scripted, marked, rare/set and high-value equipment out of this
 * ordinary-gear editor. This is a conservative eligibility filter, not a
 * rarity classifier; the separate native rarity hooks are not changed. */
static inline int hd_dm_ordinary_gear(unsigned id,object *o)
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

#endif
