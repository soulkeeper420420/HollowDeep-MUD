/* Include mstruct.h first. Native creature, object and room ABIs stay intact. */
#ifndef HOLLOWDEEP_HOME_H
#define HOLLOWDEEP_HOME_H

#include "hd_home_store.h"

#define HD_HOME_CONFIRM_SECONDS 120L
#define HD_HOME_COMMAND_BLOCKED 2

int hd_home(creature *player, cmd *command);
int hd_home_is_room(int room_number);
/* Housing templates and the public approach's named connection are managed
 * together by deployment; neither native nor role-based building may edit them. */
int hd_home_build_reserved(int room_number);
int hd_home_exit_reserved(int source_number, const char *exit_name, int destination_number);

/* Entry checks precede the native Breath/location checkpoint. The central
 * resolver is a final guard for login, magic, traps and staff movement.
 * It returns an authorized destination or a durably saved public fallback.
 * NULL means no safe fallback could be loaded or its save was not confirmed;
 * callers must stop insertion and honor the reload fence. */
int hd_home_enter_allowed(const creature *player, int room_number);
room *hd_home_resolve_entry(creature *player, room *destination);
int hd_home_view_allowed(const creature *viewer, const room *location);
/* Only hhome enter and an ACL-checked login issue central insertion permits.
 * Other native transport rejects home destinations before side effects. */
int hd_home_native_route(creature *player, int destination_number);
int hd_home_precommit_allowed(const creature *player, const room *destination);
int hd_home_prepare_login(creature *player, room **destination);
int hd_home_travel_failure(creature *player);

/* Called after command alias resolution, before any native dispatch. Returns
 * 0 to dispatch, HD_HOME_COMMAND_BLOCKED when input was safely consumed, or
 * DISCONNECT when saved state must be reloaded without stale cleanup writes. */
int hd_home_command_guard(creature *player, int command_number,
                          const char *resolved_command);

int hd_home_pending_reload(const creature *player);
int hd_home_blocks_save(const char *name);
void hd_home_forget(int fd);

#endif
