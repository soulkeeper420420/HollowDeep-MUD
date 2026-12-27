#include "hdtr4_core.inc"
#include <assert.h>
#include <stdio.h>
#include <stdlib.h>
static char claim[33],digest[65];
static void ids(unsigned n) {snprintf(claim,sizeof claim,"%032x",n);snprintf(digest,sizeof digest,"%064x",n+1U);}
static void reject(const unsigned char *wire,size_t n) {
    hdtr4_book b,before;
    const unsigned char *legacy=(const unsigned char*)"sentinel";size_t len=42;
    memset(&b,0x55,sizeof b);before=b;
    assert(hdtr4_decode(wire,n,&legacy,&len,&b)==-1);
    assert(!memcmp(&before,&b,sizeof b)&&len==42&&!strcmp((const char*)legacy,"sentinel"));
}
int main(void){
    hdtr4_book book={0},got,full;
    unsigned char legacy[]={'H','D','T','R','3',0,0,0,0,0,0,0,1,2,3,4};
    size_t cap=sizeof legacy+HDTR4_OVERHEAD,n=0,len=0,i;
    unsigned char *wire=malloc(cap+1),*copy=malloc(cap+1);
    const unsigned char *embedded=NULL;assert(wire&&copy);
    for(i=0;i<HDTR4_TREASURE_MAX;++i){ids((unsigned)i);assert(!hdtr4_add(&book,claim,digest));}
    assert(book.count==256);full=book;
    ids(257);assert(hdtr4_add(&book,claim,digest)==-1&&!memcmp(&book,&full,sizeof book));
    ids(200);assert(hdtr4_lookup(&book,claim,digest)==1);assert(!hdtr4_add(&book,claim,digest));
    digest[0]='f';assert(hdtr4_lookup(&book,claim,digest)==-1&&hdtr4_add(&book,claim,digest)==-1);
    assert(!memcmp(&book,&full,sizeof book));ids(200);
    memset(wire,0xc2,cap+1);memcpy(copy,wire,cap+1);n=99;
    assert(hdtr4_encode(legacy,sizeof legacy,&book,wire,cap-1,&n)==-1&&n==99&&!memcmp(wire,copy,cap+1));
    assert(!hdtr4_encode(legacy,sizeof legacy,&book,wire,cap,&n)&&n==cap);
    assert(!hdtr4_decode(wire,n,&embedded,&len,&got));assert(len==sizeof legacy&&!memcmp(embedded,legacy,len));
    assert(!memcmp(&got,&book,sizeof book));assert(hdtr4_lookup(&got,claim,digest)==1);
    memcpy(copy,wire,n);copy[n-1]^=1;reject(copy,n);
    reject(wire,n-1);wire[n]=0;reject(wire,n+1);
    memcpy(copy,wire,n);copy[9]=0;copy[10]=0;reject(copy,n);
    memcpy(copy,wire,n);copy[5]=0xff;reject(copy,n);
    /* Even recomputing a checksum cannot make a duplicate entry valid. */
    memcpy(copy,wire,n);memcpy(copy+HDTR4_HEADER_BYTES+sizeof legacy+HDTR4_ENTRY_BYTES,copy+HDTR4_HEADER_BYTES+sizeof legacy,HDTR4_ENTRY_BYTES);
    hdtr4_put32(copy+n-HDTR4_CRC_BYTES,hdtr4_crc(copy,n-HDTR4_CRC_BYTES));reject(copy,n);
    memcpy(copy,wire,n);copy[HDTR4_HEADER_BYTES+sizeof legacy]='G';
    hdtr4_put32(copy+n-HDTR4_CRC_BYTES,hdtr4_crc(copy,n-HDTR4_CRC_BYTES));reject(copy,n);
    memset(&book,0,sizeof book);ids(42);assert(!hdtr4_add(&book,claim,digest));
    assert(!hdtr4_encode(NULL,0,&book,wire,cap,&n));assert(!hdtr4_decode(wire,n,&embedded,&len,&got)&&!len);
    assert(hdtr4_lookup(&got,claim,digest)==1);
    free(wire);free(copy);puts("HDTR4_CAPACITY_AND_CORRUPTION_TESTS_OK");return 0;
}
