/* Link the real native_bridge against the real mstruct/mtype declarations;
 * synthetic authenticated slots only; no native world/saves/files or sockets. */
#include "mstruct.h"
#include "native_bridge.h"
#include <stdarg.h>
#include <stdint.h>
#include <stdio.h>
#include <string.h>
#include <stdlib.h>

/* Match mextern.h's actual table symbol in a separate translation unit. */
int Tablesize = PMAX;
struct {
    creature *ply;
    iobuf *io;
    extra *extr;
} Ply[PMAX];

#define FIXTURE_SLOTS 24
static creature players[FIXTURE_SLOTS];
static room rooms[FIXTURE_SLOTS];
static iobuf ios[FIXTURE_SLOTS];
static extra extras[FIXTURE_SLOTS];
static int staff_ok[FIXTURE_SLOTS];
static char message[4096];
static int expected_fd, output_fault, notification_fd = -1, notices;
uint64_t hd_ready_test_now = 100;
static unsigned int checks;
#define CHECK(x) do { ++checks; if (!(x)) { fprintf(stderr, "FAILED %d: %s\n", __LINE__, #x); return 1; } } while (0)
int hd_staff_party_finder_eligible(creature *p)
{
    return p->fd >= 0 && p->fd < FIXTURE_SLOTS ? staff_ok[p->fd] : 0;
}
void print(int fd, const char *format, ...)
{
    va_list ap;
    size_t used = strlen(message);
    if (fd == notification_fd && fd != expected_fd && !strcmp(format, "%s")) {
        const char *text;
        va_start(ap, format);
        text = va_arg(ap, const char *);
        va_end(ap);
        if (strstr(text, "ready check")) { ++notices; return; }
    }
    if (fd != expected_fd || strcmp(format, "%s")) output_fault = 1;
    va_start(ap, format);
    vsnprintf(message + used, sizeof(message) - used, format, ap);
    va_end(ap);
}
static void attach(int slot, const char *name, int level)
{
    creature *p = &players[slot];
    memset(p, 0, sizeof(*p));
    strcpy(p->name, name);
    p->type = PLAYER;
    p->fd = (short)slot;
    p->hpcur = 10;
    p->level = (char)level;
    p->parent_rom = &rooms[slot];
    Ply[slot].ply = p;
    Ply[slot].io = &ios[slot];
    Ply[slot].extr = &extras[slot];
    ios[slot].commands = 0;
    staff_ok[slot] = 1;
    hd_finder_native_login(slot);
}
static int run(int slot, const char *line)
{
    cmd c;
    memset(&c, 0, sizeof(c));
    if (strlen(line) >= sizeof(c.fullstr)) abort();
    strcpy(c.fullstr, line);
    message[0] = 0;
    expected_fd = slot;
    return hd_finder_native_command(&players[slot], &c);
}
static int has(const char *s) { return strstr(message, s) != NULL; }

int main(void)
{
    attach(0, "Viewer", 4);
    attach(1, "Arden", 8);
    attach(2, "Briar", 6);
    CHECK(!run(0, "hparty"));
    CHECK(!run(0, "group"));
    CHECK(run(0, "hparty finder") && has("15 minutes"));
    CHECK(run(1, "hparty offer bounty oceancrest") && has("active for 15"));
    CHECK(run(0, "hparty find") && has("Arden") && has("oceancrest"));
    F_SET(&players[1], PINVIS);
    CHECK(run(0, "hparty find") && !has("Arden") && has("No active listings"));
    F_CLR(&players[1], PINVIS);
    CHECK(run(1, "hparty offer bounty oceancrest") && has("active for 15"));
    F_SET(&players[1], PDMINV);
    hd_finder_native_withdraw(&players[1]);
    F_CLR(&players[1], PDMINV);
    CHECK(run(0, "hparty find") && !has("Arden"));
    CHECK(run(1, "hparty offer hunt any") && has("active for 15"));
    F_SET(&players[1], PINVIS);
    hd_finder_native_observe();
    F_CLR(&players[1], PINVIS);
    CHECK(run(0, "hparty find") && !has("Arden"));
    CHECK(run(1, "hparty offer hunt any") && has("active for 15"));
    staff_ok[1] = 0;
    hd_finder_native_withdraw_name("Arden");
    staff_ok[1] = 1;
    CHECK(run(0, "hparty find") && !has("Arden"));
    staff_ok[1] = 0;
    CHECK(run(1, "hparty offer hunt any") && has("eligible"));
    staff_ok[1] = 1;
    CHECK(run(1, "hparty offer hunt any") && has("active for 15"));
    players[1].hpcur = 0;
    hd_finder_native_withdraw(&players[1]);
    players[1].hpcur = 10;
    CHECK(run(0, "hparty find") && !has("Arden"));
    players[1].class = CARETAKER;
    CHECK(run(1, "hparty offer hunt any") && has("eligible"));
    players[1].class = 0;
    players[1].parent_rom = NULL;
    CHECK(run(1, "hparty offer hunt any") && has("eligible"));
    players[1].parent_rom = &rooms[1];
    CHECK(run(1, "hparty offer hunt any") && has("active for 15"));
    F_SET(&players[0], PBLIND);
    CHECK(run(0, "hparty find") && has("eligible") && !has("Arden"));
    F_CLR(&players[0], PBLIND);
    CHECK(run(0, "hparty find") && has("Arden"));
    hd_finder_native_logout(1);
    CHECK(run(0, "hparty find") && !has("Arden"));
    attach(1, "Arden", 8);
    CHECK(run(1, "hparty find") && !has("Arden"));
    CHECK(run(1, "hparty offer hunt any") && has("active for 15"));
    attach(3, "Arden", 8); /* same character reauthenticated on new FD */
    CHECK(run(0, "hparty find") && !has("Arden"));
    CHECK(run(1, "hparty offer hunt any") && has("eligible"));
    CHECK(run(3, "hparty offer hunt any") && has("active for 15"));
    ios[3].commands = -1;
    CHECK(run(0, "hparty find") && !has("Arden"));
    CHECK(!run(3, "hparty offer hunt any"));
    attach(3, "Doran", 4);
    CHECK(run(3, "hparty offer explore kista") && has("active for 15"));
    CHECK(run(0, "hparty find explore") && has("Doran") && !has("Arden"));
    Tablesize = PMAX + 1;
    CHECK(!run(0, "hparty find"));
    Tablesize = PMAX;
    CHECK(run(0, "hparty find") && has("Doran"));
    Ply[3].ply = NULL;
    CHECK(run(0, "hparty find") && !has("Doran"));
    /* Ready checks: authoritative direct-follow roster; exact membership and
     * session generations; no unrelated player receives a notification. */
    {
        ctag follower = {0};
        attach(0, "Viewer", 4);
        attach(1, "Arden", 8);
        follower.crt = &players[1];
        players[0].first_fol = &follower;
        players[1].following = &players[0];
        CHECK(run(0, "hparty readycheck") && has("same room"));
        players[1].parent_rom = players[0].parent_rom;
        CHECK(run(1, "hparty readycheck") && has("Only the party leader"));
        CHECK(run(0, "hparty readycheck extra") && has("Use hparty"));
        F_SET(&players[1], PDMINV);
        CHECK(run(0, "hparty readycheck") && has("eligible") && !has("Arden"));
        F_CLR(&players[1], PDMINV);
        notification_fd = 1;
        CHECK(run(0, "hparty readycheck") && has("1/2 ready") && has("Arden: Pending"));
        CHECK(notices == 1);
        notification_fd = -1;
        CHECK(run(2, "hparty readystatus") && has("No active") && !has("Arden"));
        CHECK(run(1, "hparty ready") && has("2/2 ready") && has("Everyone is ready"));
        CHECK(run(0, "hparty readystatus") && has("2/2 ready"));
        CHECK(run(1, "hparty notready") && has("Arden: Not ready"));
        CHECK(run(1, "hparty readycancel") && has("Only the party leader"));
        CHECK(run(0, "hparty readycheck") && has("1/2 ready"));
        hd_ready_test_now = 159;
        CHECK(run(1, "hparty readystatus") && has("1 seconds left"));
        hd_ready_test_now = 160;
        CHECK(run(1, "hparty readystatus") && has("No active"));
        notification_fd = 1;
        CHECK(run(0, "hparty readycheck") && has("1/2 ready"));
        notification_fd = -1;
        CHECK(run(0, "hparty readycancel") && has("cancelled"));
        CHECK(run(0, "hparty readycheck") && has("Wait 60 seconds"));
        hd_ready_test_now = 220;
        notification_fd = 1;
        CHECK(run(0, "hparty readycheck") && has("1/2 ready"));
        notification_fd = -1;
        players[1].parent_rom = &rooms[1];
        hd_finder_native_observe();
        players[1].parent_rom = players[0].parent_rom;
        CHECK(run(0, "hparty readystatus") && has("No active"));
        hd_ready_test_now = 280;
        notification_fd = 1;
        CHECK(run(0, "hparty readycheck") && has("1/2 ready"));
        notification_fd = -1;
        hd_finder_native_withdraw_name("Arden");
        CHECK(run(0, "hparty readystatus") && has("No active"));
        hd_ready_test_now = 340;
        notification_fd = 1;
        CHECK(run(0, "hparty readycheck") && has("1/2 ready"));
        notification_fd = -1;
        hd_finder_native_logout(1);
        CHECK(run(0, "hparty readystatus") && has("No active"));
        attach(1, "Arden", 8);
        players[1].following = &players[0];
        players[1].parent_rom = players[0].parent_rom;
        CHECK(run(1, "hparty ready") && has("No active"));
        hd_ready_test_now = 400;
        notification_fd = 1;
        CHECK(run(0, "hparty readycheck") && has("1/2 ready"));
        notification_fd = -1;
        players[1].following = NULL;
        hd_finder_native_observe();
        players[1].following = &players[0];
        CHECK(run(1, "hparty ready") && has("No active"));
        players[0].first_fol = NULL;
        players[1].following = NULL;
    }
    /* Hunt plan: same eligible direct-follow group and common level bands,
     * aggregate output only; never change character, room or roster bytes. */
    {
        ctag tags[8] = {{0}}, savedtags[8];
        creature before[9];
        room before_room;
        unsigned int i;
        for(i=0;i<9;i++) {
            char name[20];
            snprintf(name,sizeof name,"Hunt%c",'a'+i);
            attach((int)i,name,4);
        }
        rooms[0].rom_num=1000;
        for(i=0;i<9;i++) {
            players[i].rom_num=1000; players[i].parent_rom=&rooms[0];
        }
        CHECK(run(0,"hparty huntplan") && has("Gather 2-8") && !has("PARTY HUNT PLAN"));
        CHECK(run(0,"hparty huntplan Hunta") && has("your current party only"));
        tags[0].crt=&players[1]; players[0].first_fol=&tags[0]; players[1].following=&players[0];
        players[1].level=8;
        memcpy(before,players,sizeof before);
        memcpy(savedtags,tags,sizeof tags); memcpy(&before_room,&rooms[0],sizeof before_room);
        CHECK(run(0,"hparty huntplan") && has("2 members | Levels 4-8") && has("Hunting Trail (L1-10)"));
        CHECK(!has("Dunes (L1-5)") && !has("Marsh (L5-9)") && has("Saltwater slime") && !has("Sand crab"));
        CHECK(has("not a live spawn") && has("XP or safety guarantee") && !has("Hunta") && !has("Huntb"));
        CHECK(!memcmp(before,players,sizeof before) && !memcmp(savedtags,tags,sizeof tags) &&
              !memcmp(&before_room,&rooms[0],sizeof before_room));
        CHECK(run(1,"hparty huntplan") && has("2 members | Levels 4-8") && !has("Hunta"));
        CHECK(run(2,"hparty huntplan") && has("Gather 2-8") && !has("Levels"));
        players[0].level=9; players[1].level=10;
        CHECK(run(0,"hparty huntplan") && has("Hunting Trail (L1-10)") && !has("Ruins (L10-15)") && has("Stormfang wolf"));
        players[0].level=10; players[1].level=11;
        CHECK(run(1,"hparty huntplan") && has("Ruins (L10-15)") && !has("Hunting Trail (L1-10)") && has("Old Breakwater") && !has("Saltwatch Point"));
        players[0].level=1; players[1].level=11;
        CHECK(run(0,"hparty huntplan") && has("No documented district band") && has("Wharf rat") && has("Sand hopper") && has("Grain sparrow"));
        CHECK(!has("covering every party") && !has("Tempest Crown"));
        players[0].level=16; players[1].level=60;
        CHECK(run(0,"hparty huntplan") && has("levels 1-15") && !has("Reference encounter") && !has("Wharf rat"));
        players[0].level=2; players[1].level=2;
        CHECK(run(1,"hparty huntplan") && has("Dunes (L1-5)") && has("Piers (L2-6)") && has("Hunting Trail (L1-10)") && !has("Marsh (L5-9)"));
        CHECK(has("Sand crab") && has("Dune beetle") && has("Dock weasel"));
        /* All 136 ordered low/high combinations across and just beyond
         * the published range; verify each band's inclusive edges. */
        for(int low=1;low<=16;low++) for(int high=low;high<=16;high++) {
            players[0].level=low; players[1].level=high;
            CHECK(run(0,"hparty huntplan") && has("PARTY HUNT PLAN"));
            CHECK(has("Hunting Trail (L1-10)") == (low>=1 && high<=10));
            CHECK(has("Dunes (L1-5)") == (low>=1 && high<=5));
            CHECK(has("Piers (L2-6)") == (low>=2 && high<=6));
            CHECK(has("Marsh (L5-9)") == (low>=5 && high<=9));
            CHECK(has("Ruins (L10-15)") == (low>=10 && high<=15));
            CHECK(!has("Hunta") && !has("Huntb"));
        }
        players[0].level=2; players[1].level=2;
        F_SET(&players[1],PINVIS);
        CHECK(run(0,"hparty huntplan") && has("Gather 2-8") && !has("Levels") && !has("Huntb"));
        F_CLR(&players[1],PINVIS); F_SET(&players[1],PDMINV);
        CHECK(run(0,"hparty huntplan") && has("Gather 2-8") && !has("Levels"));
        F_CLR(&players[1],PDMINV); F_SET(&players[1],PBLIND);
        CHECK(run(0,"hparty huntplan") && !has("Levels"));
        F_CLR(&players[1],PBLIND); F_SET(&players[1],PALIAS);
        CHECK(run(0,"hparty huntplan") && !has("Levels"));
        F_CLR(&players[1],PALIAS);
        players[1].hpcur=0; CHECK(run(0,"hparty huntplan") && !has("Levels")); players[1].hpcur=10;
        staff_ok[1]=0; CHECK(run(0,"hparty huntplan") && !has("Levels")); staff_ok[1]=1;
        players[1].class=CARETAKER; CHECK(run(0,"hparty huntplan") && !has("Levels")); players[1].class=FIGHTER;
        players[1].rom_num=1001; CHECK(run(0,"hparty huntplan") && !has("Levels")); players[1].rom_num=1000;
        players[1].parent_rom=&rooms[1]; CHECK(run(0,"hparty huntplan") && !has("Levels")); players[1].parent_rom=&rooms[0];
        players[1].following=NULL; CHECK(run(0,"hparty huntplan") && !has("Levels")); players[1].following=&players[0];
        players[0].first_fol=NULL; CHECK(run(0,"hparty huntplan") && !has("Levels")); players[0].first_fol=&tags[0];
        tags[0].next_tag=&tags[0]; CHECK(run(0,"hparty huntplan") && !has("Levels")); tags[0].next_tag=NULL;
        hd_finder_native_logout(1); CHECK(run(0,"hparty huntplan") && !has("Levels"));
        attach(1,"Huntb",2); players[1].rom_num=1000; players[1].parent_rom=&rooms[0]; players[1].following=&players[0];
        CHECK(run(0,"hparty huntplan") && has("2 members | Levels 2-2"));
        /* Eight distinct same-room members accepted; ninth denies entire plan. */
        for(i=1;i<8;i++) {
            tags[i-1].crt=&players[i]; tags[i-1].next_tag=(i<7?&tags[i]:NULL);
            players[i].following=&players[0];
        }
        CHECK(run(7,"hparty huntplan") && has("8 members | Levels 2-4"));
        tags[6].next_tag=&tags[7]; tags[7].crt=&players[8]; players[8].following=&players[0];
        CHECK(run(0,"hparty huntplan") && has("Gather 2-8") && !has("Levels"));
        players[0].first_fol=NULL;
        for(i=1;i<9;i++) players[i].following=NULL;
        CHECK(!output_fault);
    }
    /* Event Board uses the same verified synthetic authenticated slots,
     * but independent in-memory commitments and a deterministic clock. */
    {
        unsigned int i;
        char name[20], command[100];
        attach(0,"Viewer",4); attach(1,"Arden",8);
        attach(2,"Briar",6); attach(3,"Doran",4);
        hd_ready_test_now=1000;
        CHECK(run(0,"hparty events") && has("No events"));
        CHECK(run(0,"hparty schedule hunt kista 4") && has("5-60 minutes"));
        CHECK(run(0,"hparty schedule hunt kista 61") && has("5-60 minutes"));
        CHECK(run(0,"hparty schedule bogus kista 10") && has("5-60 minutes"));
        CHECK(run(0,"hparty schedule hunt unknown 10") && has("5-60 minutes"));
        CHECK(run(0,"hparty schedule hunt kista 10 extra") && has("5-60 minutes"));
        CHECK(run(0,"hparty schedule hunt kista 10") && has("scheduled") && has("in 10 min") && has("1/8"));
        CHECK(run(0,"hparty schedule bounty kista 5") && has("current event"));
        CHECK(run(1,"hparty events") && has("Viewer") && has("1/8"));
        CHECK(run(1,"hparty rsvp viewer") && has("RSVP reserved") && has("2/8"));
        CHECK(run(1,"hparty rsvp viewer") && has("current event"));
        CHECK(run(1,"hparty schedule hunt any 5") && has("current event"));
        CHECK(run(2,"hparty rsvp Viewer") && has("3/8"));
        CHECK(run(0,"hparty eventstatus") && has("Arden") && has("Briar"));
        CHECK(run(1,"hparty eventstatus") && has("Guest names are host-only") && !has("Briar"));
        CHECK(run(3,"hparty events") && has("3/8") && !has("Arden") && !has("Briar"));
        CHECK(run(3,"hparty eventstatus") && has("no active event"));
        CHECK(run(1,"hparty eventcancel") && has("Only the host"));
        CHECK(run(0,"hparty unrsvp") && has("Hosts use"));
        CHECK(run(1,"hparty unrsvp") && has("removed"));
        CHECK(run(0,"hparty eventstatus") && !has("Arden") && has("Briar"));
        CHECK(run(1,"hparty rsvp Viewer") && has("3/8"));
        hd_finder_native_withdraw_name("Arden");
        CHECK(run(0,"hparty eventstatus") && !has("Arden") && has("Briar") && has("2/8"));
        CHECK(run(1,"hparty eventstatus") && has("no active event"));
        F_SET(&players[2],PINVIS);
        hd_finder_native_observe();
        F_CLR(&players[2],PINVIS);
        CHECK(run(0,"hparty eventstatus") && !has("Briar") && has("1/8"));
        CHECK(run(0,"hparty eventcancel") && has("cancelled"));
        CHECK(run(0,"hparty schedule hunt any 5") && has("Wait 60 seconds"));
        hd_ready_test_now=1060;
        CHECK(run(0,"hparty schedule hunt any 5") && has("scheduled"));
        hd_ready_test_now=1359;
        CHECK(run(1,"hparty rsvp Viewer") && has("in 1 min"));
        hd_ready_test_now=1360;
        CHECK(run(2,"hparty rsvp Viewer") && has("No open event"));
        CHECK(run(1,"hparty eventstatus") && has("starting now"));
        hd_ready_test_now=1959;
        CHECK(run(0,"hparty eventstatus") && has("starting now"));
        hd_ready_test_now=1960;
        CHECK(run(0,"hparty eventstatus") && has("no active event"));
        CHECK(run(1,"hparty eventstatus") && has("no active event"));
        CHECK(run(0,"hparty schedule hunt any 5") && has("scheduled"));
        CHECK(run(1,"hparty rsvp Viewer") && has("RSVP reserved"));
        hd_finder_native_logout(0);
        CHECK(run(1,"hparty eventstatus") && has("no active event"));
        attach(0,"Viewer",4);
        CHECK(run(0,"hparty eventstatus") && has("no active event"));
        CHECK(run(0,"hparty schedule hunt any 5") && has("scheduled"));
        CHECK(run(1,"hparty rsvp Viewer") && has("RSVP reserved"));
        attach(1,"Arden",8);
        CHECK(run(1,"hparty eventstatus") && has("no active event"));
        CHECK(run(0,"hparty eventstatus") && has("1/8") && !has("Arden"));
        CHECK(run(0,"hparty eventcancel") && has("cancelled"));
        /* Fill all seven guest seats, reject the eighth, then free a seat. */
        hd_ready_test_now=2020;
        CHECK(run(0,"hparty schedule quest kista 60") && has("scheduled"));
        for(i=1;i<=8;++i) {
            snprintf(name,sizeof(name),"Event%c%c",'a'+i/26,'a'+i%26);
            attach((int)i,name,5);
            CHECK(run((int)i,"hparty rsvp Viewer") && (i<=7?has("RSVP reserved"):has("fully reserved")));
        }
        CHECK(run(0,"hparty eventstatus") && has("8/8"));
        CHECK(run(2,"hparty unrsvp") && has("removed"));
        CHECK(run(8,"hparty rsvp Viewer") && has("8/8"));
        CHECK(run(0,"hparty eventcancel") && has("cancelled"));
        /* Capacity and chronological pagination, using distinct online hosts. */
        hd_ready_test_now=2080;
        for(i=0;i<17;++i) {
            snprintf(name,sizeof(name),"Host%c%c",'a'+i/26,'a'+i%26);
            attach((int)i,name,6);
            snprintf(command,sizeof(command),"hparty schedule hunt oceancrest %u",60-i);
            CHECK(run((int)i,command) && (i<16?has("scheduled"):has("Board is full")));
        }
        CHECK(run(16,"hparty events") && has("Hostap") && !has("Hostaa") && has("16 active"));
        CHECK(run(16,"hparty events 2") && has("Hostaa") && !has("Hostap"));
        CHECK(run(16,"hparty events 3") && has("5-60 minutes"));
        staff_ok[15]=0;
        CHECK(run(16,"hparty events") && !has("Hostap") && has("15 active"));
        staff_ok[15]=1;
        CHECK(run(16,"hparty schedule explore any 5") && has("scheduled"));
        hd_ready_test_now=2070; /* monotonic rollback invalidates all commitments */
        CHECK(run(16,"hparty events") && has("No events"));
    }
    CHECK(!output_fault);
    printf("Native Finder bridge: %u checks passed\n", checks);
    return 0;
}
