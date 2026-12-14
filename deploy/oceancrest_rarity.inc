/* Display is derived from the saved Oceancrest keys. Never write ANSI to items. */
#include <string.h>
static int oc_grade(const object *o)
{
    if (!o || strncmp(o->key[2], "oceancrest", sizeof o->key[2]) ||
        (o->type != ARMOR && o->wearflag != WIELD)) return 0;
    if (!strncmp(o->key[1], "trail", sizeof o->key[1])) return 1;
    if (!strncmp(o->key[1], "rare", sizeof o->key[1])) return 2;
    if (!strncmp(o->key[1], "signature", sizeof o->key[1])) return 3;
    return 0;
}
static inline const char *oc_tint(const object *o, int ansi)
{
    static const char *const colors[] = {"", "\033[32m", "\033[36m", "\033[1;33m"};
    return ansi ? colors[oc_grade(o)] : "";
}

#ifdef OC_IDENTIFY
static void oc_detail(int fd, const object *o, int ansi)
{
    static const char *const grades[] = {"", "Trail", "Rare", "Signature"};
    int grade = oc_grade(o);
    const char *effect = "None";
    if (!grade) return;
    if (!strncmp(o->name, "Keen ", 5)) effect = "Keen (+1 damage)";
    else if (!strncmp(o->name, "Fierce ", 7)) effect = "Fierce (+2 damage)";
    else if (!strncmp(o->name, "Guarded ", 8)) effect = "Guarded (+1 AC)";
    else if (!strncmp(o->name, "Fortified ", 10)) effect = "Fortified (+2 AC)";
    else if (!strncmp(o->name, "Enduring ", 9)) effect = "Enduring (+40 durability)";
    else if (!strncmp(o->name, "Tempered ", 9)) effect = "Tempered (+60 durability)";
    print(fd, "Rarity: %s%s%s   Affix: %s\n", oc_tint(o, ansi),
          grades[grade], ansi ? "\033[0m" : "", effect);
}
#endif

#ifdef OC_ROLL
/* Called only on a fresh reward, before it enters the corpse. */
static void oc_enchant(object *o, int roll)
{
    int grade = oc_grade(o), bonus, durable;
    size_t length, prefix;
    const char *word;
    if (!grade || roll < 1 || roll > 100 || (grade == 1 && roll > 25)) return;
    bonus = grade == 3 ? 2 : 1;
    durable = roll % 2 == 0;
    if (o->type == ARMOR && o->armor <= 5) {
        /* Preserve the light-armor eligibility of the original item. */
        if (o->armor == 5) durable = 1;
        else if (o->armor == 4) bonus = 1;
    }
    if (durable) word = grade == 3 ? "Tempered " : "Enduring ";
    else if (o->type == ARMOR) word = bonus == 2 ? "Fortified " : "Guarded ";
    else word = bonus == 2 ? "Fierce " : "Keen ";
    length = strnlen(o->name, sizeof o->name);
    prefix = strlen(word);
    if (length + prefix >= sizeof o->name) return;
    memmove(o->name + prefix, o->name, length + 1);
    memcpy(o->name, word, prefix);
    if (durable) {
        o->shotsmax += grade == 3 ? 60 : 40;
        o->shotscur = o->shotsmax;
    } else if (o->type == ARMOR) o->armor += bonus;
    else o->pdice += bonus;
}
#endif
