#ifndef HD_PROFESSION_PROFILE_H
#define HD_PROFESSION_PROFILE_H
#include <stdint.h>
struct creature;
enum hd_profession_snapshot_status {
    HD_PROFESSION_RECORDED=1, HD_PROFESSION_UNTRAINED=2, HD_PROFESSION_UNAVAILABLE=3
};
struct hd_profession_profile {
    unsigned status;
    uint32_t count[3];
};
int hd_profession_profile_read(struct creature *,struct hd_profession_profile *);
#endif
