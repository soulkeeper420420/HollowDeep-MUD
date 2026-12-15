/* Outskirts collection v1. This is deliberately separate from oc_book v1.
 * Registry order corresponds to reserved native template IDs 901..929.
 * No native character, monster or object struct layouts are changed.
 */
#ifndef OC_OUTSKIRTS_KILL
struct coast_item {
    const char *name,*key;
    int slot,type,sides,plus,ac;
};
#endif

/* GENERATED_ITEMS */
static const struct out_entry {
    int room,level,permanent,district;
    const char *name,*key;
    int signature;
} out_entries[] = {
/* GENERATED_ENTRIES */
};
#define OUT_COUNT 29
#define OUT_SIGNATURE_CHANCE 2
struct out_book {
    uint32_t version,kills[OUT_COUNT],drops[OUT_COUNT],checksum;
};
static const char *const out_districts[]={"dunes","piers","marsh","ruins"};
static const char *const out_titles[]={
    "Newcomer","Dune Wayfarer","Harbor Tracker","Coastwarden","Outskirts Chronicler"
};
static int out_rank(int count) {
    return (count>=5)+(count>=12)+(count>=21)+(count==OUT_COUNT);
}
static int out_total(const struct out_book *b) {
    int i,count=0;
    for(i=0;i<OUT_COUNT;i++) count+=!!b->kills[i];
    return count;
}
static uint32_t out_sum(const struct out_book *b) {
    uint32_t hash=2166136261u;
    int i;
    for(i=0;i<OUT_COUNT;i++)
        hash=((hash^b->kills[i])*16777619u^b->drops[i])*16777619u;
    return hash;
}
static int out_read(const creature *p,struct out_book *b,char path[80]) {
    int fd,ok,i;
    struct stat st;
    size_t n;
    if(!p || p->type!=PLAYER) return 0;
    n=strnlen(p->name,sizeof p->name);
    if(!n || n>19 || strspn(p->name,"abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ")!=n) return 0;
    snprintf(path,80,"hollowdeep-data/outskirts-bestiary-%s.v1",p->name);
    memset(b,0,sizeof *b);
    b->version=1;
    fd=open(path,O_RDONLY|O_NOFOLLOW|O_NONBLOCK);
    if(fd<0) return errno==ENOENT;
    ok=!fstat(fd,&st) && S_ISREG(st.st_mode) && st.st_size==sizeof *b &&
       read(fd,b,sizeof *b)==sizeof *b && b->version==1 && b->checksum==out_sum(b);
    close(fd);
    if(!ok) return 0;
    for(i=0;i<OUT_COUNT;i++) {
        unsigned allowed=out_entries[i].permanent?4u:3u;
        if((b->drops[i]&~allowed) || (!b->kills[i] && b->drops[i]) ||
           b->kills[i]>999999999u) return 0;
    }
    return 1;
}
#ifdef OC_OUTSKIRTS_KILL
static int out_save(struct out_book *b,const char *path) {
    char tmp[96];
    int fd,ok;
    snprintf(tmp,sizeof tmp,"%s.XXXXXX",path);
    fd=mkstemp(tmp);
    if(fd<0) return 0;
    b->checksum=out_sum(b);
    ok=write(fd,b,sizeof *b)==sizeof *b && !fsync(fd);
    if(close(fd) || !ok || rename(tmp,path)) { unlink(tmp); return 0; }
    return 1;
}
static int out_eligible(const creature *m,const creature *p) {
    const etag *hit;
    int i;
    if(!m || !p || m->type!=MONSTER || p->type!=PLAYER ||
       p->class>=CARETAKER || p->hpcur<1 || !m->parent_rom ||
       p->parent_rom!=m->parent_rom ||
       m->parent_rom->rom_num<8950 || m->parent_rom->rom_num>8970 ||
       F_ISSET(m,MDMFOL) || F_ISSET(m,MTRADE) || F_ISSET(m,MCHARM) ||
       !memchr(m->name,0,sizeof m->name) || !memchr(m->key[0],0,sizeof m->key[0]))
        return -1;
    for(i=0;i<OUT_COUNT;i++) {
        const struct out_entry *e=&out_entries[i];
        if(e->room==m->parent_rom->rom_num && e->level==m->level &&
           e->permanent==!!F_ISSET(m,MPERMT) && !strcmp(e->name,m->name) &&
           !strcmp(e->key,m->key[0])) {
            for(hit=m->first_enm;hit;hit=hit->next_tag)
                if(hit->damage>0 && !strcmp(hit->enemy,p->name)) return i;
            return -1;
        }
    }
    return -1;
}
static unsigned out_reward(const creature *m,int i,int roll,object *item) {
    const struct out_entry *e;
    const struct coast_item *choice;
    unsigned grade;
    if(i<0 || i>=OUT_COUNT || roll<1 || roll>100) return 0;
    e=&out_entries[i];
    if(e->permanent) {
        if(roll>OUT_SIGNATURE_CHANCE) return 0;
        choice=&out_signature[e->signature]; grade=4;
    } else if(roll<=5) {
        choice=&out_rare[e->district]; grade=2;
    } else if(roll<=25) {
        choice=&out_trail[e->level-1]; grade=1;
    } else return 0;
    coast_make(m,choice,grade==4?"signature":grade==2?"rare":"trail",item);
    return grade;
}
static int out_record_kill(creature *m,creature *p) {
    int i=out_eligible(m,p),before,after;
    struct out_book b;
    char path[80];
    object reward,*copy;
    unsigned seen,fresh;
    if(i<0) return 0;
    /* One equipment roll: 20% trail and 5% rare for ordinary wanderers,
     * 2% signature for named guardians. No guaranteed or extra unique roll.
     * Reuse original rarity keys/affixes and the existing corpse. */
    seen=out_reward(m,i,mrand(1,100),&reward);
    if(seen) {
        copy=malloc(sizeof *copy);
        if(copy) {
            *copy=reward;
            oc_enchant(copy,mrand(1,100));
            add_obj_crt(copy,m);
        } else seen=0;
    }
    /* A missing/unreadable collection must not take away the corpse loot. */
    if(!out_read(p,&b,path)) goto error;
    before=out_total(&b);
    fresh=seen & ~b.drops[i];
    if(b.kills[i]<999999999u) b.kills[i]++;
    b.drops[i]|=seen;
    if(!out_save(&b,path)) goto error;
    after=out_total(&b);
    if(after>before) print(p->fd,"Outskirts Bestiary: %s discovered (%d/29).\n",m->name,after);
    if(fresh) print(p->fd,"New equipment recorded. Type bestiary outskirts drops.\n");
    if(out_rank(after)>out_rank(before))
        print(p->fd,"Outskirts title unlocked: %s!\n",out_titles[out_rank(after)]);
    return 1;
error:
    print(p->fd,"Outskirts Bestiary unavailable. This kill was not recorded.\n");
    return 1;
}
#else
static int out_bestiary(creature *p,cmd *c) {
    struct out_book b;
    char path[80];
    const char *q=c->num>2?c->str[2]:"";
    int i,d,total,found=0,district=-1,gear=!strcasecmp(q,"drops");
    if(c->num>3) {
        print(p->fd,"Use bestiary outskirts [dunes|piers|marsh|ruins|drops|rewards|keyword].\n");
        return 0;
    }
    if(!out_read(p,&b,path)) { print(p->fd,"Outskirts Bestiary unavailable.\n"); return 0; }
    total=out_total(&b);
    print(p->fd,"Oceancrest Outskirts | %d/29 discovered | %s\n",total,out_titles[out_rank(total)]);
    if(!*q) {
        for(d=0;d<4;d++) {
            int n=0,max=0;
            for(i=0;i<OUT_COUNT;i++) if(out_entries[i].district==d) {
                max++; n+=!!b.kills[i];
            }
            print(p->fd,"  %s: %d/%d\n",out_districts[d],n,max);
        }
        print(p->fd,"Use bestiary outskirts <district|drops|rewards|keyword>.\n");
        return 0;
    }
    if(!strcasecmp(q,"rewards")) {
        print(p->fd,"5 Dune Wayfarer | 12 Harbor Tracker | 21 Coastwarden | 29 Outskirts Chronicler\n");
        return 0;
    }
    for(d=0;d<4;d++) if(!strcasecmp(q,out_districts[d])) district=d;
    for(i=0;i<OUT_COUNT;i++) {
        const struct out_entry *e=&out_entries[i];
        unsigned flags=b.drops[i];
        if(!b.kills[i] || (gear&&!flags) ||
           (district>=0 && district!=e->district) ||
           (!gear && district<0 && strcasecmp(q,e->key))) continue;
        found++;
        print(p->fd,"#%d L%d %s | Kills: %d | %s\n",e->room,e->level,e->name,(int)b.kills[i],e->key);
        if(gear) {
            /* Bounded summary even when all 29 entries are discovered. */
            print(p->fd,"  Seen: %s%s%s\n",flags&1?"Trail ":"",flags&2?"Rare ":"",flags&4?"Signature":"");
        } else if(district<0) {
            if(flags&1) print(p->fd,"  Trail: %s\n",out_trail[e->level-1].name);
            if(flags&2) print(p->fd,"  Rare: %s\n",out_rare[e->district].name);
            if(flags&4) print(p->fd,"  Signature: %s\n",out_signature[e->signature].name);
            if(!flags) print(p->fd,"  No equipment recorded yet.\n");
        }
    }
    if(!found) print(p->fd,"No matching discoveries yet. Hunt in the four Oceancrest districts.\n");
    if(gear) print(p->fd,"Use bestiary outskirts <keyword> to see the exact recorded gear names.\n");
    return 0;
}
#endif
