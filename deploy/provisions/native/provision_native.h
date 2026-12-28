#ifndef HD_PROVISION_NATIVE_H
#define HD_PROVISION_NATIVE_H
void hd_provision_session_start(creature *);
void hd_provision_session_stop(creature *);
int hd_provision_tick(creature *);
unsigned hd_provision_regen_amount(creature *,unsigned);
int hd_provision_status(creature *,cmd *);
/* Read-only personal status; reports only verified persistent reserves. */
void hd_provision_show(creature *);
int hd_provision_eat(creature *,cmd *);
/* Return 1 only when a provision-specific drink request was handled. */
int hd_provision_drink(creature *,cmd *);
/* Native shop dispatch: return 1 only for marked provision stock. */
int hd_provision_buy(creature *,const object *);
int hd_craft_info(creature *,cmd *);
int hd_craft_fish(creature *,cmd *);
int hd_craft_forage(creature *,cmd *);
int hd_craft_cook(creature *,cmd *);
#endif
