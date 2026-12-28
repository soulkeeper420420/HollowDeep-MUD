#ifndef HD_MAINTENANCE_TEST_STRUCTS
#define HD_MAINTENANCE_TEST_STRUCTS
/* Minimal test-only structures. No native save ABI is asserted here. */
#include <string.h>
#define PLAYER 0
#define SHARP 0
#define MISSILE 4
#define ARMOR 5
#define MAXWEAR 20
#define PBLIND 0
#define PDINVI 1
#define OHIDDN 0
#define OSCENE 1
#define OINVIS 2
#define ONOFIX 3
#define OENCHA 4
#define RREPAI 0
#define RPHARM 1
#define RFIRER 2
#define RWATER 3
#define RPPOIS 4
#define DISCONNECT 1
#define F_ISSET(p,f) ((p)->flags[(f)/8] & (1U<<((f)%8)))
#define F_SET(p,f) ((p)->flags[(f)/8] |= (1U<<((f)%8)))
#define F_CLR(p,f) ((p)->flags[(f)/8] &= ~(1U<<((f)%8)))
#define EQUAL(o,k) (!strncmp((o)->name,(k),strlen(k)))
typedef struct object object;
typedef struct creature creature;
typedef struct room room;
typedef struct obj_tag { struct obj_tag *next_tag; object *obj; } otag;
typedef struct crt_tag { struct crt_tag *next_tag; creature *crt; } ctag;
typedef struct enm_tag { struct enm_tag *next_tag; } etag;
typedef struct cmd { int num; char str[8][25]; long val[8]; } cmd;
struct object {
    char name[80],flags[8],type,adjustment;
    long value;short shotscur,shotsmax;
    otag *first_obj;object *parent_obj;room *parent_rom;creature *parent_crt;
};
struct room { char flags[8]; ctag *first_mon,*first_ply; };
struct creature {
    char name[80],flags[8],type;int fd,hpcur;long gold;
    room *parent_rom;etag *first_enm;otag *first_obj;object *ready[MAXWEAR];
};
#endif
