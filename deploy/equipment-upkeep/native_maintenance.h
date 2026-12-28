#ifndef HD_NATIVE_MAINTENANCE_H
#define HD_NATIVE_MAINTENANCE_H
/* Callers have included the native object/creature definitions. */
int hd_maintenance_command(creature *,cmd *,int *);
int hd_condition_command(creature *,cmd *);
#endif
