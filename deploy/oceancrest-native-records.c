/* Emit reviewed ELF32 stock-native records; this tool never edits a world. */
#include <stdio.h>
#include <stdlib.h>
#include <stddef.h>
#include <string.h>
#include <errno.h>
#include "mstruct.h"

#ifdef TRAIL_REPLAY
/* Only linked to the pinned engine codec for the disposable gameplay test. */
extern int uncompress(char *, char *, int);
void merror(void) { exit(4); }
#endif

static long integer(const char *value, long low, long high)
{
    char *end;
    long n;
    errno = 0;
    n = strtol(value, &end, 10);
    if (errno || !*value || *end || n < low || n > high) exit(2);
    return n;
}

static void copy(char *out, size_t size, const char *value)
{
    if (!*value || strlen(value) >= size) exit(2);
    memcpy(out, value, strlen(value) + 1);
}

int main(int argc, char **argv)
{
    if (sizeof(void *) != 4 || sizeof(long) != 4 ||
        sizeof(room) != 480 || sizeof(exit_) != 44 || sizeof(creature) != 1184 ||
        MFILESIZE != 100 || sizeof(struct lasttime) != 12) return 3;
    if (argc == 2 && !strcmp(argv[1], "layout")) {
        printf("{\"room_bytes\":%u,\"monster_bytes\":%u,\"file_slots\":%d,\"room_max\":%d,"
               "\"monster_max\":%d,\"random\":%u,\"traffic\":%u,\"perm\":%u,"
               "\"interval\":%u,\"ltime\":%u,\"misc\":%u,\"timer_bytes\":%u,\"flags\":%u}\n",
               (unsigned)sizeof(room), (unsigned)sizeof(creature), MFILESIZE, RMAX, CMAX,
               (unsigned)offsetof(room, random), (unsigned)offsetof(room, traffic),
               (unsigned)offsetof(room, perm_mon), (unsigned)offsetof(struct lasttime, interval),
               (unsigned)offsetof(struct lasttime, ltime), (unsigned)offsetof(struct lasttime, misc),
               (unsigned)sizeof(struct lasttime), (unsigned)offsetof(room, flags));
        return 0;
    }
#ifdef TRAIL_REPLAY
    /* Read-only synthetic player snapshot. No password, inventory or other
     * private record fields are printed. This does not alter the serializer's
     * manifest layout or any emitted world record. */
    if (argc == 3 && !strcmp(argv[1], "inspect-trailhero")) {
        creature p;
        static char packed[50000], raw[100000];
        FILE *file = fopen(argv[2], "rb");
        if (!file) return 4;
        size_t n = fread(packed, 1, sizeof packed, file);
        int failed = ferror(file);
        if (fclose(file) || failed || n < 2 || n == sizeof packed) return 4;
        int decoded = uncompress(packed, raw, (int)n);
        if (decoded < (int)sizeof p || decoded > (int)sizeof raw) return 4;
        memcpy(&p, raw, sizeof p);
        if (p.type != PLAYER || !memchr(p.name, 0, sizeof p.name) ||
            strcmp(p.name, "Trailhero")) return 4;
        printf("{\"level\":%d,\"hp\":%d,\"maxhp\":%d,\"room\":%d,"
               "\"xp\":%ld,\"gold\":%ld}\n",
               p.level, p.hpcur, p.hpmax, p.rom_num, p.experience, p.gold);
        return 0;
    }
#endif
    if ((argc == 14 || argc == 15) && !strcmp(argv[1], "monster")) {
        creature m;
        memset(&m, 0, sizeof m);
        copy(m.name, sizeof m.name, argv[2]);
        copy(m.key[0], sizeof m.key[0], argv[3]);
        copy(m.description, sizeof m.description, argv[4]);
        m.type = MONSTER; m.fd = -1;
        m.level = integer(argv[5], 1, argc == 15 ? 15 : 10);
        m.hpmax = m.hpcur = integer(argv[6], 1, 200);
        m.experience = integer(argv[7], 1, 500);
        m.gold = integer(argv[8], 0, 100);
        m.ndice = integer(argv[9], 1, 2);
        m.sdice = integer(argv[10], 1, 8);
        m.armor = integer(argv[11], 0, 100);
        m.thaco = integer(argv[12], 1, 20);
        m.strength = m.dexterity = m.constitution = 9 + m.level / 2;
        m.intelligence = m.piety = 8;
        m.numwander = argc == 15 ? integer(argv[14], 1, 3) : 1;
        /* Permanence is assigned by the native room respawn handler, not
         * by the reusable template. Named creatures avoid article prefixes. */
        if (integer(argv[13], 0, 1))
            m.flags[MNOPRE / 8] |= 1U << (MNOPRE % 8);
        m.flags[MNRGLD / 8] |= 1U << (MNRGLD % 8);
        return fwrite(&m, sizeof m, 1, stdout) != 1;
    }
    if (argc == 7 && !strcmp(argv[1], "room")) {
        room r;
        unsigned i;
        int wander, permanent, interval;
        memset(&r, 0, sizeof r);
        r.rom_num = integer(argv[2], 1, RMAX - 1);
        copy(r.name, sizeof r.name, argv[3]);
        wander = integer(argv[4], 1, CMAX - 1);
        permanent = integer(argv[5], 0, CMAX - 1);
        interval = integer(argv[6], 0, 3600);
        if (!!permanent != !!interval) return 2;
        /* One creature per random event. No player-scaled packs or aggro. */
        r.traffic = 35;
        for (i = 0; i < 10; ++i) r.random[i] = wander;
        if (permanent) {
            r.perm_mon[0].misc = permanent;
            r.perm_mon[0].interval = interval;
        }
        /* No player killing; ordinary monster combat and magic still work. */
        r.flags[RNOKIL / 8] |= 1U << (RNOKIL % 8);
        return fwrite(&r, sizeof r, 1, stdout) != 1;
    }
    return 2;
}
