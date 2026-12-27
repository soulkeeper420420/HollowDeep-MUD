/* Short-lived player-organized events on the authenticated game thread.
 * No persistent data, arbitrary text, automatic invites, travel or rewards. */
#include <strings.h>
#define EVENT_LIMIT 16U
#define EVENT_RSVPS 7U
#define EVENT_PAGE 8U
#define EVENT_MINUTES_MIN 5U
#define EVENT_MINUTES_MAX 60U
#define EVENT_GRACE 600U
#define EVENT_COOLDOWN 60U

struct event_identity {
    int fd;
    uint64_t generation;
};
struct adventure_event {
    struct event_identity host, guests[EVENT_RSVPS];
    unsigned int activity, region;
    uint64_t scheduled;
};
static struct adventure_event events[EVENT_LIMIT];
static uint64_t event_last[HD_FINDER_SESSIONS], event_generation[HD_FINDER_SESSIONS];
static uint64_t event_clock_last;
static int event_clock_set;
static const char *const event_activities[] = {"hunt","quest","bounty","elite","explore","training"};
static const char *const event_regions[] = {"any","oceancrest","brownhaven","kista"};

static int event_valid(struct event_identity id, int full)
{
    return id.generation && valid_slot(id.fd) &&
           finder.slots[id.fd].generation == id.generation &&
           ready_identity(authenticated(id.fd),full);
}
static struct event_identity event_actor(creature *p)
{
    struct event_identity id;
    id.fd=p->fd;
    id.generation=finder.slots[p->fd].generation;
    return id;
}
static int event_same(struct event_identity a, struct event_identity b)
{
    return a.generation && a.generation == b.generation && a.fd == b.fd;
}
static void event_withdraw(int fd)
{
    unsigned int i,j;
    for(i=0;i<EVENT_LIMIT;++i) {
        if (!events[i].host.generation) continue;
        if (events[i].host.fd == fd) {
            memset(&events[i],0,sizeof(events[i]));
            continue;
        }
        for(j=0;j<EVENT_RSVPS;++j)
            if(events[i].guests[j].generation && events[i].guests[j].fd == fd)
                memset(&events[i].guests[j],0,sizeof(events[i].guests[j]));
    }
}
static void event_sweep(uint64_t now,int full)
{
    unsigned int i,j;
    /* A backward clock cannot extend a schedule. */
    if(event_clock_set && now<event_clock_last) {
        memset(events,0,sizeof(events));
        memset(event_generation,0,sizeof(event_generation));
    }
    event_clock_set=1; event_clock_last=now;
    for (i=0;i<EVENT_LIMIT;++i) {
        struct adventure_event *e=&events[i];
        if (!e->host.generation) continue;
        if (!event_valid(e->host,full) || (now>=e->scheduled && now-e->scheduled>=EVENT_GRACE)) {
            memset(e,0,sizeof(*e));
            continue;
        }
        for(j=0;j<EVENT_RSVPS;++j)
            if(e->guests[j].generation && !event_valid(e->guests[j],full))
                memset(&e->guests[j],0,sizeof(e->guests[j]));
    }
}
static void event_observe(void)
{
    uint64_t now;
    if (!ready_clock(&now)) { memset(events,0,sizeof(events)); return; }
    event_sweep(now,0);
}
static int event_option(const char *s,const char *const *choices,unsigned int count)
{
    unsigned int i;
    for(i=0;i<count;++i) if(!strcasecmp(s,choices[i])) return (int)i;
    return -1;
}
static int event_number(const char *s,unsigned int max)
{
    unsigned int n=0;
    if (!*s || *s=='0') return -1;
    for(;*s;++s) {
        if(*s<'0'||*s>'9'||n>(max/10U)) return -1;
        n=n*10U+(unsigned int)(*s-'0');
        if(n>max) return -1;
    }
    return (int)n;
}
static unsigned int event_seats(const struct adventure_event *e)
{
    unsigned int i,count=1;
    for(i=0;i<EVENT_RSVPS;++i) if(e->guests[i].generation) ++count;
    return count;
}
static void event_line(int fd,const struct adventure_event *e,uint64_t now)
{
    char line[160],when[40];
    if(now>=e->scheduled) strcpy(when,"starting now");
    else snprintf(when,sizeof(when),"in %u min",(unsigned int)((e->scheduled-now+59U)/60U));
    snprintf(line,sizeof(line),"  %s | %s at %s | %s | %u/8 reserved\n",
        finder.slots[e->host.fd].name,event_activities[e->activity],
        event_regions[e->region],when,event_seats(e));
    ready_print(fd,line);
}
static struct adventure_event *event_for(struct event_identity id,int *guest)
{
    unsigned int i,j;
    *guest=-1;
    for(i=0;i<EVENT_LIMIT;++i) {
        if(event_same(id,events[i].host)) return &events[i];
        for(j=0;j<EVENT_RSVPS;++j)
            if(event_same(id,events[i].guests[j])) { *guest=(int)j; return &events[i]; }
    }
    return NULL;
}
static void event_usage(int fd)
{
    ready_print(fd,"Adventurer's Event Board (online only)\n"
        "  hparty events [page]\n"
        "  hparty schedule <hunt|quest|bounty|elite|explore|training> <any|oceancrest|brownhaven|kista> <5-60 minutes>\n"
        "  hparty rsvp <host> | hparty unrsvp | hparty eventstatus | hparty eventcancel\n"
        "Reservations are voluntary: meet in game and follow manually.\n");
}

static int event_command(creature *p,const char *line,size_t capacity)
{
    char verb[25],action[25],a[25],b[25],c[25],extra;
    unsigned int i,j,total,page,shown,order[EVENT_LIMIT];
    int words,activity,region,minutes,guest;
    uint64_t now;
    struct event_identity id;
    struct adventure_event *own,*target=NULL,*free_slot=NULL;
    if(strnlen(line,capacity)==capacity) return 0;
    words=sscanf(line,"%24s %24s %24s %24s %24s %c",verb,action,a,b,c,&extra);
    if(words<2 || strcasecmp(verb,"hparty") ||
       (strcasecmp(action,"events") && strcasecmp(action,"schedule") &&
        strcasecmp(action,"rsvp") && strcasecmp(action,"unrsvp") &&
        strcasecmp(action,"eventstatus") && strcasecmp(action,"eventcancel"))) return 0;
    if(!ready_clock(&now) || !ready_identity(p,1)) {
        ready_print(p->fd,"Event Board is available to eligible online adventurers only.\n");
        return 1;
    }
    event_sweep(now,1);
    id=event_actor(p);
    own=event_for(id,&guest);
    if(!strcasecmp(action,"events")) {
        if(words>3 || (words==3 && (minutes=event_number(a,EVENT_LIMIT/EVENT_PAGE))<1)) {
            event_usage(p->fd); return 1;
        }
        page=words==3?(unsigned int)minutes:1U;
        ready_print(p->fd,"Adventurer's Event Board\n");
        total=shown=0;
        /* Chronological order; ties retain stable board-slot order. */
        for(i=0;i<EVENT_LIMIT;++i) if(events[i].host.generation) {
            j=total;
            while(j && events[order[j-1]].scheduled>events[i].scheduled) {
                order[j]=order[j-1]; --j;
            }
            order[j]=i; ++total;
        }
        for(i=(page-1U)*EVENT_PAGE;i<total && shown<EVENT_PAGE;++i) {
            event_line(p->fd,&events[order[i]],now); ++shown;
        }
        if(!shown) ready_print(p->fd,"No events on this page.\n");
        snprintf(a,sizeof(a),"%u active event(s).\n",total);
        ready_print(p->fd,a);
        ready_print(p->fd,"Use hparty schedule or hparty rsvp <host>.\n");
        return 1;
    }
    if(!strcasecmp(action,"schedule")) {
        if(words!=5 ||
           (activity=event_option(a,event_activities,sizeof(event_activities)/sizeof(event_activities[0])))<0 ||
           (region=event_option(b,event_regions,sizeof(event_regions)/sizeof(event_regions[0])))<0 ||
           (minutes=event_number(c,EVENT_MINUTES_MAX))<(int)EVENT_MINUTES_MIN) {
            event_usage(p->fd); return 1;
        }
        if(own) { ready_print(p->fd,"Leave or cancel your current event first.\n"); return 1; }
        if(event_generation[p->fd]==id.generation &&
           (now<event_last[p->fd] || now-event_last[p->fd]<EVENT_COOLDOWN)) {
            ready_print(p->fd,"Wait 60 seconds between event listings.\n"); return 1;
        }
        if(now>UINT64_MAX-(uint64_t)minutes*60U-EVENT_GRACE) {
            ready_print(p->fd,"Event clock is unavailable.\n"); return 1;
        }
        for(i=0;i<EVENT_LIMIT;++i) if(!events[i].host.generation) { free_slot=&events[i]; break; }
        if(!free_slot) { ready_print(p->fd,"The Event Board is full.\n"); return 1; }
        memset(free_slot,0,sizeof(*free_slot));
        free_slot->host=id; free_slot->activity=(unsigned int)activity; free_slot->region=(unsigned int)region;
        free_slot->scheduled=now+(uint64_t)minutes*60U;
        event_generation[p->fd]=id.generation; event_last[p->fd]=now;
        ready_print(p->fd,"Your event is scheduled. Stay online to keep it listed.\n");
        event_line(p->fd,free_slot,now);
        return 1;
    }
    if(!strcasecmp(action,"rsvp")) {
        if(words!=3) { event_usage(p->fd); return 1; }
        if(own) { ready_print(p->fd,"Leave or cancel your current event first.\n"); return 1; }
        for(i=0;i<EVENT_LIMIT;++i)
            if(events[i].host.generation && !strcasecmp(a,finder.slots[events[i].host.fd].name)) { target=&events[i]; break; }
        if(!target || now>=target->scheduled) { ready_print(p->fd,"No open event by that host.\n"); return 1; }
        for(j=0;j<EVENT_RSVPS;++j) if(!target->guests[j].generation) break;
        if(j==EVENT_RSVPS) { ready_print(p->fd,"That event is fully reserved.\n"); return 1; }
        target->guests[j]=id;
        ready_print(p->fd,"RSVP reserved. Meet the host in game; you have not joined a party.\n");
        event_line(p->fd,target,now);
        return 1;
    }
    if(words!=2) { event_usage(p->fd); return 1; }
    if(!own) { ready_print(p->fd,"You have no active event or RSVP.\n"); return 1; }
    if(!strcasecmp(action,"eventcancel")) {
        if(guest>=0) { ready_print(p->fd,"Only the host may cancel. Use hparty unrsvp.\n"); return 1; }
        memset(own,0,sizeof(*own));
        ready_print(p->fd,"Your event was cancelled.\n"); return 1;
    }
    if(!strcasecmp(action,"unrsvp")) {
        if(guest<0) { ready_print(p->fd,"Hosts use hparty eventcancel.\n"); return 1; }
        memset(&own->guests[guest],0,sizeof(own->guests[guest]));
        ready_print(p->fd,"Your reservation was removed.\n"); return 1;
    }
    event_line(p->fd,own,now);
    if(guest<0) {
        ready_print(p->fd,"RSVPs (visible to the host only):\n");
        for(j=0;j<EVENT_RSVPS;++j) if(own->guests[j].generation) {
            snprintf(a,sizeof(a),"  %.19s\n",finder.slots[own->guests[j].fd].name);
            ready_print(p->fd,a);
        }
        if(event_seats(own)==1) ready_print(p->fd,"  No reservations yet.\n");
    } else ready_print(p->fd,"You have a reservation. Guest names are host-only.\n");
    return 1;
}
