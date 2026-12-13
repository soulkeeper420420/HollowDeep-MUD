/* Personal quest views over the existing Chronicle and bounty records.
 * This include belongs at the end of hollowdeep.c, after its static catalog
 * and loaders. It introduces no new ledger, reward or serialized field.
 */
#ifdef HD_JOURNAL_BOUNTIES
#include "hollowdeep_bounty.h"
#endif

/* Read the same bounded HOLLOWDEEP 1 records as load_journal(), without its
 * directory-creation path. Open the existing parent first so a replacement
 * or missing directory cannot redirect a read or cause mkdir indirectly.
 * There is no second copy of progress and no migration or repair on read.
 */
static int journal_read(creature *player, struct hd_state *state, int kista)
{
    struct stat st;
    char path[HD_PATH_BYTES], magic[16], extra;
    unsigned version, i, j, room_number, mask = kista ? 1U : HD_ALL_QUESTS;
    int directory, fd, saved_errno, ok;
    FILE *file;
    memset(state, 0, sizeof(*state));
    if (!state_path(player, kista ? "kista" : "journal", path, sizeof path)) return 0;
    directory = open(HOLLOWDEEP_DATA_DIR, O_RDONLY | O_NOFOLLOW | O_DIRECTORY);
    if (directory < 0) return errno == ENOENT;
    fd = openat(directory, path + strlen(HOLLOWDEEP_DATA_DIR) + 1, O_RDONLY | O_NOFOLLOW | O_NONBLOCK);
    saved_errno = errno;
    close(directory);
    if (fd < 0) return saved_errno == ENOENT;
    if (fstat(fd, &st) < 0 || !S_ISREG(st.st_mode) || st.st_size > 4096) { close(fd); return 0; }
    file = fdopen(fd, "r");
    if (!file) { close(fd); return 0; }
    if (fscanf(file, "%15s %u %u %u %u", magic, &version, &state->accepted,
               &state->claimed, &state->room_count) != 5 || strcmp(magic, "HOLLOWDEEP") || version != 1 ||
        state->room_count > HD_MAX_ROOMS || (state->accepted & ~mask) ||
        (state->claimed & ~mask) || (state->claimed & ~state->accepted)) { fclose(file); return 0; }
    for (i = 0; i < state->room_count; ++i) {
        if (fscanf(file, "%u", &room_number) != 1 || room_number < 1 || room_number > 32767) {
            fclose(file); return 0;
        }
        for (j = 0; j < i; ++j) if (state->rooms[j] == room_number) { fclose(file); return 0; }
        state->rooms[i] = room_number;
    }
    if (fscanf(file, " %c", &extra) != EOF || ferror(file)) { fclose(file); return 0; }
    ok = fclose(file) == 0;
    return ok && (!kista || (state->room_count <= 1 &&
        (!state->room_count || (state->accepted && state->rooms[0] == HD_KISTA_LOOKOUT)) &&
        (!state->claimed || state->room_count == 1)));
}

/* Use fullstr rather than truncated native argument fields. Only these
 * bounded command/ID tokens can reach the underlying bounty read handler.
 */
static int journal_words(const cmd *command, char tokens[3][25])
{
    const unsigned char *p = (const unsigned char *)command->fullstr;
    unsigned count = 0, length;
    if (strnlen(command->fullstr, sizeof command->fullstr) == sizeof command->fullstr) return -1;
    while (*p) {
        while (*p == ' ') ++p;
        if (!*p) break;
        if (count == 3) return -1;
        length = 0;
        while (*p && *p != ' ') {
            unsigned char value = *p++;
            if (length == 24 || !((value >= 'a' && value <= 'z') ||
                (value >= 'A' && value <= 'Z') ||
                (value >= '0' && value <= '9') || value == '-')) return -1;
            tokens[count][length++] = (char)tolower(value);
        }
        tokens[count++][length] = 0;
    }
    return (int)count;
}

static void journal_help(creature *player)
{
    print(player->fd, "QUEST JOURNAL (alias: hjournal)\n");
    print(player->fd, "journal | journal active | journal available\n");
    print(player->fd, "journal info <id> | journal hint <id>\n");
    print(player->fd, "journal completed | journal bounty | journal help\n");
    print(player->fd, "Read your saved objectives, requirements, hints and completed badges.\n");
    print(player->fd, "The journal is personal and never accepts or claims work for you.\n");
    print(player->fd, "Use the displayed hquest or bounty commands to act.\n");
}

static void journal_unavailable(creature *player, int kista)
{
    print(player->fd, "%s progress could not be read. Ask staff to check it; no progress was changed.\n",
          kista ? "Kista Expedition" : "Chronicle");
}

static void journal_chronicle(creature *player, const struct hd_state *state,
                              int index, int hint)
{
    const struct hd_quest *quest = &QUESTS[index];
    unsigned bit = 1U << index, level = (unsigned char)player->level;
    unsigned places = state->room_count < quest->rooms ? state->room_count : quest->rooms;
    unsigned missing_places = quest->rooms - places;
    unsigned missing_levels = level < quest->level ? quest->level - level : 0;
    int claimed = (state->claimed & bit) != 0;
    int accepted = (state->accepted & bit) != 0;
    const char *status = claimed ? "COMPLETED" : !accepted ? "AVAILABLE" :
        (!missing_places && !missing_levels) ? "READY TO CLAIM" : "ACTIVE";
    print(player->fd, "%s - %s [%s]\n", quest->id, quest->title, status);
    print(player->fd, "  Reward: %s badge (cosmetic).\n", quest->badge);
    if (claimed) {
        print(player->fd, "  This badge is already yours. It can be claimed only once.\n");
        return;
    }
    print(player->fd, "  Progress: %u/%u places; level %u/%u.\n",
          places, quest->rooms, level, quest->level);
    print(player->fd, "  Remaining for completion: %u places; %u levels.\n",
          missing_places, missing_levels);
    if (!accepted) print(player->fd, "  Next: hquest accept %s.\n", quest->id);
    else if (!missing_places && !missing_levels)
        print(player->fd, "  Next: hquest claim %s.\n", quest->id);
    else if (missing_places) print(player->fd, "  Next: explore new rooms and use hquest survey.\n");
    else print(player->fd, "  Next: hclass progress, then train at your class's trainer.\n");
    if (hint) {
        print(player->fd, "  Hint: surveys are shared across your Chronicles; each real room counts once.\n");
        if (!accepted)
            print(player->fd, "  You may accept before reaching the completion level; earlier surveys still count.\n");
        if (missing_levels)
            print(player->fd, "  Use hclass trainer to check your training location and requirements.\n");
        if (accepted && !missing_places && !missing_levels)
            print(player->fd, "  A Chronicle badge can be claimed from your current room.\n");
    }
}

static void journal_kista(creature *player, const struct hd_state *state, int hint)
{
    const char *status = state->claimed ? "COMPLETED" : state->room_count ? "READY TO CLAIM" :
        state->accepted ? "ACTIVE" : "AVAILABLE";
    print(player->fd, HD_KISTA_QUEST " - Kista Expedition [%s]\n", status);
    print(player->fd, "  Reward: " HD_KISTA_BADGE " badge (cosmetic).\n");
    if (state->claimed) {
        print(player->fd, "  You recovered and returned the survey pennant. The badge is already yours.\n");
    } else if (state->room_count) {
        print(player->fd, "  Objective complete: pennant recovered. Return to Kista Stables.\n");
        print(player->fd, "  Next: hquest claim " HD_KISTA_QUEST " at the stables.\n");
        if (hint) print(player->fd, "  Hint: return to the trailhead, then go up to Kista Stables.\n");
    } else if (state->accepted) {
        print(player->fd, "  Objective: recover the missing pennant at the Old Survey Lookout.\n");
        print(player->fd, "  Next: hquest recover " HD_KISTA_QUEST " at the lookout.\n");
        if (hint) print(player->fd, "  Hint: go down from Kista Stables; the ridge and stream routes reach the lookout.\n");
    } else {
        print(player->fd, "  Accept at Kista Stables or the trailhead.\n");
        print(player->fd, "  Next: hquest accept " HD_KISTA_QUEST ".\n");
        if (hint) print(player->fd, "  Hint: the trailhead is down from Kista Stables.\n");
    }
}

static int journal_bounty(creature *player, const char *action, const char *id)
{
#ifdef HD_JOURNAL_BOUNTIES
    cmd delegated;
    memset(&delegated, 0, sizeof delegated);
    delegated.num = id ? 3 : action ? 2 : 1;
    delegated.val[0] = delegated.val[1] = delegated.val[2] = 1;
    strcpy(delegated.str[0], "bounty");
    if (action) snprintf(delegated.str[1], sizeof delegated.str[1], "%s", action);
    if (id) snprintf(delegated.str[2], sizeof delegated.str[2], "%s", id);
    snprintf(delegated.fullstr, sizeof delegated.fullstr, "bounty%s%s%s%s",
             action ? " " : "", action ? action : "", id ? " " : "", id ? id : "");
    return hd_bounty(player, &delegated);
#else
    (void)action;
    (void)id;
    print(player->fd, "Bounty service is unavailable in this build. Chronicle and Kista progress remain available.\n");
    return 0;
#endif
}

int hd_journal(creature *player, cmd *command)
{
    char tokens[3][25], path[HD_PATH_BYTES];
    const char *action;
    int words, index, i, shown, kista_ok, chronicle_ok, result;
    struct hd_state chronicles, kista;
    if (!player || player->type != PLAYER || player->fd < 0 || player->fd >= PMAX || !command) return 0;
    if (!state_path(player, "journal", path, sizeof path)) {
        print(player->fd, "The quest journal is unavailable for this character.\n");
        return 0;
    }
    words = journal_words(command, tokens);
    if (words < 1 || (strcmp(tokens[0], "journal") && strcmp(tokens[0], "hjournal"))) goto usage;
    action = words == 1 ? "active" : tokens[1];
    if (!strcmp(action, "help") && words == 2) goto usage;
    if (!strcmp(action, "bounty") && words == 2) return journal_bounty(player, NULL, NULL);
    if ((!strcmp(action, "info") || !strcmp(action, "hint")) && words == 3) {
        int hint = !strcmp(action, "hint");
        index = quest_index(tokens[2]);
        if (index >= 0) {
            if (!journal_read(player, &chronicles, 0)) journal_unavailable(player, 0);
            else journal_chronicle(player, &chronicles, index, hint);
            return 0;
        }
        if (!strcmp(tokens[2], HD_KISTA_QUEST)) {
            if (!journal_read(player, &kista, 1)) journal_unavailable(player, 1);
            else journal_kista(player, &kista, hint);
            return 0;
        }
#ifdef HD_JOURNAL_BOUNTIES
        result = journal_bounty(player, "info", tokens[2]);
        if (result == DISCONNECT) return result;
        if (hint)
            print(player->fd, "Hunting hint: use bounty active to check your accepted target; contribute damage in its region and remain alive in the target's room.\n");
        return result;
#else
        print(player->fd, "Unknown Chronicle or expedition ID. Use journal available or journal completed to find one.\n");
        return journal_bounty(player, "info", tokens[2]);
#endif
    }
    if (words > 2 || (strcmp(action, "active") && strcmp(action, "available") && strcmp(action, "completed"))) goto usage;
    print(player->fd, "QUEST JOURNAL / %s / %s\n", player->name, action);
    chronicle_ok = journal_read(player, &chronicles, 0);
    kista_ok = journal_read(player, &kista, 1);
    shown = 0;
    if (!chronicle_ok) journal_unavailable(player, 0);
    else {
        print(player->fd, "CHRONICLES\n");
        for (i = 0; i < HD_QUEST_COUNT; ++i) {
            unsigned bit = 1U << i;
            int matches = !strcmp(action, "completed") ? (chronicles.claimed & bit) != 0 :
                !strcmp(action, "available") ? (chronicles.accepted & bit) == 0 :
                (chronicles.accepted & bit) && !(chronicles.claimed & bit);
            if (matches) { journal_chronicle(player, &chronicles, i, 0); ++shown; }
        }
        if (!shown) print(player->fd, "  No %s Chronicles.\n", action);
    }
    if (!kista_ok) journal_unavailable(player, 1);
    else {
        int matches = !strcmp(action, "completed") ? kista.claimed != 0 :
            !strcmp(action, "available") ? !kista.accepted : kista.accepted && !kista.claimed;
        print(player->fd, "KISTA EXPEDITION\n");
        if (matches) journal_kista(player, &kista, 0);
        else print(player->fd, "  No %s Kista Expedition.\n", action);
    }
    if (!strcmp(action, "active") || !strcmp(action, "completed")) {
        result = journal_bounty(player, !strcmp(action, "active") ? "active" : "history", NULL);
        if (result == DISCONNECT) return result;
    } else print(player->fd, "Regional offers: journal bounty.\n");
    if (!strcmp(action, "completed"))
        print(player->fd, "Chronicles record completed badges without dates; bounty history retains its latest five dated claims.\n");
    print(player->fd, "journal active | journal available | journal completed | journal info <id> | journal hint <id>\n");
    return 0;
usage:
    journal_help(player);
    return 0;
}
