/* Original HollowDeep expedition pack. Read-only, direct owned items only.
 * Nested contents affect load (as native weight does), not the visible list.
 * A bounded, acyclic inventory graph prevents hangs and integer overflow. */
#include <ctype.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <strings.h>

extern int hd_pack_provision_info(creature *,object *,unsigned *);
#define HDP_SCAN_MAX 1024
#define HDP_PAGE_SIZE 12
#define HDP_MAX_PAGE ((HDP_SCAN_MAX+MAXWEAR+HDP_PAGE_SIZE-1)/HDP_PAGE_SIZE)
enum hdp_kind {HDP_WEAPONS,HDP_ARMOR,HDP_FOOD,HDP_DRINK,HDP_CRAFT,HDP_MAGIC,HDP_CONTAINERS,HDP_LIGHTS,HDP_KEYS,HDP_OTHER,HDP_KINDS};
static const char *const hdp_name[HDP_KINDS]={"weapons","armor","food","drink","craft","magic","containers","lights","keys","other"};
struct hdp_weightscan {const object *obj[HDP_SCAN_MAX];const otag *tag[HDP_SCAN_MAX];unsigned no,nt;long weight;};
static int hdp_seen_obj(struct hdp_weightscan *s,const object *o)
{
    unsigned i;
    if(!o||s->no>=HDP_SCAN_MAX)return 0;
    for(i=0;i<s->no;i++)if(s->obj[i]==o)return 0;
    s->obj[s->no++]=o;return 1;
}
static int hdp_seen_tag(struct hdp_weightscan *s,const otag *t)
{
    unsigned i;
    if(!t||s->nt>=HDP_SCAN_MAX)return 0;
    for(i=0;i<s->nt;i++)if(s->tag[i]==t)return 0;
    s->tag[s->nt++]=t;return 1;
}
/* Match native weight_obj/weight_ply, including the weightless flag:
 * a carried weightless object contributes nothing; worn weightless root
 * objects are still counted. Weightless children contribute nothing. */
static int hdp_weight_object(struct hdp_weightscan *s,const object *o,unsigned depth)
{
    const otag *t;
    if(depth>32||!hdp_seen_obj(s,o)||o->weight<0)return 0;
    s->weight+=o->weight;
    for(t=o->first_obj;t;t=t->next_tag){
        if(!hdp_seen_tag(s,t)||!t->obj)return 0;
        if(F_ISSET(t->obj,OWTLES)){if(!hdp_seen_obj(s,t->obj))return 0;continue;}
        if(!hdp_weight_object(s,t->obj,depth+1))return 0;
    }
    return 1;
}
static int hdp_load(creature *p,long *out)
{
    struct hdp_weightscan s;const otag *t;unsigned i;
    memset(&s,0,sizeof s);
    for(t=p->first_obj;t;t=t->next_tag){
        if(!hdp_seen_tag(&s,t)||!t->obj)return 0;
        if(F_ISSET(t->obj,OWTLES)){if(!hdp_seen_obj(&s,t->obj))return 0;continue;}
        if(!hdp_weight_object(&s,t->obj,0))return 0;
    }
    for(i=0;i<MAXWEAR;i++)if(p->ready[i]&&!hdp_weight_object(&s,p->ready[i],0))return 0;
    *out=s.weight;return 1;
}
static int hdp_visible(const creature *p,const object *o)
{
    return o&&!F_ISSET(o,OHIDDN)&&!F_ISSET(o,OSCENE)&&
        (!F_ISSET(o,OINVIS)||F_ISSET(p,PDINVI))&&
        o->name[0]&&memchr(o->name,'\0',sizeof o->name);
}
static void hdp_label(char out[80],const object *o)
{
    unsigned i;
    for(i=0;i<sizeof o->name-1&&o->name[i];i++){
        unsigned char c=(unsigned char)o->name[i];
        out[i]=(c>=32&&c<=126)?(char)c:'?';
    }
    out[i]=0;
}
static int hdp_contains(const char *s,size_t n,const char *q)
{
    size_t i,j,len;
    const char *end=memchr(s,'\0',n);
    if(!end)return 0;
    len=(size_t)(end-s);
    for(i=0;i<len;i++){
        for(j=0;q[j]&&i+j<len&&tolower((unsigned char)s[i+j])==tolower((unsigned char)q[j]);j++){}
        if(!q[j])return 1;
    }
    return 0;
}
static int hdp_find(const object *o,const char *q)
{
    /* key[2] is reserved for internal object-index metadata. */
    return hdp_contains(o->name,sizeof o->name,q)||hdp_contains(o->key[0],sizeof o->key[0],q)||hdp_contains(o->key[1],sizeof o->key[1],q);
}
static enum hdp_kind hdp_category(creature *p,object *o,unsigned *seconds)
{
    int kind;unsigned t=0;
    *seconds=0;
    kind=hd_pack_provision_info(p,o,&t);
    if(kind==1){*seconds=t;return HDP_FOOD;}
    if(kind==2){*seconds=t;return HDP_DRINK;}
    if(kind==3)return HDP_CRAFT;
    switch((unsigned char)o->type){
    case SHARP:case THRUST:case BLUNT:case POLE:case MISSILE:return HDP_WEAPONS;
    case ARMOR:return HDP_ARMOR;
    case POTION:case WAND:case SCROLL:return HDP_MAGIC;
    case CONTAINER:return HDP_CONTAINERS;
    case LIGHTSOURCE:return HDP_LIGHTS;
    case KEY:return HDP_KEYS;
    default:return HDP_OTHER;
    }
}
static int hdp_page(const char *s,unsigned *page)
{
    unsigned v=0;size_t i;
    if(!*s||strlen(s)>3)return 0;
    for(i=0;s[i];i++){if(s[i]<'0'||s[i]>'9')return 0;v=v*10+(unsigned)(s[i]-'0');}
    if(!v||v>HDP_MAX_PAGE)return 0;
    *page=v;return 1;
}
static int hdp_keyword(const char *s)
{
    size_t i,n=strlen(s);
    if(n<1||n>24)return 0;
    for(i=0;i<n;i++)if(!isalnum((unsigned char)s[i])&&s[i]!='-'&&s[i]!='_')return 0;
    return 1;
}
static void hdp_time(creature *p,const char *label,unsigned count,unsigned seconds)
{
    print(p->fd,"%s: %u item(s), %u min %02u sec nominal reserve.\n",label,count,seconds/60,seconds%60);
}
static void hdp_load_line(creature *p)
{
    long weight;int max=max_weight(p);
    if(!hdp_load(p,&weight)||max<=0){print(p->fd,"Carrying load unavailable.\n");return;}
    print(p->fd,"Carrying load: %ld / %d lb | Free capacity: %ld lb\n",weight,max,weight<max?(long)max-weight:0L);
    if(weight>max)print(p->fd,"You are over capacity.\n");
}
static void hdp_usage(creature *p)
{
    print(p->fd,"Use pack, pack load, pack all [page], pack supplies [page], pack worn [page],\n");
    print(p->fd,"pack weapons|armor|food|drink|craft|magic|containers|lights|keys|other [page],\n");
    print(p->fd,"or pack find <keyword> [page]. Own visible items only; no changes.\n");
}
int hd_pack(creature *p,cmd *command)
{
    char line[sizeof command->fullstr],*word[4],*q,*save=NULL,label[80];
    const char *query=NULL,*mode="summary";
    object *items[HDP_SCAN_MAX],*o;otag *t;
    unsigned n=0,i,j,count=0,shown=0,page=1,start=0,category[HDP_KINDS]={0},foodsec=0,drinksec=0,seconds,worn=0,visible=0;
    int filter=-1,summary=0,worn_only=0,supplies=0;
    enum hdp_kind kind;
    if(!p||!command||p->type!=PLAYER||p->fd<0||p->fd>=PMAX||!p->parent_rom||F_ISSET(p,PALIAS))return 0;
    if(F_ISSET(p,PBLIND)){print(p->fd,"You're blind!\n");return 0;}
    if(strnlen(command->fullstr,sizeof command->fullstr)==sizeof command->fullstr){hdp_usage(p);return 0;}
    memcpy(line,command->fullstr,strlen(command->fullstr)+1);
    for(q=strtok_r(line," \t",&save);q;q=strtok_r(NULL," \t",&save)){
        if(count==4||strlen(q)>24){hdp_usage(p);return 0;}
        word[count++]=q;
    }
    if(!count){hdp_usage(p);return 0;}
    if(count==1)summary=1;
    else {
        mode=word[1];
        if(!strcasecmp(mode,"load")){if(count!=2){hdp_usage(p);return 0;}hdp_load_line(p);return 0;}
        if(!strcasecmp(mode,"find")){
            if(count<3||!hdp_keyword(word[2])||(count==4&&!hdp_page(word[3],&page))){hdp_usage(p);return 0;}
            query=word[2];
        }else{
            if(count>3||(count==3&&!hdp_page(word[2],&page))){hdp_usage(p);return 0;}
            if(!strcasecmp(mode,"all")){}
            else if(!strcasecmp(mode,"supplies"))supplies=1;
            else if(!strcasecmp(mode,"worn"))worn_only=1;
            else {
                for(i=0;i<HDP_KINDS;i++)if(!strcasecmp(mode,hdp_name[i])){filter=(int)i;break;}
                if(filter<0){hdp_usage(p);return 0;}
            }
        }
    }
    /* Scan direct tags completely, reject duplicate object pointers or cycles
     * before listing. Never traverse a room or another character's objects. */
    for(t=p->first_obj;t;t=t->next_tag){
        if(n>=HDP_SCAN_MAX||!t->obj){print(p->fd,"Pack inventory unavailable.\n");return 0;}
        for(i=0;i<n;i++)if(items[i]==t->obj){print(p->fd,"Pack inventory unavailable.\n");return 0;}
        items[n++]=t->obj;
    }
    for(i=0;i<MAXWEAR;i++)if(p->ready[i]){
        for(j=0;j<n;j++)if(items[j]==p->ready[i]){print(p->fd,"Pack inventory unavailable.\n");return 0;}
        for(j=0;j<i;j++)if(p->ready[j]==p->ready[i]){print(p->fd,"Pack inventory unavailable.\n");return 0;}
        if(hdp_visible(p,p->ready[i]))worn++;
    }
    print(p->fd,"EXPEDITION PACK (read-only)\n");
    if(summary){
        for(i=0;i<n;i++)if(hdp_visible(p,items[i])){
            o=items[i];kind=hdp_category(p,o,&seconds);category[kind]++;visible++;
            if(kind==HDP_FOOD)foodsec+=seconds;
            if(kind==HDP_DRINK)drinksec+=seconds;
        }
        hdp_load_line(p);
        print(p->fd,"Visible carried: %u | Visible worn/readied: %u\n",visible,worn);
        hdp_time(p,"Food",category[HDP_FOOD],foodsec);hdp_time(p,"Drink",category[HDP_DRINK],drinksec);
        print(p->fd,"Weapons %u | Armor %u | Craft %u | Magic %u\n",category[HDP_WEAPONS],category[HDP_ARMOR],category[HDP_CRAFT],category[HDP_MAGIC]);
        print(p->fd,"Containers %u | Lights %u | Keys %u | Other %u\n",category[HDP_CONTAINERS],category[HDP_LIGHTS],category[HDP_KEYS],category[HDP_OTHER]);
        print(p->fd,"Use pack supplies, pack weapons, pack find <keyword>, pack worn, or pack all.\n");
        print(p->fd,"Reserve estimates are raw restoration, not guaranteed travel time; check provisions.\n");
        return 0;
    }
    start=(page-1)*HDP_PAGE_SIZE;count=0;
    for(i=0;i<(worn_only?MAXWEAR:n);i++){
        o=worn_only?p->ready[i]:items[i];if(!hdp_visible(p,o))continue;
        kind=hdp_category(p,o,&seconds);
        if(supplies&&kind!=HDP_FOOD&&kind!=HDP_DRINK)continue;
        if(filter>=0&&(int)kind!=filter)continue;
        if(query&&!hdp_find(o,query))continue;
        if(count++<start||shown>=HDP_PAGE_SIZE)continue;
        hdp_label(label,o);
        if(worn_only)print(p->fd,"  [%s] %s | %s | %d base lb\n",wear_slot((int)i+1),label,hdp_name[kind],(int)o->weight);
        else if(kind==HDP_FOOD||kind==HDP_DRINK)print(p->fd,"  %s | %s | %d base lb | %u:%02u reserve\n",label,hdp_name[kind],(int)o->weight,seconds/60,seconds%60);
        else print(p->fd,"  %s | %s | %d base lb\n",label,hdp_name[kind],(int)o->weight);
        shown++;
    }
    if(!count)print(p->fd,"No visible matching items.\n");
    else if(!shown)print(p->fd,"No items on this page; %u matching item(s).\n",count);
    else print(p->fd,"Page %u/%u | %u matching item(s)\n",page,(count+HDP_PAGE_SIZE-1)/HDP_PAGE_SIZE,count);
    print(p->fd,"Top-level owned items only; use inventory, id, compare or provisions for details.\n");
    return 0;
}
