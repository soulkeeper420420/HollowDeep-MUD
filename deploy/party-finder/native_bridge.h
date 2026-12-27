#ifndef HD_PARTY_FINDER_NATIVE_H
#define HD_PARTY_FINDER_NATIVE_H
/* Include after mstruct.h. Only the native game thread may invoke these. */
void hd_finder_native_login(int fd);
void hd_finder_native_logout(int fd);
void hd_finder_native_withdraw(creature *player);
void hd_finder_native_withdraw_name(const char *name);
/* Cheap public body-state reconciliation after native commands and ticks. */
void hd_finder_native_observe(void);
int hd_finder_native_command(creature *player, cmd *command);
/* Implemented within the verified staff source so the native reader can
 * validate role and mute state silently, without a chat message or write. */
int hd_staff_party_finder_eligible(creature *player);
#endif
