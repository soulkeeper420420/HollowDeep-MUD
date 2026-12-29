/* Exact staged native faction display in a disposable fixture, no live writes. */
#include <assert.h>
#include <stdarg.h>
#include "hollowdeep_bounty.c"

static char output[8192];
static size_t used;
void print(int fd,const char *format,...)
{
    int n;
    va_list args;
    assert(fd==3);
    va_start(args,format);n=vsnprintf(output+used,sizeof output-used,format,args);va_end(args);
    assert(n>=0 && (size_t)n<sizeof output-used);
    used+=(size_t)n;
}
static void reset(void){used=0;output[0]=0;}
static void see(const char *text){assert(strstr(output,text));}
int main(void)
{
    creature player={0};room desk={0};struct hd_bounty_record state={0},before;
    const uint32_t points[]={0,1,9,10,19,20,49,50,99,100,UINT32_MAX};
    const unsigned ranks[]={0,1,1,2,2,3,3,4,4,5,5};
    const uint32_t next[]={1,10,10,20,20,50,50,100,100,0,0};
    unsigned i;
    player.fd=3;player.parent_rom=&desk;desk.rom_num=1000;
    for(i=0;i<sizeof points/sizeof points[0];++i) {
        assert(hd_faction_rank(points[i])==ranks[i]);
        assert(hd_faction_next(points[i])==next[i]);
    }
    before=state;show_factions(&player,&state,-1);
    see("Brownhaven Ward | Visitor | 0 standing");
    see("Oceancrest Tidewatch | Visitor | 0 standing");
    see("Kista Trailwardens | Visitor | 0 standing");
    see("Next: Recognized at 1");see("Brownhaven Lantern Cloak - 10 more standing");
    assert(!memcmp(&before,&state,sizeof state));
    reset();state.reputation=35;state.local.earned[0]=10;state.local.earned[1]=5;
    state.local.earned[2]=20;state.redeemed=33;before=state;
    show_factions(&player,&state,-1);
    see("Brownhaven Ward | Trusted | 10 standing");
    see("Brownhaven Lantern Cloak - redeemed");
    see("Kista Ridge Ring - redeemed");
    see("Kista Trailguard Cloak - eligible: bounty redeem trailguard");
    see("Oceancrest Tidewatch | Recognized | 5 standing");
    assert(!memcmp(&before,&state,sizeof state));
    reset();show_factions(&player,&state,1);
    see("Oceancrest Memorial Fountain, Oceancrest [You are here]");
    see("goblin-patrol");see("goblin-guards");see("bounty oceancrest");
    assert(!strstr(output,"Brownhaven Ward"));
    reset();state.redeemed=35;show_factions(&player,&state,-1);
    see("Regional standing is unavailable");assert(!strstr(output,"eligible"));
    reset();state.redeemed=33;state.local.earned[1]=UINT32_MAX;show_factions(&player,&state,-1);
    see("Regional standing is unavailable");
    puts("NATIVE_REGION_FACTION_DISPLAY_OK");return 0;
}
