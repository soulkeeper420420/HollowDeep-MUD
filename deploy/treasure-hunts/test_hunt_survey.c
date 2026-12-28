#include "hdtr4_core.inc"
#include "hunt_checkpoint.inc"
#include "hunt_survey.inc"
#include <assert.h>
#include <stdio.h>
static void cas(hdtr4_book *b,const char *old,hd_hunt *h,char next[65]) {
    assert(!hd_hunt_encode(h,next)&&!hd_hunt_cas(b,old,next));
}
int main(void) { (void)hdgp_claim;(void)hdgp_parse_manifest;
    hdtr4_book b={0},prior;hd_hunt h={100,8920,0,0,25,0,HD_HUNT_ACTIVE,"0123456789abcdef0123456789ab",HD_HUNT_LEGACY},decoded;
    char old[65]="",next[65],a[HD_SURVEY_TOKEN_SIZE],c[HD_SURVEY_TOKEN_SIZE],chart[64];
    unsigned i,r,steps,count=0;for(r=0;r<10000;++r)count+=hd_survey_map_roll(1,1,r);
    assert(count==500&&!hd_survey_map_roll(20,1,0)&&hd_survey_map_roll(20,15,0));
    assert(!hd_survey_map_roll(0,1,0)&&!hd_survey_map_roll(1,0,0)&&!hd_survey_map_roll(13,9,0));
    cas(&b,old,&h,next);strcpy(old,next);
    assert(!hd_survey_issue_allowed(&h,100)&&hd_survey_issue_allowed(&h,101));
    h.window=hd_survey_next_serial(&h,101);h.mode=HD_HUNT_SURVEY;cas(&b,old,&h,next);strcpy(old,next);
    assert(!hd_hunt_decode(next,&decoded)&&decoded.mode==HD_HUNT_SURVEY);
    assert(!hd_survey_issue_allowed(&h,100000)&&!hd_survey_next_serial(&h,100000));
    assert(hd_survey_token("Smokehero",&h,a));assert(hd_survey_token("Scout",&h,c)&&strcmp(a,c));
    h.progress=1;assert(hd_survey_token("Smokehero",&h,c)&&!strcmp(a,c));cas(&b,old,&h,next);strcpy(old,next);
    h.status=HD_HUNT_PAID;assert(hd_survey_token("Smokehero",&h,c)&&!strcmp(a,c));cas(&b,old,&h,next);strcpy(old,next);
    h.window=hd_survey_next_serial(&h,101);h.progress=0;h.status=HD_HUNT_ACTIVE;cas(&b,old,&h,next);strcpy(old,next);
    assert(hd_survey_token("Smokehero",&h,c)&&strcmp(a,c));
    prior=b;h.window++;assert(!hd_hunt_encode(&h,next)&&hd_hunt_cas(&b,old,next)<0&&!memcmp(&b,&prior,sizeof b));h.window--;
    h.status=HD_HUNT_ABANDONED;cas(&b,old,&h,next);strcpy(old,next);
    h.window=hd_survey_next_serial(&h,101);h.status=HD_HUNT_ACTIVE;cas(&b,old,&h,next);strcpy(old,next);
    prior=b;h.mode=HD_HUNT_LEGACY;h.window++;assert(!hd_hunt_encode(&h,next)&&hd_hunt_cas(&b,old,next)<0&&!memcmp(&b,&prior,sizeof b));
    for(i=8920;i<=8929;i++){assert(hd_survey_chart(i,chart));assert(strlen(chart)==39&&chart[(i-8920)*4+1]=='X'&&!strchr(strchr(chart,'X')+1,'X'));}
    for(i=8966;i<=8970;i++){assert(hd_survey_chart(i,chart));assert(strlen(chart)==19&&chart[(i-8966)*4+1]=='X'&&!strchr(strchr(chart,'X')+1,'X'));}
    assert(!hd_survey_chart(1,chart));
    assert(hd_survey_bearing_for(8920,8929,&steps)==HD_SURVEY_EAST&&steps==9);
    assert(hd_survey_bearing_for(8970,8966,&steps)==HD_SURVEY_WEST&&steps==4);
    assert(hd_survey_bearing_for(8921,8921,&steps)==HD_SURVEY_HERE&&steps==0);
    assert(hd_survey_bearing_for(8920,8966,&steps)==HD_SURVEY_UNKNOWN&&steps==0);
    assert(hd_survey_bearing_for(1,8920,&steps)==HD_SURVEY_UNKNOWN);assert(b.count==1);
    puts("HOLLOWDEEP_PHYSICAL_SURVEY_POLICY_TESTS_OK");return 0;
}
