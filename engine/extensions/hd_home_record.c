#include "hd_home_record.h"
#include <string.h>

static uint32_t home_u32(const unsigned char *p)
{
    return ((uint32_t)p[0] << 24) | ((uint32_t)p[1] << 16) |
           ((uint32_t)p[2] << 8) | (uint32_t)p[3];
}

static void home_put32(unsigned char *p, uint32_t value)
{
    p[0] = (unsigned char)(value >> 24);
    p[1] = (unsigned char)(value >> 16);
    p[2] = (unsigned char)(value >> 8);
    p[3] = (unsigned char)value;
}

static int home_name_valid(const unsigned char *name)
{
    size_t i, length = 0;
    if (name[0] < 'A' || name[0] > 'Z') return 0;
    for (i = 1; i < HD_HOME_NAME_BYTES; ++i) {
        if (!name[i]) { length = i; break; }
        if (name[i] < 'a' || name[i] > 'z') return 0;
    }
    if (length < 3U || length >= HD_HOME_NAME_BYTES) return 0;
    for (i = length + 1U; i < HD_HOME_NAME_BYTES; ++i)
        if (name[i]) return 0;
    return 1;
}

static int home_guests_valid(const unsigned char *guests, unsigned count)
{
    size_t i, j, k;
    if (count > HD_HOME_GUEST_MAX) return 0;
    for (i = 0; i < HD_HOME_GUEST_MAX; ++i) {
        const unsigned char *name = guests + i * HD_HOME_NAME_BYTES;
        if (i < count) {
            if (!home_name_valid(name)) return 0;
            for (j = 0; j < i; ++j)
                if (!memcmp(name, guests + j * HD_HOME_NAME_BYTES,
                            HD_HOME_NAME_BYTES)) return 0;
        } else {
            for (k = 0; k < HD_HOME_NAME_BYTES; ++k)
                if (name[k]) return 0;
        }
    }
    return 1;
}

static int home_counts_valid(unsigned count, uint32_t bytes)
{
    return count <= HD_HOME_VAULT_ITEM_MAX && bytes <= HD_HOME_VAULT_MAX &&
           ((!count && !bytes) || (count && bytes));
}

int hd_home_record_valid(const hd_home_record *record)
{
    return record && record->revision && record->plot_id &&
           home_counts_valid(record->vault_count, record->vault_size) &&
           home_guests_valid((const unsigned char *)record->guests,
                             record->guest_count);
}

int hd_home_record_wire_valid(const unsigned char *wire, size_t length)
{
    uint32_t size;
    if (!wire || length < HD_HOME_RECORD_FIXED ||
            length > HD_HOME_RECORD_WIRE_MAX || memcmp(wire, "HDH1", 4) ||
            !home_u32(wire + 4) || (!wire[8] && !wire[9])) return 0;
    size = home_u32(wire + 12);
    return home_counts_valid(wire[11], size) &&
           length == HD_HOME_RECORD_FIXED + (size_t)size &&
           home_guests_valid(wire + HD_HOME_RECORD_HEADER, wire[10]);
}

size_t hd_home_record_encode(const hd_home_record *record,
                            unsigned char *wire, size_t capacity)
{
    unsigned char encoded[HD_HOME_RECORD_WIRE_MAX];
    size_t length;
    if (!wire || !hd_home_record_valid(record)) return 0;
    length = HD_HOME_RECORD_FIXED + (size_t)record->vault_size;
    if (capacity < length) return 0;
    memcpy(encoded, "HDH1", 4);
    home_put32(encoded + 4, record->revision);
    encoded[8] = (unsigned char)(record->plot_id >> 8);
    encoded[9] = (unsigned char)record->plot_id;
    encoded[10] = record->guest_count;
    encoded[11] = record->vault_count;
    home_put32(encoded + 12, record->vault_size);
    memcpy(encoded + HD_HOME_RECORD_HEADER, record->guests,
           HD_HOME_GUEST_MAX * HD_HOME_NAME_BYTES);
    memcpy(encoded + HD_HOME_RECORD_FIXED, record->vault, record->vault_size);
    memmove(wire, encoded, length);
    return length;
}

int hd_home_record_decode(const unsigned char *wire, size_t length,
                          hd_home_record *out)
{
    hd_home_record parsed;
    if (!out || !hd_home_record_wire_valid(wire, length)) return -1;
    memset(&parsed, 0, sizeof parsed);
    parsed.revision = home_u32(wire + 4);
    parsed.plot_id = (uint16_t)(((uint16_t)wire[8] << 8) | wire[9]);
    parsed.guest_count = wire[10];
    parsed.vault_count = wire[11];
    parsed.vault_size = home_u32(wire + 12);
    memcpy(parsed.guests, wire + HD_HOME_RECORD_HEADER,
           HD_HOME_GUEST_MAX * HD_HOME_NAME_BYTES);
    memcpy(parsed.vault, wire + HD_HOME_RECORD_FIXED, parsed.vault_size);
    *out = parsed;
    return 0;
}
