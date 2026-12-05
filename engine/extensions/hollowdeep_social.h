#ifndef HOLLOWDEEP_PLAYER_SOCIAL_H
#define HOLLOWDEEP_PLAYER_SOCIAL_H
/* Include after mstruct.h. No fields are added to the serialized creature. */
struct hd_party_rewards {
    int count;
    creature *players[PMAX];
    creature *leaders[PMAX];
    unsigned char percent[PMAX];
};
int hclan(creature *player, cmd *command);
int hparty(creature *player, cmd *command);
void hd_party_begin(creature *monster, struct hd_party_rewards *party);
long hd_party_base_xp(creature *monster, etag *enemy);
long hd_party_xp(const struct hd_party_rewards *party, creature *player, long base, long event);
#endif
