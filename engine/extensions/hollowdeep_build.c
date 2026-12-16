/* Hollowdeep world building and DM tools for original Mordor 3.00.
 * Use the original room serialization and movement routines without changing
 * a character's native class or lending privileges to another command.
 */
#include "mstruct.h"
#include "hd_dm_templates.h"
#include "hollowdeep_staff.h"
#include "hollowdeep_build.h"
#include "hollowdeep_ranges.h"
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <ctype.h>
#include <errno.h>
#include <fcntl.h>
#include <unistd.h>
#include <sys/stat.h>
#include <time.h>
#include <limits.h>

extern void print(int fd, const char *format, ...);
extern int load_rom(int number, room **result);
extern int write_rom(int fd, room *location, int permanent_only);
extern void add_ply_rom(creature *player, room *location);
extern void del_ply_rom(creature *player, room *location);
extern creature *find_who(char *name);
extern osparse Obj[];

/* Read the original line: Mordor's word parser consumes numbers as selectors
 * and drops articles, both of which would corrupt builder input. */
static int arguments(cmd *command, char *storage, char **action, char **rest)
{
    char *p;
    size_t i, length = strnlen(command->fullstr, sizeof(command->fullstr));
    if (length == sizeof(command->fullstr)) return 0;
    for (i = 0; i < length; i++)
        if ((unsigned char)command->fullstr[i] < 32 || (unsigned char)command->fullstr[i] > 126) return 0;
    memcpy(storage, command->fullstr, length + 1);
    p = storage;
    while (*p && *p != ' ') p++;
    while (*p == ' ') p++;
    *action = p;
    while (*p && *p != ' ') { *p = (char)tolower((unsigned char)*p); p++; }
    if (*p) *p++ = 0;
    while (*p == ' ') p++;
    *rest = p;
    length = strlen(p);
    while (length && p[length - 1] == ' ') p[--length] = 0;
    return 1;
}

static int number(const char *text)
{
    const char *p;
    long value;
    if (!*text || strlen(text) > 4) return -1;
    for (p = text; *p; p++) if (*p < '0' || *p > '9') return -1;
    value = strtol(text, NULL, 10);
    return value >= 1 && value < RMAX ? (int)value : -1;
}

static int permission(creature *player, int required)
{
    int role = hd_staff_role(player);
    if (role < 0) print(player->fd, "Staff data is unavailable; no builder or DM action is allowed.\n");
    else if (hd_staff_rank(role) < hd_staff_rank(required)) print(player->fd, "%s permission required.\n",
                                   required == HD_ROLE_OWNER ? "Owner" : required == HD_ROLE_ADMIN ? "Admin" : "Moderator");
    return hd_staff_rank(role) >= hd_staff_rank(required);
}

static int record(creature *player, int required, const char *action,
                  const char *target, const char *operation, int room_number)
{
    char value[16];
    if (room_number >= 0) snprintf(value, sizeof(value), "%s:%d", operation, room_number);
    else snprintf(value, sizeof(value), "%s", operation);
    return hd_staff_authorize_action(player, required, action, target, value);
}

/* Commit the native room format through a private temporary file. Existing
 * rooms are replaced only after a complete write. Creation never overwrites.
 * Non-permanent mobs/items keep their normal runtime-only behavior. */
static int save_room(room *location, int creating)
{
    char destination[512], temporary[512];
    struct stat st;
    int fd, ok, exists;
    if (location->rom_num < 1 || location->rom_num >= RMAX) return 0;
    if (lstat(ROOMPATH, &st) || !S_ISDIR(st.st_mode) || st.st_uid != geteuid()
            || (st.st_mode & (S_IWGRP | S_IWOTH))) return 0;
    snprintf(destination, sizeof(destination), "%s/r%05d", ROOMPATH, location->rom_num);
    exists = lstat(destination, &st) == 0;
    if ((exists && (creating || !S_ISREG(st.st_mode) || st.st_uid != geteuid()))
            || (!exists && (errno != ENOENT || !creating))) return 0;
    snprintf(temporary, sizeof(temporary), "%s/.hbuild-XXXXXX", ROOMPATH);
    fd = mkstemp(temporary);
    if (fd < 0) return 0;
    ok = write_rom(fd, location, PERMONLY) >= 0 && fsync(fd) == 0;
    if (close(fd)) ok = 0;
    if (ok) ok = creating ? link(temporary, destination) == 0 : rename(temporary, destination) == 0;
    unlink(temporary);
    return ok;
}

static const char *direction(const char *name)
{
    static const char *names[] = {"north", "south", "east", "west", "northeast",
                                 "northwest", "southeast", "southwest", "up", "down"};
    size_t i;
    for (i = 0; i < sizeof(names)/sizeof(names[0]); i++) if (!strcmp(name, names[i])) return names[i];
    return NULL;
}

/* Atlas-style spellings route to the existing audited, range-limited
 * builder. Literal text is preserved and no new mutation path is added. */
static int build_alias(creature *player, cmd *original, cmd *alias)
{
    const char *p=original->fullstr, *rest, *action=NULL;
    char verb[24];
    size_t n;
    int written;
    if (strnlen(p,sizeof original->fullstr)==sizeof original->fullstr) return -1;
    while (*p==' ') p++;
    n=strcspn(p," ");
    if (!n || n>=sizeof verb) return 0;
    memcpy(verb,p,n); verb[n]=0;
    rest=p+n; while (*rest==' ') rest++;
    if (!strcmp(verb,"*rdescribe")) action="describe";
    else if (!strcmp(verb,"*link")) action="link";
    else if (!strcmp(verb,"*rname")) action="name";
    else if (!strcmp(verb,"*runlink")) action="unlink";
    else if (!strcmp(verb,"*rtraffic")) action="traffic";
    else if (!strcmp(verb,"*rspawn")) action="spawn";
    else if (!strcmp(verb,"*rperm")) action="perm";
    else if (!strcmp(verb,"*rrespawn")) action="respawn";
    else if (!strcmp(verb,"*rpermobj")) action="permobj";
    else if (!strcmp(verb,"*rorespawn")) action="objrespawn";
    else if (!strcmp(verb,"*rlevels")) action="levels";
    else if (!strcmp(verb,"*rflagset")) action="flagset";
    else if (!strcmp(verb,"*xdoor")) action="door";
    else if (!strcmp(verb,"*xflagset")) action="exitflag";
    else if (!strcmp(verb,"*blist")) {
        if (!*rest) action=hd_staff_role(player)==HD_ROLE_OWNER?"ranges":"mine";
        else if (!strcmp(rest,"mine")) action="mine";
        else if (!strcmp(rest,"all")) action="ranges";
        else return -1;
        rest="";
    } else return 0;
    memset(alias,0,sizeof *alias);
    written=snprintf(alias->fullstr,sizeof alias->fullstr,"hbuild %s%s%s",
                     action,*rest?" ":"",rest);
    return written>=0 && (size_t)written<sizeof alias->fullstr?1:-1;
}

/* Native respawn and death accounting compare monster names, not just IDs.
 * Never introduce an overlapping permanent identity or edit occupied rooms. */
static int template_conflict(const creature *record, const room *where, int check_random)
{
    creature other;
    int i;
    for (i=0;i<10;i++) {
        int id=where->perm_mon[i].misc;
        if (id && (id<0 || !hd_dm_monster_template((unsigned)id,&other) ||
                   !strcasecmp(record->name,other.name))) return 1;
        id=where->random[i];
        if (check_random && id && (id<0 || !hd_dm_monster_template((unsigned)id,&other) ||
                                   !strcasecmp(record->name,other.name))) return 1;
    }
    return 0;
}

static int quiet_room(creature *player, const room *where)
{
    ctag *tag;
    int seen=0;
    if (where->first_mon || player->first_enm || F_ISSET(player,PALIAS)) return 0;
    for (tag=where->first_ply;tag;tag=tag->next_tag)
        if (tag->crt!=player || ++seen>1) return 0;
    return 1;
}

static int permanent_edit(creature *player, room *current, const char *action, char *rest)
{
    room candidate=*current;
    unsigned slot,id=0,seconds=0;
    int i,clear=0,interval_only=!strcmp(action,"respawn");
    char *second,*third, audit[32];
    creature record;
    time_t now;
    if (!*rest && !interval_only) {
        print(player->fd,"Room %d permanent monster slots (0 = empty):\n",current->rom_num);
        for (i=0;i<10;i++) print(player->fd,"  slot %d: template %d | interval %ld seconds | last timer %ld\n",
            i+1,current->perm_mon[i].misc,(long)current->perm_mon[i].interval,(long)current->perm_mon[i].ltime);
        return 0;
    }
    second=strchr(rest,' ');
    if (!second) goto usage;
    *second++=0; while (*second==' ') second++;
    if (!hd_dm_number(rest,10,&slot) || !slot) goto usage;
    i=(int)slot-1;
    if (interval_only) {
        if (!hd_dm_number(second,86400,&seconds) || seconds<60) goto usage;
        if (!current->perm_mon[i].misc) {
            print(player->fd,"That permanent slot is empty. Use *rperm to configure it.\n"); return 0;
        }
        if (current->perm_mon[i].misc<0 || current->perm_mon[i].ltime<0 ||
            current->perm_mon[i].ltime>LONG_MAX-(long)seconds) {
            print(player->fd,"Existing timer is invalid; room unchanged.\n"); return 0;
        }
        if (current->perm_mon[i].interval==(long)seconds) {
            print(player->fd,"Respawn interval already set; unchanged.\n"); return 0;
        }
        candidate.perm_mon[i].interval=(long)seconds;
        snprintf(audit,sizeof audit,"t%u:%u:%d",slot,seconds,current->rom_num);
    } else if (!strcmp(second,"clear")) {
        clear=1;
        if (!current->perm_mon[i].misc) {
            print(player->fd,"Permanent slot already empty; unchanged.\n"); return 0;
        }
        memset(&candidate.perm_mon[i],0,sizeof candidate.perm_mon[i]);
        snprintf(audit,sizeof audit,"p%u:0:%d",slot,current->rom_num);
    } else {
        third=strchr(second,' ');
        if (!third) goto usage;
        *third++=0; while (*third==' ') third++;
        if (!hd_dm_number(second,CMAX-1,&id) || !id || id>32767u ||
            !hd_dm_number(third,86400,&seconds) || seconds<60) goto usage;
        if (current->perm_mon[i].misc || current->perm_mon[i].ltime || current->perm_mon[i].interval) {
            print(player->fd,"Permanent slot is not empty; explicitly clear an occupied slot first.\n"); return 0;
        }
        if (!hd_dm_monster_template(id,&record) || F_ISSET(&record,MPERMT)) {
            print(player->fd,"Choose an existing valid non-permanent monster template. Room unchanged.\n"); return 0;
        }
        if (template_conflict(&record,current,1)) {
            print(player->fd,"A configured template conflicts by name or cannot be verified; room unchanged.\n"); return 0;
        }
        now=time(NULL);
        if (now<=0 || now>LONG_MAX-(long)seconds) {
            print(player->fd,"Server clock cannot represent the new timer; room unchanged.\n"); return 0;
        }
        candidate.perm_mon[i].misc=(short)id;
        candidate.perm_mon[i].interval=(long)seconds;
        candidate.perm_mon[i].ltime=(long)now;
        snprintf(audit,sizeof audit,"p%u:%u:%d",slot,id,current->rom_num);
    }
    if (!quiet_room(player,current)) {
        print(player->fd,"Permanent edits require a quiet room: only you, no monsters or combat.\n"); return 0;
    }
    if (!hd_staff_authorize_action(player,HD_ROLE_ADMIN,"buildtry",player->name,audit)) return 0;
    if (!save_room(&candidate,0)) {
        print(player->fd,"Permanent slot could not be saved; the edit was not applied.\n"); return 0;
    }
    current->perm_mon[i]=candidate.perm_mon[i];
    if (interval_only) print(player->fd,"Room %d permanent slot %u respawn interval %u seconds saved; last timer preserved.\n",current->rom_num,slot,seconds);
    else if (clear) print(player->fd,"Room %d permanent slot %u cleared and saved.\n",current->rom_num,slot);
    else print(player->fd,"Room %d permanent slot %u template %u saved; first eligibility after %u seconds.\n",current->rom_num,slot,id,seconds);
    return 0;
usage:
    print(player->fd,"Use *rperm [slot 1-10 <template> <60-86400 seconds>|slot clear] or *rrespawn <slot> <60-86400 seconds>.\n");
    return 0;
}

/* Object respawn and pickup timers compare names in the stock engine.
 * Admit only ordinary gear whose cached template agrees with the disk. */
static int verified_room_object(unsigned id, object *item)
{
    return hd_dm_ordinary_gear(id,item) &&
        (!Obj[id].obj || !memcmp(Obj[id].obj,item,sizeof *item));
}
static int room_object_conflict(const room *r,const object *item,int except)
{
    object other;
    int i,id;
    for (i=0;i<10;i++) if (i!=except && (id=r->perm_obj[i].misc)) {
        if (id<0 || !hd_dm_object_template((unsigned)id,&other) ||
            !strcasecmp(item->name,other.name)) return 1;
    }
    return 0;
}
static int permanent_object_edit(creature *player,room *current,const char *action,char *rest)
{
    room candidate=*current;
    unsigned slot,id=0,seconds=0;
    int i,clear=0,interval_only=!strcmp(action,"objrespawn");
    object item;
    char *second,*third,audit[32];
    time_t now;
    if (!*rest && !interval_only) {
        print(player->fd,"Room %d permanent object slots (0 = empty):\n",current->rom_num);
        for (i=0;i<10;i++)
            print(player->fd,"  slot %d: template %d | interval %ld seconds | last timer %ld\n",
                i+1,current->perm_obj[i].misc,(long)current->perm_obj[i].interval,(long)current->perm_obj[i].ltime);
        return 0;
    }
    second=strchr(rest,' ');
    if (!second) goto usage;
    *second++=0; while (*second==' ') second++;
    if (!hd_dm_number(rest,10,&slot) || !slot) goto usage;
    i=(int)slot-1;
    if (interval_only || !strcmp(second,"clear")) {
        if (interval_only && (!hd_dm_number(second,86400,&seconds) || seconds<300)) goto usage;
        if (!current->perm_obj[i].misc) {
            print(player->fd,"That permanent object slot is empty.\n"); return 0;
        }
        if (current->perm_obj[i].misc<0 ||
            !verified_room_object((unsigned)current->perm_obj[i].misc,&item) ||
            room_object_conflict(current,&item,i)) goto protected_slot;
        if (interval_only) {
            if (current->perm_obj[i].ltime<0 ||
                current->perm_obj[i].ltime>LONG_MAX-(long)seconds) {
                print(player->fd,"Existing object timer is invalid; room unchanged.\n"); return 0;
            }
            if (current->perm_obj[i].interval==(long)seconds) {
                print(player->fd,"Object respawn interval already set; unchanged.\n"); return 0;
            }
            candidate.perm_obj[i].interval=(long)seconds;
            snprintf(audit,sizeof audit,"ot%u:%u:%d",slot,seconds,current->rom_num);
        } else {
            clear=1;
            memset(&candidate.perm_obj[i],0,sizeof candidate.perm_obj[i]);
            snprintf(audit,sizeof audit,"op%u:0:%d",slot,current->rom_num);
        }
    } else {
        third=strchr(second,' ');
        if (!third) goto usage;
        *third++=0; while (*third==' ') third++;
        if (!hd_dm_number(second,OMAX-1,&id) || !id ||
            !hd_dm_number(third,86400,&seconds) || seconds<300) goto usage;
        if (current->perm_obj[i].misc || current->perm_obj[i].ltime || current->perm_obj[i].interval) {
            print(player->fd,"Permanent object slot is not empty; clear it explicitly first.\n"); return 0;
        }
        if (!verified_room_object(id,&item) || room_object_conflict(current,&item,i)) goto protected_slot;
        now=time(NULL);
        if (now<=0 || now>LONG_MAX-(long)seconds) {
            print(player->fd,"Server clock cannot represent the new timer; room unchanged.\n"); return 0;
        }
        candidate.perm_obj[i].misc=(short)id;
        candidate.perm_obj[i].interval=(long)seconds;
        candidate.perm_obj[i].ltime=(long)now;
        snprintf(audit,sizeof audit,"op%u:%u:%d",slot,id,current->rom_num);
    }
    if (!quiet_room(player,current) || current->first_obj) {
        print(player->fd,"Object edits require a quiet empty room: only you, no monsters, objects or combat.\n"); return 0;
    }
    if (!hd_staff_authorize_action(player,HD_ROLE_ADMIN,"buildtry",player->name,audit)) return 0;
    if (!save_room(&candidate,0)) {
        print(player->fd,"Permanent object slot could not be saved; the edit was not applied.\n"); return 0;
    }
    current->perm_obj[i]=candidate.perm_obj[i];
    if (interval_only)
        print(player->fd,"Object slot %u interval %u seconds saved; last timer preserved.\n",slot,seconds);
    else if (clear) print(player->fd,"Object slot %u cleared and saved.\n",slot);
    else print(player->fd,"Object slot %u template %u saved; first eligibility after %u seconds.\n",slot,id,seconds);
    return 0;
protected_slot:
    print(player->fd,"Object template is protected, unverified, or conflicts by name. Room unchanged.\n"); return 0;
usage:
    print(player->fd,"Use *rpermobj [slot 1-10 <ordinary item id> <300-86400 seconds>|slot clear] or *rorespawn <slot> <300-86400 seconds>.\n"); return 0;
}

/* Only ordinary one-way exits are editable here. Native locked, keyed,
 * guarded, special and otherwise restricted exits retain their semantics. */
static int ordinary_exit(const exit_ *e)
{
    exit_ allowed={0};
    size_t i;
    F_SET(&allowed,XCLOSS); F_SET(&allowed,XCLOSD); F_SET(&allowed,XSECRT);
    if (e->key || e->ltime.misc) return 0;
    for (i=0;i<sizeof e->flags;i++)
        if ((unsigned char)e->flags[i] & ~(unsigned char)allowed.flags[i]) return 0;
    if (!F_ISSET(e,XCLOSS))
        return !F_ISSET(e,XCLOSD) && !e->ltime.interval && !e->ltime.ltime;
    return e->ltime.interval>=30 && e->ltime.interval<=3600 &&
        e->ltime.ltime>=0 && e->ltime.ltime<=LONG_MAX-e->ltime.interval;
}

/* The staff audit value holds at most 15 characters. Compact, unique
 * direction codes retain the complete room and interval in that limit. */
static const char *exit_audit_direction(const char *name)
{
    static const struct { const char *name,*code; } directions[]={
        {"north","n"},{"south","s"},{"east","e"},{"west","w"},
        {"northeast","ne"},{"northwest","nw"},{"southeast","se"},{"southwest","sw"},
        {"up","u"},{"down","d"}
    };
    size_t i;
    for (i=0;i<sizeof directions/sizeof directions[0];i++)
        if (!strcmp(name,directions[i].name)) return directions[i].code;
    return NULL;
}
static int exit_edit(creature *player,room *current,const char *action,char *rest)
{
    xtag *tag,*selected=NULL;
    exit_ *original,candidate;
    char *mode,*value=NULL,audit[32];
    const char *audit_dir;
    unsigned seconds=0;
    int secret=!strcmp(action,"exitflag"),enable;
    time_t now;
    mode=strchr(rest,' ');
    if (mode) {
        *mode++=0; while (*mode==' ') mode++;
        value=strchr(mode,' ');
        if (value) { *value++=0; while (*value==' ') value++; }
    }
    if (!direction(rest) || !(audit_dir=exit_audit_direction(rest))) goto usage;
    for (tag=current->first_ext;tag;tag=tag->next_tag)
        if (tag->ext && !strncmp(tag->ext->name,rest,sizeof tag->ext->name)) {
            if (selected) {
                print(player->fd,"Multiple matching exits; edit refused.\n"); return 0;
            }
            selected=tag;
        }
    if (!selected) { print(player->fd,"That exit does not exist.\n"); return 0; }
    original=selected->ext;
    if (hd_build_access(player,original->room)!=1) {
        print(player->fd,"The destination must also be in your assigned range.\n"); return 0;
    }
    if (!ordinary_exit(original)) {
        print(player->fd,"Keyed, restricted or unverified exit is protected.\n"); return 0;
    }
    if (!mode || !*mode) {
        print(player->fd,"Exit %s -> %d | %s | secret %s\n",rest,original->room,
              F_ISSET(original,XCLOSS)?"closable door":"plain passage",
              F_ISSET(original,XSECRT)?"on":"off");
        if (F_ISSET(original,XCLOSS))
            print(player->fd,"Door %s | auto-close %ld seconds\n",
                F_ISSET(original,XCLOSD)?"closed":"open",original->ltime.interval);
        return 0;
    }
    candidate=*original;
    if (secret) {
        if (strcmp(mode,"secret") || !value || (strcmp(value,"on") && strcmp(value,"off"))) goto usage;
        enable=!strcmp(value,"on");
        if (enable) F_SET(&candidate,XSECRT); else F_CLR(&candidate,XSECRT);
        snprintf(audit,sizeof audit,"xs:%d:%s:%d",current->rom_num,audit_dir,enable);
    } else if (!strcmp(mode,"plain") && !value) {
        F_CLR(&candidate,XCLOSS); F_CLR(&candidate,XCLOSD);
        memset(&candidate.ltime,0,sizeof candidate.ltime);
        snprintf(audit,sizeof audit,"xd:%d:%s:0",current->rom_num,audit_dir);
    } else if (!strcmp(mode,"closable") && value && hd_dm_number(value,3600,&seconds) && seconds>=30) {
        if (!F_ISSET(original,XCLOSS)) {
            now=time(NULL);
            if (now<=0 || now>LONG_MAX-(long)seconds) {
                print(player->fd,"Server clock cannot represent the door timer.\n"); return 0;
            }
            F_SET(&candidate,XCLOSS); F_SET(&candidate,XCLOSD);
            candidate.ltime.ltime=(long)now;
        } else if (original->ltime.ltime>LONG_MAX-(long)seconds) {
            print(player->fd,"Existing door timer cannot represent the new interval.\n"); return 0;
        }
        candidate.ltime.interval=(long)seconds;
        snprintf(audit,sizeof audit,"xd:%d:%s:%u",current->rom_num,audit_dir,seconds);
    } else goto usage;
    if (!memcmp(&candidate,original,sizeof candidate)) {
        print(player->fd,"Exit setting already set; unchanged.\n"); return 0;
    }
    if (!quiet_room(player,current)) {
        print(player->fd,"Exit edits require a quiet room: only you, no monsters or combat.\n"); return 0;
    }
    if (!hd_staff_authorize_action(player,HD_ROLE_ADMIN,"buildtry",player->name,audit)) return 0;
    /* Serialize the candidate with the existing list, restoring the live
     * pointer before returning even when persistence is refused. */
    selected->ext=&candidate;
    enable=save_room(current,0);
    selected->ext=original;
    if (!enable) {
        print(player->fd,"Exit setting could not be saved; room unchanged.\n"); return 0;
    }
    *original=candidate;
    if (secret) print(player->fd,"Exit %s secret %s saved.\n",rest,value);
    else if (seconds) print(player->fd,"Exit %s closable door %u seconds saved.\n",rest,seconds);
    else print(player->fd,"Exit %s plain passage saved.\n",rest);
    return 0;
usage:
    print(player->fd,"Use *xdoor <direction> [plain|closable <30-3600 seconds>] or *xflagset <direction> [secret on|off].\n");
    return 0;
}

int hbuild(creature *player, cmd *command)
{
    char storage[256], *action, *rest, *split, *description;
    room *current = player->parent_rom, *destination, candidate;
    xtag *exit_tag, **link_at;
    int id, ok, compat;
    cmd alias;
    if (hd_staff_role(player)!=HD_ROLE_IMPLEMENTOR && !permission(player, HD_ROLE_ADMIN)) return 0;
    compat=build_alias(player,command,&alias);
    if (compat<0) { print(player->fd, "Use *rdescribe <text> | *link <direction> <room> | *runlink <direction> | *rname <text> | *rtraffic [0-100] | *blist [mine|all].\n"); return 0; }
    if (compat) command=&alias;
    if (!arguments(command, storage, &action, &rest)) {
        print(player->fd, "Use printable text; see help hbuild.\n"); return 0;
    }
    /* Implementors may maintain assignment records, not edit rooms. */
    if (hd_staff_role(player)==HD_ROLE_IMPLEMENTOR) {
        if (hd_build_ranges(player,action,rest)) return 0;
        print(player->fd,"Admin permission required for room editing. Implementor range tools: hbuild assign | unassign | ranges | mine.\n");
        return 0;
    }
    if (!*action || !strcmp(action, "help")) {
        print(player->fd, "HBUILD: mine | info | create <room> | name <text> | describe <text> | link <direction> <room> | unlink <direction> | traffic [0-100] | spawn [slot template] | perm | respawn | permobj | objrespawn | levels | flagset | door | exitflag\nAdmins and owners can edit all rooms; Implementors can manage assign/unassign/ranges. Default assignment: 50 rooms.\nChanges save immediately; links are one-way. See help hbuild.\n");
        return 0;
    }
    if (hd_build_ranges(player, action, rest)) return 0;
    id = !strcmp(action, "create") ? number(rest) : current ? current->rom_num : -1;
    ok = hd_build_access(player, id);
    if (ok < 0) { print(player->fd, "Builder assignments or staff data are unavailable; no changes allowed.\n"); return 0; }
    if (strcmp(action, "info") && !ok) {
        print(player->fd, "Building requires an assigned room range. Use hbuild mine; ask an owner to assign rooms.\n"); return 0;
    }
    if (!current || current->rom_num < 1 || current->rom_num >= RMAX) {
        print(player->fd, "Your current room is unavailable for building.\n"); return 0;
    }
    if (!strcmp(action, "info") && !*rest) {
        print(player->fd, "Room %d: %s\n", current->rom_num, current->name);
        for (exit_tag = current->first_ext; exit_tag; exit_tag = exit_tag->next_tag)
            print(player->fd, "  %s -> %d\n", exit_tag->ext->name, exit_tag->ext->room);
        return 0;
    }
    if (!strcmp(action, "create") && (id = number(rest)) >= 2) {
        memset(&candidate, 0, sizeof(candidate));
        candidate.rom_num = id;
        snprintf(candidate.name, sizeof(candidate.name), "New room %d", id);
        if (!record(player, HD_ROLE_PLAYER, "buildtry", player->name, "create", id)) return 0;
        if (save_room(&candidate, 1)) print(player->fd, "Created room %d. Use hdm goto %d to enter it.\n", id, id);
        else print(player->fd, "Room already exists or could not be saved; no existing room was replaced.\n");
        return 0;
    }
    if (!strcmp(action,"perm") || !strcmp(action,"respawn")) return permanent_edit(player,current,action,rest);
    if (!strcmp(action,"permobj") || !strcmp(action,"objrespawn")) return permanent_object_edit(player,current,action,rest);
    if (!strcmp(action,"door") || !strcmp(action,"exitflag")) return exit_edit(player,current,action,rest);
    candidate = *current;
    if (!strcmp(action,"levels")) {
        unsigned low,high;
        char audit_value[32];
        if (!*rest) {
            print(player->fd,"Room %d entry levels %u-%u (0 = unrestricted).\n",
                current->rom_num,(unsigned)(unsigned char)current->lolevel,
                (unsigned)(unsigned char)current->hilevel);
            return 0;
        }
        split=strchr(rest,' ');
        if (!split) goto levels_usage;
        *split++=0; while (*split==' ') split++;
        if (!hd_dm_number(rest,25,&low) || !hd_dm_number(split,25,&high) ||
            (high && low>high)) goto levels_usage;
        if (low==(unsigned)(unsigned char)current->lolevel &&
            high==(unsigned)(unsigned char)current->hilevel) {
            print(player->fd,"Room entry levels already set; unchanged.\n"); return 0;
        }
        if (!quiet_room(player,current)) {
            print(player->fd,"Entry level edits require a quiet room: only you, no monsters or combat.\n"); return 0;
        }
        candidate.lolevel=(char)low; candidate.hilevel=(char)high;
        snprintf(audit_value,sizeof audit_value,"rl:%d:%u:%u",current->rom_num,low,high);
        if (!hd_staff_authorize_action(player,HD_ROLE_ADMIN,"buildtry",player->name,audit_value)) return 0;
        if (!save_room(&candidate,0)) {
            print(player->fd,"Entry levels could not be saved; the edit was not applied.\n"); return 0;
        }
        current->lolevel=candidate.lolevel; current->hilevel=candidate.hilevel;
        print(player->fd,"Room %d entry levels %u-%u saved.\n",current->rom_num,low,high);
        return 0;
levels_usage:
        print(player->fd,"Use *rlevels [minimum maximum] (0-25, zero = unrestricted; minimum cannot exceed nonzero maximum).\n");
        return 0;
    }
    if (!strcmp(action,"flagset")) {
        static const struct { const char *name; unsigned bit; } flags[]={
            {"indoors",RNDOOR},{"dark-always",RDARKR},{"dark-night",RDARKN}
        };
        unsigned i,bit;
        int enable;
        char audit_value[32];
        if (!*rest) {
            print(player->fd,"Editable environmental flags:\n");
            for (i=0;i<sizeof flags/sizeof flags[0];i++)
                print(player->fd,"  %s %s\n",flags[i].name,F_ISSET(current,flags[i].bit)?"on":"off");
            return 0;
        }
        split=strchr(rest,' ');
        if (!split) goto flagset_usage;
        *split++=0; while (*split==' ') split++;
        if (strcmp(split,"on") && strcmp(split,"off")) goto flagset_usage;
        enable=!strcmp(split,"on");
        for (i=0;i<sizeof flags/sizeof flags[0];i++)
            if (!strcasecmp(rest,flags[i].name)) break;
        if (i==sizeof flags/sizeof flags[0]) goto flagset_usage;
        bit=flags[i].bit;
        if (!!F_ISSET(current,bit)==enable) {
            print(player->fd,"Room flag already set; unchanged.\n"); return 0;
        }
        if (enable && ((bit==RDARKR && F_ISSET(current,RDARKN)) ||
                       (bit==RDARKN && F_ISSET(current,RDARKR)))) {
            print(player->fd,"Turn off the other darkness flag first. Room unchanged.\n"); return 0;
        }
        if (!quiet_room(player,current)) {
            print(player->fd,"Environmental edits require a quiet room: only you, no monsters or combat.\n"); return 0;
        }
        if (enable) F_SET(&candidate,bit); else F_CLR(&candidate,bit);
        snprintf(audit_value,sizeof audit_value,"rf:%d:%u:%d",current->rom_num,bit,enable);
        if (!hd_staff_authorize_action(player,HD_ROLE_ADMIN,"buildtry",player->name,audit_value)) return 0;
        if (!save_room(&candidate,0)) {
            print(player->fd,"Room flag could not be saved; the edit was not applied.\n"); return 0;
        }
        memcpy(current->flags,candidate.flags,sizeof current->flags);
        print(player->fd,"Room %d flag %s %s saved.\n",current->rom_num,flags[i].name,split);
        return 0;
flagset_usage:
        print(player->fd,"Use *rflagset [indoors|dark-always|dark-night on|off].\n");
        return 0;
    }
    if (!strcmp(action, "spawn")) {
        unsigned slot, template_id;
        creature template_record;
        char audit_value[32];
        if (!*rest) {
            int i;
            print(player->fd,"Room %d wandering slots (0 = empty):\n",current->rom_num);
            for (i=0;i<10;i++) print(player->fd,"  slot %d: %d\n",i+1,current->random[i]);
            return 0;
        }
        split=strchr(rest,' ');
        if (!split) goto spawn_usage;
        *split++=0;
        while (*split==' ') split++;
        if (!hd_dm_number(rest,10,&slot) || !slot ||
            !hd_dm_number(split,CMAX-1,&template_id) || template_id>32767u) goto spawn_usage;
        if (template_id && (!hd_dm_monster_template(template_id,&template_record) ||
                            F_ISSET(&template_record,MPERMT))) {
            print(player->fd,"Choose an existing valid non-permanent monster template. Room unchanged.\n");
            return 0;
        }
        if (template_id && template_conflict(&template_record,current,0)) {
            print(player->fd,"A permanent template conflicts by name or cannot be verified; room unchanged.\n"); return 0;
        }
        if (current->random[slot-1]==(int)template_id) {
            print(player->fd,"Wandering slot already set; unchanged.\n");
            return 0;
        }
        candidate.random[slot-1]=template_id;
        snprintf(audit_value,sizeof audit_value,"s%u:%u:%d",slot,template_id,current->rom_num);
        if (!hd_staff_authorize_action(player,HD_ROLE_ADMIN,"buildtry",player->name,audit_value)) return 0;
        if (!save_room(&candidate,0)) {
            print(player->fd,"Wandering slot could not be saved; the edit was not applied.\n");
            return 0;
        }
        current->random[slot-1]=candidate.random[slot-1];
        print(player->fd,"Room %d wandering slot %u template %u saved.\n",current->rom_num,slot,template_id);
        return 0;
spawn_usage:
        print(player->fd,"Use *rspawn [slot 1-10 <monster template id|0>]. 0 clears a slot.\n");
        return 0;
    }
    if (!strcmp(action, "traffic")) {
        const char *p;
        unsigned value = 0;
        char operation[12];
        if (!*rest) {
            print(player->fd, "Room %d traffic %u%%. Use *rtraffic <0-100>.\n", current->rom_num, (unsigned)(unsigned char)current->traffic);
            return 0;
        }
        if (strlen(rest) > 3) goto traffic_usage;
        for (p = rest; *p; p++) {
            if (*p < '0' || *p > '9') goto traffic_usage;
            value = value * 10 + (unsigned)(*p - '0');
        }
        if (value > 100) goto traffic_usage;
        if (value == (unsigned)(unsigned char)current->traffic) {
            print(player->fd, "Room %d traffic already %u%%; unchanged.\n", current->rom_num, value);
            return 0;
        }
        candidate.traffic = value;
        snprintf(operation, sizeof operation, "traffic%u", value);
        if (!record(player, HD_ROLE_ADMIN, "buildtry", player->name, operation, current->rom_num)) return 0;
        if (!save_room(&candidate, 0)) {
            print(player->fd, "Room traffic could not be saved; the edit was not applied.\n");
            return 0;
        }
        current->traffic = candidate.traffic;
        print(player->fd, "Room %d traffic %u%% saved.\n", current->rom_num, value);
        return 0;
traffic_usage:
        print(player->fd, "Use *rtraffic <0-100> (whole percentage).\n");
        return 0;
    }
    if ((!strcmp(action, "name") || !strcmp(action, "describe")) && *rest) {
        if (strlen(rest) > (!strcmp(action, "name") ? 79U : 180U)) {
            print(player->fd, "Names allow 1-79 characters; descriptions allow 1-180.\n"); return 0;
        }
        description = NULL;
        if (!strcmp(action, "name")) strcpy(candidate.name, rest);
        else {
            description = malloc(strlen(rest) + 2);
            if (!description) { print(player->fd, "Not enough memory; room unchanged.\n"); return 0; }
            sprintf(description, "%s\n", rest);
            candidate.long_desc = description;
        }
        if (!record(player, HD_ROLE_PLAYER, "buildtry", player->name, action, current->rom_num)) {
            free(description); return 0;
        }
        ok = save_room(&candidate, 0);
        if (ok) {
            if (description) free(current->long_desc);
            *current = candidate;
            print(player->fd, "Room %d %s saved.\n", current->rom_num, action);
        } else { free(description); print(player->fd, "Room could not be saved; the edit was not applied.\n"); }
        return 0;
    }
    if (!strcmp(action, "link") || !strcmp(action, "unlink")) {
        split = strchr(rest, ' ');
        if (split) { *split++ = 0; while (*split == ' ') split++; }
        if (!direction(rest) || (!strcmp(action, "link") && (!split || (id = number(split)) < 0))
                || (!strcmp(action, "unlink") && split)) goto usage;
        link_at = &current->first_ext;
        while (*link_at && strcmp((*link_at)->ext->name, rest)) link_at = &(*link_at)->next_tag;
        if (!strcmp(action, "link")) {
            if (hd_build_access(player, id) != 1) { print(player->fd, "The destination must also be in your assigned range; ask an owner to connect it to the public world.\n"); return 0; }
            if (*link_at) { print(player->fd, "That exit already exists. Unlink it explicitly before replacing it.\n"); return 0; }
            if (load_rom(id, &destination) < 0) { print(player->fd, "Destination room does not exist.\n"); return 0; }
            exit_tag = calloc(1, sizeof(*exit_tag));
            if (!exit_tag) return 0;
            exit_tag->ext = calloc(1, sizeof(*exit_tag->ext));
            if (!exit_tag->ext) { free(exit_tag); return 0; }
            strcpy(exit_tag->ext->name, rest);
            exit_tag->ext->room = id;
            if (!record(player, HD_ROLE_PLAYER, "buildtry", player->name, "link", current->rom_num)) {
                free(exit_tag->ext); free(exit_tag); return 0;
            }
            *link_at = exit_tag;
            if (!save_room(current, 0)) {
                *link_at = NULL; free(exit_tag->ext); free(exit_tag);
                print(player->fd, "Exit could not be saved; room unchanged.\n"); return 0;
            }
            print(player->fd, "Exit %s to room %d saved (one-way).\n", rest, id);
        } else {
            if (!*link_at) { print(player->fd, "That exit does not exist.\n"); return 0; }
            if (!record(player, HD_ROLE_PLAYER, "buildtry", player->name, "unlink", current->rom_num)) return 0;
            exit_tag = *link_at;
            *link_at = exit_tag->next_tag;
            if (!save_room(current, 0)) {
                *link_at = exit_tag; print(player->fd, "Exit could not be saved; room unchanged.\n"); return 0;
            }
            free(exit_tag->ext); free(exit_tag);
            print(player->fd, "Exit %s removed and saved.\n", rest);
        }
        return 0;
    }
usage:
    print(player->fd, "Use help hbuild for exact syntax; room numbers must be 2-8999.\n");
    return 0;
}

static creature *target_player(creature *actor, const char *name)
{
    char canonical[20];
    size_t i, length = strlen(name);
    creature *target;
    int role;
    if (length < 3 || length >= sizeof(canonical)) return NULL;
    for (i = 0; i < length; i++) {
        if (!((name[i] >= 'a' && name[i] <= 'z') || (name[i] >= 'A' && name[i] <= 'Z'))) return NULL;
        canonical[i] = (char)(i ? tolower((unsigned char)name[i]) : toupper((unsigned char)name[i]));
    }
    canonical[length] = 0;
    target = find_who(canonical);
    if (!target || target->type != PLAYER) return NULL;
    role = hd_staff_role(target);
    if (target != actor && (role < 0 || hd_staff_rank(role) >= hd_staff_rank(hd_staff_role(actor)) || !strcmp(target->name, DMNAME))) return NULL;
    return target;
}

static int in_combat(creature *player)
{
    ctag *occupant;
    etag *enemy;
    int group;
    if (player->first_enm) return 1;
    /* Mordor keeps monster hostility on the monster, not on its victim. */
    for (group = 0; group < 2; group++) {
        occupant = group ? player->parent_rom->first_ply : player->parent_rom->first_mon;
        for (; occupant; occupant = occupant->next_tag)
            for (enemy = occupant->crt->first_enm; enemy; enemy = enemy->next_tag)
                if (!strcmp(enemy->enemy, player->name)) return 1;
    }
    return 0;
}

int hdm(creature *player, cmd *command)
{
    char storage[256], *action, *rest;
    creature *target = player;
    room *destination = player->parent_rom;
    int id, required;
    if (!permission(player, HD_ROLE_ADMIN)) return 0;
    if (!arguments(command, storage, &action, &rest)) { print(player->fd, "Use help hdm for syntax.\n"); return 0; }
    if (!*action || !strcmp(action, "help")) {
        print(player->fd, "HDM: goto <room> (admin+ anywhere), restore (admin+); bring <character>, restore <character> (admin+).\nOther targets must be online and below your role. See help hdm.\n"); return 0;
    }
    required = HD_ROLE_ADMIN;
    if (!strcmp(action, "goto")) {
        id = number(rest);
        if (id < 0 || load_rom(id, &destination) < 0) { print(player->fd, "Use hdm goto <existing room 2-8999>.\n"); return 0; }
    } else if (!strcmp(action, "bring") || !strcmp(action, "restore")) {
        if (!strcmp(action, "bring") && !*rest) { print(player->fd, "Use hdm bring <character>.\n"); return 0; }
        if (*rest) target = target_player(player, rest);
        if (!target) { print(player->fd, "Target must be an online character below your role; founder and peers are protected.\n"); return 0; }
    } else { print(player->fd, "Use help hdm for exact syntax.\n"); return 0; }
    if (F_ISSET(target, PALIAS) || !target->parent_rom || !destination) {
        print(player->fd, "The target must be in a room and not possessing a creature.\n"); return 0;
    }
    if (!strcmp(action, "restore")) {
        if (target->hpmax <= 0 || target->mpmax < 0) { print(player->fd, "The target's maximum health or mana is invalid.\n"); return 0; }
        if (!record(player, required, "powertry", target->name, "restore", -1)) return 0;
        target->hpcur = target->hpmax; target->mpcur = target->mpmax;
        print(target->fd, "Your health and mana were restored by %s.\n", player->name);
        print(player->fd, "Restored %s. Use save to retain the restored values.\n", target->name);
    } else {
        if (in_combat(target)) { print(player->fd, "Finish combat before teleporting.\n"); return 0; }
        if (!record(player, required, "powertry", target->name, action, destination->rom_num)) return 0;
        if (target->parent_rom != destination) {
            del_ply_rom(target, target->parent_rom);
            add_ply_rom(target, destination);
        }
        print(target->fd, "Teleported by %s to room %d.\n", player->name, destination->rom_num);
        print(player->fd, "Teleported %s to room %d.\n", target->name, destination->rom_num);
    }
    return 0;
}
