#include "mstruct.h"
#include "hollowdeep_game.h"
#include "hd_item_flags.h"
#include "hollowdeep_staff.h"
#include <assert.h>
#include <stdarg.h>
#include <stdio.h>
#include <string.h>
#include <sys/stat.h>
#include <unistd.h>

static char output[8192];

void print(int fd, const char *format, ...)
{
    size_t len = strlen(output);
    va_list arguments;
    (void)fd;
    va_start(arguments, format);
    vsnprintf(output + len, sizeof(output) - len, format, arguments);
    va_end(arguments);
}

void broadcast(const char *format, ...) { (void)format; }
creature *find_who(char *name) { (void)name; return NULL; }
void disconnect(int fd) { (void)fd; }
void output_buf(void) {}

static void set_character(creature *player, const char *name)
{
    memset(player, 0, sizeof(*player));
    strcpy(player->name, name);
    player->type = PLAYER;
    player->fd = 1;
}

static void log_command(creature *player, const char *text)
{
    cmd command = {0};
    strcpy(command.fullstr, text);
    output[0] = 0;
    hd_game_log(player, &command);
}

static void item_checks(void)
{
    creature p={0},q={0};
    object a={0},other={0},before,parts[4]={0};
    otag ta={NULL,&a},tb={NULL,&other};
    cmd c={0};
    unsigned i;
    const char *marks[]={"soulbound","bind_on_equip","nodrop","nosell","notrade","quest_item",
                         "set_piece","salvageable","unique_equip","kept_on_death"};
    set_character(&p,"Rook"); set_character(&q,"Cove");
    p.first_obj=&ta;
    strcpy(a.name,"glass ring"); strcpy(a.key[0],"ring"); a.type=ARMOR; a.wearflag=FINGER;
    strcpy(a.use_output,"A cold glimmer."); before=a; other=a;
    strcpy(c.str[0],"*itemflag"); strcpy(c.fullstr,"*itemflag ring soulbound on");
    hd_identify(&p,&c); assert(!hi_mask(&a));
    p.class=DM;
    for (i=0;i<10;i++) {
        snprintf(c.fullstr,sizeof c.fullstr,"*itemflag ring %s %s",marks[i],i==6?"3":"on");
        hd_identify(&p,&c); assert(hi_mask(&a)==(1u<<i) && !hi_mask(&other));
        snprintf(c.fullstr,sizeof c.fullstr,"*itemflag ring %s off",marks[i]);
        hd_identify(&p,&c); assert(!memcmp(&before,&a,sizeof a));
    }
    /* Exercise every representable flag mask against the native object type. */
    for (i=0;i<=1023;i++) {
        unsigned set=(i&HI_SET)?99:0;
        const char *owner=(i&HI_BOUND)?p.name:"";
        int conflicting=(i&(HI_BOUND|HI_BIND))==(HI_BOUND|HI_BIND);
        a=before;
        if (conflicting) {
            assert(!hi_write(&a,i,set,owner));
            assert(!memcmp(&a,&before,sizeof a));
        } else {
            assert(hi_write(&a,i,set,owner) && hi_mask(&a)==i);
            assert(!strcmp(a.use_output,before.use_output));
            assert(hi_write(&a,0,0,"") && !memcmp(&a,&before,sizeof a));
        }
    }
    a=before;
    a.use_output[60]=7;
    other=a;
    assert(!hi_write(&a,HI_DROP,0,"") && !memcmp(&a,&other,sizeof a));
    a=before; other=before;
    assert(hi_write(&a,HI_BIND|HI_SET|HI_UNIQUE,4,""));
    assert(!hi_can_equip(&p,&a,1) && hi_mask(&a)&HI_BIND);
    assert(hi_equip(&p,&a) && !strcmp(a.use_output,"A cold glimmer."));
    assert(hi_mask(&a)&HI_BOUND); assert(!hi_equip(&q,&a));
    assert(hi_mask(&a)&HI_DEATH); assert(hi_mask(&a)&HI_TRANSFER);
    p.ready[0]=&a; assert(!hi_equip(&p,&other)); p.ready[0]=NULL;
    memcpy(&other,&a,sizeof a); assert(hi_can_equip(&p,&other,1) && !hi_can_equip(&q,&other,0));
    other.use_output[79]^=1; assert(hi_mask(&other)==HI_INVALID && !hi_equip(&p,&other));
    assert(!hi_write(&a,HI_BOUND|HI_BIND,0,p.name));
    /* Recomputed checksums must not admit impossible metadata. */
    other=a;
    ((unsigned char *)other.use_output)[54]=100;
    ((unsigned char *)other.use_output)[79]=hi_check(hi_record(&other));
    assert(hi_mask(&other)==HI_INVALID);
    other=a;
    ((unsigned char *)other.use_output)[52]|=HI_BIND;
    ((unsigned char *)other.use_output)[79]=hi_check(hi_record(&other));
    assert(hi_mask(&other)==HI_INVALID);
    other=a;
    ((unsigned char *)other.use_output)[75]=1;
    ((unsigned char *)other.use_output)[79]=hi_check(hi_record(&other));
    assert(hi_mask(&other)==HI_INVALID);
    for(i=0;i<4;i++){
        memset(&parts[i],0,sizeof a); snprintf(parts[i].name,80,"part%u",i);
        assert(hi_write(&parts[i],HI_SET,2,"")); p.ready[i]=&parts[i];
        assert(hi_armor(&p)==(i==3?5:i?2:0));
    }
    strcpy(parts[3].name,parts[0].name); assert(hi_armor(&p)==2);
    memset(p.ready,0,sizeof p.ready);
    a=before; memset(a.use_output,'z',60); a.use_output[60]=0;
    assert(!hi_write(&a,HI_SELL,0,"") && strlen(a.use_output)==60);
    a=before; other=before; assert(hi_write(&a,HI_SALVAGE,0,""));
    strcpy(c.str[0],"salvage"); strcpy(c.fullstr,"salvage ring");
    hd_identify(&p,&c); assert(hi_mask(&a)==HI_SALVAGE);
    strcpy(c.fullstr,"salvage ring confirm"); ta.next_tag=&tb;
    hd_identify(&p,&c); assert(hi_mask(&a)==HI_SALVAGE); ta.next_tag=NULL;
    a.questnum=2; hd_identify(&p,&c); assert(hi_mask(&a)==HI_SALVAGE); a.questnum=0;
    assert(hi_write(&a,HI_SALVAGE|HI_SELL,0,"")); hd_identify(&p,&c); assert(a.type==ARMOR);
    assert(hi_write(&a,HI_SALVAGE,0,"")); hd_identify(&p,&c);
    assert(!strcmp(a.key[0],"scrap") && a.type==MISC && !hi_mask(&a) && !a.value);
    hd_identify(&p,&c); assert(a.type==MISC && !strcmp(a.key[0],"scrap"));
    puts("PASS: ten per-item marks, equipment, ownership, corruption, set bonuses and salvage");
}
int main(int argc, char **argv)
{
    creature player, admin, mod, implementor;
    object sword = {0}, shield = {0};
    otag carried = {0};
    cmd identify = {0};
    FILE *file;
    struct stat metadata;
    char line[80];
    int i, lines = 0;
    assert(argc == 2 && chdir(argv[1]) == 0);
    item_checks();
    assert(mkdir("hollowdeep-data", 0700) == 0);
    file = fopen("hollowdeep-data/staff.db", "w");
    assert(file);
    fputs("HOLLOWDEEP_STAFF 1 3 0\nAdmin 2 0\nMod 1 0\nBuilder 4 0\n", file);
    assert(fclose(file) == 0);
    set_character(&player, "Visitor");
    set_character(&admin, "Admin");
    set_character(&mod, "Mod");
    set_character(&implementor, "Builder");
    log_command(&player, "log");
    assert(strstr(output, "permission required"));
    log_command(&implementor, "log");
    assert(strstr(output, "No matching game events"));
    log_command(&mod, "log");
    assert(strstr(output, "No matching game events"));
    hd_game_log_event(&player, HD_GAME_JOIN);
    hd_game_log_event(&player, HD_GAME_DEATH);
    hd_game_log_event(&player, HD_GAME_LEAVE);
    log_command(&implementor, "log deaths 1");
    assert(strstr(output, "Visitor died") && !strstr(output, "left"));
    log_command(&mod, "log sessions 1");
    assert(strstr(output, "Visitor left") && !strstr(output, "Visitor joined") && !strstr(output, "died"));
    log_command(&admin, "LOG deaths 2");
    assert(strstr(output, "Visitor died") && !strstr(output, "left"));
    log_command(&admin, "log 31");
    assert(strstr(output, "1-30"));
    strcpy(player.name, "Bad\nName");
    hd_game_log_event(&player, HD_GAME_JOIN);
    strcpy(player.name, "Visitor");
    for (i = 0; i < 265; i++) hd_game_log_event(&player, HD_GAME_JOIN);
    file = fopen("hollowdeep-data/game-log.db", "r");
    assert(file);
    while (fgets(line, sizeof(line), file)) {
        assert(strstr(line, " 0 Visitor\n"));
        lines++;
    }
    assert(lines == 256 && fclose(file) == 0);
    assert(stat("hollowdeep-data/game-log.db", &metadata) == 0 && (metadata.st_mode & 0777) == 0600);
    assert(rename("hollowdeep-data/game-log.db", "saved-log") == 0);
    assert(symlink("../saved-log", "hollowdeep-data/game-log.db") == 0);
    log_command(&admin, "log");
    assert(strstr(output, "unavailable"));

    strcpy(sword.name, "steel sword");
    strcpy(sword.key[0], "sword");
    sword.type = SHARP;
    sword.ndice = 2;
    sword.sdice = 6;
    sword.pdice = 1;
    sword.shotscur = 8;
    sword.shotsmax = 10;
    strcpy(shield.name, "oak shield");
    strcpy(shield.key[0], "shield");
    strcpy(shield.key[1], "sword");
    shield.type = ARMOR;
    shield.armor = 4;
    shield.wearflag = FINGER;
    shield.weight = 1;
    shield.value = 100;
    shield.adjustment = 2;
    shield.shotscur = 19;
    shield.shotsmax = 20;
    F_SET(&shield, OENCHA);
    F_SET(&shield, ONOFIX);
    F_SET(&shield, OFIGHO);
    carried.obj = &sword;
    player.first_obj = &carried;
    player.ready[0] = &shield;
    identify.num = 2;
    strcpy(identify.str[1], "sword");
    identify.val[1] = 1;
    output[0] = 0;
    hd_identify(&player, &identify);
    assert(strstr(output, "2d6+1") && strstr(output, "8/10"));
    identify.val[1] = 2;
    output[0] = 0;
    hd_identify(&player, &identify);
    assert(strstr(output, "You identify:\noak shield  [armor] [finger] [+2]  19/20  4 AC  100 gold  1 lb\n"));
    assert(strstr(output, "Flags: Enchanted, No repair, No size restriction, Classes: Fig\n"));
    assert(!strchr(output, '\033'));
    F_SET(&player, PANSIC);
    output[0] = 0;
    hd_identify(&player, &identify);
    assert(strstr(output, "\033[36moak shield\033[0m") && strstr(output, "Flags: \033[33mEnchanted"));
    F_CLR(&player, PANSIC);
    F_SET(&shield, OINVIS);
    output[0] = 0;
    hd_identify(&player, &identify);
    assert(strstr(output, "visible item") && !strstr(output, "oak shield"));
    puts("Identify lookup, game log permissions, filters, retention, and private file checks passed.");
    return 0;
}
