#ifndef HD_PERM_NATIVE_CATALOG_H
#define HD_PERM_NATIVE_CATALOG_H
#include "native_types.h"
/* Detached trial templates, not live item IDs or native markers.
 * Never serialize or issue these until the trusted private factory assigns
 * authoritative metadata and the temporary-artifact lease is reserved. */
enum hd_perm_catalog_kind {
    HD_CATALOG_BLADE,HD_CATALOG_BULWARK,HD_CATALOG_ORACLE,
    HD_CATALOG_CANDY,HD_CATALOG_FIREWORK,HD_CATALOG_COUNT
};
int hd_perm_catalog_object(enum hd_perm_catalog_kind,object *);
#endif
