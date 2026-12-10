#include "hd_home_record.h"
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

static unsigned checks;
#define CHECK(condition) do { ++checks; if (!(condition)) { \
    fprintf(stderr, "Home record check failed at line %d: %s\n", __LINE__, #condition); \
    exit(1); } } while (0)

static hd_home_record record, decoded, untouched;
static unsigned char wire[HD_HOME_RECORD_WIRE_MAX + 1U], original_wire[sizeof wire];

static void new_record(void)
{
    memset(&record, 0, sizeof record);
    record.revision = 1;
    record.plot_id = 1;
}

static void record_rejected(void)
{
    memset(wire, 0x91, sizeof wire);
    memcpy(original_wire, wire, sizeof wire);
    CHECK(!hd_home_record_valid(&record));
    CHECK(!hd_home_record_encode(&record, wire, sizeof wire));
    CHECK(!memcmp(wire, original_wire, sizeof wire));
}

static void wire_rejected(size_t length)
{
    memset(&decoded, 0xa5, sizeof decoded);
    untouched = decoded;
    CHECK(!hd_home_record_wire_valid(wire, length));
    CHECK(hd_home_record_decode(wire, length, &decoded) == -1);
    CHECK(!memcmp(&decoded, &untouched, sizeof decoded));
}

static void record_tests(void)
{
    static const char *names[HD_HOME_GUEST_MAX] = {
        "Ada", "Bryn", "Cora", "Dara", "Elsa", "Fern", "Gwen", "Hera"
    };
    size_t length, i;
    CHECK(HD_HOME_PLAYER_RAW_CAPACITY == 116566U);
    CHECK(HD_HOME_PLAYER_COMPRESSED_LIMIT == 233132U);
    CHECK(HD_HOME_PLAYER_RAW_CAPACITY >= 100000U + HD_HOME_RECORD_WIRE_MAX + 6U);
    new_record();
    CHECK(hd_home_record_valid(&record));
    length = hd_home_record_encode(&record, wire, sizeof wire);
    CHECK(length == HD_HOME_RECORD_FIXED);
    CHECK(!memcmp(wire, "HDH1\0\0\0\1\0\1\0\0\0\0\0\0", 16));
    CHECK(hd_home_record_wire_valid(wire, length));
    CHECK(!hd_home_record_decode(wire, length, &decoded));
    CHECK(!memcmp(&record, &decoded, sizeof record));
    CHECK(!hd_home_record_valid(NULL));
    CHECK(!hd_home_record_encode(NULL, wire, sizeof wire));
    CHECK(!hd_home_record_encode(&record, NULL, sizeof wire));
    CHECK(!hd_home_record_wire_valid(NULL, length));
    CHECK(hd_home_record_decode(NULL, length, &decoded) == -1);
    CHECK(hd_home_record_decode(wire, length, NULL) == -1);

    record.revision = 0; record_rejected();
    new_record(); record.plot_id = 0; record_rejected();
    new_record(); record.guest_count = HD_HOME_GUEST_MAX + 1; record_rejected();
    new_record(); record.vault_count = HD_HOME_VAULT_ITEM_MAX + 1; record_rejected();
    new_record(); record.vault_size = HD_HOME_VAULT_MAX + 1; record_rejected();
    new_record(); record.vault_count = 1; record_rejected();
    new_record(); record.vault_size = 1; record_rejected();
    new_record(); record.guest_count = 1; record_rejected();
    new_record(); strcpy(record.guests[0], "Ada"); record_rejected();
    new_record(); record.guest_count = 1; strcpy(record.guests[0], "Ad"); record_rejected();
    new_record(); record.guest_count = 1; strcpy(record.guests[0], "ada"); record_rejected();
    new_record(); record.guest_count = 1; strcpy(record.guests[0], "ADa"); record_rejected();
    new_record(); record.guest_count = 1; strcpy(record.guests[0], "A1a"); record_rejected();
    new_record(); record.guest_count = 1; strcpy(record.guests[0], "A a"); record_rejected();
    new_record(); record.guest_count = 1; strcpy(record.guests[0], "Ada");
    record.guests[0][19] = 'x'; record_rejected();
    new_record(); record.guest_count = 1; memset(record.guests[0], 'a', 20);
    record.guests[0][0] = 'A'; record_rejected();
    new_record(); record.guest_count = 2;
    strcpy(record.guests[0], "Ada"); strcpy(record.guests[1], "Ada"); record_rejected();
    new_record(); record.guest_count = 1; strcpy(record.guests[0], "Ada");
    record.guests[7][9] = 'z'; record_rejected();

    new_record();
    record.revision = UINT32_MAX;
    record.plot_id = UINT16_MAX;
    record.guest_count = HD_HOME_GUEST_MAX;
    for (i = 0; i < HD_HOME_GUEST_MAX; ++i) strcpy(record.guests[i], names[i]);
    record.vault_count = HD_HOME_VAULT_ITEM_MAX;
    record.vault_size = HD_HOME_VAULT_MAX;
    for (i = 0; i < HD_HOME_VAULT_MAX; ++i) record.vault[i] = (unsigned char)(i * 19U);
    CHECK(hd_home_record_valid(&record));
    length = hd_home_record_encode(&record, wire, sizeof wire);
    CHECK(length == HD_HOME_RECORD_WIRE_MAX);
    CHECK(!hd_home_record_decode(wire, length, &decoded));
    CHECK(!memcmp(&record, &decoded, sizeof record));
    memcpy(original_wire, wire, sizeof wire);
    CHECK(!hd_home_record_encode(&record, wire, length - 1));
    CHECK(!memcmp(original_wire, wire, sizeof wire));
    for (i = 0; i < length; ++i) wire_rejected(i);
    wire_rejected(length + 1);

    for (i = 0; i < 4; ++i) {
        wire[i] ^= 1; wire_rejected(length); wire[i] ^= 1;
    }
    memset(wire + 4, 0, 4); wire_rejected(length); memcpy(wire, original_wire, length);
    memset(wire + 8, 0, 2); wire_rejected(length); memcpy(wire, original_wire, length);
    wire[10] = 9; wire_rejected(length); memcpy(wire, original_wire, length);
    wire[11] = 33; wire_rejected(length); memcpy(wire, original_wire, length);
    memset(wire + 12, 255, 4); wire_rejected(length); memcpy(wire, original_wire, length);
    wire[16] = 'a'; wire_rejected(length); memcpy(wire, original_wire, length);

    /* The framing accepts an opaque nonempty blob; native item validation
     * belongs to the transaction and is not pretended by this codec. */
    new_record(); record.vault_count = 1; record.vault_size = 1; record.vault[0] = 0xff;
    record.vault[HD_HOME_VAULT_MAX - 1] = 0xcc;
    length = hd_home_record_encode(&record, wire, sizeof wire);
    CHECK(length == HD_HOME_RECORD_FIXED + 1);
    CHECK(!hd_home_record_decode(wire, length, &decoded));
    CHECK(decoded.vault[0] == 0xff && decoded.vault[HD_HOME_VAULT_MAX - 1] == 0);

    /* Encoders/decoders stage first, so overlap cannot corrupt input fields. */
    {
        union { hd_home_record home; unsigned char bytes[HD_HOME_RECORD_WIRE_MAX]; } overlap;
        overlap.home = record;
        CHECK(hd_home_record_encode(&overlap.home, overlap.bytes, sizeof overlap.bytes) == length);
        CHECK(!hd_home_record_decode(overlap.bytes, length, &overlap.home));
        CHECK(overlap.home.revision == 1 && overlap.home.vault[0] == 0xff);
    }
}

#ifdef HD_HOME_TEST_RECEIPTS
#include "treasure_receipt.h"
extern int legacy_hd_receipt_encode(unsigned char *, size_t, size_t,
                                    const hd_receipt_set *, size_t *);
extern int legacy_hd_receipt_decode(const unsigned char *, size_t, size_t,
                                    hd_receipt_set *);

#define PREFIX 17U
#define RECEIPT_BYTES (PREFIX + HD_RECEIPT_TRAILER_MAX + 16U)
static hd_receipt_set receipts, recovered, expected_set;
static unsigned char framed[RECEIPT_BYTES], saved[RECEIPT_BYTES], legacy[RECEIPT_BYTES];

static void receipt_sample(unsigned count, size_t roster_size, int home)
{
    unsigned i;
    memset(&receipts, 0, sizeof receipts);
    receipts.count = count;
    for (i = 0; i < count; ++i) {
        snprintf(receipts.entries[i].claim_id, sizeof receipts.entries[i].claim_id, "%032x", i + 1);
        snprintf(receipts.entries[i].manifest_sha256, sizeof receipts.entries[i].manifest_sha256,
                 "%064x", i + 33);
    }
    receipts.roster_size = roster_size;
    for (i = 0; i < roster_size; ++i) receipts.roster[i] = (unsigned char)(i * 31U);
    if (home) {
        new_record(); record.revision = 7; record.plot_id = 3;
        record.guest_count = 2;
        strcpy(record.guests[0], "Ada"); strcpy(record.guests[1], "Bryn");
        record.vault_count = 1; record.vault_size = 23;
        for (i = 0; i < record.vault_size; ++i) record.vault[i] = (unsigned char)(i * 7U);
        receipts.home_size = hd_home_record_encode(&record, receipts.home, sizeof receipts.home);
        CHECK(receipts.home_size == HD_HOME_RECORD_FIXED + 23);
    }
}

static void receipt_rejected(size_t length)
{
    memset(&recovered, 0x4b, sizeof recovered);
    expected_set = recovered;
    CHECK(hd_receipt_decode(framed, length, PREFIX, &recovered) == -1);
    CHECK(!memcmp(&recovered, &expected_set, sizeof recovered));
}

/* Independent test-side CRC to exercise semantic errors even with a valid
 * outer checksum. The home bytes are not trusted just because CRC matches. */
static void repair_crc(size_t length)
{
    uint32_t crc = UINT32_C(0xffffffff);
    size_t i;
    unsigned b;
    for (i = PREFIX; i < length - 4U; ++i) {
        crc ^= framed[i];
        for (b = 0; b < 8; ++b)
            crc = (crc >> 1) ^ ((crc & 1U) ? UINT32_C(0xedb88320) : 0);
    }
    crc = ~crc;
    for (b = 0; b < 4; ++b) framed[length - 4U + b] = (unsigned char)(crc >> (24U - 8U * b));
}

static void receipt_tests(void)
{
    size_t length, old_length, i, home_offset;
    unsigned count, shape;
    for (count = 0; count <= HD_RECEIPT_MAX; ++count) {
        for (shape = 0; shape < 3; ++shape) {
            receipt_sample(count, shape == 0 ? 0 : shape == 1 ? 1 : HD_ROSTER_WIRE_MAX, 0);
            memset(framed, 0xb3, sizeof framed); memcpy(legacy, framed, sizeof framed);
            CHECK(!hd_receipt_encode(framed, sizeof framed, PREFIX, &receipts, &length));
            CHECK(!legacy_hd_receipt_encode(legacy, sizeof legacy, PREFIX, &receipts, &old_length));
            CHECK(length == old_length && !memcmp(framed, legacy, sizeof framed));
            CHECK(!hd_receipt_decode(framed, length, PREFIX, &recovered));
            CHECK(!memcmp(&recovered, &receipts, sizeof receipts));
            CHECK(!legacy_hd_receipt_decode(framed, length, PREFIX, &expected_set));
            CHECK(!memcmp(&recovered, &expected_set, sizeof recovered));
        }
    }

    receipt_sample(4, 37, 1);
    memset(framed, 0xb3, sizeof framed);
    CHECK(!hd_receipt_encode(framed, sizeof framed, PREFIX, &receipts, &length));
    CHECK(!memcmp(framed + PREFIX, "HDTR3", 5));
    CHECK(framed[PREFIX + 5] == 4 && framed[PREFIX + 6] == 0 && framed[PREFIX + 7] == 37);
    CHECK(!hd_receipt_decode(framed, length, PREFIX, &recovered));
    CHECK(!memcmp(&recovered, &receipts, sizeof recovered));
    CHECK(legacy_hd_receipt_decode(framed, length, PREFIX, &expected_set) == -1);
    memcpy(saved, framed, sizeof framed);
    old_length = 123;
    CHECK(hd_receipt_encode(framed, length - 1, PREFIX, &receipts, &old_length) == -1);
    CHECK(old_length == 123 && !memcmp(framed, saved, sizeof framed));

    for (i = PREFIX + 1; i < length; ++i) receipt_rejected(i);
    receipt_rejected(length + 1);
    for (i = PREFIX; i < length; ++i) {
        framed[i] ^= 1; receipt_rejected(length); framed[i] ^= 1;
    }
    home_offset = PREFIX + 12 + 4 * HD_RECEIPT_ENTRY_BYTES + 37;
    framed[home_offset + 10] = 9; repair_crc(length); receipt_rejected(length);
    memcpy(framed, saved, sizeof framed);
    framed[home_offset + 16] = 'a'; repair_crc(length); receipt_rejected(length);
    memcpy(framed, saved, sizeof framed);
    memset(framed + PREFIX + 8, 0, 4); repair_crc(length); receipt_rejected(length);
    memcpy(framed, saved, sizeof framed);
    memset(framed + PREFIX + 6, 255, 2); repair_crc(length); receipt_rejected(length);
    memcpy(framed, saved, sizeof framed);
    memset(framed + PREFIX + 8, 255, 4); repair_crc(length); receipt_rejected(length);

    /* Existing receipt/roster writers round-trip the independent home bytes. */
    receipts.entries[0].manifest_sha256[63] = 'a';
    receipts.roster[0] ^= 0xff;
    CHECK(!hd_receipt_encode(framed, sizeof framed, PREFIX, &receipts, &length));
    CHECK(!hd_receipt_decode(framed, length, PREFIX, &recovered));
    CHECK(!memcmp(&recovered, &receipts, sizeof receipts));
    CHECK(!hd_receipt_add(&recovered, "aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa",
                         "bbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbb"));
    CHECK(recovered.home_size == receipts.home_size &&
          !memcmp(recovered.home, receipts.home, receipts.home_size));

    receipt_sample(0, 0, 1);
    CHECK(!hd_receipt_encode(framed, sizeof framed, PREFIX, &receipts, &length));
    CHECK(!hd_receipt_decode(framed, length, PREFIX, &recovered));
    CHECK(!memcmp(&recovered, &receipts, sizeof receipts));
    receipt_sample(HD_RECEIPT_MAX, HD_ROSTER_WIRE_MAX, 1);
    record.vault_count = HD_HOME_VAULT_ITEM_MAX; record.vault_size = HD_HOME_VAULT_MAX;
    memset(record.vault, 0x42, sizeof record.vault);
    receipts.home_size = hd_home_record_encode(&record, receipts.home, sizeof receipts.home);
    CHECK(receipts.home_size == HD_HOME_RECORD_WIRE_MAX);
    CHECK(!hd_receipt_encode(framed, sizeof framed, PREFIX, &receipts, &length));
    CHECK(length == PREFIX + HD_RECEIPT_TRAILER_MAX);
    CHECK(!hd_receipt_decode(framed, length, PREFIX, &recovered));
    CHECK(!memcmp(&recovered, &receipts, sizeof receipts));
    expected_set = recovered;
    CHECK(hd_receipt_add(&recovered, "aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa",
                        "bbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbb") == -1);
    CHECK(!memcmp(&recovered, &expected_set, sizeof recovered));
    receipts.home[0] = '!'; old_length = 321;
    memcpy(saved, framed, sizeof framed);
    CHECK(hd_receipt_encode(framed, sizeof framed, PREFIX, &receipts, &old_length) == -1);
    CHECK(old_length == 321 && !memcmp(framed, saved, sizeof framed));
}
#endif

int main(void)
{
    record_tests();
#ifdef HD_HOME_TEST_RECEIPTS
    receipt_tests();
    printf("Home record and private receipt compatibility: %u checks passed.\n", checks);
#else
    printf("Home record: %u checks passed.\n", checks);
#endif
    return 0;
}
