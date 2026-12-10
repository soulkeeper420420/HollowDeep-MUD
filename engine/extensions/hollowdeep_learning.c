/*
 * Safe scroll study for HollowDeep's native Mordor engine.
 *
 * Spell IDs and the creature/object layouts stay unchanged. Detaching an
 * inventory tag is reversible until the character store reports its result.
 * Native builds use the same transactional store as their train() handler.
 */
#ifdef HD74_PRIVATE_NATIVE
/* The live store header supplies mstruct.h, which has no include guard. */
#include "hd_player_store.h"
#else
#include "mstruct.h"
#endif
#include "hollowdeep_learning.h"
#include <limits.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

extern void print(int fd, const char *format, ...);
extern void broadcast_rom(int fd, int room_number, const char *format, ...);
extern void free_obj(object *item);
#ifndef HD74_PRIVATE_NATIVE
extern int save_ply(char *name, creature *player);
#endif
extern struct {
    char *splstr;
    int splno;
    int (*splfn)();
} spllist[];

/* The saved scroll magicpower is a one-based spell ID, not a table index. */
static const char *scroll_spell(const creature *player, const object *item,
                                int *spell_id)
{
    size_t i, capacity = sizeof(player->spells) * 8;
    int power = item->magicpower;
    if (power < 1 || (size_t)power > capacity) return NULL;
    *spell_id = power - 1;
    for (i = 0; i <= capacity && spllist[i].splno != -1; i++) {
        if (spllist[i].splno == *spell_id && spllist[i].splstr &&
            spllist[i].splstr[0] && spllist[i].splfn)
            return spllist[i].splstr;
    }
    return NULL;
}

static int visible(const creature *player, const object *item)
{
    return F_ISSET(player, PDINVI) || !F_ISSET(item, OINVIS);
}

static int equipped(const creature *player, const object *item)
{
    int i;
    for (i = 0; i < MAXWEAR; i++)
        if (player->ready[i] == item) return 1;
    return 0;
}

/* Refuse a damaged list before any traversal that could loop indefinitely. */
static int valid_inventory(const creature *player)
{
    const otag *slow = player->first_obj, *fast = player->first_obj, *tag;
    while (fast && fast->next_tag) {
        slow = slow->next_tag;
        fast = fast->next_tag->next_tag;
        if (slow == fast) return 0;
    }
    for (tag = player->first_obj; tag; tag = tag->next_tag)
        if (!tag->obj) return 0;
    return 1;
}

static const char *restriction(const creature *player, const object *item)
{
    const otag *tag;
    int references = 0;
    int class_number = player->class;
    if (F_ISSET(player, PBLIND)) return "you are blind";
    if (equipped(player, item)) return "remove it from your equipment first";
    if (item->parent_crt != player || item->parent_obj || item->parent_rom)
        return "its inventory location could not be verified";
    for (tag = player->first_obj; tag; tag = tag->next_tag)
        if (tag->obj == item) references++;
    if (references != 1) return "its inventory could not be verified";
    if (item->first_obj) return "remove its contents first";
    if ((F_ISSET(item, OGOODO) && player->alignment < -100) ||
        (F_ISSET(item, OEVILO) && player->alignment > 100))
        return "your alignment prevents its use";
    if (F_ISSET(item, OPLDGK) &&
        (BOOL(F_ISSET(item, OKNGDM)) != BOOL(F_ISSET(player, PKNGDM))))
        return "your kingdom allegiance prevents its use";
    if (F_ISSET(item, OCLSEL) && class_number < CARETAKER &&
        (class_number < ASSASSIN ||
         (size_t)(OCLSEL + class_number) >= sizeof(item->flags) * 8 ||
         !F_ISSET(item, OCLSEL + class_number)))
        return "your class prevents its use";
    return NULL;
}

static void item_name(const object *item, char name[81])
{
    memcpy(name, item->name, sizeof(item->name));
    name[sizeof(item->name)] = '\0';
}

/* Match the native inventory keyword/number rules, including non-scrolls. */
static otag **selected_link(creature *player, char *keyword, int number)
{
    otag **link = &player->first_obj;
    int matches = 0;
    while (*link) {
        object *item = (*link)->obj;
        if (visible(player, item) && EQUAL(item, keyword) && ++matches == number)
            return link;
        link = &(*link)->next_tag;
    }
    return NULL;
}

static object *selected_equipment(const creature *player, char *keyword, int number)
{
    int i, matches = 0;
    for (i = 0; i < MAXWEAR; i++) {
        object *item = player->ready[i];
        if (item && visible(player, item) && EQUAL(item, keyword) &&
            ++matches == number)
            return item;
    }
    return NULL;
}

/* 0 = confirmed, 1 = definite failure, 2 = uncertain; never infer a commit. */
static int persist_learning(creature *player)
{
#ifdef HD74_PRIVATE_NATIVE
    int result = hd_store_save_live_player(player->name, player);
    if (result == HD_STORE_OK) return 0;
    if (result == HD_STORE_UNCERTAIN) return 2;
    return 1;
#else
    /* Portable original-engine kits expose only save_ply's zero/nonzero
     * result. Production uses the native transactional store above. */
    return save_ply(player->name, player) == 0 ? 0 : 1;
#endif
}

int hd_study(creature *player, cmd *command)
{
    creature before;
    object *item;
    otag **link, *selected, *next;
    const char *spell_name, *blocked;
    char name[81];
    int spell_id = -1, save_status;

    if (!player || player->type != PLAYER) return 0;
    if (!command || command->num != 2 || !command->str[1][0] ||
        strnlen(command->str[1], sizeof(command->str[1])) == sizeof(command->str[1])) {
        print(player->fd, "Usage: study <scroll> [number] (or learn).\n");
        return 0;
    }
    if (command->val[1] < 1 || command->val[1] > INT_MAX) {
        print(player->fd, "Choose a scroll number starting at 1.\n");
        return 0;
    }
    if (F_ISSET(player, PBLIND)) {
        print(player->fd, "You cannot study a scroll while blind.\n");
        return 0;
    }
    if (!valid_inventory(player)) {
        print(player->fd, "Your inventory could not be verified. No scroll was used.\n");
        return 0;
    }
    link = selected_link(player, command->str[1], (int)command->val[1]);
    if (!link) {
        item = selected_equipment(player, command->str[1], (int)command->val[1]);
        if (item && item->type == SCROLL)
            print(player->fd, "Remove that scroll from your equipment first, then study it.\n");
        else if (item)
            print(player->fd, "That is not a scroll.\n");
        else
            print(player->fd, "You do not have that carried scroll.\n");
        return 0;
    }
    selected = *link;
    item = selected->obj;
    if (item->type != SCROLL) {
        print(player->fd, "That is not a scroll.\n");
        return 0;
    }
    spell_name = scroll_spell(player, item, &spell_id);
    if (!spell_name) {
        print(player->fd, "That scroll does not contain a valid learnable spell. It was not used.\n");
        return 0;
    }
    if (S_ISSET(player, spell_id)) {
        print(player->fd, "You already know %s. You keep the scroll.\n", spell_name);
        return 0;
    }
    blocked = restriction(player, item);
    if (blocked) {
        print(player->fd, "You cannot study that scroll: %s. The scroll was not used.\n", blocked);
        return 0;
    }
    /* Keep the exact object/tag alive while the combined spell+inventory
     * character snapshot is saved. Nothing has been announced or freed. */
    before = *player;
    next = selected->next_tag;
    *link = next;
    selected->next_tag = NULL;
    item->parent_crt = NULL;
    F_CLR(player, PHIDDN);
    S_SET(player, spell_id);
    save_status = persist_learning(player);
    if (save_status == 1) {
        *player = before;
        selected->next_tag = next;
        *link = selected;
        item->parent_crt = player;
        print(player->fd, "Learning could not be saved. Your scroll and known spells are unchanged.\n");
        return 0;
    }

    item_name(item, name);
    free_obj(item);
    free(selected);
    if (save_status == 2) {
        /* The store may have published the new snapshot. Do not roll back
         * or permit another command; reconnect resolves the saved result. */
        print(player->fd, "Learning could not be confirmed. Reconnect to check your saved spells and inventory.\n");
        return DISCONNECT;
    }
    print(player->fd, "You learn the %s spell.\n", spell_name);
    print(player->fd, "%s disintegrates. Your learning has been saved.\n", name);
    broadcast_rom(player->fd, player->rom_num, "%s studies %s.", player->name, name);
    return 0;
}

int hd_scrolls(creature *player, cmd *command)
{
    const otag *tag;
    int count = 0, spell_id;
    (void)command;
    if (!player || player->type != PLAYER) return 0;
    if (!valid_inventory(player)) {
        print(player->fd, "Your inventory could not be verified. No scrolls were inspected.\n");
        return 0;
    }
    print(player->fd, "YOUR CARRIED SCROLLS\n");
    for (tag = player->first_obj; tag; tag = tag->next_tag) {
        const object *item = tag->obj;
        const char *spell_name, *blocked;
        char name[81];
        if (item->type != SCROLL || !visible(player, item)) continue;
        count++;
        item_name(item, name);
        spell_name = scroll_spell(player, item, &spell_id);
        if (!spell_name) {
            print(player->fd, "  %s -> [invalid spell; keep for staff inspection]\n", name);
            continue;
        }
        if (S_ISSET(player, spell_id)) {
            print(player->fd, "  %s -> %s [already learned; scroll preserved]\n", name, spell_name);
            continue;
        }
        blocked = restriction(player, item);
        if (blocked)
            print(player->fd, "  %s -> %s [restricted: %s]\n", name, spell_name, blocked);
        else
            print(player->fd, "  %s -> %s [available to learn]\n", name, spell_name);
    }
    if (!count) print(player->fd, "You have no visible carried scrolls.\n");
    print(player->fd, "Use study <scroll keyword> [number], or learn. Numbers count all visible carried items matching that keyword.\n");
    print(player->fd, "Remove equipped scrolls first. Learning a spell does not remove its casting requirements.\n");
    return 0;
}
