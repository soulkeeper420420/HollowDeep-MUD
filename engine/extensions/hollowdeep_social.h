#ifndef HOLLOWDEEP_PLAYER_SOCIAL_H
#define HOLLOWDEEP_PLAYER_SOCIAL_H
/* Include after mstruct.h. No fields are added to the serialized creature. */
struct hd_party_rewards {
    int count;
    creature *players[PMAX];
    creature *leaders[PMAX];
    unsigned char doubled[PMAX], rank[PMAX];
    unsigned char gold_bonus;
    /* A separate payout plan: passive recipients never become contributors. */
    int shared_count;
    creature *shared_players[PMAX];
    long shared_base[PMAX], contribution_base[PMAX];
#ifdef HD_CLAN_EXPEDITIONS
    unsigned char wardens[PMAX];
#endif
};
int hclan(creature *player, cmd *command);
int hparty(creature *player, cmd *command);
int hd_group(creature *player, cmd *command);
int hd_party_grouped(creature *player);
void hd_party_status(creature *player);
void hd_party_award_notice(creature *monster, creature *recipient, long awarded);
void hd_party_begin(creature *monster, struct hd_party_rewards *party);
long hd_party_base_xp(creature *monster, etag *enemy);
int hd_party_shared(const struct hd_party_rewards *party, creature *player);
void hd_party_award_shared(const struct hd_party_rewards *party, creature *monster);
long hd_party_xp(const struct hd_party_rewards *party, creature *player, long base, long event);
long hd_party_gold(const struct hd_party_rewards *party, long base, long event);
#define HD_CLAN_DEED_PRICE 100000L
#define HD_CLAN_DEED_LIMIT 2147483647UL
#define HD_CLAN_DEED_ID "ffffffffffffffffffffffffffffff85"
#define HD_CLAN_HALL_APPROACH 757
#define HD_CLAN_HALL_REGISTRY 8600
#define HD_CLAN_HALL_PLOTS 24
#define HD_CLAN_HALL_WINGS 3
#define HD_CLAN_HALL_FIRST (HD_CLAN_HALL_REGISTRY + 1)
#define HD_CLAN_HALL_END (HD_CLAN_HALL_FIRST + HD_CLAN_HALL_PLOTS * HD_CLAN_HALL_WINGS)
#ifdef HD_CLAN_HALLS
int hd_clan_hall_room(int number);
int hd_clan_hall_member(const creature *player, int number);
int hd_clan_hall_plot_ready(unsigned plot);
int hd_clan_hall_move(creature *player, int destination);
int hd_clan_hall_recheck(creature *player);
#endif
#ifdef HD_CLAN_EXPEDITIONS
#define HD_CLAN_VAULT_ID "ffffffffffffffffffffffffffffff86"
#define HD_CLAN_VAULT_LIMIT 2147483647UL
int hd_clan_vault_receipt(const char *name, unsigned long *serial);
int hd_clan_vault_gold(creature *player, unsigned long expected, long change);
int hd_clan_vault_reload(creature *player);
#define HD_CLAN_SANCTUARY_ID "ffffffffffffffffffffffffffffff87"
int hd_clan_workshop(const creature *player);
long hd_clan_repair_price(long standard_price);
int hd_clan_sanctuary_restore(creature *player, unsigned long now, unsigned long *wait);
int hd_clan_sanctuary_reload(creature *player);
#endif
#ifdef HD_CLAN_NATIVE_DEEDS
int hd_clan_deed_read(const char *name, unsigned long *serial);
int hd_clan_deed_purchase(creature *player, unsigned long expected, unsigned long next);
#endif
#endif
