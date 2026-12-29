#define _GNU_SOURCE
#include <stdio.h>
#include <stdarg.h>
#include <string.h>
#include <stdlib.h>
#include <assert.h>
typedef struct {int fd;} creature;
#define DOCPATH "/fixture"
#define R_OK 4
#define HD_LOG_COMMAND 249
static char buf[10000];
static size_t used;
static void print(int fd,const char *fmt,...){
    va_list ap;int n;(void)fd;va_start(ap,fmt);
    n=vsnprintf(buf+used,sizeof buf-used,fmt,ap);va_end(ap);
    assert(n>=0&&(size_t)n<sizeof buf-used);used+=(size_t)n;
}
static int access(const char *name,int mode){(void)mode;return strstr(name,"/help.77")?-1:0;}
static const struct {const char *cmdstr;int cmdno;} cmdlist[]={
    {"backstab",33},{"backstab",33},{"compass",55},{"provisions",252},{"fish",61},{"cook",62},{"forage",63},
    {"*backstab",105},{"spy",122},{"hbuild",92},{"look",122},{"steal",77},{"gamelog",249},{NULL,0}};
static const struct {const char *splstr;int splno;} spllist[]={
    {"fireball",7},{"frostbolt",14},{"frostbolt",14},{NULL,-1}};
#include "guide_generated.inc"
static void reset(void){used=0;buf[0]=0;}
static int has(const char *s){return strstr(buf,s)!=NULL;}
int main(void){
    creature p={1};hd_help_match m[HD_HELP_LIMIT];size_t n=0,i;
    assert(hd_help_distance("bakcstab","backstab")==1);
    assert(hd_help_distance("firball","fireball")==1);
    assert(hd_help_score("x","backstab")==HD_HELP_NO_SCORE);
    assert(hd_help_score("<bad>","backstab")==HD_HELP_NO_SCORE);
    assert(hd_help_score("zzzzzzzz","backstab")==HD_HELP_NO_SCORE);
    assert(hd_help_score("back","backstab")<hd_help_score("bakcstab","backstab"));
    hd_help_offer(m,&n,"cook","cook",0);hd_help_offer(m,&n,"cook","cook",0);assert(n==1);
    hd_help_offer(m,&n,"cook","cook",2);assert(n==2&&m[0].kind==0);
    hd_help_suggestions(&p,"bakstab");assert(has("help backstab (command)")&&!has("*backstab"));assert(strstr(strstr(buf,"help backstab")+1,"help backstab")==NULL);
    reset();hd_help_suggestions(&p,"fierball");assert(has("help fireball (spell)"));
    reset();hd_help_suggestions(&p,"spy");assert(!has("help spy")&&has("No close"));
    reset();hd_help_suggestions(&p,"look");assert(!has("help look (command)"));
    reset();hd_help_suggestions(&p,"steal");assert(!has("help steal (command)"));
    reset();hd_help_suggestions(&p,"*backstab");assert(!has("help backstab")&&has("Use help suggest"));
    reset();hd_help_suggestions(&p,"provsions");assert(has("help provisions (command)"));
    reset();hd_help_suggestions(&p,"zzzzzzzz");assert(has("No close"));
    reset();hd_guide_show(&p,NULL);assert(has("help guide start")&&has("help guide website"));
    reset();hd_guide_show(&p,"crafts");assert(has("Gathering and cooking")&&has("help fish")&&has("help cook"));
    reset();hd_guide_show(&p,"../../secret");assert(has("Unknown guide topic")&&!has("secret"));
    n=0;{const char *names[]={"bar","baz","bat","bag","bad","ban","bap","baq","bar",NULL};for(i=0;names[i];i++)hd_help_offer(m,&n,"ba",names[i],0);}
    assert(n==6);for(i=1;i<n;i++)assert(hd_help_better(&m[i-1],&m[i]));
    puts("HELP_GUIDE_NATIVE_MATCH_RANK_PRIVACY_BOUNDS_OK");
    return 0;
}
