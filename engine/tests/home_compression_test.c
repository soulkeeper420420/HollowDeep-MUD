#include "hd_home_record.h"
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

extern int hd_compress_bounded(char *, char *, int, int);
extern int hd_uncompress_bounded(char *, char *, int, int);

static unsigned checks;
#define CHECK(condition) do { ++checks; if (!(condition)) { \
    fprintf(stderr, "Home compression boundary failed at line %d: %s\n", __LINE__, #condition); \
    exit(1); } } while (0)

static unsigned char input[HD_HOME_PLAYER_RAW_CAPACITY + 17U];
static unsigned char packed[HD_HOME_PLAYER_COMPRESSED_LIMIT + 17U];
static unsigned char restored[HD_HOME_PLAYER_RAW_CAPACITY + 17U];
static unsigned char tiny[32];

static void guards(const unsigned char *data, size_t size, unsigned char value)
{
    size_t i;
    for (i = 0; i < 8; ++i) CHECK(data[i] == value && data[8U + size + i] == value);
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
    printf("Home native compression boundaries: %u checks passed.\n", checks);
    return 0;
}
