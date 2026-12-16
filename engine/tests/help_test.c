/* Use actual command names, permission storage and skill handlers. */
#include "mstruct.h"
#include "hollowdeep_help.h"
#include "hd_flags.h"
#include "hollowdeep_game.h"
#include "hollowdeep_staff.h"
#include "hollowdeep_ranges.h"
#include "test_tables.h"
#include <assert.h>
#include <stdarg.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/stat.h>
#include <unistd.h>

static char output[8][32768], viewed[256];
static creature players[5];
csparse Crt[CMAX];
osparse Obj[OMAX];
static int checks;
long hd_staff_test_now(void) { return 1800000000L; }
void print(int fd, const char *format, ...)
{
    va_list args;
    size_t used;
    assert(fd >= 0 && fd < 8);
    used = strlen(output[fd]);
    va_start(args, format);
    vsnprintf(output[fd] + used, sizeof(output[fd]) - used, format, args);
    va_end(args);
}
void view_file(int fd, int param, char *path)
{
    (void)fd; (void)param;
    snprintf(viewed, sizeof(viewed), "%s", path);
}
void broadcast(const char *format, ...) { (void)format; }
void output_buf(void) {}
void disconnect(int fd) { (void)fd; }
creature *find_who(char *name)
{
    int i;
    for (i = 0; i < 5; i++) if (!strcmp(players[i].name, name) && players[i].fd >= 0) return &players[i];
    return NULL;
}
#define check(ok) do { if (!(ok)) { fprintf(stderr, "Failed line %d: %s\n", __LINE__, #ok); exit(1); } checks++; } while (0)
static void has(int fd, const char *text)
{
    if (!strstr(output[fd], text)) { fprintf(stderr, "Missing %s in: %s\n", text, output[fd]); exit(1); }
    checks++;
}
static void run(creature *player, const char *text, int (*handler)(creature *, cmd *))
{
    cmd command;
    memset(&command, 0, sizeof(command));
    snprintf(command.fullstr, sizeof(command.fullstr), "%s", text);
    memset(output, 0, sizeof(output)); viewed[0] = 0;
    handler(player, &command);
}
static void character(creature *p, const char *name, int fd, int class_id)
{
    char path[256]; FILE *file;
    memset(p, 0, sizeof(*p)); strcpy(p->name, name);
    p->type = PLAYER; p->fd = fd; p->class = class_id; p->level = 1;
    snprintf(path, sizeof(path), "%s/%s", PLAYERPATH, name);
    file = fopen(path, "w"); assert(file); fputs("test saved account", file); assert(!fclose(file));
}
static void catalog_check(creature *player)
{
    char all[32768] = "", line[128], needle[128]; int page, i, j, seen;
    for (page = 1; page < 30; page++) {
        snprintf(line, sizeof(line), "help commands %d", page); run(player, line, help);
        if (strstr(output[player->fd], "Choose a page")) break;
        check(strlen(all) + strlen(output[player->fd]) < sizeof(all));
        strcat(all, output[player->fd]);
    }
    check(page < 30);
    for (i = 0; cmdlist[i].cmdno; i++) {
        seen = 0;
        for (j = 0; j < i; j++) if (!strcmp(cmdlist[i].cmdstr, cmdlist[j].cmdstr)) seen = 1;
        if (seen) continue;
        snprintf(needle, sizeof(needle), "  %s\n", cmdlist[i].cmdstr);
        if (((cmdlist[i].cmdno == 92 || cmdlist[i].cmdno == 93) &&
             hd_staff_rank(hd_staff_role(player)) < hd_staff_rank(HD_ROLE_ADMIN) &&
             !(hd_staff_role(player)==HD_ROLE_IMPLEMENTOR && !strcmp(cmdlist[i].cmdstr,"hbuild"))) ||
            (cmdlist[i].cmdno == HD_LOG_COMMAND && !hd_staff_can_read_game_log(player)) ||
            (cmdlist[i].cmdstr[0] == '*' && !hd_native_command_allowed(player, cmdlist[i].cmdno))) {
            check(!strstr(all, needle)); continue;
        }
        check(strstr(all, needle) != NULL);
        check(strstr(strstr(all, needle) + strlen(needle), needle) == NULL);
        snprintf(line, sizeof(line), "help %s", cmdlist[i].cmdstr); run(player, line, help);
        if (!viewed[0]) fprintf(stderr, "No page for %s: %s\n", line, output[player->fd]);
        check(viewed[0] != 0);
    }
}
int main(int argc, char **argv)
{
    creature *owner = &players[0], *admin = &players[1], *mod = &players[2], *visitor = &players[3], *impl = &players[4], before;
    FILE *file;
    assert(argc == 2 && !chdir(argv[1]) && !mkdir(PLAYERPATH, 0700));
    assert(!mkdir(MONPATH,0700));
    assert(!mkdir(ROOMPATH,0700));
    {
        room fixture={0};
        int empty[6]={0};
        fixture.rom_num=100; strcpy(fixture.name,"Reference fixture");
        fixture.random[0]=901; fixture.random[9]=901;
        fixture.perm_mon[2].misc=901; fixture.perm_obj[3].misc=912;
        file=fopen(ROOMPATH "/r00100","wb"); assert(file);
        assert(fwrite(&fixture,sizeof fixture,1,file)==1);
        assert(fwrite(empty,sizeof empty,1,file)==1); assert(!fclose(file));
        assert(!symlink("r00100",ROOMPATH "/r00101"));
        file=fopen(ROOMPATH "/r00102","wb"); assert(file);
        assert(fwrite(&fixture,10,1,file)==1); assert(!fclose(file));
        file=fopen(ROOMPATH "/r00103","wb"); assert(file);
        assert(fwrite(&fixture,sizeof fixture,1,file)==1);
        assert(fwrite(empty,sizeof empty,1,file)==1); assert(!fclose(file));
        fixture.rom_num=150;
        file=fopen(ROOMPATH "/r00150","wb"); assert(file);
        assert(fwrite(&fixture,sizeof fixture,1,file)==1);
        assert(fwrite(empty,sizeof empty,1,file)==1); assert(!fclose(file));
    }
    {
        creature fixture={0};
        fixture.type=MONSTER; fixture.level=3; fixture.hpmax=fixture.hpcur=24;
        fixture.experience=40; fixture.gold=8;
        fixture.ndice=1; fixture.sdice=4; fixture.thaco=18; fixture.numwander=1;
        strcpy(fixture.name,"Test shore crab"); strcpy(fixture.key[0],"crab");
        file=fopen(MONPATH "/m09","wb"); assert(file);
        assert(fseek(file,sizeof fixture,SEEK_SET)==0);
        assert(fwrite(&fixture,sizeof fixture,1,file)==1);
        assert(!fclose(file));
    }
    {
        object fixture={0};
        strcpy(fixture.name,"Test amber blade"); strcpy(fixture.key[0],"blade");
        fixture.value=123; fixture.ndice=2; fixture.sdice=6;
        fixture.type=SHARP; fixture.wearflag=WIELD; fixture.shotsmax=fixture.shotscur=20;
        file=fopen(OBJPATH "/o09","wb"); assert(file);
        assert(!fseek(file,sizeof fixture,SEEK_SET));
        assert(fwrite(&fixture,sizeof fixture,1,file)==1);
        memset(&fixture,0,sizeof fixture);
        assert(fwrite(&fixture,sizeof fixture,1,file)==1);
        assert(fwrite(&fixture,1,20,file)==20);
        assert(!fclose(file));
        assert(!symlink("o09",OBJPATH "/o08"));
    }
    character(owner, DMNAME, 1, DM); character(admin, "Adminhero", 2, FIGHTER);
    character(mod, "Modhero", 3, FIGHTER); character(visitor, "Visitor", 4, MAGE);
    character(impl, "Implhero", 5, FIGHTER);
    run(owner, "hstaff grant Adminhero admin", hstaff); has(1, "now has the admin role");
    run(admin, "hstaff grant Modhero mod", hstaff); has(2, "now has the mod role");
    run(admin, "hstaff grant Implhero implementor", hstaff); has(2, "now has the implementor role");
    catalog_check(visitor); catalog_check(owner); catalog_check(admin); catalog_check(mod); catalog_check(impl);
    run(visitor,"*mrefs 901 100",dmcommands); has(4,"Native DM required");
    run(admin,"*orefs 912 rooms 100",dmcommands); has(2,"Native DM required");
    run(owner,"*mrefs 901 100",dmcommands);
    has(1,"rooms 100-149"); has(1,"Room 100: wandering=2; permanent=1");
    has(1,"Matching records 1 | checked 1 | missing/empty 46 | unverified 3");
    has(1,"Next start: 150"); check(!strstr(output[1],"Room 150:"));
    run(owner,"*mrefs 901 150",dmcommands); has(1,"Room 150: wandering=2; permanent=1");
    run(owner,"*orefs 912 rooms 100",dmcommands); has(1,"Room 100: wandering=0; permanent=1");
    run(owner,"*orefs 911 rooms 100",dmcommands); has(1,"Matching records 0");
    has(1,"Not a complete reference or rename audit");
    run(owner,"*mrefs 901 0",dmcommands); has(1,"Use *mrefs");
    run(owner,"*mrefs 901 9000",dmcommands); has(1,"Use *mrefs");
    run(owner,"*orefs 912 other 100",dmcommands); has(1,"Use *mrefs");
    run(owner,"*mrefs 901 8999",dmcommands); has(1,"End of this source range");
    check(!Crt[901].crt && !Obj[912].obj);
    check(hd_native_command_allowed(owner,264)); check(!hd_native_command_allowed(admin,264));
    {
        hd_bank bank;
        const char *k;
        unsigned bit;
        room r = {0};
        object obj = {0};
        creature mob = {0};
        exit_ ex = {0};
        otag ot = {NULL, &obj};
        ctag mt = {NULL, &mob};
        xtag xt = {NULL, &ex};
        for (k = "OMPRX"; *k; ++k) {
            check(hd_bank_read(&bank, *k, "123") && !hd_bit(&bank, 256));
            for (bit = 1; bit <= 256; ++bit) check(hd_bank_update(*k, "123", bit, 1));
            check(hd_bank_read(&bank, *k, "123"));
            for (bit = 1; bit <= 256; ++bit) check(hd_bit(&bank, bit));
            check(hd_bank_update(*k, "123", 1, 0) && hd_bank_read(&bank, *k, "123"));
            check(!hd_bit(&bank, 1) && hd_bit(&bank, 2) && hd_bit(&bank, 256));
        }
        check(!hd_bank_update('P', "../bad", 1, 1));
        check(!hd_bank_update('P', "bad", 0, 1) && !hd_bank_update('P', "bad", 257, 1));
        file = fopen(HD_FLAG_ROOT "/P-bad", "w"); assert(file); fputs("broken",file); assert(!fclose(file));
        check(!hd_bank_update('P', "bad", 1, 1));
        check(!symlink("P-bad", HD_FLAG_ROOT "/P-link") && !hd_bank_update('P',"link",1,1));
        run(visitor, "*flags info OLUCKY", dmcommands); check(!*output[4]);
        run(mod, "*flags search fire", dmcommands); has(3,"RFIRER");
        run(mod, "*rflags here", dmcommands); has(3,"Native DM required");
        run(owner, "*flags info olucky", dmcommands); has(1,"O 45 OLUCKY");
        run(owner, "*oflags 4", dmcommands); has(1,"Page 4/5");
        run(owner, "*mflags 6", dmcommands); has(1,"Choose a page");
        run(owner, "*flags info soulbound", dmcommands); has(1,"O ext1 SOULBOUND");
        owner->parent_rom = &r; owner->first_obj = &ot; r.first_mon = &mt; r.first_ext = &xt;
        strcpy(obj.key[0],"sword"); strcpy(mob.key[0],"orc"); strcpy(ex.name,"east");
        F_SET(&r,RTRAIN+2); F_SET(&obj,OLUCKY); F_SET(&mob,MROBOT); F_SET(&ex,XPMONK);
        run(owner,"*rflags here",dmcommands); has(1,"R 4-7 RTRAIN");
        run(owner,"*oflags sword",dmcommands); has(1,"OLUCKY");
        run(owner,"*mflags orc",dmcommands); has(1,"MROBOT");
        run(owner,"*xflags east",dmcommands); has(1,"XPMONK");
        check(hd_bank_update('P',owner->name,HD_MUTE_BONUS,1));
        run(owner,"*pflags self",dmcommands); has(1,"MUTE_BONUS");
        run(owner,"*cflags player",dmcommands); has(1,"MUTE_BONUS");
        run(owner,"*cflags monster orc",dmcommands); has(1,"MROBOT");
        run(mod,"*cflags monster orc",dmcommands); has(3,"Native DM required");
        /* Inspect actual native room/entity structures without mutating them. */
        {
            room room_before;
            creature mob_before;
            object object_before;
            ctag second_mob={NULL,&mob};
            r.rom_num=1000; strcpy(r.name,"Inspection square");
            r.traffic=55; r.random[0]=901; r.perm_mon[0].misc=903;
            r.perm_mon[0].interval=340;
            ex.room=1002;
            mob.type=MONSTER; strcpy(mob.name,"Shore orc"); mob.level=4;
            mob.hpcur=12; mob.hpmax=20; mob.experience=40; mob.gold=8;
            mob.ndice=1; mob.sdice=4;
            strcpy(obj.name,"Steel sword"); obj.type=SHARP; obj.sdice=8; obj.value=25;
            r.first_obj=&ot;
            room_before=r; mob_before=mob; object_before=obj;
            run(owner,"*rcheck",dmcommands); has(1,"ROOM CHECK #1000"); has(1,"Traffic 55%"); has(1,"template 903"); has(1,"Exit east -> 1002");
            run(owner,"*rspawns",dmcommands); has(1,"SPAWN CHECK #1000"); has(1,"Traffic 55%"); has(1,"901"); has(1,"template 903"); has(1,"340 seconds");
            run(owner,"*rspawns here",dmcommands); has(1,"SPAWN CHECK #1000");
            run(mod,"*rspawns",dmcommands); has(3,"Native DM required");
            run(owner,"*rspawns edit",dmcommands); has(1,"Use *rcheck");
            run(owner,"*mtemplate 901",dmcommands); has(1,"MONSTER TEMPLATE #901"); has(1,"Test shore crab"); has(1,"XP 40 | Gold 8");
            run(owner,"*mtemplate 902",dmcommands); has(1,"unavailable or invalid");
            run(owner,"*mtemplate 0",dmcommands); has(1,"Use *mtemplate");
            run(mod,"*mtemplate 901",dmcommands); has(3,"Native DM required");
            run(owner,"*otemplate 901",dmcommands); has(1,"OBJECT TEMPLATE #901"); has(1,"Test amber blade"); has(1,"Value 123 gold");
            run(owner,"*otemplate 902",dmcommands); has(1,"unavailable or invalid");
            run(owner,"*otemplate 903",dmcommands); has(1,"unavailable or invalid");
            run(owner,"*otemplate 899",dmcommands); has(1,"unavailable or invalid");
            run(owner,"*otemplate 0",dmcommands); has(1,"Use *otemplate");
            run(owner,"*otemplate 1000",dmcommands); has(1,"Use *otemplate");
            run(mod,"*otemplate 901",dmcommands); has(3,"Native DM required");
            {
                creature cached, disk, expected;
                object cached_item, disk_item, expected_item;
                FILE *record_file;
                record_file=fopen(MONPATH "/m09","rb"); assert(record_file);
                assert(!fseek(record_file,sizeof cached,SEEK_SET));
                assert(fread(&cached,sizeof cached,1,record_file)==1); fclose(record_file);
                expected=cached; Crt[901].crt=&cached;
                run(admin,"*mset 901 hp 80 apply",dmcommands); has(2,"owner role required");
                run(owner,"*mset 901 hp 80",dmcommands); has(1,"PREVIEW ONLY");
                check(!memcmp(&cached,&expected,sizeof cached));
                run(owner,"*mtemplate 901",dmcommands); has(1,"HP 24/24");
                run(owner,"*mset 901 hp 2001 apply",dmcommands); has(1,"Use *mset");
                cached.hpmax=25;
                run(owner,"*mset 901 hp 80 apply",dmcommands); has(1,"Cached template differs");
                check(cached.hpmax==25 && cached.hpcur==24); cached.hpmax=24;
                run(owner,"*mset 901 hp 80 apply",dmcommands); has(1,"Template stat saved");
                expected.hpmax=expected.hpcur=80;
                check(!memcmp(&cached,&expected,sizeof cached));
                record_file=fopen(MONPATH "/m09","rb"); assert(record_file);
                assert(!fseek(record_file,sizeof disk,SEEK_SET));
                assert(fread(&disk,sizeof disk,1,record_file)==1); fclose(record_file);
                check(!memcmp(&disk,&expected,sizeof disk));
                run(owner,"*mset 901 hp 80 apply",dmcommands); has(1,"unchanged");
                run(owner,"*mtemplate 901",dmcommands); has(1,"HP 80/80");
                Crt[901].crt=NULL;
                record_file=fopen(OBJPATH "/o09","rb"); assert(record_file);
                assert(!fseek(record_file,sizeof cached_item,SEEK_SET));
                assert(fread(&cached_item,sizeof cached_item,1,record_file)==1); fclose(record_file);
                expected_item=cached_item; Obj[901].obj=&cached_item;
                run(owner,"*oset 901 value 250 apply",dmcommands); has(1,"original table unchanged");
                check(!memcmp(&cached_item,&expected_item,sizeof cached_item));
                assert(!truncate(OBJPATH "/o09",3*sizeof(object)));
                run(owner,"*oset 901 value 250",dmcommands); has(1,"PREVIEW ONLY");
                run(owner,"*otemplate 901",dmcommands); has(1,"Value 123 gold");
                assert(!chmod(OBJPATH "/o09",0666));
                run(owner,"*oset 901 value 250 apply",dmcommands); has(1,"original table unchanged");
                assert(!chmod(OBJPATH "/o09",0600));
                run(owner,"*oset 901 sdice 0 apply",dmcommands); has(1,"Positive damage dice");
                run(owner,"*oset 901 value 250 apply",dmcommands); has(1,"Template stat saved");
                expected_item.value=250;
                check(!memcmp(&cached_item,&expected_item,sizeof cached_item));
                record_file=fopen(OBJPATH "/o09","rb"); assert(record_file);
                assert(!fseek(record_file,sizeof disk_item,SEEK_SET));
                assert(fread(&disk_item,sizeof disk_item,1,record_file)==1);
                check(!memcmp(&disk_item,&expected_item,sizeof disk_item));
                assert(fread(&disk_item,sizeof disk_item,1,record_file)==1);
                { object empty={0}; check(!memcmp(&disk_item,&empty,sizeof empty)); }
                fclose(record_file);
                run(owner,"*otemplate 901",dmcommands); has(1,"Value 250 gold");
                Obj[901].obj=NULL;
            }
            {
                creature saved_m, original_m, cache_guard={0};
                object saved_o, original_o;
                FILE *rf;
                /* Extend only the synthetic fixture, leaving actual engine
                 * creation limited to already allocated zero records. */
                assert(!truncate(MONPATH "/m09",20*sizeof(creature)));
                rf=fopen(MONPATH "/m09","r+b"); assert(rf);
                assert(!fseek(rf,4*sizeof(creature),SEEK_SET)); assert(fputc(1,rf)==1); fclose(rf);
                assert(!truncate(OBJPATH "/o09",20*sizeof(object)));
                rf=fopen(MONPATH "/m09","rb"); assert(rf);
                assert(!fseek(rf,sizeof original_m,SEEK_SET));
                assert(fread(&original_m,sizeof original_m,1,rf)==1); fclose(rf);
                rf=fopen(OBJPATH "/o09","rb"); assert(rf);
                assert(!fseek(rf,sizeof original_o,SEEK_SET));
                assert(fread(&original_o,sizeof original_o,1,rf)==1); fclose(rf);
                run(admin,"*mcreate 910 harbor-crab apply",dmcommands); has(2,"owner role required");
                run(owner,"*mcreate 910 harbor-crab",dmcommands); has(1,"PREVIEW ONLY");
                run(owner,"*mtemplate 910",dmcommands); has(1,"unavailable or invalid");
                run(owner,"*mcreate 901 overwritten apply",dmcommands); has(1,"not a verified empty");
                run(owner,"*mcreate 904 truncated-data apply",dmcommands); has(1,"not a verified empty");
                run(owner,"*mcreate 899 bad-link apply",dmcommands); has(1,"not a verified empty");
                run(owner,"*mcreate 950 outside apply",dmcommands); has(1,"not a verified empty");
                Crt[910].crt=&cache_guard;
                run(owner,"*mcreate 910 harbor-crab apply",dmcommands); has(1,"not a verified empty");
                Crt[910].crt=NULL;
                run(owner,"*mcreate 910 bad--name apply",dmcommands); has(1,"*mcreate <id>");
                run(owner,"*mcreate 910 harbor-crab apply",dmcommands); has(1,"Template 910 created and saved");
                check(!Crt[910].crt);
                run(owner,"*mtemplate 910",dmcommands); has(1,"harbor crab"); has(1,"HP 12/12");
                run(owner,"*mcreate 910 cannot-overwrite apply",dmcommands); has(1,"not a verified empty");
                run(owner,"*mcopy 901 911 test-shore-crab apply",dmcommands); has(1,"different name");
                run(owner,"*mcopy 901 911 harbor-crawler apply",dmcommands); has(1,"Template 911 created and saved");
                rf=fopen(MONPATH "/m09","rb"); assert(rf);
                assert(!fseek(rf,11*sizeof saved_m,SEEK_SET));
                assert(fread(&saved_m,sizeof saved_m,1,rf)==1);
                check(saved_m.hpmax==80 && saved_m.hpcur==80 && saved_m.experience==40);
                check(saved_m.type==MONSTER && saved_m.fd==-1 && !saved_m.first_obj && !saved_m.parent_rom && !saved_m.first_tlk);
                check(!strcmp(saved_m.name,"harbor crawler") && !strcmp(saved_m.key[0],"harbor"));
                assert(!fseek(rf,sizeof saved_m,SEEK_SET));
                assert(fread(&saved_m,sizeof saved_m,1,rf)==1); fclose(rf);
                check(!memcmp(&saved_m,&original_m,sizeof saved_m));
                run(owner,"*ocreate 910 armor bronze-mail",dmcommands); has(1,"PREVIEW ONLY");
                run(owner,"*otemplate 910",dmcommands); has(1,"unavailable or invalid");
                run(owner,"*ocreate 910 armor bronze-mail apply",dmcommands); has(1,"Template 910 created and saved");
                run(owner,"*ocreate 912 weapon bronze-sabre apply",dmcommands); has(1,"Template 912 created and saved");
                run(owner,"*ocopy 901 911 bronze-cutlass apply",dmcommands); has(1,"Template 911 created and saved");
                rf=fopen(OBJPATH "/o09","rb"); assert(rf);
                assert(!fseek(rf,10*sizeof saved_o,SEEK_SET));
                assert(fread(&saved_o,sizeof saved_o,1,rf)==1);
                check(saved_o.type==ARMOR && saved_o.wearflag==BODY && saved_o.armor==1);
                assert(fread(&saved_o,sizeof saved_o,1,rf)==1);
                check(saved_o.type==SHARP && saved_o.wearflag==WIELD && saved_o.value==250 && saved_o.sdice==6);
                check(!saved_o.first_obj && !saved_o.parent_crt && !saved_o.parent_rom && !saved_o.parent_obj);
                check(!strcmp(saved_o.name,"bronze cutlass"));
                assert(!fseek(rf,sizeof saved_o,SEEK_SET));
                assert(fread(&saved_o,sizeof saved_o,1,rf)==1); fclose(rf);
                check(!memcmp(&saved_o,&original_o,sizeof saved_o));
                check(!Obj[910].obj && !Obj[911].obj && !Obj[912].obj);
                {
                    creature base_m, cached_m, expected_m;
                    object base_o, cached_o, expected_o;
                    rf=fopen(MONPATH "/m09","rb"); assert(rf);
                    assert(!fseek(rf,10*sizeof base_m,SEEK_SET));
                    assert(fread(&base_m,sizeof base_m,1,rf)==1); fclose(rf);
                    cached_m=base_m; expected_m=base_m; Crt[910].crt=&cached_m;
                    rf=fopen(OBJPATH "/o09","rb"); assert(rf);
                    assert(!fseek(rf,12*sizeof base_o,SEEK_SET));
                    assert(fread(&base_o,sizeof base_o,1,rf)==1); fclose(rf);
                    cached_o=base_o; expected_o=base_o; Obj[912].obj=&cached_o;
                    run(owner,"*mset 910 strength 14",dmcommands); has(1,"PREVIEW ONLY");
                    check(!memcmp(&cached_m,&base_m,sizeof base_m));
                    run(owner,"*mset 910 strength 19 apply",dmcommands); has(1,"Use *mset");
                    run(admin,"*mset 910 strength 14 apply",dmcommands); has(2,"owner role required");
                    run(owner,"*mset 910 strength 14 apply",dmcommands); has(1,"Template stat saved");
                    expected_m.strength=14; base_m.strength=14;
                    check(!memcmp(&cached_m,&expected_m,sizeof cached_m));
                    run(owner,"*oset 912 durability 100",dmcommands); has(1,"PREVIEW ONLY");
                    check(!memcmp(&cached_o,&base_o,sizeof base_o));
                    run(owner,"*oset 912 durability 0 apply",dmcommands); has(1,"Use *oset");
                    run(owner,"*oset 911 durability 100 apply",dmcommands); has(1,"verified ordinary equipment");
                    run(owner,"*oset 912 durability 100 apply",dmcommands); has(1,"Template stat saved");
                    expected_o.shotscur=expected_o.shotsmax=100;
                    base_o.shotscur=base_o.shotsmax=100;
                    check(!memcmp(&cached_o,&expected_o,sizeof cached_o));
                    run(admin,"*mdescribe 910 apply Forbidden.",dmcommands); has(2,"owner role required");
                    run(owner,"*mdescribe 910 preview A small crab scuttles along the wet rocks.",dmcommands); has(1,"PREVIEW ONLY");
                    check(!memcmp(&cached_m,&base_m,sizeof base_m));
                    run(owner,"*mdescribe 910",dmcommands); has(1,"(empty)");
                    run(owner,"*mdescribe 910 apply Bad % text.",dmcommands); has(1,"Use *mdescribe");
                    strcpy(cached_m.description,"Other");
                    run(owner,"*mdescribe 910 apply A little crab.",dmcommands); has(1,"Cached template differs");
                    cached_m=base_m;
                    run(owner,"*mdescribe 910 apply A small crab scuttles along the wet rocks.",dmcommands); has(1,"Template detail saved");
                    strcpy(expected_m.description,"A small crab scuttles along the wet rocks.");
                    check(!memcmp(&cached_m,&expected_m,sizeof cached_m));
                    run(owner,"*mdescribe 910",dmcommands); has(1,"A small crab scuttles along the wet rocks.");
                    run(owner,"*odescribe 912 preview A Bronze Sabre.",dmcommands); has(1,"PREVIEW ONLY");
                    check(!memcmp(&cached_o,&base_o,sizeof cached_o));
                    run(owner,"*odescribe 912 apply A Bronze Sabre.",dmcommands); has(1,"Template detail saved");
                    strcpy(expected_o.description,"A Bronze Sabre.");
                    check(!memcmp(&cached_o,&expected_o,sizeof cached_o));
                    run(owner,"*mloot 910",dmcommands); has(1,"Slot 1 is protected");
                    run(owner,"*mloot 910 1 912 apply",dmcommands); has(1,"Use *mloot");
                    run(owner,"*mloot 910 2 911 apply",dmcommands); has(1,"marked or special loot");
                    run(owner,"*mloot 910 2 912",dmcommands); has(1,"PREVIEW ONLY");
                    check(cached_m.carry[1]==0);
                    run(owner,"*mloot 910 2 912 apply",dmcommands); has(1,"Template detail saved");
                    expected_m.carry[1]=912;
                    check(!memcmp(&cached_m,&expected_m,sizeof cached_m));
                    run(owner,"*mloot 910 3 912 apply",dmcommands); has(1,"Duplicate loot IDs");
                    run(owner,"*mloot 910",dmcommands); has(1,"Slot 2: 912 bronze sabre");
                    run(owner,"*orefs 912 carry 900",dmcommands); has(1,"Monster 910: carry slots 2-10=1; slot 1 raw match=0");
                    has(1,"Slot 1 may be a fleeing threshold");
                    run(owner,"*mloot 910 2 0 apply",dmcommands); has(1,"Template detail saved");
                    run(owner,"*orefs 912 carry 900",dmcommands); has(1,"Matching records 0");
                    expected_m.carry[1]=0;
                    check(!memcmp(&cached_m,&expected_m,sizeof cached_m));
                    rf=fopen(MONPATH "/m09","rb"); assert(rf);
                    assert(!fseek(rf,10*sizeof saved_m,SEEK_SET));
                    assert(fread(&saved_m,sizeof saved_m,1,rf)==1); fclose(rf);
                    check(!memcmp(&saved_m,&expected_m,sizeof saved_m));
                    rf=fopen(OBJPATH "/o09","rb"); assert(rf);
                    assert(!fseek(rf,12*sizeof saved_o,SEEK_SET));
                    assert(fread(&saved_o,sizeof saved_o,1,rf)==1); fclose(rf);
                    check(!memcmp(&saved_o,&expected_o,sizeof saved_o));
                    run(admin,"*mbehavior 910 aggression on apply",dmcommands); has(2,"owner role required");
                    run(owner,"*mbehavior 910",dmcommands); has(1,"aggression off");
                    run(owner,"*mbehavior 910 aggression on",dmcommands); has(1,"PREVIEW ONLY");
                    check(!memcmp(&cached_m,&expected_m,sizeof cached_m));
                    run(owner,"*mbehavior 910 roaming on apply",dmcommands); has(1,"Movement enabling is deferred");
                    run(owner,"*mbehavior 910 follow on apply",dmcommands); has(1,"Movement enabling is deferred");
                    F_SET(&cached_m,MFOLLO);
                    run(owner,"*mbehavior 910 aggression on apply",dmcommands); has(1,"Cached template differs");
                    cached_m=expected_m;
                    run(owner,"*mbehavior 910 aggression on apply",dmcommands); has(1,"Template detail saved");
                    F_SET(&expected_m,MAGGRE);
                    check(!memcmp(&cached_m,&expected_m,sizeof cached_m));
                    /* Seed only the synthetic saved record with movement
                     * flags to exercise their supported disabling path. */
                    F_SET(&expected_m,MMOBIL); F_SET(&expected_m,MFOLLO);
                    rf=fopen(MONPATH "/m09","r+b"); assert(rf);
                    assert(!fseek(rf,10*sizeof saved_m,SEEK_SET));
                    assert(fwrite(&expected_m,sizeof expected_m,1,rf)==1); fclose(rf);
                    cached_m=expected_m;
                    run(owner,"*mbehavior 910 roaming off",dmcommands); has(1,"PREVIEW ONLY");
                    check(!memcmp(&cached_m,&expected_m,sizeof cached_m));
                    run(owner,"*mbehavior 910 roaming off apply",dmcommands); has(1,"Template detail saved");
                    F_CLR(&expected_m,MMOBIL);
                    run(owner,"*mbehavior 910 follow off apply",dmcommands); has(1,"Template detail saved");
                    F_CLR(&expected_m,MFOLLO);
                    check(!memcmp(&cached_m,&expected_m,sizeof cached_m));
                    run(owner,"*mbehavior 910",dmcommands); has(1,"aggression on | roaming off | follow off");
                    rf=fopen(MONPATH "/m09","rb"); assert(rf);
                    assert(!fseek(rf,10*sizeof saved_m,SEEK_SET));
                    assert(fread(&saved_m,sizeof saved_m,1,rf)==1); fclose(rf);
                    check(!memcmp(&saved_m,&expected_m,sizeof saved_m));
                    {
                        object armor,expected_armor;
                        rf=fopen(OBJPATH "/o09","rb"); assert(rf);
                        assert(!fseek(rf,10*sizeof armor,SEEK_SET));
                        assert(fread(&armor,sizeof armor,1,rf)==1); fclose(rf);
                        expected_armor=armor; Obj[910].obj=&armor;
                        run(mod,"*owearslot 910 head apply",dmcommands); has(3,"owner role required");
                        run(owner,"*owearslot 910",dmcommands); has(1,"wear slot body");
                        run(owner,"*owearslot 910 head",dmcommands); has(1,"PREVIEW ONLY");
                        check(!memcmp(&armor,&expected_armor,sizeof armor));
                        run(owner,"*owearslot 910 ring apply",dmcommands); has(1,"Use *owearslot");
                        run(owner,"*owearslot 912 head apply",dmcommands); has(1,"ordinary single-slot armor");
                        armor.wearflag=LEGS;
                        run(owner,"*owearslot 910 head apply",dmcommands); has(1,"Cached template differs");
                        armor=expected_armor;
                        run(owner,"*owearslot 910 head apply",dmcommands); has(1,"Template detail saved");
                        expected_armor.wearflag=HEAD;
                        check(!memcmp(&armor,&expected_armor,sizeof armor));
                        rf=fopen(OBJPATH "/o09","rb"); assert(rf);
                        assert(!fseek(rf,10*sizeof saved_o,SEEK_SET));
                        assert(fread(&saved_o,sizeof saved_o,1,rf)==1); fclose(rf);
                        check(!memcmp(&saved_o,&expected_armor,sizeof saved_o));
                        run(owner,"*owearslot 910",dmcommands); has(1,"wear slot head");
                        Obj[910].obj=NULL;
                    }
                    Crt[910].crt=NULL; Obj[912].obj=NULL;
                }
            }
            run(owner,"*activec",dmcommands); has(1,"Shore orc"); has(1,"HP 12/20");
            run(owner,"*mcheck orc",dmcommands); has(1,"XP 40 | Gold 8");
            run(owner,"*activeo",dmcommands); has(1,"Steel sword"); has(1,"ground"); has(1,"carried");
            run(owner,"*ocheck sword",dmcommands); has(1,"Multiple or incomplete");
            run(owner,"*ocheck sword 2",dmcommands); has(1,"Steel sword"); has(1,"carried"); has(1,"Value 25 gold");
            run(owner,"*ocheck sword 3",dmcommands); has(1,"No matching local");
            run(owner,"*activeo 99",dmcommands); has(1,"Choose a page");
            run(owner,"*mcheck orc 0",dmcommands); has(1,"Use *rcheck");
            run(mod,"*rcheck",dmcommands); has(3,"Native DM required");
            run(admin,"*activec",dmcommands); has(2,"Native DM required");
            run(visitor,"*ocheck sword",dmcommands); has(4,"Native DM required");
            check(!memcmp(&r,&room_before,sizeof r)); check(!memcmp(&mob,&mob_before,sizeof mob));
            check(!memcmp(&obj,&object_before,sizeof obj));
            mt.next_tag=&second_mob;
            run(owner,"*mcheck orc",dmcommands); has(1,"Multiple or incomplete");
            run(owner,"*mcheck orc 2",dmcommands); has(1,"Shore orc");
            mt.next_tag=NULL;
        }
        owner->parent_rom = NULL; owner->first_obj = NULL;
    }
    run(visitor, "help log", help); check(!viewed[0]);
    run(mod, "help log", help); check(strstr(viewed, "help.246") != NULL);
    run(impl, "help log", help); check(strstr(viewed,"help.246")!=NULL);
    run(impl, "help hbuild", help); check(strstr(viewed,"help.92")!=NULL);
    run(impl, "help hdm", help); check(!viewed[0]);
    run(visitor, "help hbuild", help); check(!viewed[0]);
    run(admin, "help hbuild", help); check(strstr(viewed, "help.92") != NULL);
    run(visitor, "help wave", help); check(strstr(viewed, "help.100") != NULL);
    run(visitor, "help spell", help); check(strstr(viewed, "help.91") != NULL);
    run(visitor, "help spells", help); check(strstr(viewed, "spellfile") != NULL);
    run(visitor, "help search STAFF", help); has(4, "hstaffclan");
    run(visitor, "help search zzzzzzz", help); has(4, "No matching commands");
    run(visitor, "help commands 0", help); has(4, "help [command]");
    run(visitor, "help commands -1", help); has(4, "help [command]");
    run(visitor, "help commands 9999", help); has(4, "Choose a page");
    run(visitor, "help ../../staff.db", help); check(!viewed[0]);
    run(visitor, "help *memory", help); check(!viewed[0]);
    check(!hd_native_command_allowed(visitor, 149));
    before = *visitor; visitor->class = CARETAKER;
    check(hd_native_command_allowed(visitor, 149)); check(!hd_native_command_allowed(visitor, 148));
    *visitor = before;
    check(!hd_native_command_allowed(owner, 113));
    run(owner, "hstaff grant Visitor owner", hstaff);
    check(!hd_native_command_allowed(visitor, 149));
    run(visitor, "dmcommands", dmcommands); has(4, "x1-x20"); has(4, "Native * commands require");
    run(owner, "hstaff revoke Visitor", hstaff);
    run(visitor, "dmcommands", dmcommands); has(4, "No staff or DM powers assigned");
    run(impl, "dmcommands", dmcommands); has(5, "x1-x5, 1-60"); has(5,"hstaff audit"); has(5,"hbuild assign"); has(5,"log [sessions|deaths]"); check(!strstr(output[5],"hdm bring"));
    run(admin, "dmcommands", dmcommands); has(2, "x1-x20, 1-1440"); has(2,"hbuild assign"); has(2,"hdm bring");
    F_SET(owner, PANSIC);
    run(owner, "dmcommands native", dmcommands); has(1, "NATIVE DM COMMANDS");
    has(1, "Total DM commands:"); has(1, "*goldbonus"); has(1, "*expbonus"); has(1, "\033[36m");
    F_CLR(owner, PANSIC);
    check(hd_native_command_allowed(owner,261)); check(!hd_native_command_allowed(admin,261));
    check(hd_native_command_allowed(owner,262)); check(!hd_native_command_allowed(admin,262));
    check(hd_native_command_allowed(owner,263)); check(!hd_native_command_allowed(admin,263));
    admin->class=DM;
    check(hd_native_command_allowed(admin,262) && hd_native_command_allowed(admin,263));
    run(admin,"*mset 910 strength 15",dmcommands); has(2,"PREVIEW ONLY");
    run(admin,"*mset 910 strength 15 apply",dmcommands); has(2,"Template stat saved");
    run(admin,"*mtemplate 910",dmcommands); has(2,"STR 15");
    admin->class=FIGHTER;
    run(owner,"*dmhelp mset",dmcommands); check(strstr(viewed,"help.262")!=NULL);
    check(hd_native_command_allowed(admin,92)); check(!hd_native_command_allowed(mod,92));
    check(hd_native_command_allowed(mod,89)); check(!hd_native_command_allowed(visitor,89));
    run(owner,"*dm all",dmcommands); has(1,"AVAILABLE DM HELP FILES"); has(1,"*rcheck"); has(1,"*rbuild");
    run(owner,"*dmhelp rcheck",dmcommands); check(strstr(viewed,"help.261")!=NULL);
    run(owner,"*dmhelp *link",dmcommands); check(strstr(viewed,"help.92")!=NULL);
    run(mod,"*dmhelp shutdown",dmcommands); has(3,"No matching DM help"); check(!viewed[0]);
    run(mod,"*dmhelp rcheck",dmcommands); has(3,"No matching DM help");
    run(visitor,"*dm all",dmcommands); check(!*output[4]);
    run(admin,"*dm all",dmcommands); has(2,"*rbuild"); has(2,"*boot"); check(!strstr(output[2],"*rcheck"));
    run(impl, "*dmcommands", dmcommands); has(5, "*expbonus"); check(!strstr(output[5], "*shutdown"));
    check(!strstr(output[5], "\033"));
    before = *visitor;
    run(visitor, "skills", skills); has(4, "teach -"); check(!memcmp(visitor, &before, sizeof(before)));
    visitor->class = CLERIC; run(visitor, "skills", skills); has(4, "teach -"); has(4, "turn -");
    visitor->class = FIGHTER; run(visitor, "skills", skills); has(4, "bash -"); has(4, "circle -"); check(!strstr(output[4], "haste -"));
    visitor->class = MONK; visitor->level = 9;
    run(visitor, "skills", skills); has(4, "pick -"); has(4, "sneak -"); check(!strstr(output[4], "touch -"));
    visitor->level = 10; run(visitor, "skills", skills); has(4, "touch -");
    visitor->class = THIEF; run(visitor, "skills", skills); has(4, "peek -");
    visitor->class = ASSASSIN; run(visitor, "skills", skills); check(!strstr(output[4], "peek -"));
    visitor->class = RANGER; run(visitor, "skills", skills); has(4, "track -"); has(4, "haste -");
    run(visitor, "skills all", skills); has(4, "18 skills listed"); has(4, "touch [monk, level 10]");
    run(visitor, "skills all extra", skills); has(4, "skills | skills all");
    *visitor = before;
    run(visitor, "staffclan", staffclan); has(4, "staff role is required");
    check(!strcmp(hd_staff_badge(owner), "[OWNER]")); check(!strcmp(hd_staff_badge(admin), "[ADMIN]"));
    check(!strcmp(hd_staff_badge(mod), "[MOD]")); check(!strcmp(hd_staff_badge(impl), "[IMPLEMENTOR]"));
    check(!strcmp(hd_staff_badge(visitor), ""));
    run(impl, "staffclan say Keep the lantern burning", staffclan);
    has(1, "[IMPLEMENTOR] Implhero: Keep the lantern burning"); has(2, "Keep the lantern burning");
    has(3, "Keep the lantern burning"); has(5, "Keep the lantern burning"); check(!output[4][0]);
    run(admin, "hmoderate mute Implhero 1", hmoderate);
    run(impl, "staffclan say secret muted text", staffclan); has(5, "You are muted"); check(!output[1][0] && !output[2][0] && !output[3][0]);
    run(admin, "hmoderate unmute Implhero", hmoderate);
    run(owner, "hstaff revoke Modhero", hstaff); check(!strcmp(hd_staff_badge(mod), ""));
    run(mod, "staffclan who", staffclan); has(3, "staff role is required");
    run(impl, "staffclan say Private after revocation", staffclan); check(!output[3][0] && !output[4][0]);
    run(owner, "staffclan who", staffclan); has(1, "[IMPLEMENTOR] Implhero"); check(!strstr(output[1], "Modhero"));
    check(hd_build_ranges(owner, "assign", "Visitor 8850 50"));
    check(hd_build_access(visitor, 8850) == 0);
    run(visitor, "staffclan", staffclan); has(4, "staff role is required");
    file = fopen("hollowdeep-data/staff.db", "w"); assert(file); fputs("corrupt", file); assert(!fclose(file));
    run(impl, "staffclan say No leak", staffclan); check(!output[1][0] && !output[2][0]);
    check(!strcmp(hd_staff_badge(impl), ""));
    printf("PASS: %d help, skills, staff-clan and permission assertions\n", checks);
    return 0;
}
