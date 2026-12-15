/* Searchable help from the registered command table, with role-aware guides. */
#include "mstruct.h"
#include "hd_dm_templates.h"
#include "hollowdeep_help.h"
#include "hollowdeep_game.h"
#include "hollowdeep_staff.h"
#include "hollowdeep_ranges.h"
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <ctype.h>
#include <unistd.h>

extern void print(int fd, const char *format, ...);
extern void view_file(int fd, int param, char *path);
extern struct { char *cmdstr; int cmdno; int (*cmdfn)(); } cmdlist[];
extern struct { char *splstr; int splno; int (*splfn)(); } spllist[];
#include "hd_dm_edit.h"
#include "hd_dm_create.h"
#include "hd_dm_detail.h"
#include "hd_dm_refs.h"
#define PAGE_SIZE 30

/* Native DM class checks are separate from HollowDeep staff roles. The one
 * named-operator-only command remains unavailable when DMNAME2 is empty. */
int hd_native_command_allowed(creature *player, int number)
{
    if (!player || player->type != PLAYER) return 0;
    if (number == HD_IDENTIFY_COMMAND) return player->class >= DM;
    if (number == 94) return hd_staff_rank(hd_staff_role(player)) >= 1;
    if (number == 95) return player->class >= CARETAKER || hd_staff_rank(hd_staff_role(player)) >= 1;
    if (number == 89) return hd_staff_rank(hd_staff_role(player)) >= hd_staff_rank(HD_ROLE_MOD);
    if (number == 92) return hd_staff_rank(hd_staff_role(player)) >= hd_staff_rank(HD_ROLE_ADMIN);
    if (number == 261 || number == 264) return player->class >= DM;
    if (number == 262 || number == 263) return player->class >= DM && hd_staff_rank(hd_staff_role(player))>=hd_staff_rank(HD_ROLE_ADMIN);
    if (player->class < CARETAKER) return 0;
    switch (number) {
    case 113:
        return player->class >= DM && *DMNAME2 && !strcmp(player->name, DMNAME2);
    case 106: case 119: case 129: case 141: case 144: case 145: case 146: case 148:
        return player->class >= DM;
    default: return number >= 101 && number <= 149;
    }
}

static int words(const cmd *command, char result[5][32])
{
    const unsigned char *p = (const unsigned char *)command->fullstr;
    int count = 0;
    size_t length;
    if (strnlen(command->fullstr, sizeof(command->fullstr)) == sizeof(command->fullstr)) return -1;
    while (*p) {
        while (*p == ' ') p++;
        if (!*p) break;
        if (count == 5) return -1;
        length = 0;
        while (*p && *p != ' ') {
            if (*p < 33 || *p > 126 || length == 31) return -1;
            result[count][length++] = (char)tolower(*p++);
        }
        result[count++][length] = 0;
    }
    return count;
}

static int page_number(const char *text)
{
    const char *p;
    if (!*text || strlen(text) > 4) return 0;
    for (p = text; *p; p++) if (*p < '0' || *p > '9') return 0;
    return atoi(text);
}

static int compare_names(const void *a, const void *b)
{
    return strcmp(*(const char *const *)a, *(const char *const *)b);
}

/* mode 0: reference, 1: socials, 2: native DM commands. Duplicate table
 * entries are removed; registered aliases remain independently searchable. */
static void catalog(creature *player, int mode, const char *query, int page)
{
    const char **names;
    int i, count = 0, total = 0, pages, start, end;
    for (i = 0; cmdlist[i].cmdno; i++) total++;
    names = malloc((size_t)(total ? total : 1) * sizeof(*names));
    if (!names) { print(player->fd, "Command index is temporarily unavailable.\n"); return; }
    for (i = 0; i < total; i++) {
        int native = cmdlist[i].cmdstr[0] == '*';
        if ((cmdlist[i].cmdno == 92 || cmdlist[i].cmdno == 93) &&
            hd_staff_rank(hd_staff_role(player)) < hd_staff_rank(HD_ROLE_ADMIN) &&
            !(hd_staff_role(player)==HD_ROLE_IMPLEMENTOR && !strcmp(cmdlist[i].cmdstr,"hbuild"))) continue;
        if (cmdlist[i].cmdno == HD_LOG_COMMAND && !hd_staff_can_read_game_log(player)) continue;
        if (native && !hd_native_command_allowed(player, cmdlist[i].cmdno)) continue;
        if ((mode == 1 && cmdlist[i].cmdno != 100) || (mode >= 2 && !native)) continue;
        if (mode == 3) {
            char path[160];
            snprintf(path,sizeof path,"%s/help.%d",DOCPATH,cmdlist[i].cmdno);
            if (access(path,R_OK)) continue;
        }
        if (query && !strstr(cmdlist[i].cmdstr, query)) continue;
        names[count++] = cmdlist[i].cmdstr;
    }
    qsort(names, (size_t)count, sizeof(*names), compare_names);
    total = 0;
    for (i = 0; i < count; i++) if (!total || strcmp(names[i], names[total - 1])) names[total++] = names[i];
    if (mode >= 2 && page == 0) {
        char cell[64];
        int color = F_ISSET(player, PANSIC);
        print(player->fd, mode == 3 ? "AVAILABLE DM HELP FILES\n" : "NATIVE DM COMMANDS\n");
        for (i = 0; i < total; i++) {
            snprintf(cell, sizeof cell, "%-17s", names[i]);
            print(player->fd, "%s%s%s%s", color ? (i < 32 ? "\033[36m" : "\033[1;37m") : "",
                  cell, color ? "\033[0m" : "", (i % 4 == 3 || i + 1 == total) ? "\n" : "");
        }
        print(player->fd, "%s%s: %d%s\n", color ? "\033[1;34m" : "",
              mode == 3 ? "Commands with help" : "Total DM commands",
              total, color ? "\033[0m" : "");
        print(player->fd, "*dm all | *dmhelp <command> | dmcommands (role tools)\n");
        free(names);
        return;
    }
    pages = (total + PAGE_SIZE - 1) / PAGE_SIZE;
    if (!total) { print(player->fd, "No matching commands available in this index.\n"); free(names); return; }
    if (page < 1 || page > pages) { print(player->fd, "Choose a page from 1 to %d.\n", pages); free(names); return; }
    print(player->fd, "%s: %d names/aliases. Page %d/%d.\n", mode == 2 ? "NATIVE DM COMMANDS" : "COMMAND INDEX", total, page, pages);
    start = (page - 1) * PAGE_SIZE; end = start + PAGE_SIZE;
    if (end > total) end = total;
    for (i = start; i < end; i++) print(player->fd, "  %s\n", names[i]);
    if (page < pages) {
        if (mode == 2) print(player->fd, "Next: dmcommands native %d\n", page + 1);
        else if (query) print(player->fd, "Next: help search %s %d\n", query, page + 1);
        else print(player->fd, "Next: help %s %d\n", mode == 1 ? "social" : "commands", page + 1);
    }
    print(player->fd, "Details: help <command>. Class, target, equipment and cooldown rules still apply.\n");
    free(names);
}

static int show_page(creature *player, const char *name)
{
    char path[160];
    snprintf(path, sizeof(path), "%s/%s", DOCPATH, name);
    if (access(path, R_OK)) { print(player->fd, "That help page is unavailable; ask the host to check the installed help files.\n"); return 0; }
    view_file(player->fd, 1, path);
    return DOPROMPT;
}

int help(creature *player, cmd *command)
{
    char token[5][32], file[64];
    int count = words(command, token), i, found = 0, number = 0, exact = 0, page = 1;
    if (count == 1) {
        print(player->fd, "HOLLOWDEEP HELP\nhelp <command> | help commands <page> | help search <text> [page]\nhelp social [page] | help spells | help policy | dmcommands | skills\nProgression: hclass progress | hclass trainer | hprogress | remort status\nThis index lists registered commands and aliases; each command enforces its requirements.\n");
        catalog(player, 0, NULL, 1); return 0;
    }
    if (count < 2) goto usage;
    if (!strcmp(token[1], "commands") || !strcmp(token[1], "all") || !strcmp(token[1], "social")) {
        if (count > 3 || (count == 3 && !(page = page_number(token[2])))) goto usage;
        catalog(player, !strcmp(token[1], "social"), NULL, page); return 0;
    }
    if (!strcmp(token[1], "search") && count > 2) {
        if (count < 3 || count > 4 || (count == 4 && !(page = page_number(token[3])))) goto usage;
        catalog(player, 0, token[2], page); return 0;
    }
    if (count != 2) goto usage;
    if (!strcmp(token[1], "spells")) return show_page(player, "spellfile");
    if (!strcmp(token[1], "policy")) return show_page(player, "policy");
    if (!strcmp(token[1], "dm") || !strcmp(token[1], "staff")) {
        cmd guide;
        memset(&guide, 0, sizeof(guide)); strcpy(guide.fullstr, "dmcommands");
        return dmcommands(player, &guide);
    }
    for (i = 0; cmdlist[i].cmdno; i++) {
        if ((cmdlist[i].cmdno == 92 || cmdlist[i].cmdno == 93) &&
            hd_staff_rank(hd_staff_role(player)) < hd_staff_rank(HD_ROLE_ADMIN) &&
            !(hd_staff_role(player)==HD_ROLE_IMPLEMENTOR && !strcmp(cmdlist[i].cmdstr,"hbuild"))) continue;
        if (cmdlist[i].cmdno == HD_LOG_COMMAND && !hd_staff_can_read_game_log(player)) continue;
        if (cmdlist[i].cmdstr[0] == '*' && !hd_native_command_allowed(player, cmdlist[i].cmdno)) continue;
        if (!strcmp(token[1], cmdlist[i].cmdstr)) { number = cmdlist[i].cmdno; found = exact = 1; break; }
        if (!strncmp(cmdlist[i].cmdstr, token[1], strlen(token[1])) && (!found || number != cmdlist[i].cmdno)) {
            found++; number = cmdlist[i].cmdno;
        }
    }
    if (found == 1 || exact) {
        snprintf(file, sizeof(file), "help.%d", number);
        return show_page(player, file);
    }
    if (found > 1) { print(player->fd, "Command is not unique. Use help search %s.\n", token[1]); return 0; }
    for (i = 0; spllist[i].splno != -1; i++) {
        if (!strcmp(token[1], spllist[i].splstr)) { number = spllist[i].splno; found = 1; break; }
        if (!strncmp(spllist[i].splstr, token[1], strlen(token[1]))) { found++; number = spllist[i].splno; }
    }
    if (found == 1) { snprintf(file, sizeof(file), "spell.%d", number); return show_page(player, file); }
    print(player->fd, found ? "Spell name not unique.\n" : "No matching command or spell. Use help search <text>.\n");
    return 0;
usage:
    print(player->fd, "help [command] | commands [page] | social [page] | search <text> [page]\n");
    return 0;
}

#include "hd_flag_catalog.inc"

/* Bounded read-only local views. Do not load offline characters, mutate
 * caches, scan private inventories, or perform edits through an inspector. */
#define DM_INSPECT_MAX 240
#define DM_INSPECT_PAGE 12
static int is_inspection(const char *verb)
{
    return !strcmp(verb,"*rcheck") || !strcmp(verb,"*mcheck") ||
           !strcmp(verb,"*ocheck") || !strcmp(verb,"*activec") || !strcmp(verb,"*activeo") || !strcmp(verb,"*rspawns");
}

static void inspect_monster(creature *p,const creature *m)
{
    print(p->fd,"Monster: %.79s [%.20s] | L%d | %s\n",m->name,m->key[0],(int)m->level,
          F_ISSET(m,MPERMT)?"permanent":"wandering/runtime");
    print(p->fd,"HP %d/%d | MP %d/%d | AC %d | THAC0 %d\n",m->hpcur,m->hpmax,m->mpcur,m->mpmax,m->armor,m->thaco);
    print(p->fd,"Damage %dd%d | XP %ld | Gold %ld | Pack %d\n",
          m->ndice,m->sdice,(long)m->experience,(long)m->gold,(int)m->numwander);
    print(p->fd,"STR %d | DEX %d | CON %d | INT %d | PIE %d\n",
          m->strength,m->dexterity,m->constitution,m->intelligence,m->piety);
}

static void inspect_object(creature *p,const object *o,const char *where)
{
    print(p->fd,"Object: %.79s [%.20s] | %s\n",o->name,o->key[0],where);
    print(p->fd,"Type %d | Wear slot %d | AC %d | Weight %d | Value %ld gold\n",
          (int)o->type,(int)o->wearflag,o->armor,o->weight,(long)o->value);
    print(p->fd,"Damage %dd%d%+d | Durability/uses %d/%d | Adjustment %+d\n",
          o->ndice,o->sdice,o->pdice,o->shotscur,o->shotsmax,o->adjustment);
}

static int inspect_world(creature *p,int count,char token[5][32])
{
    room *r=p->parent_rom;
    ctag *m;
    otag *o;
    xtag *x;
    const creature *monsters[DM_INSPECT_MAX];
    const object *objects[DM_INSPECT_MAX];
    const char *where[DM_INSPECT_MAX];
    int nm=0,no=0,np=0,ne=0,i,j,page=1,seen=0,selected=0,ordinal=0,truncated=0;
    int creature_list=!strcmp(token[0],"*activec"),object_list=!strcmp(token[0],"*activeo");
    int creature_check=!strcmp(token[0],"*mcheck"),object_check=!strcmp(token[0],"*ocheck");
    int spawn_check=!strcmp(token[0],"*rspawns");
    if (!hd_native_command_allowed(p,261)) { print(p->fd,"Native DM required for world inspections.\n"); return 0; }
    if (!r || r->rom_num<1 || r->rom_num>=RMAX) { print(p->fd,"No current room available.\n"); return 0; }
    if ((creature_list || object_list) && (count>2 || (count==2 && !(page=page_number(token[1]))))) goto usage;
    if ((creature_check || object_check) && (count<2 || count>3 ||
            (count==3 && !(ordinal=page_number(token[2]))))) goto usage;
    if (!creature_list && !object_list && !creature_check && !object_check &&
        (count>2 || (count==2 && strcmp(token[1],"here")))) goto usage;
    if (spawn_check) goto spawn_details;
    for (m=r->first_mon;m && nm<DM_INSPECT_MAX;m=m->next_tag) {
        monsters[nm++]=m->crt;
    }
    if (m) truncated=1;
    for (m=r->first_ply;m && np<DM_INSPECT_MAX;m=m->next_tag) np++;
    if (m) truncated=1;
    for (o=r->first_obj;o && no<DM_INSPECT_MAX;o=o->next_tag) {
        objects[no]=o->obj; where[no++]="ground";
    }
    if (o) truncated=1;
    for (o=p->first_obj;o && no<DM_INSPECT_MAX;o=o->next_tag) {
        objects[no]=o->obj; where[no++]="carried";
    }
    if (o) truncated=1;
    for (i=0;i<MAXWEAR;i++) if (p->ready[i]) {
        if (no==DM_INSPECT_MAX) { truncated=1; break; }
        objects[no]=p->ready[i]; where[no++]="worn";
    }
    if (truncated) print(p->fd,"Inspection bounded to the first %d entries; counts may be incomplete.\n",DM_INSPECT_MAX);
    if (creature_check || object_check) {
        for (i=0;i<(creature_check?nm:no);i++) {
            const char *key=creature_check?(monsters[i]?monsters[i]->key[0]:NULL):
                                        (objects[i]?objects[i]->key[0]:NULL);
            if (!key || strnlen(key,20)>=20 || strcasecmp(key,token[1])) continue;
            seen++;
            if (!ordinal || ordinal==seen) selected=i;
        }
        if (!seen || ordinal>seen) { print(p->fd,"No matching local keyword/selection. Use *activec or *activeo.\n"); return 0; }
        if (!ordinal && (seen>1 || truncated)) { print(p->fd,"Multiple or incomplete matches; choose a numbered selection (%d found).\n",seen); return 0; }
        if (creature_check) inspect_monster(p,monsters[selected]);
        else inspect_object(p,objects[selected],where[selected]);
        return 0;
    }
    if (creature_list || object_list) {
        j=creature_list?nm:no;
        if (!j) { print(p->fd,"No local entries.\n"); return 0; }
        if (page>(j+DM_INSPECT_PAGE-1)/DM_INSPECT_PAGE) { print(p->fd,"Choose a page from 1 to %d.\n",(j+DM_INSPECT_PAGE-1)/DM_INSPECT_PAGE); return 0; }
        print(p->fd,"%s | Room %d | Page %d/%d\n",creature_list?"LOCAL ACTIVE MONSTERS":"GROUND AND OWN OBJECTS",
              r->rom_num,page,(j+DM_INSPECT_PAGE-1)/DM_INSPECT_PAGE);
        for (i=(page-1)*DM_INSPECT_PAGE;i<j && i<page*DM_INSPECT_PAGE;i++) {
            if (creature_list && monsters[i])
                print(p->fd,"%.79s [%.20s] L%d HP %d/%d%s\n",monsters[i]->name,monsters[i]->key[0],
                      (int)monsters[i]->level,monsters[i]->hpcur,monsters[i]->hpmax,F_ISSET(monsters[i],MPERMT)?" permanent":"");
            if (object_list && objects[i])
                print(p->fd,"%.79s [%.20s] %s\n",objects[i]->name,objects[i]->key[0],where[i]);
        }
        print(p->fd,"Details: %s <keyword> [number]. Numbers select matching entries, not rows.\n",creature_list?"*mcheck":"*ocheck");
        return 0;
    }
    print(p->fd,"ROOM CHECK #%d: %.79s\n",r->rom_num,r->name);
    print(p->fd,"Players %d | Monsters %d | Traffic %u%% | Entry levels %u-%u (0 = unrestricted)\n",
          np,nm,(unsigned)(unsigned char)r->traffic,(unsigned)(unsigned char)r->lolevel,(unsigned)(unsigned char)r->hilevel);
    for (x=r->first_ext;x && ne<DM_INSPECT_MAX;x=x->next_tag,ne++)
        if (x->ext) print(p->fd,"Exit %.19s -> %d\n",x->ext->name,x->ext->room);
    if (x) print(p->fd,"Exit list truncated.\n");
spawn_details:
    if (spawn_check) print(p->fd,"SPAWN CHECK #%d: %.79s | Traffic %u%%\n",r->rom_num,r->name,(unsigned)(unsigned char)r->traffic);
    print(p->fd,"Random monster slots:");
    for (i=0;i<(int)(sizeof r->random/sizeof r->random[0]);i++) if (r->random[i]>0) print(p->fd," %d",r->random[i]);
    print(p->fd,"\nPermanent templates:\n");
    for (i=0;i<(int)(sizeof r->perm_mon/sizeof r->perm_mon[0]);i++) if (r->perm_mon[i].misc>0)
        print(p->fd,"  slot %d: template %d | interval %ld seconds | last timer %ld\n",
              i+1,r->perm_mon[i].misc,(long)r->perm_mon[i].interval,(long)r->perm_mon[i].ltime);
    print(p->fd,"Permanent object templates:\n");
    for (i=0;i<10;i++) if (r->perm_obj[i].misc>0)
        print(p->fd,"  object slot %d: template %d | interval %ld seconds | last timer %ld\n",
              i+1,r->perm_obj[i].misc,(long)r->perm_obj[i].interval,(long)r->perm_obj[i].ltime);
    print(p->fd,"Flags: *rflags here | Monsters: *activec | Objects: *activeo | Spawns: *rspawns\n");
    return 0;
usage:
    print(p->fd,"Use *rcheck [here] | *rspawns [here] | *activec [page] | *activeo [page] | *mcheck <keyword> [number] | *ocheck <keyword> [number].\n");
    return 0;
}

int dmcommands(creature *player, cmd *command)
{
    char token[5][32];
    int count = words(command, token), rank = hd_staff_rank(hd_staff_role(player)), build = hd_build_access(player, -1), page = 1;
    if (hd_dm_description_command(command)) return hd_dm_description(player,command);
    if (count > 0 && !strcmp(token[0],"*mloot")) return hd_dm_loot(player,count,token);
    if (count > 0 && (!strcmp(token[0],"*mrefs") || !strcmp(token[0],"*orefs")))
        return hd_dm_refs(player,count,token);
    if (count > 0 && !strcmp(token[0],"*mbehavior")) return hd_dm_behavior(player,count,token);
    if (count > 0 && !strcmp(token[0],"*owearslot")) return hd_dm_wearslot(player,count,token);
    if (count > 0 && !strcmp(token[0],"*cflags")) {
        char mapped[5][32]={{0}};
        if (!hd_native_command_allowed(player,95)) return 0;
        if (count>=2 && count<=3 && !strcmp(token[1],"player")) {
            strcpy(mapped[0],"*pflags"); strcpy(mapped[1],"self");
            if (count==3) strcpy(mapped[2],token[2]);
            return hd_flags(player,count,mapped);
        }
        if (count>=2 && count<=4 && !strcmp(token[1],"monster")) {
            strcpy(mapped[0],"*mflags");
            if (count>=3) strcpy(mapped[1],token[2]);
            if (count==4) strcpy(mapped[2],token[3]);
            return hd_flags(player,count-1,mapped);
        }
        print(player->fd,"Use *cflags player [page] | *cflags monster [keyword|page] [page].\n"); return 0;
    }
    if (count > 0 && token[0][0] == '*' && strstr(token[0], "flags")) return hd_flags(player, count, token);
    if (count > 0 && !strcmp(token[0],"*mtemplate")) {
        unsigned id;
        creature record;
        if (!hd_native_command_allowed(player,261)) {
            print(player->fd,"Native DM required for template inspection.\n"); return 0;
        }
        if (count!=2 || !hd_dm_number(token[1],CMAX-1,&id) || !id || id>32767u) {
            print(player->fd,"Use *mtemplate <monster template id>.\n"); return 0;
        }
        if (!hd_dm_monster_template(id,&record)) {
            print(player->fd,"Monster template unavailable or invalid.\n"); return 0;
        }
        print(player->fd,"MONSTER TEMPLATE #%u (saved base record; no live spawn)\n",id);
        inspect_monster(player,&record);
        return 0;
    }
    if (count > 0 && !strcmp(token[0],"*otemplate")) {
        unsigned id;
        object record;
        if (!hd_native_command_allowed(player,261)) {
            print(player->fd,"Native DM required for template inspection.\n"); return 0;
        }
        if (count!=2 || !hd_dm_number(token[1],OMAX-1,&id) || !id) {
            print(player->fd,"Use *otemplate <object template id>.\n"); return 0;
        }
        if (!hd_dm_object_template(id,&record)) {
            print(player->fd,"Object template unavailable or invalid.\n"); return 0;
        }
        print(player->fd,"OBJECT TEMPLATE #%u (saved base record; no live object)\n",id);
        inspect_object(player,&record,"template");
        return 0;
    }
    if (count > 0 && (!strcmp(token[0],"*mset") || !strcmp(token[0],"*oset")))
        return hd_dm_edit_template(player,count,token);
    if (count > 0 && (!strcmp(token[0],"*mcreate") || !strcmp(token[0],"*ocreate") ||
                      !strcmp(token[0],"*mcopy") || !strcmp(token[0],"*ocopy")))
        return hd_dm_create_template(player,count,token);
    if (count > 0 && is_inspection(token[0])) return inspect_world(player,count,token);
    if (count>0 && (!strcmp(token[0],"*dm") || !strcmp(token[0],"*dmhelp") || !strcmp(token[0],"*dmcommands"))) {
        if (!hd_native_command_allowed(player,95)) return 0;
        if (count==1) { catalog(player,2,NULL,0); return 0; }
        if (count==2 && !strcmp(token[1],"all")) { catalog(player,3,NULL,0); return 0; }
        if (count==2 && strcmp(token[1],"native")) {
            int i; char name[34],file[64];
            snprintf(name,sizeof name,"%s%s",token[1][0]=='*'?"":"*",token[1]);
            for (i=0;cmdlist[i].cmdno;i++) {
                if (strcmp(name,cmdlist[i].cmdstr)) continue;
                if (!hd_native_command_allowed(player,cmdlist[i].cmdno)) break;
                snprintf(file,sizeof file,"help.%d",cmdlist[i].cmdno);
                return show_page(player,file);
            }
            print(player->fd,"No matching DM help available. Use *dm all.\n"); return 0;
        }
    }
    if (count >= 2 && !strcmp(token[1], "native")) {
        page = 0;
        if (count > 3 || (count == 3 && !(page = page_number(token[2])))) goto usage;
        catalog(player, 2, NULL, page); return 0;
    }
    if (count != 1) goto usage;
    print(player->fd, "YOUR STAFF AND DM COMMANDS\n");
    if (rank < 0) print(player->fd, "Staff roles could not be verified. No role powers are listed.\n");
    if (rank >= 1) {
        print(player->fd, "%s\nhstaff whoami | list\nhmoderate review <name> | announce | mute | unmute | kick\nstaffclan who | say <message>\n", hd_staff_badge(player));
        print(player->fd, "hbonus presets | start <preset> | start <xp|gold|both> <multiplier> <minutes> | stop\n");
        print(player->fd, "*expbonus <multiplier> <minutes> | *goldbonus <multiplier> <minutes>\n");
        print(player->fd, "Your event limits: x1-x%d, 1-%d minutes.\n", rank >= 2 ? 20 : 5, rank >= 2 ? 1440 : 60);
    }
    if (hd_staff_can_read_game_log(player)) print(player->fd, "log [sessions|deaths] [1-30]\n");
    if (hd_staff_can_audit(player)) print(player->fd,"hstaff audit [name]\n");
    if (hd_staff_can_manage_ranges(player)) print(player->fd,"hbuild assign <name> <start> [count] | unassign <name> | ranges | mine\n");
    if (rank >= 2) print(player->fd,"hstaff grant <name> <role> | revoke <name>\nhbuild info | hdm goto <room> | restore\nhdm bring <name> | restore <name>\n");
    if (build == 1) print(player->fd, "BUILDING: hbuild mine | info | create | name | describe | link | unlink\nAliases: *rbuild | *rset | *rdescribe | *link | *blist | *rname | *runlink | *rtraffic | *rspawn | *rperm | *rrespawn | *rpermobj | *rorespawn | *rlevels | *rflagset | *xdoor | *xflagset\nAdmins and owners have full-world editing access\n");
    else if (build < 0) print(player->fd, "Builder assignments could not be verified. No editing powers are listed.\n");
    if (player->class >= DM) print(player->fd,"LOCAL WORLD INSPECTION: *rcheck | *mcheck | *ocheck | *activec | *activeo | *rspawns | *mtemplate | *otemplate\n");
    if (hd_native_command_allowed(player,264)) print(player->fd,"SAVED REFERENCE SEARCH: *mrefs | *orefs (50 records per page)\n");
    if (hd_native_command_allowed(player,262)) print(player->fd,"TEMPLATE STATS: *mset | *oset (preview before apply)\nTEMPLATE CREATION: *mcreate | *ocreate | *mcopy | *ocopy\nTEMPLATE DETAILS: *mloot | *mdescribe | *odescribe | *mbehavior | *owearslot\n");
    if (player->class >= CARETAKER) print(player->fd, "NATIVE CLASS POWERS: dmcommands native [page]; help *<command>.\nLegacy target and named-operator restrictions still apply.\n");
    else print(player->fd, "Native * commands require the original caretaker/DM class. A staff role does not grant that class.\n");
    if (player->class >= CARETAKER || rank >= 1) catalog(player, 2, NULL, 0);
    if (rank == 0 && build == 0 && player->class < CARETAKER) print(player->fd, "No staff or DM powers assigned.\n");
    print(player->fd, "Use help <command> for exact syntax. Target hierarchy and room limits still apply.\n");
    return 0;
usage:
    print(player->fd, "dmcommands | dmcommands native [page] | *dm all | *dmhelp <command>\n"); return 0;
}

#define CLASS(c) (1U << (c))
struct hd_skill { const char *name; unsigned int classes; int level; const char *requirement; const char *purpose; };
static const struct hd_skill SKILLS[] = {
    {"backstab", CLASS(THIEF)|CLASS(ASSASSIN), 1, "thief/assassin", "hidden opening strike; suitable weapon required"},
    {"bash", CLASS(FIGHTER)|CLASS(BARBARIAN), 1, "fighter/barbarian", "physical attack that can stun"},
    {"charm", CLASS(BARD), 1, "bard", "charm through song; daily uses and silence apply"},
    {"circle", CLASS(FIGHTER)|CLASS(BARBARIAN), 1, "fighter/barbarian", "confuse an opponent and delay its attacks"},
    {"haste", CLASS(RANGER), 1, "ranger", "temporary dexterity increase"},
    {"hide", 0, 1, "all classes", "conceal yourself or an object"},
    {"meditate", CLASS(MONK), 1, "monk", "attempt to recover health"},
    {"peek", CLASS(THIEF), 1, "thief", "inspect another creature's inventory"},
    {"pick", CLASS(THIEF)|CLASS(MONK), 1, "thief/monk", "attempt to pick a lock"},
    {"pray", CLASS(CLERIC)|CLASS(PALADIN), 1, "cleric/paladin", "temporary piety increase"},
    {"prepare", 0, 1, "all classes", "prepare for traps"},
    {"search", 0, 1, "all classes", "search the room for hidden details"},
    {"sneak", CLASS(THIEF)|CLASS(ASSASSIN)|CLASS(MONK), 1, "thief/assassin/monk", "attempt hidden movement through an exit"},
    {"steal", CLASS(THIEF), 1, "thief", "attempt to take an item from a creature"},
    {"teach", CLASS(MAGE)|CLASS(CLERIC), 1, "mage/cleric", "teach an eligible learned spell to another player"},
    {"touch", CLASS(MONK), 10, "monk, level 10", "touch of death; empty hands and a valid target required"},
    {"track", CLASS(RANGER), 1, "ranger", "read the last creature's direction"},
    {"turn", CLASS(CLERIC)|CLASS(PALADIN), 1, "cleric/paladin", "turn an undead monster"}
};

int skills(creature *player, cmd *command)
{
    char token[5][32];
    int count = words(command, token), all = count == 2 && !strcmp(token[1], "all"), eligible, shown = 0;
    size_t i;
    if (count != 1 && !all) { print(player->fd, "skills | skills all\n"); return 0; }
    print(player->fd, all ? "ALL NATIVE SKILLS\n" : "YOUR AVAILABLE SKILLS (class/level eligibility)\n");
    for (i = 0; i < sizeof(SKILLS)/sizeof(SKILLS[0]); i++) {
        const struct hd_skill *skill = &SKILLS[i];
        eligible = player->type == PLAYER && player->class >= ASSASSIN && player->class <= DM && player->level >= skill->level
                && (!skill->classes || player->class >= CARETAKER || (skill->classes & CLASS(player->class)));
        if (!all && !eligible) continue;
        if (all) print(player->fd, "%s [%s] - %s\n", skill->name, eligible ? "eligible" : skill->requirement, skill->purpose);
        else print(player->fd, "%s - %s\n", skill->name, skill->purpose);
        shown++;
    }
    print(player->fd, "%d skills listed. Use help <skill> for exact rules.\n", shown);
    print(player->fd, "Eligibility is not readiness: cooldowns, equipment, targets and conditions still apply.\nKnown magic: spells. Full skill catalog: skills all. Other commands: help commands.\n");
    return 0;
}
