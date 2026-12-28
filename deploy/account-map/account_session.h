#ifndef HD_ACCOUNT_SESSION_H
#define HD_ACCOUNT_SESSION_H
#include "account_map.h"
/* One authenticated native character only. Initialize after password
   verification and discard before an fd is reused. The owner is not
   inferred from chat, terminal output, or a browser-supplied name. */
typedef struct {
    int dirfd;
    const void *owner;
    char key[33];
    uint32_t from,to,current;
    char exit[HD_MAP_EXIT];
    int pending;
} hd_map_session;
int hd_map_session_start(hd_map_session *s,int dirfd,const void *owner,const char *generation);
void hd_map_session_end(hd_map_session *s);
/* Record an actual successful move. Invoke before destination render,
   after all movement checks, only on an authenticated player's own body.
   Failed movement, teleports and unrecognized moves must clear pending. */
void hd_map_session_cancel(hd_map_session *s,const void *owner);
int hd_map_session_move(hd_map_session *s,const void *owner,uint32_t from,uint32_t to,const char *exit_name);
/* Call on any render, even dark or remote, with explicit physical/visible
   flags. No room/exit is discovered merely from destination metadata. */
int hd_map_session_observe(hd_map_session *s,const void *owner,uint32_t id,const char *title,int physical,int visible);
int hd_map_session_export(hd_map_session *s,const void *owner,const char *challenge,uint32_t cursor,
                          uint32_t revision,hd_map_emit emit,void *ctx);
#endif
