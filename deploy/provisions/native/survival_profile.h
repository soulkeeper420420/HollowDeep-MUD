#ifndef HD_SURVIVAL_PROFILE_H
#define HD_SURVIVAL_PROFILE_H
struct creature;
enum hd_survival_snapshot_status {
    HD_SURVIVAL_RECORDED=1, HD_SURVIVAL_NOT_RECORDED=2,
    HD_SURVIVAL_UNAVAILABLE=3, HD_SURVIVAL_EXEMPT=4
};
struct hd_survival_profile {
    unsigned status, food, water, food_empty, water_empty, gather_wait;
};
#ifdef HD_CHARACTER_SURVIVAL
int hd_survival_profile_read(struct creature *,struct hd_survival_profile *);
#endif
#endif
