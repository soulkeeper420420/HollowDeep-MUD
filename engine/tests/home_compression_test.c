#include "hd_home_record.h"
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

extern int hd_compress_bounded(char *, char *, int, int);
extern int hd_uncompress_bounded(char *, char *, int, int);
extern int legacy_compress(char *, char *, int);
extern int legacy_uncompress(char *, char *, int);
extern int wrapped32_compress(char *, char *, int);
extern int wrapped32_uncompress(char *, char *, int);
extern int historical_compress(char *, char *, int);
extern int historical_uncompress(char *, char *, int);
extern int historical_hd_compress_bounded(char *, char *, int, int);
extern int historical_hd_uncompress_bounded(char *, char *, int, int);
extern int model_hd_compress_bounded(char *, char *, int, int);
extern int model_hd_uncompress_bounded(char *, char *, int, int);

static unsigned checks;
#define CHECK(condition) do { ++checks; if (!(condition)) { \
    fprintf(stderr, "Home compression boundary failed at line %d: %s\n", __LINE__, #condition); \
    exit(1); } } while (0)

static unsigned char input[HD_HOME_PLAYER_RAW_CAPACITY + 17U];
static unsigned char packed[HD_HOME_PLAYER_COMPRESSED_LIMIT + 17U];
static unsigned char restored[HD_HOME_PLAYER_RAW_CAPACITY + 17U];
static unsigned char reference[HD_HOME_PLAYER_COMPRESSED_LIMIT + 17U];
static unsigned char tiny[32];

static void guards(const unsigned char *data, size_t size, unsigned char value)
{
    size_t i;
    for (i = 0; i < 8; ++i) CHECK(data[i] == value && data[8U + size + i] == value);
}

static void legacy_wire_tests(void)
{
    static const unsigned sizes[] = {1, 2, 3, 255, 4096, 32768, 49999, 100000,
                                     HD_HOME_PLAYER_RAW_CAPACITY};
    static const unsigned char old_text[] = "HollowDeep legacy player snapshot.\n";
    /* A frozen legacy compressed stream, generated before the hash change. */
    static const unsigned char old_frame[] = {
        0xa0,0xec,0x3d,0x37,0x23,0x72,0xc3,0xde,0x59,0x90,0x69,0x9c,0x99,0xc4,
        0x80,0xfc,0xf3,0x72,0x99,0xca,0x22,0x89,0x09,0x16,0xee,0x1f,0xcf,0x48,
        0x03,0x72,0x89,0x0e,0xe1,0x99,0xc5,0x07,0xfc,0xfd,0x4b,0x3f,0x98,0x90,
        0x48,0x0d,0x4b,0x26,0x5c,0x3d,0x58,0xe3,0x5f,0xa4,0x10
    };
    unsigned pattern, n, i;
    uint32_t random;
    int length, other;
    CHECK(hd_uncompress_bounded((char *)old_frame, (char *)restored,
                               sizeof old_frame, sizeof restored) == (int)sizeof old_text - 1);
    CHECK(!memcmp(restored, old_text, sizeof old_text - 1));
    CHECK(historical_hd_uncompress_bounded((char *)old_frame, (char *)restored,
                                          sizeof old_frame, sizeof restored) == (int)sizeof old_text - 1);
    CHECK(!memcmp(restored, old_text, sizeof old_text - 1));
    CHECK(hd_compress_bounded((char *)old_text, (char *)packed,
                             sizeof old_text - 1, sizeof packed) == (int)sizeof old_frame);
    CHECK(!memcmp(packed, old_frame, sizeof old_frame));
    for (pattern = 0; pattern < 3; ++pattern) {
        random = UINT32_C(0x12345678);
        memset(input, 0x93, sizeof input);
        for (i = 0; i < HD_HOME_PLAYER_RAW_CAPACITY; ++i) {
            random ^= random << 13; random ^= random >> 17; random ^= random << 5;
            input[8U + i] = pattern == 0 ? (unsigned char)random :
                pattern == 1 ? old_text[i % (sizeof old_text - 1)] :
                i % 17U ? 0 : (unsigned char)i;
        }
        for (n = 0; n < sizeof sizes / sizeof sizes[0]; ++n) {
            unsigned size = sizes[n];
            memset(packed, 0x6c, sizeof packed); memset(reference, 0x6c, sizeof reference);
            length = hd_compress_bounded((char *)input + 8, (char *)packed + 8,
                                        (int)size, HD_HOME_PLAYER_COMPRESSED_LIMIT);
            CHECK(length > 0 && length <= (int)HD_HOME_PLAYER_COMPRESSED_LIMIT);
            other = legacy_compress((char *)input + 8, (char *)reference + 8, (int)size);
            CHECK(other == length && !memcmp(packed + 8, reference + 8, (size_t)length));
            other = wrapped32_compress((char *)input + 8, (char *)reference + 8, (int)size);
            CHECK(other == length && !memcmp(packed + 8, reference + 8, (size_t)length));
            other = historical_compress((char *)input + 8, (char *)reference + 8, (int)size);
            CHECK(other == length && !memcmp(packed + 8, reference + 8, (size_t)length));
            other = model_hd_compress_bounded((char *)input + 8, (char *)reference + 8,
                                             (int)size, HD_HOME_PLAYER_COMPRESSED_LIMIT);
            CHECK(other == length && !memcmp(packed + 8, reference + 8, (size_t)length));
            guards(packed, HD_HOME_PLAYER_COMPRESSED_LIMIT, 0x6c);
            guards(reference, HD_HOME_PLAYER_COMPRESSED_LIMIT, 0x6c);
            memset(restored, 0x51, sizeof restored);
            CHECK(hd_uncompress_bounded((char *)reference + 8, (char *)restored + 8,
                                       length, (int)size) == (int)size);
            CHECK(!memcmp(restored + 8, input + 8, size)); guards(restored, size, 0x51);
            memset(restored, 0x51, sizeof restored);
            CHECK(legacy_uncompress((char *)packed + 8, (char *)restored + 8, length) == (int)size);
            CHECK(!memcmp(restored + 8, input + 8, size)); guards(restored, size, 0x51);
            memset(restored, 0x51, sizeof restored);
            CHECK(wrapped32_uncompress((char *)packed + 8, (char *)restored + 8, length) == (int)size);
            CHECK(!memcmp(restored + 8, input + 8, size)); guards(restored, size, 0x51);
            memset(restored, 0x51, sizeof restored);
            CHECK(historical_uncompress((char *)packed + 8, (char *)restored + 8, length) == (int)size);
            CHECK(!memcmp(restored + 8, input + 8, size)); guards(restored, size, 0x51);
            memset(restored, 0x51, sizeof restored);
            CHECK(model_hd_uncompress_bounded((char *)packed + 8, (char *)restored + 8,
                                             length, (int)size) == (int)size);
            CHECK(!memcmp(restored + 8, input + 8, size)); guards(restored, size, 0x51);
            if (size <= 100000U && length <= 49999) {
                CHECK(historical_hd_compress_bounded((char *)input + 8, (char *)reference + 8,
                                                    (int)size, HD_HOME_PLAYER_COMPRESSED_LIMIT) == length);
                CHECK(!memcmp(packed + 8, reference + 8, (size_t)length));
                memset(restored, 0x51, sizeof restored);
                CHECK(historical_hd_uncompress_bounded((char *)packed + 8, (char *)restored + 8,
                                                      length, (int)size) == (int)size);
                CHECK(!memcmp(restored + 8, input + 8, size)); guards(restored, size, 0x51);
            }
        }
        guards(input, HD_HOME_PLAYER_RAW_CAPACITY, 0x93);
    }
}

int main(void)
{
    uint32_t random = UINT32_C(0x12345678);
    size_t i;
    int length, result;
    memset(input, 0x93, sizeof input);
    for (i = 0; i < HD_HOME_PLAYER_RAW_CAPACITY; ++i) {
        random ^= random << 13; random ^= random >> 17; random ^= random << 5;
        input[8U + i] = (unsigned char)random;
    }
    memset(packed, 0x6c, sizeof packed);
    length = hd_compress_bounded((char *)input + 8, (char *)packed + 8,
                                HD_HOME_PLAYER_RAW_CAPACITY, HD_HOME_PLAYER_COMPRESSED_LIMIT);
    CHECK(length > 49999 && length <= (int)HD_HOME_PLAYER_COMPRESSED_LIMIT);
    guards(input, HD_HOME_PLAYER_RAW_CAPACITY, 0x93);
    guards(packed, HD_HOME_PLAYER_COMPRESSED_LIMIT, 0x6c);
    memset(restored, 0x51, sizeof restored);
    result = hd_uncompress_bounded((char *)packed + 8, (char *)restored + 8,
                                  length, HD_HOME_PLAYER_RAW_CAPACITY);
    if (result != (int)HD_HOME_PLAYER_RAW_CAPACITY)
        fprintf(stderr, "Native compression diagnostics: long=%u input=%u packed=%d restored=%d\n",
                (unsigned)(sizeof(long) * 8U), HD_HOME_PLAYER_RAW_CAPACITY, length, result);
    CHECK(result == (int)HD_HOME_PLAYER_RAW_CAPACITY);
    CHECK(!memcmp(input + 8, restored + 8, HD_HOME_PLAYER_RAW_CAPACITY));
    guards(restored, HD_HOME_PLAYER_RAW_CAPACITY, 0x51);

    /* A valid record one byte larger than the output capacity must reject
     * without writing the byte just beyond the caller's supplied boundary. */
    memset(restored, 0x51, sizeof restored);
    CHECK(hd_uncompress_bounded((char *)packed + 8, (char *)restored + 8,
                               length, HD_HOME_PLAYER_RAW_CAPACITY - 1U) == -1);
    CHECK(restored[8U + HD_HOME_PLAYER_RAW_CAPACITY - 1U] == 0x51);
    guards(restored, HD_HOME_PLAYER_RAW_CAPACITY, 0x51);

    memset(tiny, 0x4a, sizeof tiny);
    CHECK(hd_compress_bounded((char *)input + 8, (char *)tiny + 8,
                             HD_HOME_PLAYER_RAW_CAPACITY, 1) == -1);
    guards(tiny, 1, 0x4a);
    CHECK(hd_compress_bounded((char *)input + 8, (char *)tiny + 8,
                             HD_HOME_PLAYER_RAW_CAPACITY + 1U, 8) == -1);
    CHECK(hd_uncompress_bounded((char *)packed + 8, (char *)tiny + 8,
                               HD_HOME_PLAYER_COMPRESSED_LIMIT + 1U, 8) == -1);
    CHECK(hd_compress_bounded(NULL, (char *)tiny, 8, 8) == -1);
    CHECK(hd_uncompress_bounded(NULL, (char *)tiny, 8, 8) == -1);
    CHECK(hd_compress_bounded((char *)input, NULL, 8, 8) == -1);
    CHECK(hd_uncompress_bounded((char *)packed, NULL, 8, 8) == -1);
    CHECK(hd_compress_bounded((char *)input, (char *)tiny, 0, 8) == -1);
    CHECK(hd_uncompress_bounded((char *)packed, (char *)tiny, 0, 8) == -1);
    CHECK(hd_compress_bounded((char *)input, (char *)tiny, -1, 8) == -1);
    CHECK(hd_uncompress_bounded((char *)packed, (char *)tiny, -1, 8) == -1);
    CHECK(hd_compress_bounded((char *)input, (char *)tiny, 8, 0) == -1);
    CHECK(hd_uncompress_bounded((char *)packed, (char *)tiny, 8, 0) == -1);

    /* The too-small call must not poison the process-global compressor state. */
    CHECK(hd_uncompress_bounded((char *)packed + 8, (char *)restored + 8,
                               length, HD_HOME_PLAYER_RAW_CAPACITY) == (int)HD_HOME_PLAYER_RAW_CAPACITY);
    CHECK(!memcmp(input + 8, restored + 8, HD_HOME_PLAYER_RAW_CAPACITY));
    legacy_wire_tests();
    printf("Home native compression boundaries and legacy wire: %u checks passed (long %u-bit).\n",
           checks, (unsigned)(sizeof(long) * 8U));
    return 0;
}
