/* Link only the actual native function and static contract catalogue. The
 * synthetic ledger reader and body setup isolate the export from real saves. */
#include <assert.h>
#include <string.h>
#include "mstruct.h"
#include "account_bounty_projection.h"

struct { creature *ply; iobuf *io; extra *extr; } Ply[PMAX];
static struct hd_bounty_record record;
static int available=1,valid=1,reads;
int hd_bounty_read(const char *name,struct hd_bounty_record *out)
{
    ++reads;assert(!strcmp(name,"Explorer"));
    if(!available)return 0;
    *out=record;return 1;
}
int hd_bounty_record_valid(const struct hd_bounty_record *p)
{
    return valid&&p->active_id<=HD_BOUNTY_CONTRACTS;
}
int main(void)
{
    creature p={0},other={0};
    struct hd_bounty_profile view,unchanged;
    p.type=PLAYER;p.fd=3;strcpy(p.name,"Explorer");Ply[3].ply=&p;
    assert(hd_bounty_profile_read(&p,&view));
    assert(!view.completed&&!view.active_id&&!strcmp(view.rank,"Applicant"));
    record.local.earned[0]=10;record.local.earned[2]=20;record.redeemed=33;
    record.completed=5;record.reputation=30;record.active_id=1;record.progress=6;
    assert(hd_bounty_profile_read(&p,&view));
    assert(view.completed==5&&view.reputation==30&&view.required==6&&view.progress==6);
    assert(view.standing[0]==10&&view.standing[1]==0&&view.standing[2]==20&&view.redeemed==33);
    assert(!strcmp(view.rank,"Hunter")&&!strcmp(view.title,"Rats in the Ruins"));
    record.active_id=8;record.progress=1;
    assert(hd_bounty_profile_read(&p,&view)&&view.required==1);
    assert(!strcmp(view.title,"The Widow Maker's Captain"));
    unchanged=view;
    record.local.earned[1]=1;assert(!hd_bounty_profile_read(&p,&view));assert(!memcmp(&view,&unchanged,sizeof view));record.local.earned[1]=0;
    record.redeemed=35;assert(!hd_bounty_profile_read(&p,&view));assert(!memcmp(&view,&unchanged,sizeof view));record.redeemed=33;
    record.progress=2;assert(!hd_bounty_profile_read(&p,&view));
    assert(!memcmp(&view,&unchanged,sizeof view));
    record.progress=1;available=0;assert(!hd_bounty_profile_read(&p,&view));
    available=1;valid=0;assert(!hd_bounty_profile_read(&p,&view));valid=1;
    {int before=reads;F_SET(&p,PALIAS);assert(!hd_bounty_profile_read(&p,&view));F_CLR(&p,PALIAS);
    Ply[3].ply=&other;assert(!hd_bounty_profile_read(&p,&view));assert(reads==before);}
    return 0;
}
