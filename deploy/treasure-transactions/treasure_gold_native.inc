/* Only included by a specifically enabled isolated gold-pilot build.
 * The live world has no pilot manifest. All state comes from trusted native
 * treasure_guard ownership/binding and native save receipts. */
#include "treasure_gold_policy.h"
#include "hd_player_store.h"
#include <sys/stat.h>
#include <fcntl.h>
#include <unistd.h>
#include <errno.h>

static int hdgp_native_fenced;

static int hdgp_native_manifest(const char *map,struct hdgp_manifest *manifest) {
    const char *path=ROOMPATH "/treasure_reward_pilot.map";
    int fd, saved_errno;
    struct stat st;
    char bytes[HDGP_MAX_FILE+1U];
    size_t used=0;
    ssize_t got;
    fd=open(path,O_RDONLY|O_NOFOLLOW|O_CLOEXEC|O_NONBLOCK);
    if(fd<0) {saved_errno=errno;return saved_errno==ENOENT?0:-1;}
    if(fstat(fd,&st)||!S_ISREG(st.st_mode)||st.st_nlink!=1||
       st.st_size<1||st.st_size>(off_t)HDGP_MAX_FILE) {close(fd);return -1;}
    while(used<sizeof bytes) {
        got=read(fd,bytes+used,sizeof bytes-used);
        if(got<0&&errno==EINTR)continue;
        if(got<0){close(fd);return -1;}
        if(!got)break;
        used+=(size_t)got;
    }
    if(close(fd)||used!=(size_t)st.st_size||!hdgp_parse_manifest(bytes,used,manifest))return -1;
    return strcmp(map,manifest->map)?0:1;
}
struct hdgp_native_context {
    creature *player;
    const struct hdgp_manifest *manifest;
    object *item;
    otag *tag;
};
/* Read one exact native template without altering the native object cache.
 * Only simple, non-magical, non-quest equipment/materials are in this pilot.
 * No containers, special flags or unchecked pointers may enter a player save. */
static int hdgp_native_text(const char *s,size_t n) {
    size_t i;
    for(i=0;i<n;++i) {
        unsigned char c=(unsigned char)s[i];
        if(!c)return 1;
        if(c<32U||c>126U)return 0;
    }
    return 0;
}
static object *hdgp_native_item(const struct hdgp_manifest *m) {
    object raw,*item;
    struct stat st;
    char path[sizeof OBJPATH+32U],digest[65];
    unsigned char hash[32];
    int fd,i;
    size_t used=0;
    ssize_t n;
    off_t offset;
    if(!m->item_id||m->item_id>=OMAX)return NULL;
    if(snprintf(path,sizeof path,"%s/o%02u",OBJPATH,m->item_id/OFILESIZE)>=(int)sizeof path)return NULL;
    fd=open(path,O_RDONLY|O_NOFOLLOW|O_CLOEXEC|O_NONBLOCK);
    if(fd<0)return NULL;
    offset=(off_t)(m->item_id%OFILESIZE)*sizeof raw;
    if(fstat(fd,&st)||!S_ISREG(st.st_mode)||st.st_nlink!=1||
       st.st_size<offset+(off_t)sizeof raw){close(fd);return NULL;}
    while(used<sizeof raw) {
        n=pread(fd,(char*)&raw+used,sizeof raw-used,offset+(off_t)used);
        if(n<0&&errno==EINTR)continue;
        if(n<=0){close(fd);return NULL;}
        used+=(size_t)n;
    }
    if(close(fd))return NULL;
    hdgp_sha256((const unsigned char*)&raw,sizeof raw,hash);
    hdgp_hex(hash,32U,digest);
    if(strcmp(digest,m->item_digest)||!raw.name[0]||!raw.key[0][0]||
       !hdgp_native_text(raw.name,sizeof raw.name)||
       !hdgp_native_text(raw.description,sizeof raw.description)||
       !hdgp_native_text(raw.use_output,sizeof raw.use_output)||
       raw.first_obj||raw.parent_obj||raw.parent_rom||raw.parent_crt||
       raw.weight<1||raw.value<0||raw.magicpower||raw.magicrealm||
       raw.special||raw.questnum||raw.shotscur<1||raw.shotsmax<raw.shotscur||
       !((raw.type>=SHARP&&raw.type<=MISSILE)||raw.type==ARMOR||raw.type==MISC))return NULL;
    for(i=0;i<(int)sizeof raw.flags;++i)if(raw.flags[i])return NULL;
    for(i=0;i<3;++i)if(!hdgp_native_text(raw.key[i],sizeof raw.key[i]))return NULL;
    item=malloc(sizeof *item);
    if(item)*item=raw;
    return item;
}
static void hdgp_native_discard(struct hdgp_native_context *c) {
    free(c->tag);free(c->item);c->tag=NULL;c->item=NULL;
}
static int hdgp_native_stage_item(struct hdgp_native_context *c,creature *snapshot) {
    int i,count=count_inv(c->player,0),weight=weight_ply(c->player),limit=max_weight(c->player);
    if(!c->manifest->item_id)return 1;
    for(i=0;i<MAXWEAR;++i)if(c->player->ready[i])++count;
    if(count>=80||weight<0||limit<weight)return 0;
    c->item=hdgp_native_item(c->manifest);
    if(!c->item||c->item->weight>limit-weight)return 0;
    c->tag=malloc(sizeof *c->tag);
    if(!c->tag)return 0;
    c->tag->obj=c->item;c->tag->next_tag=snapshot->first_obj;
    snapshot->first_obj=c->tag;
    return 1;
}
static int hdgp_native_read(void *arg) {
    struct hdgp_native_context *c=arg;
    return hd_store_read_claim(c->player->name,c->manifest->claim,c->manifest->digest);
}
static int hdgp_native_commit(void *arg,long gold) {
    struct hdgp_native_context *c=arg;
    creature snapshot=*c->player;
    otag worn[MAXWEAR];
    int i,r;
    snapshot.gold=gold;
    if(!hdgp_native_stage_item(c,&snapshot))return HDGP_SAVE_FAILED;
    /* The existing native live-save adapter serializes equipped items as
     * inventory tags in its staged copy. Never mutate the live inventory. */
    for(i=0;i<MAXWEAR;++i) {
        if(!snapshot.ready[i])continue;
        worn[i].obj=snapshot.ready[i];
        worn[i].next_tag=snapshot.first_obj;
        snapshot.first_obj=&worn[i];
        snapshot.ready[i]=NULL;
    }
    r=hd_store_save_treasure_claim(snapshot.name,&snapshot,c->manifest->claim,c->manifest->digest);
    if(r==HD_STORE_OK)return HDGP_SAVE_OK;
    if(r==HD_STORE_UNCERTAIN)return HDGP_SAVE_RENAMED_UNCERTAIN;
    if(r==HD_STORE_ALREADY_CLAIMED)return HDGP_SAVE_ALREADY;
    return HDGP_SAVE_FAILED;
}
static void hdgp_native_apply(void *arg,long gold) {
    struct hdgp_native_context *c=arg;
    c->player->gold=gold;
    if(c->tag) {
        /* Same stable order as add_obj_crt, but allocation was done before
         * the transaction. No allocation or fallible operation after rename. */
        otag **pos=&c->player->first_obj;
        while(*pos) {
            int n=strcmp((*pos)->obj->name,c->item->name);
            if(n>0||(!n&&(*pos)->obj->adjustment>c->item->adjustment))break;
            pos=&(*pos)->next_tag;
        }
        c->item->parent_crt=c->player;
        c->tag->next_tag=*pos;*pos=c->tag;
        c->tag=NULL;c->item=NULL;
    }
}
/* Result: 1 continue to real guardian logic; 0 already handled. */
static int hdgp_native_preflight(creature *player,const struct hdgp_manifest *m) {
    struct hdgp_native_context context={player,m,NULL,NULL};
    int seen;
    if(hdgp_native_fenced){print(player->fd,"Treasure rewards are paused for repair.\n");return 0;}
    seen=hdgp_native_read(&context);
    if(seen==HDGP_READ_PRESENT){print(player->fd,"You have already claimed this treasure.\n");return 0;}
    if(seen!=HDGP_READ_MISSING){print(player->fd,"Your treasure receipt could not be verified. No gold granted.\n");return 0;}
    return 1;
}
static void hdgp_native_reward(creature *player,const struct hdgp_manifest *m) {
    struct hdgp_native_context context={player,m,NULL,NULL};
    struct hdgp_io io={&context,hdgp_native_read,hdgp_native_commit,hdgp_native_apply};
    enum hdgp_result result;
    if(hdgp_native_fenced){print(player->fd,"Treasure rewards are paused for repair.\n");return;}
    result=hdgp_claim(m,player->gold,&io);
    hdgp_native_discard(&context);
    if(result==HDGP_DELIVERED) {
        if(m->item_id)print(player->fd,"The guardian seals dissolve. You claim %ld treasure gold and a treasure item.\n",m->gold);
        else print(player->fd,"The guardian seals dissolve. You claim %ld treasure gold.\n",m->gold);
    }
    else if(result==HDGP_ALREADY)
        print(player->fd,"You have already claimed this treasure.\n");
    else if(result==HDGP_FENCE) {
        hdgp_native_fenced=1;
        fprintf(stderr,"[treasure gold pilot] uncertain or inconsistent receipt; further claims paused\n");
        print(player->fd,"Treasure reward verification is pending. Further claims paused.\n");
    } else print(player->fd,"The chest remains unclaimed. No gold granted.\n");
}
