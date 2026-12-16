/* Test actual permissions and file commits with an isolated native-world adapter. */
#include "mstruct.h"
#include "hollowdeep_staff.h"
#include "hollowdeep_build.h"
#include "hollowdeep_ranges.h"
#include "hollowdeep_bonus.h"
#include <assert.h>
#include <stdarg.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/stat.h>
#include <unistd.h>

static creature founder, owner, admin, moderator, implementor, visitor;
static room first, second;
osparse Obj[OMAX];
static char output[32768];
static int checks, writes, fail_write, moves;
static long clock_now = 1800000000L;
long hd_staff_test_now(void) { return clock_now; }
void print(int fd, const char *format, ...)
{
    va_list args;
    size_t used = strlen(output);
    (void)fd;
    va_start(args, format);
    vsnprintf(output + used, sizeof(output) - used, format, args);
    va_end(args);
}
int Tablesize;
struct { creature *ply; iobuf *io; extra *extr; } Ply[PMAX];
void broadcast(const char *format, ...) { (void)format; }
void output_buf(void) {}
void disconnect(int fd) { (void)fd; }
creature *find_who(char *name)
{
    creature *all[] = {&founder, &owner, &admin, &moderator, &implementor, &visitor};
    size_t i;
    for (i = 0; i < sizeof(all)/sizeof(all[0]); i++) if (!strcmp(name, all[i]->name)) return all[i];
    return NULL;
}
int load_rom(int id, room **result)
{
    if (id != 10 && id != 20) return -1;
    *result = id == 10 ? &first : &second;
    return 0;
}
int write_rom(int fd, room *location, int permanent_only)
{
    writes++;
    assert(permanent_only == PERMONLY);
    if (fail_write) { assert(write(fd, "partial", 7) == 7); return -1; }
    assert(write(fd, location->name, sizeof(location->name)) == sizeof(location->name));
    assert(write(fd, &location->traffic, sizeof(location->traffic)) == sizeof(location->traffic));
    assert(write(fd, location->random, sizeof(location->random)) == sizeof(location->random));
    assert(write(fd, location->perm_mon, sizeof(location->perm_mon)) == sizeof(location->perm_mon));
    assert(write(fd, location->perm_obj, sizeof(location->perm_obj)) == sizeof(location->perm_obj));
    assert(write(fd, &location->lolevel, sizeof(location->lolevel)) == sizeof(location->lolevel));
    assert(write(fd, &location->hilevel, sizeof(location->hilevel)) == sizeof(location->hilevel));
    assert(write(fd, location->flags, sizeof(location->flags)) == sizeof(location->flags));
    { xtag *tag; for (tag=location->first_ext;tag;tag=tag->next_tag)
        assert(write(fd,tag->ext,sizeof *tag->ext)==sizeof *tag->ext); }
    return 0;
}
void del_ply_rom(creature *player, room *location) { assert(player->parent_rom == location); player->parent_rom = NULL; }
void add_ply_rom(creature *player, room *location) { player->parent_rom = location; player->rom_num = location->rom_num; moves++; }
static void check(int condition) { assert(condition); checks++; }
static void contains(const char *text)
{
    if (!strstr(output, text)) { fprintf(stderr, "Missing %s in %s\n", text, output); exit(1); }
    checks++;
}
static void call(creature *player, const char *line)
{
    cmd command;
    memset(&command, 0, sizeof(command));
    snprintf(command.fullstr, sizeof(command.fullstr), "%s", line);
    output[0] = 0;
    /* Deliberately omit the native tokens: handlers must parse literal text. */
    if (!strncmp(line, "hbuild", 6) || !strncmp(line,"*rbuild",7) ||
        !strncmp(line,"*rset",5) || !strncmp(line,"*rdescribe",10) ||
        !strncmp(line,"*link",5) || !strncmp(line,"*blist",6) ||
        !strncmp(line,"*rname",6) || !strncmp(line,"*runlink",8) || !strncmp(line,"*rtraffic",9) || !strncmp(line,"*rspawn",7) || !strncmp(line,"*rperm",6) || !strncmp(line,"*rrespawn",9) || !strncmp(line,"*rorespawn",10) || !strncmp(line,"*rlevels",8) || !strncmp(line,"*rflagset",9) || !strncmp(line,"*xdoor",6) || !strncmp(line,"*xflagset",9)) hbuild(player,&command);
    else if (!strncmp(line,"*boot",5) || !strncmp(line,"*mute",5) ||
             !strncmp(line,"*unmute",7)) hmoderate(player,&command);
    else if (line[0] == '*' || !strncmp(line, "hbonus", 6)) hbonus(player, &command);
    else if (!strncmp(line, "hdm", 3)) hdm(player, &command);
    else if (!strncmp(line, "hmoderate", 9)) hmoderate(player, &command);
    else hstaff(player, &command);
}
static void character(creature *player, const char *name, int fd, int class_number)
{
    char path[256];
    FILE *file;
    strcpy(player->name, name); player->fd = fd; player->type = PLAYER;
    player->class = class_number; player->level = 1; player->parent_rom = &first; player->rom_num = 10;
    player->hpcur = 1; player->hpmax = 40; player->mpcur = 0; player->mpmax = 20;
    snprintf(path, sizeof(path), "%s/%s", PLAYERPATH, name);
    file = fopen(path, "w"); assert(file); fputs("saved character sentinel", file); fclose(file);
}
static void disk_name(const char *expected)
{
    char name[80] = {0};
    FILE *file = fopen(ROOMPATH "/r00010", "r"); assert(file);
    assert(fread(name, 1, sizeof(name), file) > 0); fclose(file);
    check(!strcmp(name, expected));
}
int main(int argc, char **argv)
{
    FILE *file;
    char saved[32768], overlong[256];
    size_t saved_size;
    int previous_writes;
    creature before;
    etag combat;
    object money;
    creature monster;
    ctag monster_tag;
    (void)argc;
    assert(chdir(argv[1]) == 0);
    assert(mkdir(ROOMPATH, 0700) == 0); assert(mkdir(PLAYERPATH, 0700) == 0);
    assert(mkdir(MONPATH, 0700) == 0);
    {
        creature fixture={0};
        fixture.type=MONSTER; fixture.level=3; fixture.hpmax=fixture.hpcur=24;
        strcpy(fixture.name,"Test shore crab"); strcpy(fixture.key[0],"crab");
        file=fopen(MONPATH "/m09","wb"); assert(file);
        assert(fseek(file,sizeof fixture,SEEK_SET)==0);
        assert(fwrite(&fixture,sizeof fixture,1,file)==1);
        F_SET(&fixture,MPERMT);
        assert(fwrite(&fixture,sizeof fixture,1,file)==1);
        memset(&fixture,0,sizeof fixture);
        assert(fwrite(&fixture,sizeof fixture,1,file)==1);
        assert(fwrite(&fixture,1,20,file)==20);
        assert(!fclose(file));
        assert(!symlink("m09",MONPATH "/m08"));
        fixture.type=MONSTER; fixture.level=3; fixture.hpmax=fixture.hpcur=24;
        file=fopen(MONPATH "/m00","wb"); assert(file);
        strcpy(fixture.name,"Test wandering rat"); strcpy(fixture.key[0],"rat");
        assert(!fseek(file,9*sizeof fixture,SEEK_SET));
        assert(fwrite(&fixture,sizeof fixture,1,file)==1);
        strcpy(fixture.name,"Test resident wolf"); strcpy(fixture.key[0],"wolf");
        assert(!fseek(file,12*sizeof fixture,SEEK_SET));
        assert(fwrite(&fixture,sizeof fixture,1,file)==1);
        assert(!fclose(file));
    }
    {
        object fixture={0};
        strcpy(fixture.name,"Plain bronze sabre"); strcpy(fixture.key[0],"sabre");
        fixture.type=SHARP; fixture.wearflag=WIELD; fixture.value=5; fixture.weight=1;
        fixture.ndice=1; fixture.sdice=2; fixture.shotsmax=fixture.shotscur=20;
        file=fopen(OBJPATH "/o09","wb"); assert(file);
        assert(!fseek(file,sizeof fixture,SEEK_SET));
        assert(fwrite(&fixture,sizeof fixture,1,file)==1);
        assert(fwrite(&fixture,sizeof fixture,1,file)==1);
        strcpy(fixture.name,"Protected blade"); fixture.value=500;
        assert(fwrite(&fixture,sizeof fixture,1,file)==1); assert(!fclose(file));
    }
    first.rom_num = 10; strcpy(first.name, "Original room"); second.rom_num = 20;
    file = fopen(ROOMPATH "/r00010", "w"); assert(file); fputs(first.name, file); fclose(file);
    character(&founder, DMNAME, 1, DM); character(&owner, "Ownerhero", 2, FIGHTER);
    character(&admin, "Adminhero", 3, MAGE); character(&moderator, "Modhero", 4, FIGHTER);
    character(&visitor, "Visitor", 5, MAGE);
    character(&implementor, "Implhero", 6, MAGE);
    call(&founder, "hstaff grant Ownerhero owner"); contains("now has the owner");
    call(&founder, "hstaff grant Adminhero admin"); contains("now has the admin");
    call(&admin, "hstaff grant Modhero mod"); contains("now has the mod");
    call(&admin, "hstaff grant Implhero implementor"); contains("now has the implementor role");
    check(hd_staff_role(&implementor) == HD_ROLE_IMPLEMENTOR);
    check(HD_ROLE_MOD == 1 && HD_ROLE_ADMIN == 2 && HD_ROLE_OWNER == 3);
    check(hd_staff_rank(HD_ROLE_IMPLEMENTOR) == hd_staff_rank(HD_ROLE_MOD));
    check(hd_staff_rank(-1) == -1 && hd_staff_rank(HD_ROLE_COUNT) == -1);
    call(&implementor, "hstaff whoami"); contains("role: implementor");
    call(&implementor, "hstaff list"); contains("Implhero: implementor");
    call(&implementor, "hstaff audit"); contains("RECENT STAFF ACTIONS");
    check(hd_staff_can_read_game_log(&implementor) && hd_staff_can_audit(&implementor));
    check(hd_staff_can_manage_ranges(&implementor) && !hd_staff_can_manage_ranges(&moderator));
    call(&implementor, "hstaff grant Visitor mod"); contains("permission required");
    call(&implementor, "hmoderate mute Modhero 1"); contains("below your own");
    call(&moderator, "hmoderate mute Implhero 1"); contains("below your own");
    call(&implementor, "hmoderate mute Adminhero 1"); contains("below your own");
    call(&implementor, "hmoderate mute Ownerhero 1"); contains("below your own");
    call(&implementor, "hmoderate mute Visitor 1"); contains("muted for 1");
    call(&implementor, "hmoderate unmute Visitor"); contains("may chat again");
    call(&visitor,"*mute Modhero 1"); contains("Moderator permission");
    call(&implementor,"*mute Adminhero 1"); contains("below your own");
    call(&implementor,"*mute Visitor 2"); contains("muted for 2");
    call(&implementor,"*unmute Visitor"); contains("may chat again");
    call(&implementor,"*mute Visitor 1441"); contains("1-1440");
    call(&implementor,"*boot Adminhero"); contains("below your own");
    call(&implementor,"*boot Visitor"); contains("disconnected through the engine");
    call(&implementor,"*boot Visitor extra"); contains("Use *boot");
    call(&admin, "hmoderate mute Implhero 1"); contains("muted for 1");
    call(&admin, "hmoderate unmute Implhero"); contains("may chat again");
    call(&implementor, "hdm restore"); contains("Admin permission");
    call(&implementor, "hdm goto 20"); contains("Admin permission");
    call(&implementor, "hbuild assign Visitor 8000"); contains("8000-8049");
    call(&implementor,"hbuild ranges"); contains("Visitor: 8000-8049");
    call(&implementor,"hbuild unassign Visitor"); contains("revoked immediately");
    call(&moderator,"hbuild assign Visitor 8000"); contains("Admin permission");
    check(hd_build_access(&implementor,8000)==0 && hd_build_access(&visitor,8000)==0);
    call(&implementor, "hbuild name Not assigned"); contains("Admin permission");
    call(&implementor, "hbuild info"); contains("Admin permission");
    check(implementor.class == MAGE && implementor.level == 1 && moves == 0 && writes == 0);
    check(hd_build_access(&admin,10)==1 && hd_build_access(&admin,8998)==1);
    check(hd_build_access(&admin,RMAX)==0);
    check(writes == 0 && first.traffic == 0);
    call(&founder, "hbuild assign Adminhero 10 11"); contains("10-20 (11 rooms)");
    call(&founder, "hbuild assign Adminhero 8999 1"); contains("8999-8999");
    call(&admin, "hbuild assign Visitor 8000"); contains("8000-8049");
    call(&admin, "hbuild unassign Visitor"); contains("revoked immediately");
    call(&admin,"*blist"); contains("10-20");
    call(&admin,"*blist all"); contains("Adminhero");
    call(&founder,"*blist all"); contains("Adminhero");
    call(&moderator,"*rbuild info"); contains("Admin permission");
    call(&visitor, "hbuild info"); contains("Admin permission");
    call(&moderator, "hbuild info"); contains("Admin permission");
    call(&moderator, "hbuild create 8000"); contains("Admin permission"); check(writes == 0);
    call(&moderator, "hdm goto 20"); contains("Admin permission"); check(moves == 0);
    before = admin;
    call(&admin, "hbuild name The Hall of 42 Candles"); contains("name saved"); disk_name("The Hall of 42 Candles");
    check(!memcmp(&before, &admin, sizeof(admin)));
    call(&admin, "*rdescribe The road is long and full of wonders."); contains("describe saved");
    check(!strcmp(first.long_desc, "The road is long and full of wonders.\n"));
    call(&admin,"*rset name The Hall of 42 Candles"); contains("name saved");
    call(&admin,"*rname The Hall of 42 Candles"); contains("name saved");
    call(&admin,"*rtraffic"); contains("traffic 0%");
    first.random[0] = 9; first.perm_mon[0].misc = 12;
    call(&admin,"*rtraffic 100"); contains("traffic 100% saved");
    check(first.traffic == 100 && first.random[0] == 9 && first.perm_mon[0].misc == 12);
    call(&admin,"*rtraffic 0"); contains("traffic 0% saved");
    call(&admin,"hbuild traffic 65"); contains("traffic 65% saved");
    previous_writes = writes;
    call(&admin,"*rtraffic 65"); contains("unchanged");
    call(&admin,"*rtraffic 101"); contains("whole percentage");
    call(&admin,"*rtraffic -1"); contains("whole percentage");
    call(&admin,"*rtraffic 1.5"); contains("whole percentage");
    call(&admin,"*rtraffic 10 extra"); contains("whole percentage");
    call(&moderator,"*rtraffic 90"); contains("Admin permission");
    check(first.traffic == 65 && writes == previous_writes);
    fail_write = 1;
    call(&admin,"*rtraffic 95"); contains("not applied");
    check(first.traffic == 65);
    fail_write = 0;
    file = fopen(ROOMPATH "/r00010", "rb"); assert(file);
    assert(fseek(file, sizeof(first.name), SEEK_SET) == 0);
    check(fgetc(file) == 65); fclose(file);
    call(&admin,"*rspawn"); contains("slot 1: 9");
    call(&admin,"*rspawn 2 901"); contains("slot 2 template 901 saved");
    check(first.random[0]==9 && first.random[1]==901 && first.traffic==65 && first.perm_mon[0].misc==12);
    previous_writes=writes;
    call(&admin,"*rspawn 2 901"); contains("unchanged");
    call(&admin,"*rspawn 0 901"); contains("Use *rspawn");
    call(&admin,"*rspawn 11 901"); contains("Use *rspawn");
    call(&admin,"*rspawn 2 -1"); contains("Use *rspawn");
    call(&admin,"*rspawn 2 901 extra"); contains("Use *rspawn");
    call(&admin,"*rspawn 2 902"); contains("valid non-permanent");
    call(&admin,"*rspawn 2 903"); contains("valid non-permanent");
    call(&admin,"*rspawn 2 904"); contains("valid non-permanent");
    call(&admin,"*rspawn 2 899"); contains("valid non-permanent");
    call(&moderator,"*rspawn 2 0"); contains("Admin permission");
    check(first.random[1]==901 && writes==previous_writes);
    fail_write=1;
    call(&admin,"*rspawn 2 0"); contains("not applied");
    check(first.random[1]==901);
    fail_write=0;
    file=fopen(ROOMPATH "/r00010","rb"); assert(file);
    assert(fseek(file,sizeof first.name+sizeof first.traffic,SEEK_SET)==0);
    { short slots[10]; assert(fread(slots,sizeof slots,1,file)==1); check(slots[1]==901); }
    fclose(file);
    call(&admin,"*rspawn 2 0"); contains("slot 2 template 0 saved");
    check(first.random[1]==0 && first.random[0]==9 && first.perm_mon[0].misc==12);
    {
        long initial_timer;
        ctag occupied={0};
        call(&admin,"*rperm"); contains("slot 1: template 12");
        previous_writes=writes;
        call(&admin,"*rperm 2 9 3600"); contains("conflicts by name");
        call(&admin,"*rperm 2 12 3600"); contains("conflicts by name");
        call(&admin,"*rperm 1 901 3600"); contains("not empty");
        call(&admin,"*rperm 2 901 59"); contains("Use *rperm");
        call(&admin,"*rperm 2 901 86401"); contains("Use *rperm");
        call(&admin,"*rrespawn 2 3600"); contains("slot is empty");
        call(&moderator,"*rperm 2 901 3600"); contains("Admin permission");
        occupied.crt=&visitor; first.first_ply=&occupied;
        call(&admin,"*rperm 2 901 3600"); contains("quiet room");
        first.first_ply=NULL; first.first_mon=&occupied;
        call(&admin,"*rperm 2 901 3600"); contains("quiet room");
        first.first_mon=NULL;
        check(writes==previous_writes && !first.perm_mon[1].misc);
        fail_write=1;
        call(&admin,"*rperm 2 901 3600"); contains("not applied");
        check(!first.perm_mon[1].misc);
        fail_write=0;
        call(&admin,"*rperm 2 901 3600"); contains("slot 2 template 901 saved");
        initial_timer=first.perm_mon[1].ltime;
        check(initial_timer>0 && first.perm_mon[1].interval==3600);
        check(first.perm_mon[0].misc==12 && first.random[0]==9 && first.traffic==65);
        call(&admin,"*rspawn 3 901"); contains("conflicts by name");
        call(&admin,"*rrespawn 2 7200"); contains("interval 7200 seconds saved");
        check(first.perm_mon[1].ltime==initial_timer && first.perm_mon[1].interval==7200);
        file=fopen(ROOMPATH "/r00010","rb"); assert(file);
        assert(!fseek(file,sizeof first.name+sizeof first.traffic+sizeof first.random,SEEK_SET));
        { lasttime slots[10]; assert(fread(slots,sizeof slots,1,file)==1);
          check(slots[1].misc==901 && slots[1].ltime==initial_timer && slots[1].interval==7200); }
        fclose(file);
        fail_write=1;
        call(&admin,"*rperm 2 clear"); contains("not applied");
        check(first.perm_mon[1].misc==901 && first.perm_mon[1].ltime==initial_timer);
        fail_write=0;
        call(&admin,"*rperm 2 clear"); contains("slot 2 cleared and saved");
        check(!first.perm_mon[1].misc && !first.perm_mon[1].ltime && !first.perm_mon[1].interval);
        check(first.perm_mon[0].misc==12);
    }
    {
        long initial_timer;
        object cache={0};
        otag occupied={0};
        lasttime old_monsters[10];
        memcpy(old_monsters,first.perm_mon,sizeof old_monsters);
        call(&admin,"*rpermobj"); contains("permanent object slots");
        previous_writes=writes;
        call(&admin,"*rpermobj 1 901 299"); contains("Use *rpermobj");
        call(&admin,"*rpermobj 1 903 3600"); contains("protected");
        call(&admin,"*rorespawn 1 3600"); contains("slot is empty");
        call(&moderator,"*rpermobj 1 901 3600"); contains("Admin permission");
        first.first_obj=&occupied;
        call(&admin,"*rpermobj 1 901 3600"); contains("quiet empty room");
        first.first_obj=NULL;
        Obj[901].obj=&cache;
        call(&admin,"*rpermobj 1 901 3600"); contains("unverified");
        Obj[901].obj=NULL;
        check(writes==previous_writes && !first.perm_obj[0].misc);
        fail_write=1;
        call(&admin,"*rpermobj 1 901 3600"); contains("not applied");
        check(!first.perm_obj[0].misc);
        fail_write=0;
        call(&admin,"*rpermobj 1 901 3600"); contains("Object slot 1 template 901 saved");
        initial_timer=first.perm_obj[0].ltime;
        check(initial_timer>0 && first.perm_obj[0].interval==3600);
        call(&admin,"*rpermobj 2 902 3600"); contains("conflicts by name");
        call(&admin,"*rpermobj 1 902 3600"); contains("not empty");
        call(&admin,"*rorespawn 1 7200"); contains("last timer preserved");
        check(first.perm_obj[0].ltime==initial_timer && first.perm_obj[0].interval==7200);
        file=fopen(ROOMPATH "/r00010","rb"); assert(file);
        assert(!fseek(file,sizeof first.name+sizeof first.traffic+sizeof first.random+sizeof first.perm_mon,SEEK_SET));
        { lasttime slots[10]; assert(fread(slots,sizeof slots,1,file)==1);
          check(slots[0].misc==901 && slots[0].ltime==initial_timer && slots[0].interval==7200); }
        fclose(file);
        fail_write=1;
        call(&admin,"*rpermobj 1 clear"); contains("not applied");
        check(first.perm_obj[0].misc==901 && first.perm_obj[0].ltime==initial_timer);
        fail_write=0;
        call(&admin,"*rpermobj 1 clear"); contains("Object slot 1 cleared and saved");
        check(!first.perm_obj[0].misc && !first.perm_obj[0].ltime && !first.perm_obj[0].interval);
        check(!memcmp(old_monsters,first.perm_mon,sizeof old_monsters));
        check(first.random[0]==9 && first.traffic==65);
    }
    {
        ctag occupied={0};
        char before_flags[sizeof first.flags];
        F_SET(&first,RNOKIL);
        memcpy(before_flags,first.flags,sizeof before_flags);
        call(&admin,"*rlevels"); contains("entry levels 0-0");
        previous_writes=writes;
        call(&admin,"*rlevels 8 3"); contains("Use *rlevels");
        call(&admin,"*rlevels 0 26"); contains("Use *rlevels");
        call(&admin,"*rlevels -1 10"); contains("Use *rlevels");
        call(&admin,"*rlevels 1 5 extra"); contains("Use *rlevels");
        call(&moderator,"*rlevels 3 10"); contains("Admin permission");
        call(&moderator,"*rflagset indoors on"); contains("Admin permission");
        occupied.crt=&visitor; first.first_ply=&occupied;
        call(&admin,"*rlevels 3 10"); contains("quiet room");
        call(&admin,"*rflagset indoors on"); contains("quiet room");
        first.first_ply=NULL;
        check(writes==previous_writes && !first.lolevel && !first.hilevel);
        fail_write=1;
        call(&admin,"*rlevels 3 10"); contains("not applied");
        check(!first.lolevel && !first.hilevel);
        fail_write=0;
        call(&admin,"*rlevels 3 10"); contains("entry levels 3-10 saved");
        check(first.lolevel==3 && first.hilevel==10);
        call(&admin,"*rlevels 5 0"); contains("entry levels 5-0 saved");
        check(first.lolevel==5 && !first.hilevel);
        call(&admin,"*rlevels 0 0"); contains("entry levels 0-0 saved");
        call(&admin,"*rflagset"); contains("indoors off");
        call(&admin,"*rflagset RNOKIL off"); contains("Use *rflagset");
        check(!memcmp(before_flags,first.flags,sizeof before_flags));
        fail_write=1;
        call(&admin,"*rflagset indoors on"); contains("not applied");
        check(!F_ISSET(&first,RNDOOR));
        fail_write=0;
        call(&admin,"*rflagset indoors on"); contains("indoors on saved");
        call(&admin,"*rflagset dark-night on"); contains("dark-night on saved");
        call(&admin,"*rflagset dark-always on"); contains("other darkness flag");
        check(F_ISSET(&first,RDARKN) && !F_ISSET(&first,RDARKR));
        call(&admin,"*rflagset dark-night off"); contains("dark-night off saved");
        call(&admin,"*rflagset dark-always on"); contains("dark-always on saved");
        call(&admin,"*rlevels 3 10"); contains("entry levels 3-10 saved");
        file=fopen(ROOMPATH "/r00010","rb"); assert(file);
        assert(!fseek(file,sizeof first.name+sizeof first.traffic+sizeof first.random+
            sizeof first.perm_mon+sizeof first.perm_obj,SEEK_SET));
        check(fgetc(file)==3 && fgetc(file)==10);
        { char flags[sizeof first.flags]; assert(fread(flags,sizeof flags,1,file)==1);
          check(!memcmp(flags,first.flags,sizeof flags)); }
        fclose(file);
        call(&admin,"*rflagset dark-always off"); contains("dark-always off saved");
        call(&admin,"*rflagset indoors off"); contains("indoors off saved");
        call(&admin,"*rlevels 0 0"); contains("entry levels 0-0 saved");
        check(!memcmp(first.flags,before_flags,sizeof before_flags));
    }
    call(&visitor,"*rdescribe Forbidden edit"); contains("Admin permission");
    fail_write = 1;
    call(&admin, "hbuild name Broken save"); contains("not applied");
    check(!strcmp(first.name, "The Hall of 42 Candles")); disk_name("The Hall of 42 Candles");
    call(&admin, "hbuild describe Failed description"); contains("not applied");
    check(!strcmp(first.long_desc, "The road is long and full of wonders.\n"));
    fail_write = 0;
    call(&admin, "*rbuild create 8999"); contains("Created room 8999");
    call(&admin, "hbuild create 8999"); contains("already exists");
    previous_writes = writes;
    call(&admin, "hbuild create 9000"); contains("exact syntax");
    call(&admin, "hbuild create -1"); contains("exact syntax");
    call(&admin, "hbuild create 20 extra"); contains("exact syntax");
    call(&admin, "hbuild create ../../out"); contains("exact syntax"); check(writes == previous_writes);
    memset(overlong, 'a', sizeof(overlong)); strcpy(overlong, "hbuild name ");
    memset(overlong + 12, 'a', 80); overlong[92] = 0;
    call(&admin, overlong); contains("1-79");
    call(&admin, "hbuild name Bad\033[31m"); contains("printable"); check(writes == previous_writes);
    call(&admin, "*link north 20"); contains("one-way");
    check(first.first_ext && first.first_ext->ext->room == 20 && !second.first_ext);
    {
        exit_ *e=first.first_ext->ext,before=*e,saved;
        ctag occupied={0};
        long initial_timer;
        call(&admin,"*xdoor north"); contains("plain passage");
        previous_writes=writes;
        call(&admin,"*xdoor east closable 60"); contains("does not exist");
        call(&admin,"*xdoor north closable 29"); contains("Use *xdoor");
        call(&admin,"*xdoor north closable 3601"); contains("Use *xdoor");
        call(&admin,"*xdoor north plain extra"); contains("Use *xdoor");
        call(&admin,"*xflagset north locked on"); contains("Use *xdoor");
        call(&moderator,"*xdoor north closable 60"); contains("Admin permission");
        occupied.crt=&visitor; first.first_ply=&occupied;
        call(&admin,"*xdoor north closable 60"); contains("quiet room");
        first.first_ply=NULL;
        e->key=7;
        call(&admin,"*xdoor north closable 60"); contains("protected");
        e->key=0;
        F_SET(e,XLOCKS);
        call(&admin,"*xflagset north secret on"); contains("protected");
        F_CLR(e,XLOCKS);
        e->room=RMAX;
        call(&admin,"*xdoor north closable 60"); contains("destination must also");
        e->room=20;
        check(writes==previous_writes && !memcmp(e,&before,sizeof before));
        fail_write=1;
        call(&admin,"*xdoor north closable 60"); contains("unchanged");
        check(first.first_ext->ext==e && !memcmp(e,&before,sizeof before));
        fail_write=0;
        call(&admin,"*xdoor north closable 60"); contains("closable door 60 seconds saved");
        check(F_ISSET(e,XCLOSS) && F_ISSET(e,XCLOSD) && e->ltime.interval==60 && e->ltime.ltime>0);
        initial_timer=e->ltime.ltime;
        call(&admin,"*xdoor north closable 120"); contains("closable door 120 seconds saved");
        check(e->ltime.ltime==initial_timer && e->ltime.interval==120);
        call(&admin,"*xflagset north secret on"); contains("secret on saved");
        check(F_ISSET(e,XSECRT) && e->ltime.ltime==initial_timer);
        file=fopen(ROOMPATH "/r00010","rb"); assert(file);
        assert(!fseek(file,-(long)sizeof saved,SEEK_END));
        assert(fread(&saved,sizeof saved,1,file)==1); fclose(file);
        check(!memcmp(&saved,e,sizeof saved));
        call(&admin,"*xdoor north plain"); contains("plain passage saved");
        check(!F_ISSET(e,XCLOSS) && !F_ISSET(e,XCLOSD) && F_ISSET(e,XSECRT));
        check(!e->ltime.interval && !e->ltime.ltime && !e->ltime.misc);
        call(&admin,"*xflagset north secret off"); contains("secret off saved");
        check(!memcmp(e,&before,sizeof before) && !second.first_ext);
    }
    call(&admin, "hbuild link north 10"); contains("already exists"); check(first.first_ext->ext->room == 20);
    fail_write = 1;
    call(&admin, "hbuild unlink north"); contains("unchanged"); check(first.first_ext != NULL);
    call(&admin, "hbuild link south 20"); contains("unchanged"); check(first.first_ext->next_tag == NULL);
    fail_write = 0;
    call(&admin, "*runlink north"); contains("removed and saved"); check(first.first_ext == NULL);
    call(&admin, "hbuild link south 8998"); contains("does not exist");
    call(&admin, "hbuild link south 8999"); contains("does not exist");
    call(&founder, "hbuild assign Visitor 8000"); contains("8000-8049 (50 rooms)");
    call(&visitor, "hbuild mine"); contains("Admin permission");
    call(&founder, "hbuild assign Modhero 8049 50"); contains("overlaps Visitor");
    call(&founder, "hbuild assign Modhero 8050 50"); contains("8050-8099");
    call(&founder, "hbuild assign Visitor 8980 50"); contains("count 1-500");
    call(&visitor, "hbuild create 8000"); contains("Admin permission");
    call(&visitor, "hbuild create 8049"); contains("Admin permission");
    call(&visitor, "hbuild create 8050"); contains("Admin permission");
    call(&visitor, "hbuild name Outside range"); contains("Admin permission");
    call(&visitor, "hdm restore"); contains("Admin permission");
    call(&visitor, "hdm goto 8000"); contains("Admin permission");
    call(&visitor, "hstaff whoami"); contains("role: player");
    check(hd_build_access(&visitor, 7999) == 0 && hd_build_access(&visitor, 8000) == 0);
    check(hd_build_access(&visitor, 8049) == 0 && hd_build_access(&visitor, 8050) == 0);
    call(&founder, "hbuild unassign Visitor"); contains("revoked immediately"); check(hd_build_access(&visitor, 8000) == 0);
    call(&admin, "hdm goto 20"); contains("Teleported Adminhero to room 20"); check(admin.parent_rom == &second);
    check(admin.class == MAGE && admin.level == 1);
    call(&admin, "hdm restore"); contains("Restored Adminhero"); check(admin.hpcur == 40 && admin.mpcur == 20);
    call(&admin, "hdm restore Visitor"); contains("Restored Visitor"); check(visitor.hpcur == 40);
    call(&admin,"hdm restore Ownerhero"); contains("protected");
    call(&owner, "hdm restore Visitor"); contains("Restored Visitor"); check(visitor.hpcur == 40);
    call(&owner, "hdm restore Realmkeeper"); contains("protected");
    call(&owner, "hdm bring Adminhero"); contains("Teleported Adminhero to room 10"); check(admin.parent_rom == &first);
    call(&founder, "hdm bring Ownerhero"); contains("protected");
    call(&owner, "hdm bring Nobody"); contains("online character");
    memset(&combat, 0, sizeof(combat)); admin.first_enm = &combat;
    call(&admin, "hdm goto 20"); contains("Finish combat"); check(admin.parent_rom == &first); admin.first_enm = NULL;
    memset(&monster, 0, sizeof(monster)); memset(&monster_tag, 0, sizeof(monster_tag));
    strcpy(combat.enemy, admin.name); monster.first_enm = &combat;
    monster_tag.crt = &monster; first.first_mon = &monster_tag;
    call(&admin, "hdm goto 20"); contains("Finish combat"); check(admin.parent_rom == &first);
    first.first_mon = NULL;
    F_SET(&admin, PALIAS); call(&admin, "hdm goto 20"); contains("possessing"); F_CLR(&admin, PALIAS);
    call(&founder, "hstaff audit"); contains("powertry");
    call(&founder, "hstaff revoke Adminhero"); contains("player role");
    call(&founder, "hbuild unassign Adminhero"); contains("revoked immediately");
    previous_writes = writes;
    call(&admin, "hbuild name No longer allowed"); contains("Admin permission"); check(writes == previous_writes);
    call(&admin, "*rtraffic 5"); contains("Admin permission"); check(first.traffic == 65 && writes == previous_writes);
    call(&admin,"*rspawn 1 0"); contains("Admin permission"); check(first.random[0]==9 && writes==previous_writes);
    call(&admin, "hdm restore"); contains("Admin permission"); check(admin.class == MAGE);
    call(&founder, "hstaff grant Adminhero admin");
    call(&founder, "hbuild assign Adminhero 10 11");
    assert(rename(ROOMPATH "/r00010", ROOMPATH "/original") == 0);
    assert(symlink("original", ROOMPATH "/r00010") == 0);
    call(&admin, "hbuild name Symlink forbidden"); contains("not applied"); check(writes == previous_writes);
    assert(unlink(ROOMPATH "/r00010") == 0); assert(rename(ROOMPATH "/original", ROOMPATH "/r00010") == 0);
    call(&visitor, "hbonus"); contains("No active bonus");
    check(hd_bonus_gold(100) == 100 && hd_bonus_xp(&visitor, 100) == 100);
    call(&visitor, "hbonus start both 1 1"); contains("permission required");
    call(&visitor, "hbonus stop"); contains("permission required");
    {
        creature *actors[] = {&moderator, &implementor, &admin, &founder};
        int factors[] = {5, 5, 20, 20}, durations[] = {60, 60, 1440, 1440};
        int i, j;
        char line[128];
        for (i = 0; i < 4; i++) {
            const char *invalid[] = {"hbonus start both 0 1", "hbonus start both 1 0",
                "hbonus start both 1.5 1", "hbonus start both -1 1", "hbonus start both 2 -1",
                "hbonus start both 2 1 extra", "hbonus start both 2 99999"};
            for (j = 0; j < (int)(sizeof(invalid)/sizeof(invalid[0])); j++) {
                call(actors[i], invalid[j]); contains("Moderators/Implementors: x1-x5");
                check(hd_bonus_gold(100) == 100 && hd_bonus_xp(&visitor, 100) == 100);
            }
            snprintf(line, sizeof(line), "hbonus start both %d 1", factors[i] + 1);
            call(actors[i], line); contains("Moderators/Implementors: x1-x5");
            snprintf(line, sizeof(line), "hbonus start both 1 %d", durations[i] + 1);
            call(actors[i], line); contains("Moderators/Implementors: x1-x5");
            call(actors[i], "hbonus start both 1 1"); contains("Bonus event started");
            call(&visitor, "hbonus"); contains("XP x1; monster gold x1; 1 minute");
            check(hd_bonus_gold(100) == 100 && hd_bonus_xp(&visitor, 100) == 100);
            call(actors[i], "hbonus stop"); contains("stopped");
            snprintf(line, sizeof(line), "hbonus start both %d %d", factors[i], durations[i]);
            call(actors[i], line); contains("Bonus event started");
            check(hd_bonus_gold(100) == 100 * factors[i] && hd_bonus_xp(&visitor, 100) == 100 * factors[i]);
            call(&founder, "hbonus start both 2 1"); contains("already active");
            call(actors[i], "hbonus stop"); contains("stopped");
        }
    }
    call(&moderator, "hbonus start both 5 60"); contains("started");
    call(&implementor, "hbonus stop"); contains("stopped");
    call(&implementor, "hbonus start both 5 60"); contains("started");
    call(&moderator, "hbonus stop"); contains("stopped");
    call(&admin, "hbonus start both 10 1440"); contains("started");
    call(&moderator, "hbonus stop"); contains("creator's rank or higher");
    call(&implementor, "hbonus stop"); contains("creator's rank or higher");
    check(hd_bonus_xp(&visitor, 100) == 1000);
    call(&founder, "hbonus stop"); contains("stopped");
    call(&implementor, "hbonus start both 5 1"); contains("started");
    clock_now += 59; check(hd_bonus_gold(100) == 500);
    clock_now++; check(hd_bonus_gold(100) == 100 && hd_bonus_xp(&visitor, 100) == 100);
    call(&founder, "hbonus start xp 20 1440"); contains("Bonus event started");
    check(hd_bonus_gold(100) == 100 && hd_bonus_xp(&visitor, 100) == 2000);
    call(&implementor, "hbonus stop"); contains("creator's rank or higher");
    visitor.experience = 2147483640L;
    check(hd_bonus_xp(&visitor, 100) == 7); check(hd_bonus_xp(&visitor, -1) == 0);
    visitor.experience = 0;
    call(&admin, "hbonus stop"); contains("stopped");
    call(&admin, "hbonus start gold 2 30"); contains("started");
    check(hd_bonus_xp(&visitor, 100) == 100 && hd_bonus_gold(100) == 200);
    check(hd_bonus_gold(2147483640L) == 2147483647L);
    memset(&money, 0, sizeof(money)); money.type = MONEY; money.value = 10;
    visitor.gold = 2147483640L; check(!hd_bonus_can_take_gold(&visitor, &money));
    money.value = 7; check(hd_bonus_can_take_gold(&visitor, &money));
    money.value = -1; check(!hd_bonus_can_take_gold(&visitor, &money));
    visitor.gold = 0;
    call(&admin, "hbonus stop");
    Tablesize = visitor.fd + 1;
    Ply[visitor.fd].ply = &visitor;
    call(&visitor,"hbonus alerts off"); contains("Bonus alerts off");
    call(&moderator,"*goldbonus 2 2"); check(!strstr(output,"###"));
    check(hd_bonus_gold(100)==200);
    call(&moderator,"*goldbonus stop");
    call(&visitor,"hbonus alerts"); contains("Bonus alerts off");
    call(&visitor,"hbonus alerts on"); contains("Bonus alerts on");
    F_SET(&visitor, PANSIC);
    call(&visitor, "*goldbonus 2 2"); contains("permission required");
    call(&moderator, "*goldbonus 2 2"); contains("\033[1;33m"); contains("### 2x goldbonus next 2 minutes! ###");
    call(&founder, "*expbonus 3 3"); contains("\033[1;31m"); contains("### 3x bonus experience next 3 minutes! ###");
    call(&moderator, "*expbonus 5 4"); contains("already active");
    call(&moderator, "hbonus stop"); contains("creator's rank or higher");
    check(hd_bonus_xp(&visitor, 100) == 300 && hd_bonus_gold(100) == 200);
    output[0] = 0; clock_now += 59; hd_bonus_tick(); check(!*output);
    clock_now++; hd_bonus_tick(); contains("### Last minute of goldbonus! ###");
    contains("### 3x experience bonus: 2 minutes remaining! ###");
    output[0] = 0; hd_bonus_tick(); check(!*output);
    clock_now += 60; hd_bonus_tick(); contains("Goldbonus has ended."); contains("Last minute of experience bonus!");
    check(hd_bonus_xp(&visitor, 100) == 300 && hd_bonus_gold(100) == 100);
    output[0] = 0; clock_now += 60; hd_bonus_tick(); contains("Experience bonus has ended.");
    output[0] = 0; hd_bonus_tick(); check(!*output);
    F_CLR(&visitor, PANSIC);
    call(&moderator, "*goldbonus 2 2"); contains("goldbonus"); check(!strstr(output, "\033"));
    call(&moderator, "*expbonus 2 2"); contains("bonus experience");
    call(&moderator, "*goldbonus stop"); contains("Goldbonus has ended.");
    check(hd_bonus_gold(100) == 100 && hd_bonus_xp(&visitor, 100) == 200);
    call(&moderator, "*expbonus stop"); contains("Experience bonus has ended.");
    /* Independent minute boundaries, missed ticks, mute and clock rollback. */
    call(&moderator,"*expbonus 2 5"); contains("next 5 minutes");
    clock_now += 30;
    call(&moderator,"*goldbonus 3 4"); contains("next 4 minutes");
    output[0]=0; clock_now += 29; hd_bonus_tick(); check(!*output);
    clock_now++; hd_bonus_tick(); contains("2x experience bonus: 4 minutes remaining");
    check(!strstr(output,"goldbonus"));
    output[0]=0; clock_now += 30; hd_bonus_tick(); contains("3x goldbonus: 3 minutes remaining");
    check(!strstr(output,"experience bonus"));
    output[0]=0; clock_now -= 30; hd_bonus_tick(); check(!*output);
    clock_now += 30; hd_bonus_tick(); check(!*output);
    /* Late heartbeat emits the current count only, not stale notices. */
    clock_now += 90; hd_bonus_tick();
    contains("2x experience bonus: 2 minutes remaining");
    contains("3x goldbonus: 2 minutes remaining");
    check(!strstr(output,"experience bonus: 3 minutes"));
    output[0]=0; hd_bonus_tick(); check(!*output);
    call(&visitor,"hbonus alerts off");
    output[0]=0; clock_now += 60; hd_bonus_tick(); check(!*output);
    call(&visitor,"hbonus alerts on");
    output[0]=0; hd_bonus_tick(); check(!*output);
    clock_now += 30; hd_bonus_tick(); contains("Goldbonus has ended.");
    check(!strstr(output,"Experience bonus has ended."));
    output[0]=0; clock_now += 30; hd_bonus_tick(); contains("Experience bonus has ended.");
    check(hd_bonus_gold(100)==100 && hd_bonus_xp(&visitor,100)==100);
    output[0]=0; hd_bonus_tick(); check(!*output);

    /* Migrate old independent V2 timers without replaying missed minutes. */
    file=fopen("hollowdeep-data/bonus.db","w"); assert(file);
    fprintf(file,"HOLLOWDEEP_BONUS 2 2 %lu 1 0 3 %lu 2 0\n",
            (unsigned long)(clock_now+180),(unsigned long)(clock_now+120));
    assert(!fclose(file));
    output[0]=0; hd_bonus_tick(); check(!*output);
    file=fopen("hollowdeep-data/bonus.db","r"); assert(file);
    assert(fgets(saved,sizeof saved,file)); assert(!fclose(file));
    check(!strncmp(saved,"HOLLOWDEEP_BONUS 3 ",19));
    check(hd_bonus_xp(&visitor,100)==200 && hd_bonus_gold(100)==300);
    clock_now += 60; hd_bonus_tick(); contains("2x experience bonus: 2 minutes remaining");
    contains("Last minute of goldbonus!");
    output[0]=0; hd_bonus_tick(); check(!*output);
    clock_now += 60; hd_bonus_tick(); contains("Last minute of experience bonus!");
    contains("Goldbonus has ended.");
    output[0]=0; clock_now += 60; hd_bonus_tick(); contains("Experience bonus has ended.");

    /* V1 combined records remain readable; a pending final warning survives. */
    file=fopen("hollowdeep-data/bonus.db","w"); assert(file);
    fprintf(file,"HOLLOWDEEP_BONUS 1 2 3 %lu 2\n",(unsigned long)(clock_now+60));
    assert(!fclose(file));
    output[0]=0; hd_bonus_tick(); contains("Last minute of experience bonus!");
    contains("Last minute of goldbonus!");
    output[0]=0; hd_bonus_tick(); check(!*output);
    clock_now += 60; hd_bonus_tick(); contains("Experience bonus has ended.");
    contains("Goldbonus has ended.");

    Tablesize = 0;
    /* Persisted role IDs must retain their limits after a fresh load. */
    {
        const char *bad[] = {"HOLLOWDEEP_BONUS 1 6 1 1800100000 1\n",
            "HOLLOWDEEP_BONUS 1 6 1 1800100000 4\n", "HOLLOWDEEP_BONUS 1 21 1 1800100000 2\n",
            "HOLLOWDEEP_BONUS 1 21 1 1800100000 3\n", "HOLLOWDEEP_BONUS 1 2 1 1800100000 5\n",
            "HOLLOWDEEP_BONUS 1 1 1 1800100000 0\n",
            "HOLLOWDEEP_BONUS 3 2 1800100000 1 0 1 0 0 0\n",
            "HOLLOWDEEP_BONUS 3 2 1800100000 1 1441 1 0 0 0\n",
            "HOLLOWDEEP_BONUS 3 1 0 0 1 1 0 0 0\n"};
        unsigned int i;
        for (i = 0; i < sizeof(bad)/sizeof(bad[0]); i++) {
            file = fopen("hollowdeep-data/bonus.db", "w"); assert(file); fputs(bad[i], file); fclose(file);
            check(hd_bonus_gold(100) == 100 && hd_bonus_xp(&visitor, 100) == 100);
            call(&founder, "hbonus stop"); contains("unavailable");
        }
    }
    call(&admin, "hstaff revoke Implhero"); contains("now has the player role");
    check(hd_staff_role(&implementor) == HD_ROLE_PLAYER);
    check(!hd_staff_can_read_game_log(&implementor) && !hd_staff_can_audit(&implementor));
    call(&implementor,"hbuild ranges"); contains("Admin permission");
    file = fopen("hollowdeep-data/bonus.db", "w"); assert(file); fputs("corrupt", file); fclose(file);
    check(hd_bonus_gold(100) == 100 && hd_bonus_xp(&visitor, 100) == 100);
    call(&founder, "hbonus stop"); contains("unavailable");
    assert(unlink("hollowdeep-data/bonus.db") == 0);
    assert(symlink("../outside", "hollowdeep-data/bonus.db") == 0);
    check(hd_bonus_gold(100) == 100); assert(unlink("hollowdeep-data/bonus.db") == 0);
    file = fopen("hollowdeep-data/builders.db", "w"); assert(file); fputs("corrupt", file); fclose(file);
    check(hd_build_access(&founder, 10) == -1);
    call(&founder, "hbuild name Corrupt ranges"); contains("unavailable"); check(writes == previous_writes);
    assert(unlink("hollowdeep-data/builders.db") == 0);
    call(&founder, "hbuild assign Adminhero 10 11");
    file = fopen("hollowdeep-data/staff.db", "r"); assert(file); saved_size = fread(saved, 1, sizeof(saved), file); fclose(file);
    file = fopen("hollowdeep-data/staff.db", "w"); assert(file); fputs("corrupt", file); fclose(file);
    call(&founder, "hdm restore"); contains("unavailable");
    call(&founder, "hbuild name Fail closed"); contains("unavailable"); check(writes == previous_writes);
    file = fopen("hollowdeep-data/staff.db", "w"); assert(file); assert(fwrite(saved, 1, saved_size, file) == saved_size); fclose(file);
    check(hd_staff_role(&admin) == HD_ROLE_ADMIN);
    assert(chmod("hollowdeep-data", 0500) == 0);
    call(&admin, "hbuild name Audit failed"); contains("audit storage"); check(writes == previous_writes);
    assert(chmod("hollowdeep-data", 0700) == 0);
    file = fopen(PLAYERPATH "/Adminhero", "r"); assert(file); assert(fgets(saved, sizeof(saved), file)); fclose(file);
    check(!strcmp(saved, "saved character sentinel"));
    printf("%d role-based builder and DM checks passed.\n", checks);
    free(first.long_desc);
    return 0;
}
