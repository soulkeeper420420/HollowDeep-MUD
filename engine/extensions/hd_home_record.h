/* Versioned owner-home metadata and opaque native vault bytes.
 * Ownership, prices, room admission and item movement are store/runtime policy.
 * The entire encoded record belongs to the owner's atomic player snapshot.
 */
#ifndef HD_HOME_RECORD_H
#define HD_HOME_RECORD_H

#include <stddef.h>
#include <stdint.h>

#define HD_HOME_GUEST_MAX 8U
#define HD_HOME_NAME_BYTES 20U
#define HD_HOME_VAULT_MAX 16384U
#define HD_HOME_VAULT_ITEM_MAX 32U
#define HD_HOME_RECORD_HEADER 16U
#define HD_HOME_RECORD_FIXED (HD_HOME_RECORD_HEADER + HD_HOME_GUEST_MAX * HD_HOME_NAME_BYTES)
#define HD_HOME_RECORD_WIRE_MAX (HD_HOME_RECORD_FIXED + HD_HOME_VAULT_MAX)
/* Preserve the prior raw-record budget plus the bounded new section and six
 * extra framing bytes. A twice-raw compressed buffer remains bounded and
 * leaves room above native 12-bit LZW output; compression still checks its
 * supplied output limit. Reader and atomic-writer limits move together.
 */
#define HD_HOME_PLAYER_RAW_CAPACITY (100000U + HD_HOME_RECORD_WIRE_MAX + 6U)
#define HD_HOME_PLAYER_COMPRESSED_LIMIT (2U * HD_HOME_PLAYER_RAW_CAPACITY)

typedef struct hd_home_record {
    uint32_t revision;
    uint16_t plot_id;
    uint8_t guest_count, vault_count;
    uint32_t vault_size;
    char guests[HD_HOME_GUEST_MAX][HD_HOME_NAME_BYTES];
    unsigned char vault[HD_HOME_VAULT_MAX];
} hd_home_record;

/* HDH1, revision:u32, plot:u16, guest_count:u8, vault_count:u8,
 * vault_size:u32, eight zero-padded 20-byte guest names, vault bytes.
 * Metadata integers are big-endian, without native pointers or struct padding.
 * Vault bytes are opaque here and require the native store's ABI validation.
 * Names use the game's canonical form: 3..19 ASCII letters, initial capital.
 * A missing home is represented by NO payload, never a zeroed home record.
 * The owner binding, actual plot catalog, guest != owner, and native object
 * subtree validation must be checked by the native store as well.
 */
int hd_home_record_valid(const hd_home_record *record);
int hd_home_record_wire_valid(const unsigned char *wire, size_t length);

/* Encode returns the byte count or zero. Decode returns zero or -1.
 * Rejection leaves the caller's destination untouched. Overlap is supported.
 * The vault's unused trailing bytes are not encoded and need not be zero.
 */
size_t hd_home_record_encode(const hd_home_record *record,
                            unsigned char *wire, size_t capacity);
int hd_home_record_decode(const unsigned char *wire, size_t length,
                          hd_home_record *out);

#endif
