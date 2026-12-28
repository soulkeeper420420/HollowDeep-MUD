#include "native_consumables.h"
#include <stddef.h>

/* Native print uses the established format language. Output is constant,
 * private to the verified room members, never a global broadcast. */
extern void print(int, const char *, ...);
#define HD_REWARD_ITEMS 256u

static int valid_player(const creature *p, const room *r)
{
    return p && p->type == PLAYER && p->fd >= 0 && p->fd < PMAX &&
        p->hpmax > 0 && p->hpcur > 0 && p->hpcur <= p->hpmax &&
        p->parent_rom == r && p->rom_num == r->rom_num && !F_ISSET(p,PALIAS);
}

static int held_once(const creature *p, const object *item)
{
    const otag *tag;
    unsigned n=0, found=0, i;
    for (i=0;i<MAXWEAR;i++) if (p->ready[i]==item) return 0;
    if (item->first_obj || item->parent_crt != p || item->parent_obj || item->parent_rom) return 0;
    for (tag=p->first_obj;tag;tag=tag->next_tag) {
        if (++n>HD_REWARD_ITEMS || !tag->obj) return 0;
        if (tag->obj==item) ++found;
    }
    return found==1;
}

enum hd_perm_use_result hd_perm_use_consumable(creature *p, object *item, int no_target,
    hd_reward_classify classify, hd_reward_eligible eligible, hd_reward_consume consume, void *ctx)
{
    const ctag *tag;
    creature *members[PMAX];
    const creature *seen[PMAX];
    unsigned used=0, nodes=0, i, actor_seen=0, injured=0;
    enum hd_perm_consumable kind;
    room *r;
    if (!item || !classify) return HD_REWARD_REFUSED;
    kind=classify(item,ctx);
    if (kind==HD_CONSUMABLE_OTHER) return HD_REWARD_NOT_HANDLED;
    if ((kind!=HD_CONSUMABLE_CANDY && kind!=HD_CONSUMABLE_FIREWORK) ||
        no_target!=1 || !p || !(r=p->parent_rom) || !valid_player(p,r) ||
        !eligible || !consume || !eligible(p,kind,1,ctx) ||
        item->shotscur!=1 || item->shotsmax!=1 || !held_once(p,item)) return HD_REWARD_REFUSED;
    if (kind==HD_CONSUMABLE_CANDY && (F_ISSET(r,RNOMAG) || F_ISSET(r,RNOPOT)))
        return HD_REWARD_REFUSED;
    for (tag=r->first_ply;tag;tag=tag->next_tag) {
        creature *target=tag->crt;
        if (!target || nodes>=PMAX) return HD_REWARD_REFUSED;
        for(i=0;i<nodes;i++) if (seen[i]==target) return HD_REWARD_REFUSED;
        seen[nodes++]=target;
        if (target==p) ++actor_seen;
        if (!valid_player(target,r) || (target!=p && !eligible(target,kind,0,ctx))) continue;
        for(i=0;i<used;i++) if(members[i]->fd==target->fd) return HD_REWARD_REFUSED;
        members[used++]=target;
        if(target->hpcur<target->hpmax) ++injured;
    }
    if (actor_seen!=1 || !used || (kind==HD_CONSUMABLE_CANDY && !injured))
        return HD_REWARD_REFUSED;
    /* Commit point: native consumption before any gameplay effect. No
     * callback or item access after removal other than native print. */
    if (consume(p,item,ctx)!=1) return HD_REWARD_REFUSED;
    for(i=0;i<used;i++) {
        creature *q=members[i];
        if(kind==HD_CONSUMABLE_CANDY) {
            int delta=q->hpmax-q->hpcur;
            if(delta>HD_CANDY_HP) delta=HD_CANDY_HP;
            if(delta>0) {
                q->hpcur+=delta;
                print(q->fd,"The candy cane's magic restores %d HP.\n",delta);
            } else print(q->fd,"A soothing wave of candy cane magic passes through the room.\n");
        } else if(F_ISSET(q,PBLIND)) {
            print(q->fd,"Festival fireworks crackle overhead.\n");
        } else {
            int color=F_ISSET(q,PANSIC);
            print(q->fd,"%sFestival fireworks burst into a shower of sparkling stars!%s\n",
                  color?"\033[1;35m":"",color?"\033[0m":"");
        }
    }
    return HD_REWARD_USED;
}
