#define _GNU_SOURCE
#include "hunt_fence.inc"
#include <assert.h>
#include <stdio.h>
#include <stdlib.h>
int main(void) {
    char tmp[]="/tmp/hd-hunt-fence.XXXXXX";char *d=mkdtemp(tmp);
    struct hd_hunt_fence a,b;char path[256];
    assert(d&&hh_pending(d)==0);
    assert(!hh_begin(d,"HDHUNT\nfixture intent\n",&a)&&hh_pending(d)==1);
    assert(hh_begin(d,"other",&b)==-1);
    assert(!hh_finish(&a,0)&&hh_pending(d)==1);
    assert(hh_begin(d,"retry",&b)==-1);
    snprintf(path,sizeof path,"%s/%s",d,HD_HUNT_PENDING);
    /* Test operator cleanup of synthetic isolated marker. */
    assert(!unlink(path));assert(!hh_begin(d,"verified",&a));
    assert(!hh_finish(&a,1)&&hh_pending(d)==0);
    assert(!symlink("missing",path)&&hh_pending(d)==1&&hh_begin(d,"retry",&b)==-1);
    assert(!unlink(path)&&!rmdir(d));puts("TREASURE_DURABLE_FENCE_TESTS_OK");return 0;
}
