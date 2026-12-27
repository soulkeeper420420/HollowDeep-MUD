/* One-shot, read-only party planning using the same authoritative eligible
 * direct-follow roster as ready checks. No names, actual locations, private
 * world records, invites, changes to ready checks or broadcasts. */
#include "native_huntguide_catalog.h"

static int huntplan_room(const creature *p,const room *location)
{
    return p && p->parent_rom == location && location &&
        location->rom_num > 0 && p->rom_num == location->rom_num &&
        !F_ISSET(p,PALIAS);
}

static creature *huntplan_leader(creature *p)
{
    int fd;
    if (!p->following || p->following==p) return p;
    /* Before inspecting a following pointer, establish live slot identity. */
    for (fd=0;fd<Tablesize;fd++)
        if (authenticated(fd)==p->following) return authenticated(fd);
    return NULL;
}

static void huntplan_render(int fd,unsigned int count,int low,int high)
{
    unsigned int common=0, stops=0;
    size_t i;
    int share[GUIDE_AREA_COUNT];
    char line[180];
    snprintf(line,sizeof line,"PARTY HUNT PLAN | %u members | Levels %d-%d\n",count,low,high);
    ready_print(fd,line);
    for(i=0;i<GUIDE_AREA_COUNT;i++) {
        const struct hd_guide_area *a=&GUIDE_AREAS[i];
        share[i]=low>=a->low && high<=a->high;
        if (share[i]) common++;
    }
    if (common) {
        ready_print(fd,"District bands covering every party member's level:\n");
        for(i=0;i<GUIDE_AREA_COUNT;i++) if(share[i]) {
            const struct hd_guide_area *a=&GUIDE_AREAS[i];
            snprintf(line,sizeof line,"  %s (L%d-%d) | huntguide %s\n",a->label,a->low,a->high,a->key);
            ready_print(fd,line);
        }
    } else ready_print(fd,"No documented district band covers the full party level range.\n");
    if(low>15) {
        ready_print(fd,"Oceancrest guide covers levels 1-15; try journal or bounties.\n");
    } else {
        ready_print(fd,common ? "Begin near the lowest member's level, not the highest:\n":
                    "If everyone agrees, consider these lowest-level reference encounters:\n");
        for(i=0;i<GUIDE_ROOM_COUNT;i++) {
            const struct hd_guide_room *r=&GUIDE_ROOMS[i];
            if(r->level!=low || r->area<0 || r->area>(int)GUIDE_AREA_COUNT ||
               (common && r->area<(int)GUIDE_AREA_COUNT && !share[r->area])) continue;
            snprintf(line,sizeof line,"  L%d %s - %s (#%d)\n",r->level,r->name,r->mob,r->number);
            ready_print(fd,line);
            stops++;
        }
        if(!stops) ready_print(fd,"  No documented encounter at that exact level.\n");
    }
    ready_print(fd,"Reference only: not a live spawn, access, XP or safety guarantee.\n");
    ready_print(fd,"Use huntguide for routes; hparty readycheck when your party agrees.\n");
}

static int huntplan_command(creature *p,const char *line,size_t capacity)
{
    char verb[25], action[25], extra;
    int words,low=0,high=0,found=0;
    unsigned int i;
    creature *leader,*m;
    struct ready_check roster;
    if (strnlen(line,capacity)==capacity) return 0;
    words=sscanf(line,"%24s %24s %c",verb,action,&extra);
    if(words<2 || strcmp(verb,"hparty") || strcmp(action,"huntplan")) return 0;
    if(words!=2) {
        ready_print(p->fd,"Use hparty huntplan (your current party only).\n");
        return 1;
    }
    if(!ready_identity(p,1) || !(leader=huntplan_leader(p)) ||
       !ready_roster(leader,&roster,1) || !huntplan_room(p,roster.location)) goto unavailable;
    for(i=0;i<roster.count;i++) {
        m=authenticated(roster.members[i].fd);
        if(!huntplan_room(m,roster.location) || !ready_identity(m,1) ||
           finder.slots[m->fd].generation!=roster.members[i].generation) goto unavailable;
        if(m==p) found=1;
        if(!low || m->level<low) low=m->level;
        if(m->level>high) high=m->level;
    }
    if(!found || low<1 || high<low) goto unavailable;
    huntplan_render(p->fd,roster.count,low,high);
    return 1;
unavailable:
    ready_print(p->fd,"Gather 2-8 eligible party members in the same room first.\n");
    ready_print(p->fd,"For solo suggestions, use huntguide.\n");
    return 1;
}
