/* Standalone executable linked against the reviewed native engine objects.
 * No production path, network listener, command execution or game login.
 * The native load functions execute only after filesystem confinement. */
#define _GNU_SOURCE
#include <errno.h>
#include <fcntl.h>
#include <limits.h>
#include <linux/landlock.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/prctl.h>
#include <sys/resource.h>
#include <sys/syscall.h>
#include <unistd.h>
#include "mstruct.h"
extern int load_rom(int, room **);
extern int load_crt(int, creature **);
extern int load_obj(int, object **);

static int confine(void)
{
    /* Require ABI 3 (including truncate protection); do not silently run
       without Landlock. Native code can read only its disposable cwd. */
    int abi = syscall(SYS_landlock_create_ruleset, NULL, 0, LANDLOCK_CREATE_RULESET_VERSION);
    if (abi < 3) return -1;
    struct landlock_ruleset_attr rules = {
        .handled_access_fs = (1ULL << 15) - 1
    };
    int fd = syscall(SYS_landlock_create_ruleset, &rules, sizeof rules, 0);
    if (fd < 0) return -1;
    int world = open(".", O_PATH | O_DIRECTORY | O_CLOEXEC);
    if (world < 0) { close(fd); return -1; }
    struct landlock_path_beneath_attr path = {
        .allowed_access = LANDLOCK_ACCESS_FS_READ_FILE | LANDLOCK_ACCESS_FS_READ_DIR,
        .parent_fd = world
    };
    int status = syscall(SYS_landlock_add_rule, fd, LANDLOCK_RULE_PATH_BENEATH, &path, 0);
    close(world);
    if (status || prctl(PR_SET_NO_NEW_PRIVS, 1, 0, 0, 0) ||
        syscall(SYS_landlock_restrict_self, fd, 0)) { close(fd); return -1; }
    close(fd);
    return 0;
}
int main(int argc, char **argv)
{
    char *end;
    long id;
    room *r = NULL;
    creature *m = NULL;
    object *o = NULL;
    struct rlimit limit = {0, 0}, output = {65536, 65536};
    if (sizeof(void *) != 4 || sizeof(long) != 4 ||
        sizeof(creature) != 1184 || sizeof(object) != 352 ||
        setrlimit(RLIMIT_CORE, &limit) || setrlimit(RLIMIT_FSIZE, &output) || confine()) return 77;
    if (argc == 2 && !strcmp(argv[1], "self-test")) {
        int fd = open("../outside", O_RDONLY);
        if (fd >= 0 || errno != EACCES) { if(fd>=0)close(fd); return 78; }
        fd = open("rooms/r00002", O_WRONLY);
        if (fd >= 0 || errno != EACCES) { if(fd>=0)close(fd); return 78; }
        fd = open("rooms/r00002", O_RDONLY);
        if (fd < 0) return 78;
        close(fd);
        puts("HD_WORLD_CONFINEMENT_OK");
        return 0;
    }
    if (argc != 3 || strlen(argv[1]) != 1) return 64;
    errno = 0; id = strtol(argv[2], &end, 10);
    if (errno || *end || id < 1 || id > INT_MAX) return 64;
    switch(argv[1][0]) {
    case 'r':
        if (id >= RMAX || load_rom((int)id, &r) < 0 || !r || r->rom_num != id) return 2;
        break;
    case 'm':
        if (id >= CMAX || load_crt((int)id, &m) < 0 || !m || !m->name[0] || m->type != MONSTER) return 3;
        break;
    case 'o':
        if (id >= OMAX || load_obj((int)id, &o) < 0 || !o || !o->name[0]) return 4;
        break;
    default: return 64;
    }
    puts("HD_WORLD_LOAD_OK");
    return 0;
}
