#include "../treasure-transactions/hdtr4_core.inc"
#include "provision_ledger.inc"
#include "profession_ledger.inc"
#include "profession_capacity.inc"
#include <assert.h>
#include <stdio.h>
#include <string.h>

static void fill(hdtr4_book *book,size_t count)
{
    unsigned n=1;char id[33],digest[65];
    while(book->count<count){
        snprintf(id,sizeof id,"%032x",n);
        snprintf(digest,sizeof digest,"%064x",n++);
        assert(!hdtr4_add(book,id,digest));
    }
}
static void provision(hdtr4_book *book,unsigned scale,uint64_t revision)
{
    hd_provision_state p;char wire[65];
    hd_provision_init(&p);p.scale=scale;p.revision=revision;
    assert(hd_provision_encode(&p,wire)&&!hdtr4_add(book,HD_PROVISION_RECEIPT,wire));
}
static void profession(hdtr4_book *book,uint64_t revision)
{
    hd_profession_state p={0};char wire[65];
    p.provision_revision=revision;p.count[0]=1;p.last_action=HD_PROFESSION_FISH;
    assert(hd_profession_encode(&p,wire)&&!hdtr4_add(book,HD_PROFESSION_RECEIPT,wire));
}
static hd_profession_capacity classify(const hdtr4_book *book)
{
    hd_profession_capacity audit;hdtr4_book before;
    if(book)before=*book;
    hd_profession_capacity_init(&audit,1);hd_profession_capacity_observe(&audit,book);
    if(book)assert(!memcmp(book,&before,sizeof before));
    return audit;
}
int main(void)
{
    hdtr4_book book={0},invalid;hd_profession_capacity audit,sum;
    char report[HD_PROFESSION_CAPACITY_REPORT_MAX],tiny[4]="old";
    char prior[65],next[65],skills[65],new_skills[65];hd_provision_state reserve;
    unsigned char encoded[HDTR4_OVERHEAD];size_t n,len;const unsigned char *legacy;
    audit=classify(&book);assert(audit.no_provision==1&&audit.unenrolled==1&&hd_profession_capacity_pass(&audit));
    fill(&book,254);audit=classify(&book);assert(audit.exact_fit==1&&hd_profession_capacity_pass(&audit));
    fill(&book,255);audit=classify(&book);assert(audit.one_free==1&&audit.blocked_slots==1&&!hd_profession_capacity_pass(&audit));
    fill(&book,256);audit=classify(&book);assert(audit.full_unenrolled==1&&audit.blocked_slots==1);
    memset(&book,0,sizeof book);provision(&book,HD_PROVISION_SCALE_CURRENT,10);fill(&book,255);
    audit=classify(&book);assert(audit.exact_fit==1&&audit.one_free==1&&hd_profession_capacity_pass(&audit));
    invalid=book;fill(&invalid,256);audit=classify(&invalid);assert(audit.full_unenrolled==1&&audit.blocked_slots==1);
    /* Prove the last-slot prediction against the actual two-receipt CAS,
       then confirm an enrolled full book can advance in place. */
    assert(hd_provision_ledger_get(&book,prior)==1&&hd_provision_decode(prior,&reserve));
    assert(hd_provision_pack(&reserve)&&hd_provision_encode(&reserve,next));
    assert(hd_profession_next(prior,next,"",HD_PROFESSION_COOK,skills));
    assert(!hd_profession_cas(&book,prior,next,"",skills,HD_PROFESSION_COOK)&&book.count==256);
    audit=classify(&book);assert(audit.full_enrolled==1&&audit.enrolled==1&&hd_profession_capacity_pass(&audit));
    memcpy(prior,next,65);
    assert(hd_provision_pack(&reserve)&&hd_provision_encode(&reserve,next));
    assert(hd_profession_next(prior,next,skills,HD_PROFESSION_COOK,new_skills));
    assert(!hd_profession_cas(&book,prior,next,skills,new_skills,HD_PROFESSION_COOK)&&book.count==256);
    assert(!hdtr4_encode(NULL,0,&book,encoded,sizeof encoded,&n));
    assert(!hdtr4_decode(encoded,n,&legacy,&len,&invalid));
    audit=classify(&invalid);assert(audit.full_enrolled==1&&hd_profession_capacity_pass(&audit));
    encoded[n-1]^=1;assert(hdtr4_decode(encoded,n,&legacy,&len,&invalid)<0);
    audit=classify(NULL);assert(audit.invalid==1&&!hd_profession_capacity_pass(&audit));
    invalid=book;memset(invalid.entries[0].digest,'0',64);audit=classify(&invalid);assert(audit.invalid==1);
    invalid=book;invalid.entries[1]=invalid.entries[0];audit=classify(&invalid);assert(audit.invalid==1);
    memset(&book,0,sizeof book);profession(&book,10);audit=classify(&book);assert(audit.invalid==1);
    provision(&book,HD_PROVISION_SCALE_CURRENT,9);audit=classify(&book);assert(audit.invalid==1);
    memset(&book,0,sizeof book);provision(&book,HD_PROVISION_SCALE_LEGACY,10);
    audit=classify(&book);assert(audit.legacy_provision==1&&hd_profession_capacity_pass(&audit));
    profession(&book,10);audit=classify(&book);assert(audit.invalid==1);
    memset(&book,0,sizeof book);provision(&book,HD_PROVISION_SCALE_CURRENT,UINT64_MAX);
    audit=classify(&book);assert(audit.blocked_revision==1&&!hd_profession_capacity_pass(&audit));
    memset(&book,0,sizeof book);provision(&book,HD_PROVISION_SCALE_LEGACY,UINT64_MAX-1);
    audit=classify(&book);assert(audit.blocked_revision==1&&!hd_profession_capacity_pass(&audit));
    memset(&book,0,sizeof book);hd_profession_capacity_init(&sum,2);
    hd_profession_capacity_observe(&sum,&book);assert(!hd_profession_capacity_pass(&sum));
    hd_profession_capacity_observe(&sum,&book);assert(hd_profession_capacity_pass(&sum));
    assert(hd_profession_capacity_report(&sum,report,sizeof report));
    assert(strstr(report,"\"capacity_pass\":true")&&strstr(report,"\"observed\":2"));
    assert(!strstr(report,HD_PROFESSION_RECEIPT)&&!strstr(report,HD_PROVISION_RECEIPT));
    assert(!hd_profession_capacity_report(&sum,tiny,sizeof tiny)&&!strcmp(tiny,"old"));
    hd_profession_capacity_observe(&sum,&book);assert(sum.overrun&&!hd_profession_capacity_pass(&sum));
    hd_profession_capacity_init(&sum,0);assert(!hd_profession_capacity_pass(&sum));
    hd_profession_capacity_init(&sum,UINT64_MAX);assert(hd_profession_capacity_report(&sum,report,sizeof report));
    assert(strstr(report,"18446744073709551615")&&!hd_profession_capacity_pass(&sum));
    puts("HOLLOWDEEP_PROFESSION_CAPACITY_TESTS_OK");return 0;
}
