/* Real native spy code, synthetic authenticated sessions and audit authority. */
#include "mstruct.h"
#include "native_spy.h"
#include "hollowdeep_staff.h"
#include "hollowdeep_home.h"
#include "hollowdeep_social.h"
#include <stdio.h>
#include <stdarg.h>
#include <string.h>
#include <time.h>
int Tablesize=PMAX;
struct { creature *ply; iobuf *io; extra *extr; } Ply[PMAX];
static creature p[4]; static iobuf io[4]; static extra ext[4]; static room r[4];
static int roles[4], audit_ok=1, audit_starts, audit_stops;
static time_t fake_time=10;
static char out[4][8192]; static unsigned checks;
#define CHECK(x) do { ++checks; if (!(x)) { fprintf(stderr,"Spy check %d failed: %s\n",__LINE__,#x); return 1; } } while (0)
void command(void) {}
void private_prompt(void) {}
time_t hd_spy_test_now(void) { return fake_time; }
int hd_staff_rank(int role) { return role==HD_ROLE_OWNER?3:role==HD_ROLE_ADMIN?2:role==HD_ROLE_MOD||role==HD_ROLE_IMPLEMENTOR?1:role==HD_ROLE_PLAYER?0:-1; }
int hd_staff_role(creature *who) { return roles[who->fd]; }
int hd_staff_spy_pair(creature *a,creature *b) { return a!=b && hd_staff_rank(hd_staff_role(a))>=2 && hd_staff_role(b)==HD_ROLE_PLAYER && b->class<CARETAKER; }
int hd_staff_authorize_action(creature *a,int required,const char *action,const char *target,const char *value) {
    (void)a; (void)required; (void)target;
    if (!audit_ok || strcmp(action,"powertry")) return 0;
    if (!strcmp(value,"spystart")) audit_starts++;
    else if (!strcmp(value,"spystop")) audit_stops++;
    else return 0;
    return 1;
}
void print(int fd,const char *fmt,...) {
    va_list ap; char msg[2048]; size_t used;
    if (fd<0 || fd>=4) return;
    va_start(ap,fmt); vsnprintf(msg,sizeof msg,fmt,ap); va_end(ap);
    used=strlen(out[fd]); snprintf(out[fd]+used,sizeof(out[fd])-used,"%s",msg);
    hd_spy_output(fd,msg); /* exactly model the real print hook, including recursion */
}
static void attach(int fd,const char *name,int role) {
    memset(&p[fd],0,sizeof p[fd]); memset(&io[fd],0,sizeof io[fd]);
    strcpy(p[fd].name,name); p[fd].fd=fd; p[fd].type=PLAYER; p[fd].rom_num=100+fd; r[fd].rom_num=100+fd; p[fd].parent_rom=&r[fd];
    Ply[fd].ply=&p[fd]; Ply[fd].io=&io[fd]; Ply[fd].extr=&ext[fd]; io[fd].intrpt=2; io[fd].fn=command; io[fd].fnparam=1;
    roles[fd]=role; hd_spy_login(fd);
}
static void run(int fd,const char *name) { cmd c={0}; c.num=2; snprintf(c.str[1],sizeof c.str[1],"%s",name); hd_spy_command(&p[fd],&c); }
static void dispatch(int fd,int number,const char *resolved,const char *input,const char *view) {
    cmd c={0}; snprintf(c.fullstr,sizeof c.fullstr,"%s",input);
    hd_spy_begin(fd,number,resolved,&c); print(fd,"%s",view); hd_spy_end();
}
static void reset(void) { memset(out,0,sizeof out); }
static int has(int fd,const char *s) { return strstr(out[fd],s)!=NULL; }
int main(void) {
    attach(0,"Admin",HD_ROLE_ADMIN); attach(1,"Hero",HD_ROLE_PLAYER); attach(2,"Mod",HD_ROLE_MOD); attach(3,"Owner",HD_ROLE_OWNER);
    run(2,"Hero"); CHECK(has(2,"Admin or owner")); CHECK(!audit_starts);
    reset(); run(0,"Mod"); CHECK(has(0,"eligible online")); CHECK(!audit_starts);
    reset(); audit_ok=0; run(0,"Hero"); CHECK(has(0,"audit or clock")); CHECK(!audit_starts && !has(1,"started")); audit_ok=1;
    reset(); run(0,"Hero"); CHECK(audit_starts==1 && has(0,"Spy active") && has(1,"observation started"));
    CHECK(!F_ISSET(&p[0],PDMINV) && !F_ISSET(&p[0],PSPYON));
    reset(); dispatch(1,2,"look","look sword","A shiny sword."); CHECK(has(0,"command] look sword") && has(0,"view] A shiny sword.")); CHECK(has(1,"A shiny sword.")); CHECK(!*out[2] && !*out[3]);
    reset(); dispatch(1,17,"tell","tell Mod PRIVATE_CANARY","PRIVATE_CANARY"); CHECK(has(0,"command] tell") && !has(0,"PRIVATE_CANARY"));
    reset(); dispatch(1,78,"password","password SECRET_CANARY","SECRET_CANARY"); CHECK(has(0,"command] password") && !has(0,"SECRET_CANARY"));
    reset(); dispatch(1,54,"readmail","readmail","MAIL_CANARY"); CHECK(has(0,"command] readmail") && !has(0,"MAIL_CANARY"));
    reset(); hd_spy_unresolved(1); print(1,"UNRESOLVED_CANARY"); CHECK(has(0,"unrecognized") && !has(0,"UNRESOLVED_CANARY"));
    reset(); print(1,"Incoming private tell CANARY"); CHECK(!*out[0]);
    reset(); { cmd other={0}; strcpy(other.fullstr,"north"); hd_spy_begin(2,1,"north",&other); print(1,"Mod arrives from the south."); hd_spy_end(); } CHECK(has(0,"Mod arrives from the south") && !has(0,"command] north"));
    reset(); hd_spy_combat_begin(); print(1,"A monster strikes you."); hd_spy_end(); CHECK(has(0,"A monster strikes you."));
    reset(); run(3,"Hero"); CHECK(has(3,"already active") && audit_starts==1);
    reset(); run(0,"status"); CHECK(has(0,"Spy active on Hero"));
    reset(); run(0,"off"); CHECK(audit_stops==1 && has(1,"ended") && has(0,"ended")); reset(); dispatch(1,2,"look","look","NOT_CAPTURED"); CHECK(!*out[0]);
    run(0,"Hero"); reset(); roles[0]=HD_ROLE_PLAYER; dispatch(1,2,"look","look","REVOKED"); CHECK(!has(0,"REVOKED") && has(1,"ended")); roles[0]=HD_ROLE_ADMIN;
    run(0,"Hero"); reset(); roles[1]=HD_ROLE_MOD; hd_spy_tick(); CHECK(has(1,"ended")); roles[1]=HD_ROLE_PLAYER;
    run(0,"Hero"); reset(); hd_spy_begin(1,78,"password",NULL); io[1].fn=private_prompt; hd_spy_end(); print(1,"LOGIN_CANARY"); CHECK(!has(0,"LOGIN_CANARY") && has(0,"ended")); io[1].fn=command;
    run(0,"Hero"); reset(); hd_spy_logout(1); attach(1,"Newhero",HD_ROLE_PLAYER); dispatch(1,2,"look","look","RECONNECT_CANARY"); CHECK(!has(0,"RECONNECT_CANARY") && has(0,"ended"));
    run(0,"Newhero"); reset(); hd_spy_logout(0); attach(0,"Newadmin",HD_ROLE_ADMIN); dispatch(1,2,"look","look","WATCHER_REUSE"); CHECK(!has(0,"WATCHER_REUSE") && has(1,"ended"));
    run(0,"Newhero"); reset(); fake_time+=600; hd_spy_tick(); dispatch(1,2,"look","look","EXPIRED_CANARY"); CHECK(!has(0,"EXPIRED_CANARY") && has(0,"ended"));
    /* Private rooms must be excluded before command, view or combat capture.
     * A split old/new room number is still protected; leaving never resumes. */
    reset(); p[1].rom_num=HD_HOME_FIRST_ROOM; run(0,"Newhero"); CHECK(has(0,"eligible online") && !has(1,"started"));
    p[1].rom_num=101; r[1].rom_num=HD_HOME_FIRST_ROOM; reset(); run(0,"Newhero"); CHECK(has(0,"eligible online"));
    r[1].rom_num=101; run(0,"Newhero"); CHECK(has(1,"started")); reset();
    { cmd c={0}; strcpy(c.fullstr,"north"); hd_spy_begin(1,1,"north",&c); p[1].rom_num=HD_HOME_FIRST_ROOM; print(1,"HOME_VIEW_CANARY"); hd_spy_end(); }
    CHECK(!has(0,"HOME_VIEW_CANARY") && has(0,"ended") && has(1,"ended"));
    reset(); dispatch(1,2,"look","look HOME_COMMAND_CANARY","HOME_VIEW_CANARY"); CHECK(!has(0,"CANARY"));
    reset(); hd_spy_combat_begin(); print(1,"HOME_COMBAT_CANARY"); hd_spy_end(); CHECK(!has(0,"CANARY"));
    p[1].rom_num=101; reset(); dispatch(1,2,"look","look","AFTER_HOME_CANARY"); CHECK(!has(0,"CANARY"));
    run(0,"Newhero"); reset(); p[2].rom_num=HD_HOME_FIRST_ROOM;
    { cmd c={0}; strcpy(c.fullstr,"look"); hd_spy_begin(2,2,"look",&c); print(1,"PRIVATE_ORIGIN_CANARY"); hd_spy_end(); }
    CHECK(!has(0,"CANARY")); p[2].rom_num=102;
    reset(); r[1].rom_num=HD_HOME_FIRST_ROOM; hd_spy_combat_begin(); print(1,"PRIVATE_ROOM_OBJECT_CANARY"); hd_spy_end(); CHECK(!has(0,"CANARY") && has(0,"ended")); r[1].rom_num=101;
    run(0,"Newhero"); reset(); p[0].rom_num=HD_HOME_FIRST_ROOM; hd_spy_tick(); CHECK(has(1,"ended")); p[0].rom_num=100;
    /* Link the actual clan-hall and personal-home room classifiers, not mocks. */
    CHECK(hd_home_is_room(HD_HOME_FIRST_ROOM) && !hd_home_is_room(101));
    CHECK(hd_home_is_room(HD_CLAN_HALL_FIRST) && hd_home_is_room(HD_CLAN_HALL_END-1) &&
          !hd_home_is_room(HD_CLAN_HALL_END));
    reset(); p[1].rom_num=HD_CLAN_HALL_FIRST; run(0,"Newhero");
    CHECK(has(0,"eligible online") && !has(1,"started"));
    p[1].rom_num=101; run(0,"Newhero"); reset();
    { cmd c={0}; strcpy(c.fullstr,"north"); hd_spy_begin(1,1,"north",&c);
      r[1].rom_num=HD_CLAN_HALL_FIRST; print(1,"CLAN_HALL_VIEW_CANARY"); hd_spy_end(); }
    CHECK(!has(0,"CLAN_HALL_VIEW_CANARY") && has(0,"ended")); r[1].rom_num=101;
    printf("Native staff spy: %u checks passed\n",checks); return 0;
}
