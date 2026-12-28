#ifndef HD_MAP_NATIVE_H
#define HD_MAP_NATIVE_H
/* Include only after the approved native mstruct.h. */
int hd_map_native_prepare(int fd,int new_character);
void hd_map_native_end(int fd);
void hd_map_native_move(creature *p,int from,int to,const char *exit_name);
void hd_map_native_observe(creature *p,room *r,int visible);
int hd_map_native_command(creature *p,cmd *command);
#ifdef HD_CHARACTER_PROFILE
void hd_map_native_profile(creature *p);
#endif
#ifdef HD_WEB_ACCOUNT_PAIRING
int hd_map_native_web_link(creature *p,cmd *command);
#endif
#endif
