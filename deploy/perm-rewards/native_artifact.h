#ifndef HD_PERM_NATIVE_ARTIFACT_H
#define HD_PERM_NATIVE_ARTIFACT_H
#include "native_save.h"
#include "policy.h"
/* Private adapter supplies authenticated metadata, not an item name or
 * mutable player flag. Ordinary=-1, unknown=-2, temporary types 0..2.
 * It must recognize copies of a temporary template as temporary too. */
#define HD_ART_ORDINARY (-1)
#define HD_ART_UNKNOWN (-2)
typedef int (*hd_art_kind)(const object *,void *);
typedef int (*hd_art_placement)(const object *,enum hd_perm_state,const creature *,void *);
/* All calls under one native engine lock; no reentrant callbacks.
 * The physical move callback moves the exact object, never clones it.
 * Return REMOVED for confirmed move, NOT_REMOVED for unchanged placement,
 * UNCERTAIN for any ambiguous physical result. */
typedef enum hd_perm_removal (*hd_art_move)(object *,enum hd_perm_state,creature *,void *);
typedef enum hd_perm_removal (*hd_art_remove)(object *,creature *,void *);

typedef struct {
    hd_perm_registry leases;
    object *instances[HD_PERM_ARTIFACT_COUNT];
    hd_art_kind kind;
    hd_art_placement placement;
    void *context;
} hd_art_runtime;
/* Zero-initialize once at boot; verified absence of restored copies. */
int hd_art_init(hd_art_runtime *,uint64_t epoch,int verified_empty,hd_art_kind,hd_art_placement,void *);
int hd_art_begin(hd_art_runtime *,unsigned kind,hd_perm_id *);
int hd_art_bind_corpse(hd_art_runtime *,hd_perm_id,object *);
int hd_art_abort_uncreated(hd_art_runtime *,hd_perm_id,enum hd_perm_removal);
int hd_art_move_ground(hd_art_runtime *,hd_perm_id,object *,hd_art_move);
int hd_art_pickup(hd_art_runtime *,hd_perm_id,object *,creature *,uint64_t owner,uint64_t generation,hd_art_move);
int hd_art_gate(hd_art_runtime *,const object *,const creature *,uint64_t owner,uint64_t generation,enum hd_perm_action);
enum hd_perm_native_kind hd_art_save_classify(const object *,void *);
int hd_art_expire(hd_art_runtime *,hd_perm_id,object *,creature *,uint64_t owner,uint64_t generation,hd_art_remove);
#endif
