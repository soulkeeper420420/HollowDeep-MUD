#ifndef HOLLOWDEEP_GAME_H
#define HOLLOWDEEP_GAME_H

#define HD_IDENTIFY_COMMAND 245
#define HD_LOG_COMMAND 246

enum hd_game_event { HD_GAME_JOIN, HD_GAME_LEAVE, HD_GAME_DEATH };

int hd_identify(creature *player, cmd *command);
int hd_game_log(creature *player, cmd *command);
void hd_game_log_event(creature *player, enum hd_game_event event);

#endif
