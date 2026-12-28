/* Exercise actual transformed native info()/health() and the real read-only
 * provision adapter. The private checkpoint API is a synthetic fixture. */
#include "mstruct.h"
#include "provision_native.h"
#include "provisions.h"
#include <assert.h>
#include <stdarg.h>
#include <stdio.h>
#include <string.h>
#include <stdlib.h>
#include <sys/stat.h>
#include <unistd.h>

struct { creature *ply; iobuf *io; extra *extr; } Ply[PMAX];
struct { char *splstr; int splno; int (*splfn)(); } spllist[128];
char class_str[20][15]={"","Fighter"};
char race_str[20][15]={"","Human"};
long needed_exp[25]={1000};
static char output[8192],records[2][65];
static creature players[2];
static iobuf io[2];
static room place;
static cmd cmnd;
static int reads,saves,updates,read_status=1,staff_eligible=1,home_pending,remort_pending;
static int target_fd;
static unsigned checks;
#define CHECK(c) do {++checks;if(!(c)){fprintf(stderr,"line %d: %s\n%s",__LINE__,#c,output);exit(1);}}while(0)
extern int health(creature *,cmd *),info(creature *,cmd *);
extern void info_2(int,int,char *);

void print(int fd,const char *fmt,...) {
    va_list ap;size_t n=strlen(output);int wrote;
    CHECK(fd==target_fd);va_start(ap,fmt);
    wrote=vsnprintf(output+n,sizeof output-n,fmt,ap);va_end(ap);
    CHECK(wrote>=0&&(size_t)wrote<sizeof output-n);
}
int hd_store_read_provision(const char *name,char *raw) {
    ++reads;
    CHECK(!strcmp(name,players[target_fd].name));
    if(read_status!=1){*raw=0;return read_status;}
    memcpy(raw,records[target_fd],65);return 1;
}
int hd_store_save_provision(const char *name,creature *p,const char *old,const char *next) {
    (void)name;(void)p;(void)old;(void)next;++saves;return -1;
}
int hd_staff_hunt_eligible(creature *p){(void)p;return staff_eligible;}
int hd_home_pending_reload(const creature *p){(void)p;return home_pending;}
int hd_remort_pending_reload(const creature *p){(void)p;return remort_pending;}
void update_ply(creature *p){CHECK(p==&players[target_fd]);++updates;}
int count_inv(creature *p,int ignored){(void)p;(void)ignored;return 0;}
int weight_ply(creature *p){(void)p;return 0;}
int profic(creature *p,int realm){(void)p;(void)realm;return 0;}
int mprofic(creature *p,int realm){(void)p;(void)realm;return 0;}
char *title_ply(creature *p){(void)p;return "Fighter";}
void output_buf(void){}
void command(int fd,int param,char *input){(void)fd;(void)param;(void)input;}

static void expect(const char *a){CHECK(strstr(output,a)!=NULL);}
static void reset_output(int fd) {
    output[0]=0;target_fd=fd;reads=0;updates=0;
}
static void assert_personal_unchanged(const creature *before,const creature *after,int pager) {
    creature expected=*before;
    if(pager)F_SET(&expected,PREADI);
    CHECK(!memcmp(&expected,after,sizeof expected));CHECK(!saves);
}
int main(void) {
    int i;hd_provision_state s;creature before,other;
    CHECK(!mkdir("hollowdeep-data",0700));
    hd_provision_init(&s);CHECK(hd_provision_encode(&s,records[0]));
    s.food=1800;s.water=0;s.water_empty=1;CHECK(hd_provision_encode(&s,records[1]));
    for(i=0;i<2;++i){
        snprintf(players[i].name,sizeof players[i].name,"Player%c",'A'+i);
        players[i].fd=i;players[i].type=PLAYER;players[i].class=1;players[i].level=1;
        players[i].hpcur=players[i].hpmax=100;players[i].mpcur=players[i].mpmax=80;
        players[i].race=1;players[i].parent_rom=&place;
        Ply[i].ply=&players[i];Ply[i].io=&io[i];
        hd_provision_session_start(&players[i]);
    }
    cmnd.num=1;
    reset_output(0);before=players[0];other=players[1];
    CHECK(!health(&players[0],&cmnd));
    expect("Hit Points");expect("Gold Pieces");
    expect("Hunger (food): 120m 00s / 120m (normal)");
    expect("Thirst (water): 90m 00s / 90m (normal)");
    CHECK(reads==1&&!updates);assert_personal_unchanged(&before,&players[0],0);
    CHECK(!memcmp(&other,&players[1],sizeof other));
    reset_output(1);before=players[1];other=players[0];
    CHECK(info(&players[1],&cmnd)==DOPROMPT);
    expect("Hunger (food): 30m 00s / 120m (low)");
    expect("Thirst (water): 0m 00s / 90m (empty; 14m 59s grace)");
    CHECK(strstr(output,"Hunger (food)")<strstr(output,"Proficiencies:"));
    expect("Hit Return, Q to Quit");CHECK(io[1].fn==info_2&&io[1].fnparam==1&&reads==1&&updates==1);
    assert_personal_unchanged(&before,&players[1],1);CHECK(!memcmp(&other,&players[0],sizeof other));
    CHECK(!strstr(output,"120m 00s / 120m (normal)"));
    reset_output(1);s.food=0;s.food_empty=900;s.water=1;s.water_empty=0;
    CHECK(hd_provision_encode(&s,records[1]));before=players[1];
    CHECK(!health(&players[1],&cmnd));expect("Hunger (food): 0m 00s / 120m (critical)");expect("Thirst (water): 0m 01s / 90m (low)");assert_personal_unchanged(&before,&players[1],0);
    reset_output(0);read_status=0;before=players[0];hd_provision_show(&players[0]);expect("not yet recorded");CHECK(reads==1);assert_personal_unchanged(&before,&players[0],0);
    reset_output(0);read_status=-1;hd_provision_show(&players[0]);expect("paused or unavailable");CHECK(reads==1);
    reset_output(0);read_status=1;records[0][0]='z';hd_provision_show(&players[0]);expect("paused or unavailable");CHECK(reads==1);
    reset_output(0);hd_provision_init(&s);CHECK(hd_provision_encode(&s,records[0]));hd_provision_show(&players[0]);expect("120m 00s");CHECK(reads==1);
    reset_output(0);players[0].class=CARETAKER;hd_provision_show(&players[0]);expect("staff exemption");CHECK(!reads);
    players[0].class=1;
    reset_output(0);staff_eligible=0;hd_provision_show(&players[0]);expect("paused or unavailable");CHECK(!reads);staff_eligible=1;
    reset_output(0);home_pending=1;hd_provision_show(&players[0]);expect("paused or unavailable");CHECK(!reads);home_pending=0;
    reset_output(0);remort_pending=1;hd_provision_show(&players[0]);expect("paused or unavailable");CHECK(!reads);remort_pending=0;
    reset_output(0);FILE *f=fopen("hollowdeep-data/provisions.pending","w");CHECK(f);fclose(f);
    hd_provision_show(&players[0]);expect("paused or unavailable");CHECK(!reads);CHECK(!unlink("hollowdeep-data/provisions.pending"));
    reset_output(0);hd_provision_session_stop(&players[0]);hd_provision_show(&players[0]);expect("paused or unavailable");CHECK(!reads);
    hd_provision_session_start(&players[0]);reset_output(0);Ply[0].ply=&players[1];hd_provision_show(&players[0]);CHECK(!output[0]&&!reads);
    Ply[0].ply=&players[0];reset_output(0);F_SET(&players[0],PBLIND);
    CHECK(!health(&players[0],&cmnd));expect("blind");CHECK(!strstr(output,"Hunger")&&!reads);F_CLR(&players[0],PBLIND);
    reset_output(0);players[0].hpcur=0;hd_provision_show(&players[0]);expect("paused or unavailable");CHECK(!reads&&!saves);
    printf("Native hunger/thirst display: %u checks passed (actual info and score handlers)\n",checks);
    return 0;
}
