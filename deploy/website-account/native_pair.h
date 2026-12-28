#ifndef HD_WEB_NATIVE_PAIR_H
#define HD_WEB_NATIVE_PAIR_H
/* Server-only hook; caller must have authenticated the exact native session. */
int hd_web_native_pair(const char *code,const char *generation,const char *character,const char *socket_path);
#endif
