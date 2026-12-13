
/* Only inspect the requesting character's own session. */
int hd_effect(creature *p, cmd *command)
{
    static const char *const wards[] = {
        "resist-earth", "resist-shock", "fireshield", "mirror-images",
        "reflect-magic", NULL, "resist-void", "mana-shield", "shadowcloak"
    };
    static const struct {int flag, timer; const char *name;} spells[] = {
        {PBLESS,LT_BLESS,"bless"}, {PLIGHT,LT_LIGHT,"light"},
        {PPROTE,LT_PROTE,"protection"}, {PINVIS,LT_INVIS,"invisibility"},
        {PDINVI,LT_DINVI,"detect-invisible"}, {PDMAGI,LT_DMAGI,"detect-magic"},
        {PLEVIT,LT_LEVIT,"levitation"}, {PRFIRE,LT_RFIRE,"resist-fire"},
        {PFLYSP,LT_FLYSP,"fly"}, {PRMAGI,LT_RMAGI,"resist-magic"},
        {PKNOWA,LT_KNOWA,"know-aura"}, {PRCOLD,LT_RCOLD,"resist-cold"},
        {PBRWAT,LT_BRWAT,"breathe-water"}, {PSSHLD,LT_SSHLD,"earth-shield"},
        {PSILNC,LT_SILNC,"silence"}
    };
    int fd, count = 0;
    unsigned int i;
    long now, left;
    extra *state;
    if (!p || p->type != PLAYER || (fd = p->fd) < 0 || fd >= PMAX ||
        Ply[fd].ply != p || !(state = Ply[fd].extr)) return 0;
    if (command->num != 1) {
        print(fd, "Usage: effect\n");
        return 0;
    }
    update_ply(p);
    now = time(NULL);
    ANSI(fd, CYAN);
    print(fd, "ACTIVE EFFECTS\n");
    ANSI(fd, WHITE);
    for (i = 0; i < sizeof wards / sizeof wards[0]; ++i) {
        left = state->ward_until[i] - now;
        if (!wards[i] || left <= 0 || (i == 3 && state->images <= 0)) continue;
        ++count;
        print(fd, "  %-20s %ld seconds remaining", wards[i], left);
        if (i == 3) {
            ANSI(fd, GREEN);
            print(fd, "  %d/5 hits remaining", state->images);
            ANSI(fd, WHITE);
        } else if (i == 4) print(fd, "  1 spell remaining");
        print(fd, "\n");
    }
    for (i = 0; i < sizeof spells / sizeof spells[0]; ++i) {
        if (!F_ISSET(p, spells[i].flag)) continue;
        ++count;
        left = LT(p, spells[i].timer) - now;
        print(fd, "  %-20s ", spells[i].name);
        if (left > 0) print(fd, "%ld seconds remaining\n", left);
        else print(fd, "active\n");
    }
    if (!count) print(fd, "No active spell effects.\n");
    return 0;
}
