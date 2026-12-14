/* Separate, unprivileged synthetic benchmark. Never linked into the realm. */
#ifndef HD_TIER_FIXTURE
#error "Build only for isolated Oceancrest trials"
#endif
#include "hd_player_store.h"
#include "mextern.h"
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <unistd.h>
#include <sys/stat.h>

static int outcome;
void __wrap_print(void) {}
void __wrap_broadcast_rom(void) {}
void __wrap_broadcast_rom2(void) {}
void __wrap_die(creature *victim, creature *killer)
{
    if (outcome || victim->hpcur > 0 || killer->hpcur < 1) exit(11);
    outcome = victim->type == PLAYER ? -1 : 1;
}

static int trial(creature *start, creature *foe, int seed, const object *axe)
{
    creature player = *start, mob = *foe;
    room arena = {0};
    ctag target = {0};
    int turn;
    srand(seed);
    target.crt = &player;
    arena.first_ply = &target;
    arena.rom_num = player.rom_num = mob.rom_num = 8919 + mob.level;
    player.parent_rom = mob.parent_rom = &arena;
    player.fd = 3;
    Ply[3].ply = &player;
    extra session = {0};
    Ply[3].extr = &session;
    F_CLR(&player, PNOAAT);
    F_CLR(&player, PWIMPY);
    player.hpcur = player.hpmax;
    if (axe) {
        object *item = malloc(sizeof *item);
        if (!item) exit(14);
        *item = *axe;
        player.ready[item->wearflag-1] = item;
        compute_ac(&player);
        compute_thaco(&player);
    }
    outcome = 0;
    player.lasttime[LT_ATTCK].ltime = 0;
    attack_crt(&player, &mob);
    for (turn=0; !outcome && turn<500; ++turn) {
        if (!mob.first_enm || player.hpcur < 1 || mob.hpcur < 1) exit(12);
        player.lasttime[LT_ATTCK].ltime = 0;
        update_combat(&mob);
    }
    if (!outcome) exit(13);
    del_enm_crt(player.name, &mob);
    if (player.ready[WIELD-1]) free_obj(player.ready[WIELD-1]);
    if (player.ready[FEET-1]) free_obj(player.ready[FEET-1]);
    while (player.first_obj) {
        object *item = player.first_obj->obj;
        del_obj_crt(item, &player);
        free_obj(item);
    }
    Ply[3].ply = NULL;
    Ply[3].extr = NULL;
    return outcome;
}

int main(void)
{
    creature *p = NULL, mob;
    struct stat st;
    FILE *table;
    int slot, count = 0, i, wins;
    otag *tag;
    if (geteuid()!=65534 || sizeof(void *)!=4 || sizeof(creature)!=1184 ||
        lstat("/.home-ownership-replay", &st) || st.st_uid!=0 || !S_ISREG(st.st_mode)) return 2;
    if (hd_store_load_player("Trailhero", &p)!=HD_STORE_OK || !p ||
        strcmp(p->name,"Trailhero") || p->level!=1 || p->type!=PLAYER) return 3;
    for (tag=p->first_obj; tag; tag=tag->next_tag) if (++count>64) return 4;
    printf("starter %d %d %d %d\n", p->class, p->hpmax, p->mpmax, count);
    if (count != 1 || !p->first_obj->obj) return 8;
    object *axe = p->first_obj->obj;
    if (axe->first_obj || (axe->wearflag != WIELD && axe->wearflag != FEET) || axe->shotscur < 1) return 9;
    p->first_obj=NULL;
    p->fd = -1;
    memset(p->ready,0,sizeof p->ready);
    table = fopen("objmon/m08","rb");
    if (!table) return 5;
    for (slot=1;slot<=15;slot++) {
        if (fseek(table,slot*sizeof(mob),SEEK_SET) || fread(&mob,sizeof(mob),1,table)!=1 ||
            mob.type!=MONSTER || mob.level<p->level || mob.level>10) return 6;
        while (p->level < mob.level) {
            i=p->level;
            up_level(p);
            if (p->level!=i+1) return 7;
        }
        compute_ac(p);
        compute_thaco(p);
        int armed=0;
        wins=0;
        for (i=0;i<100;i++) {
            wins += trial(p,&mob,slot*1000+i,NULL)==1;
            armed += trial(p,&mob,slot*1000+i,axe)==1;
        }
        printf("result %d %d %d %d %d\n",slot,p->level,p->hpmax,wins,armed);
    }
    return fclose(table)!=0;
}
