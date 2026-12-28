#ifndef HD_PROFESSION_LEDGER_H
#define HD_PROFESSION_LEDGER_H
#include "provision_ledger.h"
#define HD_PROFESSION_RECEIPT "d5f9d695bc264785834e0d3ed387e009"
#define HD_PROFESSION_MAX_LEVEL 10U
enum hd_profession_action { HD_PROFESSION_FISH=1,HD_PROFESSION_FORAGE=2,HD_PROFESSION_COOK=3 };
typedef struct hd_profession_state {
    uint64_t provision_revision; /* Last successful, exactly coupled native transaction. */
    uint32_t count[3];
    unsigned last_action;
} hd_profession_state;
unsigned hd_profession_level(uint32_t actions);
unsigned hd_profession_next_threshold(unsigned level);
int hd_profession_encode(const hd_profession_state *,char out[65]);
int hd_profession_decode(const char *,hd_profession_state *);
int hd_profession_get(const hdtr4_book *,char out[65]);
/* Derive one action from a validated provision transition and prior profession
 * receipt. An empty old_profession denotes no past recorded actions. */
int hd_profession_next(const char *old_provision,const char *next_provision,
                       const char *old_profession,unsigned action,char out[65]);
/* Under the native player writer lock, stage both receipt changes on a copy.
 * 0 applied, 1 exact idempotent readback, -1 reject without modifying book.
 * Caller verifies actual inventory delta and commits the player snapshot once. */
int hd_profession_cas(hdtr4_book *,const char *old_provision,const char *next_provision,
                      const char *old_profession,const char *next_profession,unsigned action);
#endif
