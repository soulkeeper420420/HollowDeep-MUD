/* Shared immutable public guide reference, used by personal and party views. */
#ifndef HD_HUNTGUIDE_CATALOG_H
#define HD_HUNTGUIDE_CATALOG_H
struct hd_guide_area {
    const char *key, *label;
    int entry;
    const char *entry_name, *exit_name, *walk;
    int first, low, high;
};
struct hd_guide_room {
    int number, level, area;
    const char *name, *mob;
};
#include "native_huntguide_data.inc"
#define GUIDE_AREA_COUNT (sizeof GUIDE_AREAS / sizeof GUIDE_AREAS[0])
#define GUIDE_ROOM_COUNT (sizeof GUIDE_ROOMS / sizeof GUIDE_ROOMS[0])
#endif
