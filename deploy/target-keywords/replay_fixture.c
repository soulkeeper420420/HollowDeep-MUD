/* Generate three synthetic monster templates in an otherwise absent shard of
 * a fresh archive-only disposable world. Never overwrite existing content. */
#include "mstruct.h"
#include <fcntl.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <unistd.h>

static void fail(const char *reason)
{
    fprintf(stderr,"%s\n",reason);
    exit(1);
}
int main(void)
{
    static const char *names[]={"Barnacle Bill","Barnacle Bray","barnacle crab"};
    static const char *keys[]={"bill","bray","crab"};
    creature monster;
    int fd, marker, i;
    char magic[16];
    const char *expected="target-fixture\n";
    marker=open("target-keywords-fixture.marker",O_RDONLY);
    if (marker < 0 || read(marker,magic,sizeof magic) != (ssize_t)strlen(expected) ||
        memcmp(magic,expected,strlen(expected)) || close(marker))
        fail("not a disposable target fixture world");
    if (sizeof(void *) != 4 || MFILESIZE != 100) fail("expected native ELF32 structure layout");
    fd=open("objmon/m09",O_CREAT | O_EXCL | O_WRONLY,0600);
    if (fd < 0 || ftruncate(fd,(off_t)MFILESIZE * sizeof monster))
        fail("cannot create a new synthetic template shard");
    for (i=0;i<3;++i) {
        memset(&monster,0,sizeof monster);
        snprintf(monster.name,sizeof monster.name,"%s",names[i]);
        snprintf(monster.key[0],sizeof monster.key[0],"%s",keys[i]);
        strcpy(monster.description,"A disposable target-keyword test creature.");
        monster.fd=-1; monster.type=MONSTER; monster.level=1;
        monster.hpcur=monster.hpmax=10;
        monster.strength=monster.dexterity=monster.constitution=1;
        monster.intelligence=monster.piety=1;
        monster.ndice=monster.sdice=1; monster.thaco=100;
        F_SET(&monster,MUNKIL); F_SET(&monster,MPERMT); F_SET(&monster,MNOPRE); F_SET(&monster,MMALES);
        if (pwrite(fd,&monster,sizeof monster,(off_t)(10+i)*sizeof monster) != (ssize_t)sizeof monster)
            fail("cannot write synthetic monster template");
    }
    if (fsync(fd) || close(fd)) fail("cannot sync synthetic shard");
    return 0;
}
