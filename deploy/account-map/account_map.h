#ifndef HD_ACCOUNT_MAP_H
#define HD_ACCOUNT_MAP_H
#include <stdint.h>
#include <stddef.h>
#define HD_MAP_ROOMS 4096u
#define HD_MAP_LINKS 16000u
#define HD_MAP_TITLE 80u
#define HD_MAP_EXIT 20u
typedef struct { uint32_t id; char title[HD_MAP_TITLE]; } hd_map_room;
typedef struct { uint32_t from,to; char exit[HD_MAP_EXIT]; } hd_map_link;
typedef struct {
    uint32_t revision,rooms,links;
    hd_map_room room[HD_MAP_ROOMS];
    hd_map_link link[HD_MAP_LINKS];
} hd_account_map;
enum hd_map_result { HD_MAP_ERROR=-1,HD_MAP_UNCHANGED=0,HD_MAP_CHANGED=1 };
/* Use a private, server-created stable character-generation key. Names,
   passwords, browser parameters, and transport tokens are NOT keys. */
int hd_map_key_valid(const char *key);
int hd_map_valid(const hd_account_map *m);
int hd_map_visited(const hd_account_map *m,uint32_t id);
int hd_map_visit(hd_account_map *m,uint32_t id,const char *title);
/* Only call for a confirmed actual traversal, after the destination
   has been visibly rendered. Never use known exit targets or scry. */
int hd_map_traverse(hd_account_map *m,uint32_t from,uint32_t to,const char *exit_name);
/* dirfd is a trusted game-owned private directory, not a user path.
   One native writer owns each key; no browser process writes here.
   Load: 1 existing or 0 genuinely absent, -1 invalid/unreadable.
   Store: 1 durable, -1 possible/definite failure. Reload before retry. */
int hd_map_load(int dirfd,const char *key,hd_account_map *m);
int hd_map_store(int dirfd,const char *key,const hd_account_map *m);
/* Render a bounded page of discovered data only. Pass the authenticated
   actor's own graph; the challenge is a browser response correlator,
   NOT authentication. Cursor counts rooms first, then directed links. */
typedef int (*hd_map_emit)(void *ctx,const char *line);
int hd_map_page(const hd_account_map *m,const char *challenge,uint32_t cursor,
                uint32_t revision,uint32_t current,hd_map_emit emit,void *ctx);
#endif
