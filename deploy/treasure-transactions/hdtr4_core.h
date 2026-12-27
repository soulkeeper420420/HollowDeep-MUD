#ifndef HDTR4_CORE_H
#define HDTR4_CORE_H
#include <stddef.h>
#include <stdint.h>
#define HDTR4_TREASURE_MAX 256U
#define HDTR4_CLAIM_LEN 32U
#define HDTR4_DIGEST_LEN 64U
#define HDTR4_ENTRY_BYTES (HDTR4_CLAIM_LEN+HDTR4_DIGEST_LEN)
#define HDTR4_HEADER_BYTES 11U
#define HDTR4_CRC_BYTES 4U
#define HDTR4_OVERHEAD (HDTR4_HEADER_BYTES+HDTR4_TREASURE_MAX*HDTR4_ENTRY_BYTES+HDTR4_CRC_BYTES)
/* Separate from the original 64-entry progression ledger. */
typedef struct hdtr4_entry {
    char claim[HDTR4_CLAIM_LEN+1U],digest[HDTR4_DIGEST_LEN+1U];
} hdtr4_entry;
typedef struct hdtr4_book {
    size_t count;
    hdtr4_entry entries[HDTR4_TREASURE_MAX];
} hdtr4_book;
/* 1 exact, 0 absent, -1 malformed/conflict. */
int hdtr4_lookup(const hdtr4_book *,const char *,const char *);
int hdtr4_add(hdtr4_book *,const char *,const char *); /* 0 success, -1 failure */
int hdtr4_valid(const hdtr4_book *);
/* New envelope contains the complete original HDTR1/2/3 trailer as an
 * opaque, length-bounded record, then the new treasure ledger and CRC.
 * Caller must decode/validate the embedded legacy record with the original
 * codec. Zero-treasure saves should use the original codec directly.
 * Output arguments and destination remain unchanged on rejection. */
int hdtr4_encode(const unsigned char *,size_t,const hdtr4_book *,unsigned char *,size_t,size_t *);
int hdtr4_decode(const unsigned char *,size_t,const unsigned char **,size_t *,hdtr4_book *);
#endif
