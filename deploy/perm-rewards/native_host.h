#ifndef HD_PERM_NATIVE_HOST_H
#define HD_PERM_NATIVE_HOST_H
#include "native_delivery.h"
/* Private native integration entry points. Engine-thread only. The staging
 * helper must wire every required save, command, ownership and free guard. */
void hd_perm_host_death(creature *);
int hd_perm_host_equip(const creature *,const object *);
int hd_perm_host_use(creature *,object *,int no_target);
void hd_perm_host_logout(creature *);
void hd_perm_host_free(const object *);
int hd_perm_host_fenced(const creature *);
int hd_perm_host_blocks_save(const char *);
void hd_perm_host_forget(int fd);
void hd_perm_host_fence(creature *);
int hd_perm_host_project(const creature *,hd_perm_native_snapshot **);
int hd_perm_host_object_save(const object *);
enum hd_reward_transaction hd_perm_store_award(creature *,object *,void *);
enum hd_reward_transaction hd_perm_store_consume(creature *,object *,void *);
#endif
