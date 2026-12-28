#include "native_origin.h"
#include <string.h>
#define HD_PERM_ROOM_SCAN_MAX 4096u
static int ready(const hd_perm_origin_registry *r)
{
    return r && r->records && r->capacity && r->capacity<=HD_PERM_ORIGIN_MAX;
}
static int in_room(const room *r,const creature *m,int player)
{
    const ctag *tag;
    unsigned n=0,found=0;
    if(!r||!m||m->parent_rom!=r||m->rom_num!=r->rom_num)return 0;
    for(tag=player?r->first_ply:r->first_mon;tag;tag=tag->next_tag){
        if(++n>HD_PERM_ROOM_SCAN_MAX||!tag->crt)return 0;
        if(tag->crt==m) ++found;
    }
    return found==1;
}
static int perm_monster(const creature *m)
{
    return m && m->type==MONSTER && F_ISSET(m,MPERMT) &&
        !F_ISSET(m,MCHARM) && !F_ISSET(m,MDMFOL) &&
        !F_ISSET(m,MTRADE) && !F_ISSET(m,MPURIT) && !m->following;
}
static int credited_player(const room *r,const creature *p)
{
    return p && p->type==PLAYER && p->class>0 && p->class<CARETAKER &&
        p->fd>=0 && p->fd<PMAX && p->hpcur>0 && !F_ISSET(p,PALIAS) &&
        in_room(r,p,1);
}
static hd_perm_origin_record *lookup(hd_perm_origin_registry *r,hd_perm_origin_id id)
{
    unsigned i;
    if(!ready(r)||!id.instance||!id.generation)return NULL;
    for(i=0;i<r->capacity;i++)if(r->records[i].instance==id.instance &&
        r->records[i].generation==id.generation)return &r->records[i];
    return NULL;
}
int hd_perm_origin_init(hd_perm_origin_registry *r,hd_perm_origin_record *buf,unsigned cap)
{
    if(!r||!buf||!cap||cap>HD_PERM_ORIGIN_MAX||r->records||r->capacity||r->next_generation)return 0;
    /* One initialization at verified process startup; never mid-session. */
    memset(buf,0,cap*sizeof *buf);
    r->records=buf;r->capacity=cap;r->next_generation=0;
    return 1;
}
int hd_perm_origin_register(hd_perm_origin_registry *r,const room *home,const creature *m,
                            int slot,int template_id,int trusted,hd_perm_origin_id *out)
{
    hd_perm_origin_record *record=NULL;
    unsigned i;
    uintptr_t instance=(uintptr_t)m;
    if(out)*out=(hd_perm_origin_id){0,0};
    if(!ready(r)||!home||!out||trusted!=1||slot<0||slot>=10||
        template_id<=0||home->rom_num<=0||home->perm_mon[slot].misc!=template_id||
        !perm_monster(m)||m->hpcur<=0||!in_room(home,m,0)||r->next_generation==UINT64_MAX)
        return 0;
    for(i=0;i<r->capacity;i++){
        hd_perm_origin_record *e=&r->records[i];
        if(!e->instance){if(!record)record=e;continue;}
        if(e->instance==instance||(e->room_id==home->rom_num&&e->slot==slot))return 0;
    }
    if(!record)return 0;
    *record=(hd_perm_origin_record){instance,++r->next_generation,home->rom_num,template_id,slot,0};
    *out=(hd_perm_origin_id){instance,record->generation};
    return 1;
}
hd_perm_death_result hd_perm_origin_death(hd_perm_origin_registry *r,hd_perm_origin_id id,
    const room *location,const creature *m,const creature *credited,int terminal,
    int combat,int credit,int excluded,unsigned available,hd_perm_random rng,void *ctx)
{
    hd_perm_death_result result={0,HD_PERM_NONE,0};
    hd_perm_origin_record *record=lookup(r,id);
    hd_perm_kill kill={1,1,1,1,1,1,0};
    unsigned roll,choice=0;
    if(!record||record->claimed||terminal!=1||!m||id.instance!=(uintptr_t)m||
        m->type!=MONSTER||m->hpcur>0)return result;
    /* The authoritative terminal event consumes the generation even if
     * the monster has been charmed, moved or killed by a staff command. */
    record->claimed=1;
    if(!location||record->room_id!=location->rom_num||record->slot<0||record->slot>=10||
        location->perm_mon[record->slot].misc!=record->template_id||!perm_monster(m)||
        !in_room(location,m,0)||!credited_player(location,credited)||combat!=1||
        credit!=1||excluded!=0||available&~7u||!rng)return result;
    result.eligible=1;
    roll=rng(1,HD_PERM_ROLL_MAX,ctx);
    if(roll<1||roll>HD_PERM_ROLL_MAX)return result;
    if(roll<=HD_PERM_ARTIFACT_BP){
        choice=rng(0,HD_PERM_ARTIFACT_COUNT-1,ctx);
        if(choice>=HD_PERM_ARTIFACT_COUNT)return result;
    }
    result.artifact_choice=choice;
    result.bonus=hd_perm_roll(&kill,roll,choice,available);
    return result;
}
int hd_perm_origin_retire(hd_perm_origin_registry *r,hd_perm_origin_id id,int verified)
{
    hd_perm_origin_record *record=lookup(r,id);
    if(!record||verified!=1)return 0;
    memset(record,0,sizeof *record);
    return 1;
}
