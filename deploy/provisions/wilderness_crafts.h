#ifndef HD_WILDERNESS_CRAFTS_H
#define HD_WILDERNESS_CRAFTS_H
#include "provision_items.h"
enum hd_craft_site { HD_FISH_SITE=1, HD_BERRY_SITE=2, HD_HERB_SITE=4, HD_MUSHROOM_SITE=8, HD_COOK_SITE=16 };
typedef struct hd_craft_location { int room; unsigned kinds; const char *name; } hd_craft_location;
static const hd_craft_location hd_craft_locations[]={
    {8920,HD_FISH_SITE,"Oceancrest Wharfside Walk"},
    {8921,HD_FISH_SITE,"Oceancrest Sandy Cove"},
    {8925,HD_FISH_SITE,"Oceancrest Reef Approach"},
    {8924,HD_BERRY_SITE|HD_HERB_SITE,"Oceancrest Clifftop Path"},
    {8928,HD_HERB_SITE,"Oceancrest Stormfang Ridge"},
    {8927,HD_MUSHROOM_SITE,"Oceancrest Wreckage Strand"},
    {890,HD_BERRY_SITE,"Orchard Path"},
    {1287,HD_HERB_SITE|HD_MUSHROOM_SITE,"Forest Path"},
    {1005,HD_COOK_SITE,"Oceancrest Main Street"},
    {2258,HD_COOK_SITE,"The Dragon's Claw Tavern and Grill"},
};
static inline unsigned hd_craft_site(int room) {
    size_t i;for(i=0;i<sizeof hd_craft_locations/sizeof hd_craft_locations[0];++i)
        if(hd_craft_locations[i].room==room)return hd_craft_locations[i].kinds;
    return 0;
}
typedef struct hd_craft_recipe { const char *key,*one,*two,*result; } hd_craft_recipe;
static const hd_craft_recipe hd_craft_recipes[]={
    {"roastfish","rawfish","herbs","roastfish"},
    {"wildstew","mushrooms","herbs","wildstew"},
    {"wildbrew","berries","water","wildbrew"},
    {"compote","berries","berries","compote"},
};
static inline const hd_craft_recipe *hd_craft_recipe_for(const char *key) {
    size_t i;if(!key)return NULL;
    for(i=0;i<sizeof hd_craft_recipes/sizeof hd_craft_recipes[0];++i)
        if(!strcmp(hd_craft_recipes[i].key,key))return &hd_craft_recipes[i];
    return NULL;
}
static inline unsigned hd_forage_kind(const char *key) {
    if(!key)return 0;
    if(!strcmp(key,"berries"))return HD_BERRY_SITE;
    if(!strcmp(key,"herbs"))return HD_HERB_SITE;
    if(!strcmp(key,"mushrooms"))return HD_MUSHROOM_SITE;
    return 0;
}
#endif
