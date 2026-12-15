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
#endif
