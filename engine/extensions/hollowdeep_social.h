#ifndef HOLLOWDEEP_PLAYER_SOCIAL_H
#define HOLLOWDEEP_PLAYER_SOCIAL_H
/* Include after mstruct.h. No fields are added to the serialized creature. */
struct hd_party_rewards {
    int count;
    creature *players[PMAX];
    creature *leaders[PMAX];
    unsigned char doubled[PMAX], rank[PMAX];
    unsigned char gold_bonus;
};
int hclan(creature *player, cmd *command);
int hparty(creature *player, cmd *command);
void hd_party_begin(creature *monster, struct hd_party_rewards *party);
long hd_party_base_xp(creature *monster, etag *enemy);
long hd_party_xp(const struct hd_party_rewards *party, creature *player, long base, long event);
long hd_party_gold(const struct hd_party_rewards *party, long base, long event);
#define HD_CLAN_DEED_PRICE 100000L
#define HD_CLAN_DEED_LIMIT 2147483647UL
#define HD_CLAN_DEED_ID "ffffffffffffffffffffffffffffff85"
#ifdef HD_CLAN_NATIVE_DEEDS
int hd_clan_deed_read(const char *name, unsigned long *serial);
int hd_clan_deed_purchase(creature *player, unsigned long expected, unsigned long next);
#endif
#endif
