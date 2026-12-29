/* Disposable public stock loader replay; never opens a production room. */
#include <assert.h>
#include <fcntl.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <unistd.h>
#include "mstruct.h"
extern int read_rom(int,room *);
extern void free_rom(room *);
void merror(void) { abort(); }
void del_active(creature *p) { (void)p; abort(); }

int main(int argc,char **argv)
{
    int fd,i;unsigned n=0;xtag *x;room *r;off_t used,end;
    assert(sizeof(void *)==4&&sizeof(room)==480&&sizeof(exit_)==44);
    assert(argc>=6&&(argc-6)%2==0);
    fd=open(argv[1],O_RDONLY);assert(fd>=0);r=calloc(1,sizeof *r);assert(r);
    assert(read_rom(fd,r)==0);
    used=lseek(fd,0,SEEK_CUR);end=lseek(fd,0,SEEK_END);
    assert(used>=0&&used==end);close(fd);
    assert(r->rom_num==atoi(argv[2])&&!strcmp(r->name,argv[3]));
    assert(r->short_desc&&!strcmp(r->short_desc,argv[3]));
    assert(r->long_desc&&!strcmp(r->long_desc,argv[4])&&!r->obj_desc);
    assert(!r->first_obj&&!r->first_mon&&!r->first_ply&&r->traffic==0);
    assert((r->flags[RNOKIL/8]&(1U<<(RNOKIL%8)))&&(r->flags[RNOTEL/8]&(1U<<(RNOTEL%8))));
    for(i=0;i<10;i++)assert(!r->random[i]&&!r->perm_mon[i].misc&&!r->perm_obj[i].misc);
    for(x=r->first_ext;x;x=x->next_tag,n++){
        unsigned pos=6+2*n;assert(pos+1<(unsigned)argc);
        assert(!strcmp(x->ext->name,argv[pos])&&x->ext->room==atoi(argv[pos+1]));
    }
    assert(n==(unsigned)atoi(argv[5])&&6+2*n==(unsigned)argc);
    free_rom(r);return 0;
}
