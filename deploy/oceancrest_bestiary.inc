/* Personal Oceancrest field notes. Stable order is part of the v1 save format. */
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <strings.h>
#include <stdint.h>
#include <unistd.h>
#include <fcntl.h>
#include <errno.h>
#include <sys/stat.h>

struct oc_book {
    uint32_t version, kills[18], drops[18], checksum;
};
static const char *const oc_titles[] = {
    "Newcomer", "Trail Scout", "Reef Tracker", "Coastkeeper", "Oceancrest Naturalist"
};
static int oc_total(const struct oc_book *b) {
    int i,n=0;
    for(i=0;i<18;i++) n+=b->kills[i]!=0;
    return n;
}
static int oc_rank(int n) {
    return (n>=5)+(n>=10)+(n>=15)+(n==18);
}
static uint32_t oc_sum(const struct oc_book *b) {
    uint32_t h=2166136261u;
    int i;
    for(i=0;i<18;i++) h=((h^b->kills[i])*16777619u^b->drops[i])*16777619u;
    return h;
}
static int oc_read(const creature *p, struct oc_book *b, char *path) {
    struct stat st;
    int fd,ok,i;
    size_t n=strnlen(p->name,sizeof p->name);
    if(p->type!=PLAYER || !n || n>19 || strspn(p->name,"abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ")!=n) return 0;
    snprintf(path,80,"hollowdeep-data/bestiary-%s.v1",p->name);
    memset(b,0,sizeof *b);
    b->version=1;
    fd=open(path,O_RDONLY|O_NOFOLLOW|O_NONBLOCK);
    if(fd<0) return errno==ENOENT;
    ok=!fstat(fd,&st) && S_ISREG(st.st_mode) && st.st_size==sizeof *b &&
       read(fd,b,sizeof *b)==sizeof *b && b->version==1 && b->checksum==oc_sum(b);
    close(fd);
    for(i=0;i<18;i++)
        if(b->drops[i]>7 || (!b->kills[i] && b->drops[i])) return 0;
    return ok;
}
#ifdef OC_BOOK_KILL
static int oc_save(struct oc_book *b,const char *path) {
    char tmp[96];
    int fd,ok;
    snprintf(tmp,sizeof tmp,"%s.XXXXXX",path);
    fd=mkstemp(tmp);
    if(fd<0) return 0;
    b->checksum=oc_sum(b);
    ok=write(fd,b,sizeof *b)==sizeof *b && !fsync(fd);
    if(close(fd) || !ok || rename(tmp,path)) { unlink(tmp); return 0; }
    return 1;
}
static void oc_record(creature *p,const creature *m,int hunter,unsigned seen) {
    struct oc_book b;
    char path[80];
    int i=hunter>=0 ? 15+hunter : F_ISSET(m,MPERMT) ? 9+m->level/2 : m->level-1;
    int before,after;
    unsigned fresh;
    if(i<0 || i>=18 || !oc_read(p,&b,path)) goto error;
    before=oc_total(&b);
    fresh=seen & ~b.drops[i];
    if(b.kills[i]<999999999u) b.kills[i]++;
    b.drops[i]|=seen;
    if(!oc_save(&b,path)) goto error;
    after=oc_total(&b);
    if(after>before) print(p->fd,"Bestiary: %s discovered (%d/18).\n",m->name,after);
    if(fresh) print(p->fd,"New equipment recorded. Type bestiary drops.\n");
    if(oc_rank(after)>oc_rank(before))
        print(p->fd,"Bestiary title unlocked: %s! Type bestiary rewards.\n",oc_titles[oc_rank(after)]);
    return;
error:
    print(p->fd,"Bestiary unavailable. This kill was not recorded.\n");
}
#else
static const struct oc_entry { const char *name,*key; int level; const char *signature; } oc_entries[] = {
    {"Wharf rat","rat",1,0},{"Sand crab","crab",2,0},{"Shoreline crawler","crawler",3,0},
    {"Saltwater slime","slime",4,0},{"Coastal bandit","bandit",5,0},{"Reef serpent","serpent",6,0},
    {"Smuggler scout","scout",7,0},{"Drowned marauder","marauder",8,0},{"Stormfang wolf","wolf",9,0},
    {"Tideborn raider","raider",10,0},{"Rustclaw","rustclaw",2,"Rustclaw shellguard"},
    {"Brinebelly","brinebelly",4,"Brinebelly charm"},{"Fangscale","fangscale",6,"Fangscale trident"},
    {"Captain Blacktide","blacktide",8,"Blacktide sabre"},{"The Saltwater Warden","warden",10,"Saltwater Warden crown"},
    {"Shalehide","shalehide",3,"Shalehide greaves"},{"Foamcoil","foamcoil",6,"Foamcoil loop"},
    {"Galehowl","galehowl",9,"Galehowl cloak"}
};
static int oc_bestiary(creature *p,cmd *c) {
    static const char *const common[]={"sailcloth cap","sand crab mitts","driftwood cudgel","saltproof boots",
        "coastal cutlass","reefscale sleeves","smuggler stiletto","drowned mail","stormfang hood","tideborn pike"};
    static const char *const rare[]={"moonpool band","seaglass dagger","coral mantle","wreckwood maul","squall pendant"};
    struct oc_book b;
    char path[80];
    const char *q=c->num>1 ? c->str[1] : "";
    int i,n,count=0,found=0,fd=p->fd;
    int special=!strcasecmp(q,"rare"), gear=!strcasecmp(q,"drops");
    if(!oc_read(p,&b,path)) { print(fd,"Bestiary unavailable.\n"); return 0; }
    n=oc_total(&b);
    for(i=15;i<18;i++) count+=!!b.kills[i];
    print(fd,"Oceancrest Bestiary | %d/18 discovered | Rare %d/3 | %s\n",n,count,oc_titles[oc_rank(n)]);
    if(!strcasecmp(q,"rewards")) {
        print(fd,"5 Trail Scout | 10 Reef Tracker | 15 Coastkeeper | 18 Oceancrest Naturalist\n");
        print(fd,"Every milestone reveals another scouting note.\n");
        if(n>=5) print(fd,"Shalehide hardens its armor among the crawlers in #8922.\n");
        if(n>=10) print(fd,"Foamcoil heals once among the serpents in #8925.\n");
        if(n>=15) print(fd,"Galehowl gains damage among the wolves in #8928.\n");
        if(n==18) print(fd,"Field notes complete! Rare visitors can yield both signature and usual gear.\n");
        return 0;
    }
    for(i=special?15:0;i<18;i++) {
        const struct oc_entry *e=&oc_entries[i];
        unsigned d=b.drops[i];
        if(!b.kills[i] || (gear && !d) || (*q && !special && !gear && strcasecmp(q,e->key))) continue;
        found++;
        print(fd,"#%d L%d %s | Kills: %d | %s\n",8919+e->level,e->level,e->name,(int)b.kills[i],e->key);
        if(gear || (*q && !special)) {
            if(d&1) print(fd,"  Trail: %s\n",common[e->level-1]);
            if(d&2) print(fd,"  Rare: %s\n",rare[(e->level-1)/2]);
            if((d&4) && e->signature) print(fd,"  Signature: %s\n",e->signature);
            if(!d) print(fd,"  No equipment recorded yet.\n");
        }
    }
    if(!found) print(fd,"No matching entries yet. Defeat monsters on the Oceancrest trail.\n");
    print(fd,"Use bestiary rare, bestiary drops, bestiary rewards or bestiary <keyword>.\n");
    return 0;
}
#endif
