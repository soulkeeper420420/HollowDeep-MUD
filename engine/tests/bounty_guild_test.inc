/* Guild reads run through the real bounty dispatcher and its existing native
 * validator. All players, persisted records and template copies are synthetic. */
static void guild_record(unsigned reputation)
{
    struct hd_bounty_record *state = &disk[0].record;
    unsigned i;
    memset(state, 0, sizeof *state);
    if (reputation) {
        state->revision = reputation + 1;
        state->completed = state->reputation = reputation;
        state->last_claim[0] = 20001;
        state->history_count = reputation < HD_BOUNTY_HISTORY ? reputation : HD_BOUNTY_HISTORY;
        for (i = 0; i < state->history_count; ++i) {
            state->history_id[i] = 1;
            state->history_day[i] = 20001 - 2 * i;
        }
    }
    CHECK(hd_bounty_record_valid(state));
}

static void guild_template(unsigned index)
{
    static const int ids[] = {17, 40, 322, 502, 218, 219, 154, 319, 331};
    static const char *const names[] = {
        "giant rat", "sewer rat", "goblin", "goblin guard", "alligator",
        "crocodile", "the crypt keeper", "pirate captain", "paranoid wizard"
    };
    CHECK(index < 9);
    memset(&template_record, 0, sizeof template_record);
    template_expected_id = ids[index];
    strcpy(template_record.name, names[index]);
    template_record.type = MONSTER;
    template_record.level = 7;
    template_record.hpmax = 321;
    template_record.hpcur = 1;
    F_SET(&template_record, MMAGIC);
    F_SET(&template_record, MPOISS);
    F_SET(&template_record, MRMAGI);
}

static void test_guild_membership_and_services(void)
{
    struct hd_bounty_record before;
    unsigned previous, i;
    char merchant[65536], expected[80];
    static const struct { unsigned reputation; const char *rank; } ranks[] = {
        {0, "Novice"}, {9, "Novice"}, {10, "Tracker"}, {30, "Hunter"},
        {75, "Veteran"}, {150, "Warden"}
    };
    reset();
    at(&hero, 2);
    command(&hero, "bounty guild");
    CHECK(strstr(output, "Applicant - claim any contract for your charter"));
    CHECK(strstr(output, "Guild dispatch") && strstr(output, "bounty services"));
    command(&hero, "bounty services");
    CHECK(strstr(output, "Town Square [You are here]") && strstr(output, "Oceancrest Memorial Fountain") &&
          strstr(output, "Kista Stables and Exercise Yard"));
    CHECK(strstr(output, "Dossiers: locked until your first successful bounty claim"));
    CHECK(!writes && !template_loads && !disk[0].record.completed);
    ready_daily();
    command(&hero, "bounty claim");
    CHECK(strstr(output, "Hunter's Guild charter earned!"));
    before = disk[0].record;
    previous = writes;
    reconnect(&hero);
    hero.level = 1;
    command(&hero, "bounty guild");
    CHECK(strstr(output, "Chartered Novice"));
    CHECK(writes == previous && !memcmp(&before, &disk[0].record, sizeof before));
    hero.level = 60;
    clock_now += 2 * 86400L;
    ready_daily();
    command(&hero, "bounty claim");
    CHECK(disk[0].record.completed == 2 && !strstr(output, "charter earned!"));

    for (i = 0; i < sizeof ranks / sizeof ranks[0]; ++i) {
        guild_record(ranks[i].reputation);
        previous = writes;
        command(&hero, "bounty guild");
        snprintf(expected, sizeof expected, "Chartered %s | %u reputation", ranks[i].rank, ranks[i].reputation);
        CHECK(strstr(output, ranks[i].reputation ? expected : "Applicant") && writes == previous);
    }
    guild_record(9);
    command(&hero, "bounty services");
    CHECK(strstr(output, "Tracker (10 reputation; 1 more needed)"));
    guild_record(10);
    at(&hero, 200);
    command(&hero, "bounty services");
    CHECK(strstr(output, "Dossiers: unlocked. Visit a Guild desk"));
    at(&hero, 1000);
    guild_record(30);
    disk[0].record.local.earned[0] = 10;
    disk[0].record.local.earned[1] = 20;
    disk[0].record.redeemed = 1;
    before = disk[0].record;
    previous = writes;
    command(&hero, "bounty merchant");
    strcpy(merchant, output);
    command(&hero, "bounty services");
    CHECK(strstr(output, "Dossiers: ready at the Oceancrest Guild desk"));
    CHECK(strstr(output, merchant));
    CHECK(strstr(output, "[lantern] 10 required - claimed"));
    CHECK(strstr(output, "[havenring] 20 required - locked"));
    CHECK(strstr(output, "[saltwatch] 10 required - available"));
    CHECK(strstr(output, "[tidering] 20 required - available"));
    CHECK(strstr(output, "[trailguard] 10 required - locked"));
    CHECK(strstr(output, "[ridgering] 20 required - locked"));
    CHECK(writes == previous && !memcmp(&before, &disk[0].record, sizeof before));
    CHECK(!template_loads);
    puts("PASS: earned Guild membership, first successful claim announcement, existing ranks and unchanged six outfitter rewards");
}

static void test_guild_dossier_access_and_facts(void)
{
    struct hd_bounty_record before;
    static const int branch_rooms[] = {2, 1000, 2002};
    unsigned i;
    char line[80];
    reset();
    at(&hero, 2);
    guild_template(0);
    command(&hero, "bounty dossier mansion-rats");
    CHECK(strstr(output, "Claim your first bounty") && !template_loads);
    guild_record(9);
    command(&hero, "bounty dossier mansion-rats");
    CHECK(strstr(output, "require Tracker (10 reputation; 1 more needed)") && !template_loads);
    guild_record(10);
    at(&hero, 200);
    command(&hero, "bounty dossier mansion-rats");
    CHECK(strstr(output, "Visit a Hunter's Guild desk") && strstr(output, "Town Square") &&
          strstr(output, "Oceancrest Memorial Fountain") && strstr(output, "Kista Stables"));
    CHECK(!template_loads);
    before = disk[0].record;
    /* Read-only archives remain available through clock outages and remort,
     * and all branches can inspect all contracts regardless of rotation. */
    clock_now = 0;
    hero.level = 1;
    for (i = 0; i < 3; ++i) {
        at(&hero, branch_rooms[i]);
        command(&hero, "bounty dossier mansion-rats");
        CHECK(strstr(output, "HUNTER'S GUILD / DOSSIER"));
        CHECK(strstr(output, "Template level: 7 | Maximum HP: 321"));
    }
    for (i = 0; i < 9; ++i) {
        guild_template(i);
        snprintf(line, sizeof line, "bounty dossier %s", contract_ids[i]);
        command(&hero, line);
        CHECK(strstr(output, contract_ids[i]) && strstr(output, template_record.name));
        CHECK(strstr(output, "poisoning attacks") && strstr(output, "spellcasting") && strstr(output, "magic resistance"));
        CHECK(!strstr(output, "energy drain") && !strstr(output, "breath weapon"));
    }
    CHECK(template_loads == 12 && template_frees == 12);
    guild_template(0);
    template_record.level = 12;
    template_record.hpmax = 456;
    memset(template_record.flags, 0, sizeof template_record.flags);
    command(&hero, "bounties dossier mansion-rats");
    CHECK(strstr(output, "Template level: 12 | Maximum HP: 456"));
    CHECK(strstr(output, "no listed combat flags are set") && !strstr(output, "spellcasting"));
    CHECK(template_loads == 13 && template_frees == 13);
    CHECK(!writes && !memcmp(&before, &disk[0].record, sizeof before));
    CHECK(hero.gold == 1000 && hero.experience == 2000 && !disk[0].record.active_id);
    puts("PASS: Tracker and branch gates, all nine authoritative dossiers, refreshed facts, alias, no auto-accept or rewards");
}

static void test_guild_template_failures(void)
{
    struct hd_bounty_record before;
    unsigned i;
    for (i = 0; i < 8; ++i) {
        reset();
        guild_record(10);
        at(&hero, 2);
        guild_template(0);
        before = disk[0].record;
        switch (i) {
        case 0: template_read_failure = 1; break;
        case 1: template_read_failure = 2; break; /* allocated copy on error */
        case 2: template_read_failure = 3; break; /* success with no copy */
        case 3: template_record.type = PLAYER; break;
        case 4: template_record.level = 0; break;
        case 5: template_record.hpmax = 0; break;
        case 6: strcpy(template_record.name, "counterfeit rat"); break;
        case 7: memset(template_record.name, 'x', sizeof template_record.name); break;
        }
        command(&hero, "bounty dossier mansion-rats");
        CHECK(strstr(output, "cannot verify that target's template"));
        CHECK(!strstr(output, "Template level:") && !strstr(output, "Recorded combat traits:"));
        CHECK(template_loads == 1 && template_frees == (i == 0 || i == 2 ? 0U : 1U));
        CHECK(!writes && !memcmp(&before, &disk[0].record, sizeof before));
    }
    puts("PASS: failed, empty, mismatched and malformed templates fail closed; allocated copies are always freed");
}

static void test_guild_read_boundaries(void)
{
    static const char *const bad[] = {
        "bounty guild Hunter", "bounty services Hunter", "bounty dossier",
        "bounty dossier unknown", "bounty dossier mansion-rats Hunter",
        "bounty dossier mansion-rats\nclaim", "bounty dossier 1",
        "bounty guild join", "bounty services redeem", "bounty dossier mansion-rats-extra"
    };
    static const char *const views[] = {"bounty guild", "bounty services", "bounty dossier mansion-rats"};
    static const int roles[] = {HD_ROLE_PLAYER, HD_ROLE_MOD, HD_ROLE_ADMIN, HD_ROLE_OWNER, HD_ROLE_IMPLEMENTOR, -1};
    unsigned i, previous;
    struct hd_bounty_record before;
    creature impostor;
    reset();
    guild_record(10);
    at(&hero, 2);
    guild_template(0);
    before = disk[0].record;
    for (i = 0; i < sizeof bad / sizeof bad[0]; ++i) {
        command(&hero, bad[i]);
        CHECK(!template_loads && !writes && !memcmp(&before, &disk[0].record, sizeof before));
    }
    /* Existing bounty reads allow staff and dead characters to inspect their
     * own earned record. Dossiers preserve that policy without a rank bypass. */
    hero.class = CARETAKER;
    hero.hpcur = 0;
    for (i = 0; i < sizeof roles / sizeof roles[0]; ++i) {
        staff_role[hero.fd] = roles[i];
        command(&hero, "bounty guild");
        CHECK(strstr(output, "Chartered Tracker"));
        command(&hero, "bounty dossier mansion-rats");
        CHECK(strstr(output, "Template level: 7"));
        CHECK(!writes && last_output_fd == hero.fd);
    }
    guild_record(9);
    previous = template_loads;
    command(&hero, "bounty dossier mansion-rats");
    CHECK(strstr(output, "require Tracker") && template_loads == previous);
    guild_record(10);
    impostor = hero;
    previous = reads;
    command(&impostor, "bounty dossier mansion-rats");
    CHECK(!output[0] && reads == previous);
    transients[0].alias_crt = &beast;
    command(&hero, "bounty guild");
    CHECK(!output[0] && reads == previous);
    transients[0].alias_crt = NULL;
    previous = template_loads;
    fail_reads = 1;
    command(&hero, "bounty dossier mansion-rats");
    CHECK(strstr(output, "could not be read") && template_loads == previous);
    fail_reads = 0;
    disk[0].record.completed = 0;
    command(&hero, "bounty dossier mansion-rats");
    CHECK(strstr(output, "needs a host check") && template_loads == previous);
    for (i = 0; i < sizeof views / sizeof views[0]; ++i) {
        reset();
        guild_record(10);
        at(&hero, 2);
        fenced[hero.fd] = 1;
        CHECK(command(&hero, views[i]) == DISCONNECT);
        CHECK(reloads == 1 && !reads && !template_loads && !writes);
    }
    puts("PASS: private strict syntax, existing staff/dead read policy, no rank bypass, session/read/corruption and reload fences");
}
