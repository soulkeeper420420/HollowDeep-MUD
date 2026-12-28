#ifndef HD_MAINTENANCE_POLICY_H
#define HD_MAINTENANCE_POLICY_H
#include <limits.h>
/* Half of the object's base value, scaled by missing durability, rounded up.
 * Quotient/remainder arithmetic avoids overflowing even at LONG_MAX.
 * A damaged zero-value item still costs one gold. Return -1 for bad data. */
static long hd_maintenance_price(long value, int current, int maximum)
{
    unsigned long denominator, missing, q, remainder, total;
    if(value<0||maximum<=0||maximum>SHRT_MAX||current<0||current>maximum)return -1;
    if(current==maximum)return 0;
    denominator=2UL*(unsigned long)maximum;
    missing=(unsigned long)(maximum-current);
    q=(unsigned long)value/denominator;remainder=(unsigned long)value%denominator;
    total=q*missing+(remainder*missing+denominator-1UL)/denominator;
    return total?(long)total:1;
}
static int hd_maintenance_percent(int current,int maximum)
{
    if(maximum<=0||maximum>SHRT_MAX||current<0||current>maximum)return -1;
    return (int)(100L*current/maximum);
}
#endif
