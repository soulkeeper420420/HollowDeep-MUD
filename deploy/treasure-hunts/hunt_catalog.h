#ifndef HD_HUNT_CATALOG_H
#define HD_HUNT_CATALOG_H
#include <stddef.h>
#define HD_HUNT_SITE_MAX 48U
#define HD_HUNT_REWARD_MAX 15U
#define HD_HUNT_CATALOG_MAX 16384U
struct hd_hunt_site {
    unsigned room,tier,level;
    char guardian[80],place[80],clue[160];
};
struct hd_hunt_reward {
    unsigned code,tier,kind,template_id;
    char digest[65],variant_name[64];
};
struct hd_hunt_catalog {
    unsigned count, rewards;
    struct hd_hunt_site sites[HD_HUNT_SITE_MAX];
    struct hd_hunt_reward loot[HD_HUNT_REWARD_MAX];
    char fingerprint[29];
};
int hd_hunt_catalog_parse(const char *,size_t,struct hd_hunt_catalog *);
const struct hd_hunt_site *hd_hunt_site(const struct hd_hunt_catalog *,unsigned);
const struct hd_hunt_reward *hd_hunt_reward(const struct hd_hunt_catalog *,unsigned);
#endif
