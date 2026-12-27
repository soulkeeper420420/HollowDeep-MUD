#include "provision_clock.h"
#include <string.h>
void hd_provision_clock_start(hd_provision_clock *c,uint64_t now) {
    if(c){memset(c,0,sizeof *c);c->active=1;c->committed_at=now;}
}
void hd_provision_clock_stop(hd_provision_clock *c) {
    if(c)memset(c,0,sizeof *c);
}
int hd_provision_clock_prepare(hd_provision_clock *c,uint64_t now) {
    uint64_t delta;
    if(!c||!c->active||c->pending)return -1;
    if(now<c->committed_at||now-c->committed_at>HD_PROVISION_TICK_MAX){
        hd_provision_clock_stop(c);return -1;
    }
    delta=now-c->committed_at;
    if(delta<60U)return 0;
    /* Only complete minutes: retain the partial minute until next tick. */
    delta-=delta%60U;
    c->pending=1;c->pending_at=c->committed_at+delta;
    return (int)delta;
}
int hd_provision_clock_resolve(hd_provision_clock *c,int outcome) {
    if(!c||!c->active||!c->pending||outcome < -1||outcome>1)return 0;
    if(outcome<0){hd_provision_clock_stop(c);return 1;}
    if(outcome==1)c->committed_at=c->pending_at;
    c->pending_at=0;c->pending=0;return 1;
}
