#include "provision_clock.h"
#include <assert.h>
#include <stdio.h>
int main(void) {
    hd_provision_clock c={0};hd_provision_state s;
    assert(hd_provision_clock_prepare(&c,100)==-1);
    hd_provision_init(&s);hd_provision_clock_start(&c,100);
    assert(!hd_provision_clock_prepare(&c,159));
    assert(hd_provision_clock_prepare(&c,161)==60);
    assert(hd_provision_clock_prepare(&c,162)==-1);
    assert(hd_provision_clock_resolve(&c,0)); /* failed durable write: retry */
    assert(hd_provision_clock_prepare(&c,163)==60);
    assert(hd_provision_advance(&s,60)&&hd_provision_clock_resolve(&c,1));
    assert(s.food==7140&&s.water==5340);
    assert(!hd_provision_clock_prepare(&c,219));
    assert(hd_provision_clock_prepare(&c,220)==60);
    assert(hd_provision_clock_resolve(&c,-1));
    assert(hd_provision_clock_prepare(&c,221)==-1); /* uncertain = paused */
    hd_provision_clock_stop(&c); /* logout clears the online clock */
    hd_provision_clock_start(&c,1000000); /* no offline time charged */
    assert(!hd_provision_clock_prepare(&c,1000059));
    assert(hd_provision_clock_prepare(&c,1000060)==60);
    assert(hd_provision_advance(&s,60)&&hd_provision_clock_resolve(&c,1));
    assert(s.food==7080&&s.water==5280);
    assert(hd_provision_clock_prepare(&c,1000059)==-1); /* backward clock */
    hd_provision_clock_start(&c,1000);assert(hd_provision_clock_prepare(&c,1301)==-1);
    assert(hd_provision_clock_prepare(&c,1302)==-1);
    hd_provision_clock_start(&c,1000);assert(hd_provision_clock_prepare(&c,1299)==240);
    assert(hd_provision_clock_resolve(&c,1)&&hd_provision_clock_prepare(&c,1300)==60);
    assert(hd_provision_clock_resolve(&c,1));
    hd_provision_clock_start(&c,UINT64_MAX-60U);assert(hd_provision_clock_prepare(&c,UINT64_MAX)==60);
    assert(hd_provision_clock_resolve(&c,1));assert(!hd_provision_clock_prepare(&c,UINT64_MAX));
    puts("HOLLOWDEEP_PROVISION_ONLINE_CLOCK_TESTS_OK");return 0;
}
