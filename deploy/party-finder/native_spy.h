#ifndef HOLLOWDEEP_NATIVE_SPY_H
#define HOLLOWDEEP_NATIVE_SPY_H
/* Include after mstruct.h. Gameplay observation, not a socket tap. */
int hd_spy_command(creature *actor, cmd *command);
int hd_staff_spy_pair(creature *actor, creature *target);
void hd_spy_login(int fd);
void hd_spy_logout(int fd);
void hd_spy_tick(void);
void hd_spy_combat_begin(void);
void hd_spy_begin(int fd, int number, const char *resolved, const cmd *command);
void hd_spy_unresolved(int fd);
void hd_spy_end(void);
void hd_spy_output(int fd, const char *text);
#endif
