/* Native Oceancrest death reward. Called once before party reward distribution. */
struct coast_item {
    const char *name, *key;
    int slot, type, sides, plus, ac;
};

static const struct coast_item coast_common[] = {
    {"sailcloth cap", "cap", HEAD, ARMOR, 0, 0, 1},
    {"sand crab mitts", "mitts", HANDS, ARMOR, 0, 0, 2},
    {"driftwood cudgel", "cudgel", WIELD, BLUNT, 7, 1, 0},
    {"saltproof boots", "boots", FEET, ARMOR, 0, 0, 3},
    {"coastal cutlass", "cutlass", WIELD, SHARP, 8, 1, 0},
    {"reefscale sleeves", "sleeves", ARMS, ARMOR, 0, 0, 4},
    {"smuggler stiletto", "stiletto", WIELD, THRUST, 8, 2, 0},
    {"drowned mail", "mail", BODY, ARMOR, 0, 0, 6},
    {"stormfang hood", "hood", HEAD, ARMOR, 0, 0, 5},
    {"tideborn pike", "pike", WIELD, POLE, 10, 2, 0}
};
static const struct coast_item coast_rare[] = {
    {"moonpool band", "band", FINGER, ARMOR, 0, 0, 2},
    {"seaglass dagger", "dagger", WIELD, THRUST, 7, 2, 0},
    {"coral mantle", "mantle", BODY, ARMOR, 0, 0, 5},
    {"wreckwood maul", "maul", WIELD, BLUNT, 9, 3, 0},
    {"squall pendant", "pendant", NECK, ARMOR, 0, 0, 5}
};
static const struct coast_item coast_named[] = {
    {"Rustclaw shellguard", "shellguard", BODY, ARMOR, 0, 0, 4},
    {"Brinebelly charm", "charm", NECK, ARMOR, 0, 0, 3},
    {"Fangscale trident", "trident", WIELD, POLE, 9, 2, 0},
    {"Blacktide sabre", "sabre", WIELD, SHARP, 10, 3, 0},
    {"Saltwater Warden crown", "crown", HEAD, ARMOR, 0, 0, 5}
};

/* Require the original trail room, identity and a contributing player. */
static int coast_eligible(const creature *mob, const creature *killer)
{
    static const char *names[] = {
        "Wharf rat", "Sand crab", "Shoreline crawler", "Saltwater slime",
        "Coastal bandit", "Reef serpent", "Smuggler scout", "Drowned marauder",
        "Stormfang wolf", "Tideborn raider"
    };
    static const char *keys[] = {"rat","crab","crawler","slime","bandit",
        "serpent","scout","marauder","wolf","raider"};
    static const char *bosses[] = {"Rustclaw","Brinebelly","Fangscale",
        "Captain Blacktide","The Saltwater Warden"};
    static const char *bosskeys[] = {"rustclaw","brinebelly","fangscale","blacktide","warden"};
    const etag *hit;
    int i;
    if (!mob || !killer || mob->type != MONSTER || killer->type != PLAYER ||
        killer->class >= CARETAKER || killer->hpcur < 1 || !mob->parent_rom ||
        killer->parent_rom != mob->parent_rom || mob->level < 1 || mob->level > 10 ||
        mob->parent_rom->rom_num != 8919 + mob->level ||
        F_ISSET(mob, MDMFOL) || F_ISSET(mob, MTRADE) || F_ISSET(mob, MCHARM)) return 0;
    i = mob->level - 1;
    if (F_ISSET(mob, MPERMT)) {
        if (mob->level % 2 || strcmp(mob->name, bosses[i/2]) ||
            strcmp(mob->key[0], bosskeys[i/2])) return 0;
    } else if (strcmp(mob->name, names[i]) || strcmp(mob->key[0], keys[i])) return 0;
    for (hit = mob->first_enm; hit; hit = hit->next_tag)
        if (hit->damage > 0 && !strcmp(hit->enemy, killer->name)) return 1;
    return 0;
}

static int coast_reward(const creature *mob, int roll, object *item)
{
    const struct coast_item *choice;
    const char *grade;
    int i = mob->level - 1;
    if (i < 0 || i >= 10 || roll < 1 || roll > 100) return 0;
    if (F_ISSET(mob, MPERMT)) {
        if (!(i % 2)) return 0;
        choice = &coast_named[i/2];
        grade = "signature";
    } else if (roll <= 5) {
        choice = &coast_rare[i/2];
        grade = "rare";
    } else if (roll <= 25) {
        choice = &coast_common[i];
        grade = "trail";
    } else return 0;
    memset(item, 0, sizeof *item);
    strcpy(item->name, choice->name);
    strcpy(item->key[0], choice->key);
    strcpy(item->key[1], grade);
    strcpy(item->key[2], "oceancrest");
    snprintf(item->description, sizeof item->description,
             "Oceancrest %s gear recovered from %s.", grade, mob->name);
    item->wearflag = choice->slot;
    item->type = choice->type;
    item->armor = choice->ac;
    item->ndice = choice->sides ? 1 : 0;
    item->sdice = choice->sides;
    item->pdice = choice->plus;
    item->shotscur = item->shotsmax = 80 + 10 * mob->level;
    item->weight = choice->sides ? 3 : 1;
    return 1;
}

static void coast_drop(creature *mob, creature *killer)
{
    object reward, *copy;
    if (!coast_eligible(mob, killer) || !coast_reward(mob, mrand(1,100), &reward)) return;
    copy = malloc(sizeof *copy);
    if (!copy) return;
    *copy = reward;
    add_obj_crt(copy, mob);
}
