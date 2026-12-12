/* Appended to the generated elemental boss table by the release adapter. */
static int hd_elemental_loot_kind(const creature *boss, const creature *killer)
{
    const etag *contribution;
    unsigned int i;

    if (!boss || !killer || boss->type != MONSTER || killer->type != PLAYER ||
        killer->class >= CARETAKER || killer->hpcur < 1 || !boss->parent_rom ||
        killer->parent_rom != boss->parent_rom || !F_ISSET(boss, MPERMT) ||
        F_ISSET(boss, MTRADE) || F_ISSET(boss, MDMFOL)) return -1;
    for (i = 0; i < sizeof hd_elemental_bosses / sizeof hd_elemental_bosses[0]; i++) {
        if (boss->parent_rom->rom_num != hd_elemental_bosses[i].room ||
            strcmp(boss->name, hd_elemental_bosses[i].boss)) continue;
        for (contribution = boss->first_enm; contribution; contribution = contribution->next_tag)
            if (contribution->damage > 0 && !strcmp(contribution->enemy, killer->name)) return (int)i;
        break;
    }
    return -1;
}

static int hd_elemental_scroll(object *scroll, int kind, int roll)
{
    const struct hd_elemental_boss *entry;

    if (kind < 0 || (unsigned int)kind >= sizeof hd_elemental_bosses / sizeof hd_elemental_bosses[0] ||
        roll < 1 || roll > 5) return 0;
    entry = &hd_elemental_bosses[kind];
    memset(scroll, 0, sizeof *scroll);
    snprintf(scroll->name, sizeof scroll->name, "scroll of %s", entry->spell);
    snprintf(scroll->description, sizeof scroll->description, "A rare scroll inscribed with %s.", entry->spell);
    strcpy(scroll->key[0], entry->spell);
    strcpy(scroll->key[1], "scroll");
    scroll->magicpower = entry->spell_id + 1;
    scroll->magicrealm = entry->realm;
    scroll->type = SCROLL;
    scroll->weight = 1;
    scroll->shotsmax = scroll->shotscur = 1;
    return 1;
}
