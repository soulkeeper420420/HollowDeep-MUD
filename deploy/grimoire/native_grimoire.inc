/* Original HollowDeep grimoire. The existing spell registry is the ownership
 * authority. No cast functions, item use, saving or spell learning are called. */
#include <ctype.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <strings.h>
extern struct osp_t ospell[];
#define HDG_LIMIT 256
#define HDG_ATTACK_LIMIT 64
#define HDG_PAGE 12
enum hdg_realm {HDG_EARTH=1,HDG_WIND,HDG_FIRE,HDG_WATER,HDG_VOID,HDG_SPECIAL};
static const char *const hdg_realms[]={"","earth","wind","fire","water","void","special"};
/* Exact Void names and costs generated from the authoritative native attack
 * helper during staging; elemental entries use the actual ospell table. */
#include "void_catalog.inc"
struct hdg_row {const char *name; int id,realm,cost;};
static int hdg_catalog(struct hdg_row rows[HDG_LIMIT],unsigned *count)
{
    unsigned i,j,k,attacks=0,voidn=sizeof hdg_void/sizeof hdg_void[0];
    int ids[HDG_LIMIT]={0};int void_seen[8]={0};int attack_seen[HDG_ATTACK_LIMIT]={0};
    for(;attacks<HDG_ATTACK_LIMIT&&ospell[attacks].splno!=-1;attacks++){
        int id=ospell[attacks].splno,realm=ospell[attacks].realm,cost=ospell[attacks].mp;
        if(id<0||id>=HDG_LIMIT||realm<EARTH||realm>WATER||cost<1||cost>32767)return 0;
        for(j=0;j<attacks;j++)if(ospell[j].splno==id)return 0;
    }
    if(attacks==HDG_ATTACK_LIMIT||voidn>8)return 0;
    for(i=0;i<HDG_LIMIT&&spllist[i].splno!=-1;i++){
        int id=spllist[i].splno;
        const char *name=spllist[i].splstr;
        if(id<0||id>=HDG_LIMIT||ids[id]||!name||!name[0]||strnlen(name,40)>=40)return 0;
        ids[id]=1;
        for(j=0;name[j];j++)if(!isalnum((unsigned char)name[j])&&name[j]!='-')return 0;
        for(j=0;j<i;j++)if(!strcasecmp(rows[j].name,name))return 0;
        rows[i].name=name;rows[i].id=id;rows[i].realm=HDG_SPECIAL;rows[i].cost=-1;
        for(j=0;j<attacks;j++)if(ospell[j].splno==id){
            switch(ospell[j].realm){
            case EARTH:rows[i].realm=HDG_EARTH;break;
            case WIND:rows[i].realm=HDG_WIND;break;
            case FIRE:rows[i].realm=HDG_FIRE;break;
            case WATER:rows[i].realm=HDG_WATER;break;
            default:return 0;
            }
            rows[i].cost=ospell[j].mp;attack_seen[j]=1;break;
        }
        for(k=0;k<voidn;k++)if(!strcmp(name,hdg_void[k].name)){
            if(rows[i].cost!=-1||void_seen[k]||hdg_void[k].cost<1||hdg_void[k].cost>32767)return 0;
            rows[i].realm=HDG_VOID;rows[i].cost=hdg_void[k].cost;void_seen[k]=1;break;
        }
    }
    if(i==HDG_LIMIT)return 0;
    for(j=0;j<attacks;j++)if(!attack_seen[j])return 0;
    for(k=0;k<voidn;k++)if(!void_seen[k])return 0;
    *count=i;return 1;
}
static int hdg_order(const void *a,const void *b)
{
    return strcmp(((const struct hdg_row *)a)->name,((const struct hdg_row *)b)->name);
}
static int hdg_page(const char *s,unsigned *page)
{
    unsigned v=0;size_t i,n=strlen(s);
    if(!n||n>2)return 0;
    for(i=0;i<n;i++){if(s[i]<'0'||s[i]>'9')return 0;v=v*10+(unsigned)(s[i]-'0');}
    if(!v||v>(HDG_LIMIT+HDG_PAGE-1)/HDG_PAGE)return 0;
    *page=v;return 1;
}
static int hdg_keyword(const char *s)
{
    size_t i,n=strlen(s);
    if(!n||n>24)return 0;
    for(i=0;i<n;i++)if(!isalnum((unsigned char)s[i])&&s[i]!='-')return 0;
    return 1;
}
static int hdg_contains(const char *s,const char *q)
{
    size_t len=strlen(q);
    for(;*s;s++)if(!strncasecmp(s,q,len))return 1;
    return 0;
}
static void hdg_usage(creature *p)
{
    print(p->fd,"Use grimoire [all|earth|wind|fire|water|void|special|mana] [page], or\n");
    print(p->fd,"grimoire find <keyword> [page]. Known spells only; base mana is not cast eligibility.\n");
}
int hd_grimoire(creature *p,cmd *command)
{
    struct hdg_row rows[HDG_LIMIT];unsigned i,j,n,words=0,page=1,known=0,matches=0,shown=0;
    unsigned count[HDG_SPECIAL+1]={0};
    char line[sizeof command->fullstr],*word[4],*q,*save=NULL;
    const char *query=NULL;
    int all_magic,filter=0,mana_only=0;
    if(!p||!command||p->type!=PLAYER||p->fd<0||p->fd>=PMAX||!p->parent_rom||F_ISSET(p,PALIAS))return 0;
    if(F_ISSET(p,PBLIND)){print(p->fd,"You're blind!\n");return 0;}
    if(strnlen(command->fullstr,sizeof line)==sizeof line){hdg_usage(p);return 0;}
    memcpy(line,command->fullstr,strlen(command->fullstr)+1);
    for(q=strtok_r(line," \t",&save);q;q=strtok_r(NULL," \t",&save)){
        if(words==4||strlen(q)>24){hdg_usage(p);return 0;}word[words++]=q;
    }
    if(!words){hdg_usage(p);return 0;}
    if(words>1){
        if(!strcasecmp(word[1],"find")){
            if(words<3||!hdg_keyword(word[2])||(words==4&&!hdg_page(word[3],&page))){hdg_usage(p);return 0;}
            query=word[2];
        }else{
            if(words>3||(words==3&&!hdg_page(word[2],&page))){hdg_usage(p);return 0;}
            if(!strcasecmp(word[1],"mana"))mana_only=1;
            else if(strcasecmp(word[1],"all")){
                for(i=1;i<=HDG_SPECIAL;i++)if(!strcasecmp(word[1],hdg_realms[i])){filter=(int)i;break;}
                if(!filter){hdg_usage(p);return 0;}
            }
        }
    }
    if(!hdg_catalog(rows,&n)){print(p->fd,"Grimoire catalog unavailable. Use spells.\n");return 0;}
    all_magic=hd_staff_magic(p);
    for(i=0,j=0;i<n;i++){
        if(rows[i].id<0||(size_t)rows[i].id>=sizeof p->spells*8)continue;
        if(!all_magic&&!S_ISSET(p,rows[i].id))continue;
        count[rows[i].realm]++;known++;
        if(filter&&rows[i].realm!=filter)continue;
        if(mana_only&&(rows[i].cost<0||rows[i].cost>p->mpcur))continue;
        if(query&&!hdg_contains(rows[i].name,query))continue;
        rows[j++]=rows[i];
    }
    matches=j;qsort(rows,matches,sizeof rows[0],hdg_order);
    print(p->fd,"HOLLOWDEEP GRIMOIRE (read-only)\n");
    print(p->fd,"Known spells: %u | Mana: %d/%d\n",known,p->mpcur,p->mpmax);
    print(p->fd,"Earth %u | Wind %u | Fire %u | Water %u | Void %u | Special %u\n",count[HDG_EARTH],count[HDG_WIND],count[HDG_FIRE],count[HDG_WATER],count[HDG_VOID],count[HDG_SPECIAL]);
    if(!matches)print(p->fd,"No known matching spells.\n");
    else{
        for(i=(page-1)*HDG_PAGE;i<matches&&shown<HDG_PAGE;i++,shown++){
            if(rows[i].cost<0)print(p->fd,"  %s | special | see help magic %s\n",rows[i].name,rows[i].name);
            else print(p->fd,"  %s | %s | %d base MP | %s\n",rows[i].name,hdg_realms[rows[i].realm],rows[i].cost,p->mpcur>=rows[i].cost?"mana available":"not enough mana");
        }
        if(shown)print(p->fd,"Page %u/%u | %u matching spell(s)\n",page,(matches+HDG_PAGE-1)/HDG_PAGE,matches);
        else print(p->fd,"No spells on this page; %u match(es).\n",matches);
    }
    print(p->fd,"Base mana check only. Class, level, targets, effects and casting rules still apply.\n");
    print(p->fd,"Use help magic <spell>, spells, spells scrolls, and cast <spell> [target].\n");
    return 0;
}
