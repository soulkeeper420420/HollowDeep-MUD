/* Disposable integration fixture: all five real native snapshot writers,
 * one generation, plus an independently linked character and retirement. */
#define _GNU_SOURCE
#include <assert.h>
#include "account_profile.inc"
#include "account_bounty.inc"
#include "account_survival.inc"
#include "account_profession.inc"

static void publish(int dir, const char *name, const char *key, int alternate)
{
    static hd_account_map map;
    hd_profile_record p={0};
    struct hd_bounty_profile b={0};
    struct hd_survival_profile s={1,1800,0,0,1,179};
    struct hd_profession_profile f={1,{5,15,225}};
    memset(&map,0,sizeof map);
    assert(hd_map_visit(&map,alternate?7000:1001,
                        alternate?"Private ranger room":"Oceancrest Fountain")==HD_MAP_CHANGED);
    if(!alternate){
        assert(hd_map_visit(&map,1002,"Main Street")==HD_MAP_CHANGED);
        assert(hd_map_traverse(&map,1001,1002,"east")==HD_MAP_CHANGED);
    }
    assert(hd_map_store(dir,key,&map)==1);
    p.timestamp=1798488000;p.level=alternate?3:12;p.health=23;p.health_max=42;
    p.mana=9;p.mana_max=15;p.experience=alternate?100:123456;p.gold=200;
    p.attribute[0]=16;p.attribute[1]=13;p.attribute[2]=11;p.attribute[3]=14;p.attribute[4]=9;
    p.weapon[0]=123;p.weapon[1]=234;p.realm[1]=345;p.has_void=1;p.void_points=7;
    strcpy(p.equipment[19],alternate?"ranger staff":"a <script> test blade");
    assert(hd_profile_write(dir,name,key,&p));
    if(alternate){
        strcpy(b.rank,"Applicant");s.food=3600;s.water=2700;s.water_empty=0;s.gather_wait=0;
        f.status=2;memset(f.count,0,sizeof f.count);
    } else {
        b.completed=5;b.reputation=30;b.active_id=1;b.progress=6;b.required=6;
        b.standing[0]=10;b.standing[2]=20;b.redeemed=33;
        strcpy(b.rank,"Hunter");strcpy(b.title,"Rats in the Ruins");
    }
    assert(hd_bounty_profile_write(dir,name,key,p.timestamp,&b));
    assert(hd_survival_profile_write(dir,name,key,p.timestamp,&s));
    assert(hd_profession_profile_write(dir,name,key,p.timestamp,&f));
}
int main(int argc,char **argv)
{
    char a[33],b[33];int dir;
    assert(argc==3);
    dir=open(argv[1],O_RDONLY|O_DIRECTORY|O_NOFOLLOW);
    assert(dir>=0);
    if(!strcmp(argv[2],"create")){
        assert(hd_map_identity_new(dir,"Explorer",a));
        assert(hd_map_identity_new(dir,"Ranger",b));
        assert(strcmp(a,b));
        publish(dir,"Explorer",a,0);publish(dir,"Ranger",b,1);
        printf("%s %s\n",a,b);
    } else {
        assert(!strcmp(argv[2],"retire"));
        assert(hd_map_identity_existing(dir,"Explorer",a));
        assert(hd_map_identity_retire(dir,"Explorer"));
        assert(hd_map_identity_new(dir,"Explorer",b));
        assert(strcmp(a,b));
        /* The old files intentionally still exist, but no new-generation data. */
        printf("%s\n",b);
    }
    close(dir);return 0;
}
