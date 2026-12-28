#ifndef HD_MAP_IDENTITY_H
#define HD_MAP_IDENTITY_H
/* Server-only private account-name -> random generation index. Input must
   come from a canonical native character after authentication or during
   authorized native account creation. The key is never sent to clients. */
int hd_map_identity_existing(int dirfd,const char *canonical,char key[33]);
/* Must succeed durably BEFORE the initial native character commit.
   Always rotates, even when a previously deleted account reused the name. */
int hd_map_identity_new(int dirfd,const char *canonical,char key[33]);
/* Called only after authoritative deletion; no map data is returned.
   Retiring a generation keeps old graph private until operator cleanup. */
int hd_map_identity_retire(int dirfd,const char *canonical);
int hd_map_identity_matches(int dirfd,const char *canonical,const char *key);
#endif
