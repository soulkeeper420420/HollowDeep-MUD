/* Read-only classification via the actual provision identity/amount checker.
 * Do not accept a name or marker alone, or create/consume/grant anything.
 * Return 1 food, 2 drink, 3 recognized craft material, or 0 other. */
int hd_pack_provision_info(creature *p,object *o,unsigned *seconds)
{
    const hd_provision_item *d;
    if(!seconds)return 0;
    *seconds=0;
    if(!p||!o)return 0;
    if(hpv_amount(o,p,HD_PROVISION_FOOD,seconds))return 1;
    if(hpv_amount(o,p,HD_PROVISION_WATER,seconds))return 2;
    d=hpv_item(o,0);
    return d&&d->kind==HD_PROVISION_MATERIAL?3:0;
}
