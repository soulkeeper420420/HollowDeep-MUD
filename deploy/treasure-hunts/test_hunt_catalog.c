#include "hunt_catalog.inc"
#include <assert.h>
#include <stdio.h>
#include <stdlib.h>
int main(void) {
    char data[8000],copy[8000];size_t used=0;unsigned t,k;
    struct hd_hunt_catalog c,old;
    used+=(size_t)snprintf(data+used,sizeof data-used,"HDHUNTS1\n");
    for(t=0;t<5;++t)used+=(size_t)snprintf(data+used,sizeof data-used,
       "S\t%u\t%u\t%u\tguardian%u\tSite %u\tSeek the marked path.\n",100+t,t,t*3+1,t,t);
    for(t=0;t<5;++t)for(k=1;k<=3;++k)used+=(size_t)snprintf(data+used,sizeof data-used,
       "R\t%u\t%u\t%u\t%064x\t%s\n",t,k,100+t*3+k,t*3+k,k==3?"Tidebound Blade":k==1?"Saltglass Shard":"-");
    assert(!hd_hunt_catalog_parse(data,used,&c)&&c.count==5&&c.rewards==15);
    assert(hd_hunt_site(&c,102)->tier==2&&hd_hunt_reward(&c,15)->kind==3);
    old=c;memcpy(copy,data,used);copy[9]='X';
    assert(hd_hunt_catalog_parse(copy,used,&c)==-1&&!memcmp(&old,&c,sizeof c));
    assert(hd_hunt_catalog_parse(data,used-1,&c)==-1&&!memcmp(&old,&c,sizeof c));
    memcpy(copy,data,used);copy[11]='0';assert(hd_hunt_catalog_parse(copy,used,&c)==-1);
    assert(hd_hunt_catalog_parse(data,used,&c)==0);
    /* Exercise shared parser/transaction symbols in this translation unit. */
    {struct hdgp_manifest m;assert(hdgp_parse_manifest("HDGOLD1\nmap-one\t25\n",strlen("HDGOLD1\nmap-one\t25\n"),&m)&&m.gold==25);
     assert(hdgp_claim(NULL,0,NULL)==HDGP_DENIED);}
    puts("TREASURE_HUNT_CATALOG_TESTS_OK");return 0;
}
