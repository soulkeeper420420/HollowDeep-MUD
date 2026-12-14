/* Native names use the constants from mtype.h. */
struct hd_flag_entry { char category; unsigned bit; const char *name, *description; };
static const struct hd_flag_entry hd_catalog[] = {
    {'O', OPERMT, "OPERMT", "Permanent item (not yet taken)"},
    {'O', OHIDDN, "OHIDDN", "Hidden"},
    {'O', OINVIS, "OINVIS", "Invisible"},
    {'O', OSOMEA, "OSOMEA", "\"some\" prefix"},
    {'O', ODROPS, "ODROPS", "Don't add s on plural"},
    {'O', ONOPRE, "ONOPRE", "No prefix"},
    {'O', OCONTN, "OCONTN", "Container object"},
    {'O', OWTLES, "OWTLES", "Container of weightless holding"},
    {'O', OTEMPP, "OTEMPP", "Temporarily permanent"},
    {'O', OPERM2, "OPERM2", "Permanent INVENTORY item"},
    {'O', ONOMAG, "ONOMAG", "Mages cannot wear/use it"},
    {'O', OLIGHT, "OLIGHT", "Object serves as a light"},
    {'O', OGOODO, "OGOODO", "Usable only by good players"},
    {'O', OEVILO, "OEVILO", "Usable only by evil players"},
    {'O', OENCHA, "OENCHA", "Object enchanted"},
    {'O', ONOFIX, "ONOFIX", "Cannot be repaired"},
    {'O', OCLIMB, "OCLIMB", "Climbing gear"},
    {'O', ONOTAK, "ONOTAK", "Cannot be taken"},
    {'O', OSCENE, "OSCENE", "Part of room description/scenery"},
    {'O', OSIZE1, "OSIZE1", "Size, paired with OSIZE2 - 00 any, 01 small"},
    {'O', OSIZE2, "OSIZE2", "Size, paired with OSIZE1 - 10 medium, 11 large"},
    {'O', ORENCH, "ORENCH", "Random enchantment flag"},
    {'O', OCURSE, "OCURSE", "The item is cursed"},
    {'O', OWEARS, "OWEARS", "The item is being worn"},
    {'O', OUSEFL, "OUSEFL", "Can be used from the floor"},
    {'O', OCNDES, "OCNDES", "Container devours items"},
    {'O', ONOMAL, "ONOMAL", "Usable by only females"},
    {'O', ONOFEM, "ONOFEM", "Usable by only males"},
    {'O', ODDICE, "ODDICE", "damage based on object nds"},
    {'O', OPLDGK, "OPLDGK", "pledge players may only use"},
    {'O', OKNGDM, "OKNGDM", "object belongs to kingdom 0/1"},
    {'O', OCLSEL, "OCLSEL", "class selective weapon"},
    {'O', OASSNO, "OASSNO", "class selective: assassin"},
    {'O', OBARBO, "OBARBO", "class selective: barbarian"},
    {'O', OCLERO, "OCLERO", "class selective: cleric"},
    {'O', OFIGHO, "OFIGHO", "class selective: fighter"},
    {'O', OMAGEO, "OMAGEO", "class selective: mage"},
    {'O', OPALAO, "OPALAO", "class selective: paladin"},
    {'O', ORNGRO, "ORNGRO", "class selective: ranger"},
    {'O', OTHIEO, "OTHIEO", "class selective: thief"},
    {'O', OBARDO, "OBARDO", "class selective: bard"},
    {'O', OMONKO, "OMONKO", "class selective: monk"},
    {'O', ONSHAT, "ONSHAT", "weapon will never shatter"},
    {'O', OALCRT, "OALCRT", "weapon will always critical"},
    {'O', OLUCKY, "OLUCKY", "Item is a luck charm"},
    {'M', MPERMT, "MPERMT", "Permanent monster"},
    {'M', MHIDDN, "MHIDDN", "Hidden"},
    {'M', MINVIS, "MINVIS", "Invisible"},
    {'M', MTOMEN, "MTOMEN", "Man to men on plural"},
    {'M', MDROPS, "MDROPS", "Don't add s on plural"},
    {'M', MNOPRE, "MNOPRE", "No prefix"},
    {'M', MAGGRE, "MAGGRE", "Aggressive"},
    {'M', MGUARD, "MGUARD", "Guards treasure"},
    {'M', MBLOCK, "MBLOCK", "Blocks exits"},
    {'M', MFOLLO, "MFOLLO", "Monster follows attacker"},
    {'M', MFLEER, "MFLEER", "Monster flees"},
    {'M', MSCAVE, "MSCAVE", "Monster is a scavenger"},
    {'M', MMALES, "MMALES", "Sex == male"},
    {'M', MPOISS, "MPOISS", "Poisoner"},
    {'M', MUNDED, "MUNDED", "Undead"},
    {'M', MUNSTL, "MUNSTL", "Cannot be stolen from"},
    {'M', MPOISN, "MPOISN", "Poisoned"},
    {'M', MMAGIC, "MMAGIC", "Can cast spells"},
    {'M', MHASSC, "MHASSC", "Has already scavenged something"},
    {'M', MBRETH, "MBRETH", "Breath weapon"},
    {'M', MMGONL, "MMGONL", "Can only be harmed by magic"},
    {'M', MDINVI, "MDINVI", "Detect invisibility"},
    {'M', MENONL, "MENONL", "Can only be harmed by magic/ench.weapon"},
    {'M', MTALKS, "MTALKS", "Monster can talk interactively"},
    {'M', MUNKIL, "MUNKIL", "Monster cannot be harmed"},
    {'M', MNRGLD, "MNRGLD", "Monster has fixed amt of gold"},
    {'M', MTLKAG, "MTLKAG", "Becomes aggressive after talking"},
    {'M', MRMAGI, "MRMAGI", "Resist magic"},
    {'M', MBRWP1, "MBRWP1", "Breath type, paired with MBRWP2"},
    {'M', MBRWP2, "MBRWP2", "00 fire, 01 ice, 10 gas, 11 acid"},
    {'M', MENEDR, "MENEDR", "energy (exp) drain"},
    {'M', MKNGDM, "MKNGDM", "monster belongs to kingdom 0/1"},
    {'M', MPLDGK, "MPLDGK", "players can pledge to monster"},
    {'M', MRSCND, "MRSCND", "players can rescind to monster"},
    {'M', MDISEA, "MDISEA", "Monster causes disease"},
    {'M', MDISIT, "MDISIT", "Monster can dissolve items"},
    {'M', MPURIT, "MPURIT", "player can purchase from monster"},
    {'M', MTRADE, "MTRADE", "Monster trades items"},
    {'M', MPGUAR, "MPGUAR", "passive exit guard"},
    {'M', MGAGGR, "MGAGGR", "Monster aggro to good players"},
    {'M', MEAGGR, "MEAGGR", "Monster aggro to evil players"},
    {'M', MDEATH, "MDEATH", "Additional description on death"},
    {'M', MMAGIO, "MMAGIO", "Monster cast magic percent flag (prof 1)"},
    {'M', MRBEFD, "MRBEFD", "Monster resists stun only"},
    {'M', MNOCIR, "MNOCIR", "Monster cannot be circled"},
    {'M', MBLNDR, "MBLNDR", "Monster blinds"},
    {'M', MDMFOL, "MDMFOL", "Monster will follow DM"},
    {'M', MFEARS, "MFEARS", "Monster is fearful"},
    {'M', MSILNC, "MSILNC", "Monster is silenced"},
    {'M', MBLIND, "MBLIND", "Monster is blind"},
    {'M', MCHARM, "MCHARM", "Monster is charmed"},
    {'M', MMOBIL, "MMOBIL", "Mobile monster"},
    {'M', MROBOT, "MROBOT", "Logic Monster"},
    {'P', PBLESS, "PBLESS", "Bless spell"},
    {'P', PHIDDN, "PHIDDN", "Hidden"},
    {'P', PINVIS, "PINVIS", "Invisibility"},
    {'P', PNOBRD, "PNOBRD", "Don't show broadcasts"},
    {'P', PNOLDS, "PNOLDS", "Don't show long description"},
    {'P', PNOSDS, "PNOSDS", "Don't show short description"},
    {'P', PNORNM, "PNORNM", "Don't show room name"},
    {'P', PNOEXT, "PNOEXT", "Don't show exits"},
    {'P', PPROTE, "PPROTE", "Protection spell"},
    {'P', PNOAAT, "PNOAAT", "no auto attack for players"},
    {'P', PDMINV, "PDMINV", "DM Invisibility"},
    {'P', PNOCMP, "PNOCMP", "Non-compact"},
    {'P', PMALES, "PMALES", "Sex == male"},
    {'P', PHEXLN, "PHEXLN", "Hexline"},
    {'P', PWIMPY, "PWIMPY", "Wimpy mode"},
    {'P', PEAVES, "PEAVES", "Eavesdropping mode"},
    {'P', PPOISN, "PPOISN", "Poisoned"},
    {'P', PLIGHT, "PLIGHT", "Light spell cast"},
    {'P', PPROMP, "PPROMP", "Display status prompt"},
    {'P', PHASTE, "PHASTE", "Haste flag (for rangers)"},
    {'P', PDMAGI, "PDMAGI", "Detect magic"},
    {'P', PDINVI, "PDINVI", "Detect invisible"},
    {'P', PPRAYD, "PPRAYD", "Prayer activated"},
    {'P', PROBOT, "PROBOT", "Robot mode"},
    {'P', PPREPA, "PPREPA", "Prepared for trap"},
    {'P', PLEVIT, "PLEVIT", "Levitation"},
    {'P', PANSIC, "PANSIC", "Ansi Color"},
    {'P', PSPYON, "PSPYON", "Spying on someone"},
    {'P', PCHAOS, "PCHAOS", "Chaotic/!Lawful"},
    {'P', PREADI, "PREADI", "Reading a file"},
    {'P', PRFIRE, "PRFIRE", "Resisting fire"},
    {'P', PFLYSP, "PFLYSP", "Flying"},
    {'P', PRMAGI, "PRMAGI", "Resist magic"},
    {'P', PKNOWA, "PKNOWA", "Know alignment"},
    {'P', PNOSUM, "PNOSUM", "Nosummon flag"},
    {'P', PIGNOR, "PIGNOR", "Ignore all send"},
    {'P', PRCOLD, "PRCOLD", "Resist-cold flag"},
    {'P', PBRWAT, "PBRWAT", "Breathe water"},
    {'P', PSSHLD, "PSSHLD", "Earth / stone shield effect"},
    {'P', PPLDGK, "PPLDGK", "player pledge to a prince"},
    {'P', PKNGDM, "PKNGDM", "Pledge to prince 0/1"},
    {'P', PDISEA, "PDISEA", "Player is diseased"},
    {'P', PBLIND, "PBLIND", "Player is blind"},
    {'P', PFEARS, "PFEARS", "Player is fearful"},
    {'P', PSILNC, "PSILNC", "Player has been silenced"},
    {'P', PCHARM, "PCHARM", "Player is charmed"},
    {'P', PNLOGN, "PNLOGN", "No login messages sent"},
    {'P', PLECHO, "PLECHO", "Echo comms to sender"},
    {'P', PSECOK, "PSECOK", "Internal authorization state"},
    {'P', PAUTHD, "PAUTHD", "Internal authorization state"},
    {'P', PALIAS, "PALIAS", "DM is aliasing"},
    {'R', RSHOPP, "RSHOPP", "Shoppe"},
    {'R', RDUMPR, "RDUMPR", "Dump"},
    {'R', RPAWNS, "RPAWNS", "Pawn Shoppe"},
    {'R', RTRAIN, "RTRAIN", "Training class - four bits, DM numbers 4\u20137"},
    {'R', RREPAI, "RREPAI", "Repair Shoppe"},
    {'R', RDARKR, "RDARKR", "Room is dark always"},
    {'R', RDARKN, "RDARKN", "Room is dark at night"},
    {'R', RPOSTO, "RPOSTO", "Post office"},
    {'R', RNOKIL, "RNOKIL", "Safe room, no playerkilling"},
    {'R', RNOTEL, "RNOTEL", "Cannot teleport to this room"},
    {'R', RHEALR, "RHEALR", "Heal faster in this room"},
    {'R', RONEPL, "RONEPL", "1-player only inside"},
    {'R', RTWOPL, "RTWOPL", "2-players only inside"},
    {'R', RTHREE, "RTHREE", "3-players only inside"},
    {'R', RNOMAG, "RNOMAG", "No magic allowed in room"},
    {'R', RPTRAK, "RPTRAK", "Permanent tracks in room"},
    {'R', REARTH, "REARTH", "Earth realm"},
    {'R', RWINDR, "RWINDR", "Wind realm"},
    {'R', RFIRER, "RFIRER", "Fire realm"},
    {'R', RWATER, "RWATER", "Water realm"},
    {'R', RPLWAN, "RPLWAN", "Player-dependent monster wanders"},
    {'R', RPHARM, "RPHARM", "player harming room"},
    {'R', RPPOIS, "RPPOIS", "player poison room"},
    {'R', RPMPDR, "RPMPDR", "player mp drain room"},
    {'R', RPBEFU, "RPBEFU", "player befuddle room"},
    {'R', RNOLEA, "RNOLEA", "player can not be summon out"},
    {'R', RPLDGK, "RPLDGK", "player can pledge in room"},
    {'R', RRSCND, "RRSCND", "player can rescind in room"},
    {'R', RNOPOT, "RNOPOT", "no potion room"},
    {'R', RPMEXT, "RPMEXT", "Player magic spell extend"},
    {'R', RNOLOG, "RNOLOG", "No player login"},
    {'R', RELECT, "RELECT", "Election Booth"},
    {'R', RNDOOR, "RNDOOR", "Indoors"},
    {'X', XSECRT, "XSECRT", "Secret"},
    {'X', XINVIS, "XINVIS", "Invisible"},
    {'X', XLOCKD, "XLOCKD", "Locked"},
    {'X', XCLOSD, "XCLOSD", "Closed"},
    {'X', XLOCKS, "XLOCKS", "Lockable"},
    {'X', XCLOSS, "XCLOSS", "Closable"},
    {'X', XUNPCK, "XUNPCK", "Un-pickable lock"},
    {'X', XNAKED, "XNAKED", "Naked exit"},
    {'X', XCLIMB, "XCLIMB", "Climbing gear required to go up"},
    {'X', XREPEL, "XREPEL", "Climbing gear required to rappel"},
    {'X', XDCLIM, "XDCLIM", "Very difficult climb"},
    {'X', XFLYSP, "XFLYSP", "Must fly to go that way"},
    {'X', XFEMAL, "XFEMAL", "female only exit"},
    {'X', XMALES, "XMALES", "male only exit"},
    {'X', XPLDGK, "XPLDGK", "pledge player exit only"},
    {'X', XKNGDM, "XKNGDM", "exit for kingdom 0/1"},
    {'X', XNGHTO, "XNGHTO", "only open at night"},
    {'X', XDAYON, "XDAYON", "only open during day"},
    {'X', XPGUAR, "XPGUAR", "passive guarded exit"},
    {'X', XNOSEE, "XNOSEE", "Can not use / see exit"},
    {'X', XPLSEL, "XPLSEL", "Class selective exit"},
    {'X', XPASSN, "XPASSN", "Class selection - Assassin"},
    {'X', XPBARB, "XPBARB", "Class selection - Barbarian"},
    {'X', XPCLER, "XPCLER", "Class selection - Cleric"},
    {'X', XPFGHT, "XPFGHT", "Class selection - Fighter"},
    {'X', XPMAGE, "XPMAGE", "Class selection - Mage"},
    {'X', XPPALA, "XPPALA", "Class selection - Paladin"},
    {'X', XPRNGR, "XPRNGR", "Class selection - Ranger"},
    {'X', XPTHEF, "XPTHEF", "Class selection - Thief"},
    {'X', XPBARD, "XPBARD", "Class selection - Bard"},
    {'X', XPMONK, "XPMONK", "Class selection - Monk"},
    {'O', 64, "SOULBOUND", "Bound to the owner, protected from transfer and sale"},
    {'O', 65, "BIND_ON_EQUIP", "Binds on first deliberate equip"},
    {'O', 66, "NODROP", "Blocks dropping and container placement"},
    {'O', 67, "NOSELL", "Blocks pawn sales"},
    {'O', 68, "NOTRADE", "Blocks trading, gifts, theft and floor transfers"},
    {'O', 69, "QUEST_ITEM", "Protected quest marker without completion credit"},
    {'O', 70, "SET_PIECE", "Two or four distinct pieces improve AC"},
    {'O', 71, "SALVAGEABLE", "Reclaim metal scrap with salvage"},
    {'O', 72, "UNIQUE_EQUIP", "Only one equipped per name"},
    {'O', 73, "KEPT_ON_DEATH", "Keep equipped item on death"},
    {'M', 64, "NO_ELITE", "Disable natural elite promotion for a verified bounty template"},
    {'M', 65, "ELITE_FREQUENT", "Eligible wandering bounty spawns promote every fourth instead of eighth"},
    {'M', 66, "BOSS", "Template boss classification; prevents elite promotion stacking"},
    {'R', 64, "NO_ENTRY", "Block ordinary movement into this room; not a teleport or login restriction"},
    {'R', 65, "SANCTUARY", "Prevent reviewed native attacks, hostile spells and automatic combat turns"},
    {'R', 66, "NO_MOUNTS", "Require dismounted ordinary entry in a mount-aware native world"},
    {'X', 64, "NO_PASSAGE", "Block ordinary movement through this named exit in this room"},
    {'X', 65, "NO_MOUNTS", "Require dismounted ordinary travel through this direction"},
    {'P', 64, "MUTE_BONUS", "Mute XP and gold banners via hbonus alerts off"},
    {'P', 65, "MUTE_BOUNTY_PROGRESS", "Mute routine bounty progress via bounty alerts off; completion remains visible"}
};

#include "hd_flags.h"
#include "hd_item_flags.h"
#include <stddef.h>
#include <strings.h>
static int flag_contains(const char *text, const char *term)
{
    size_t length = strlen(term);
    for (; *text; text++) if (!strncasecmp(text, term, length)) return 1;
    return 0;
}

/* Active inspections stay local. Never look up a saved character by name. */
static const char *flag_target(creature *p, char category, const char *key)
{
    room *r = p->parent_rom;
    otag *o;
    ctag *m;
    xtag *x;
    if (category == 'P' && !strcmp(key, "self")) return p->flags;
    if (category == 'O') {
        for (o = p->first_obj; o; o = o->next_tag)
            if (o->obj && !strncasecmp(key, o->obj->key[0], sizeof o->obj->key[0])) return o->obj->flags;
    }
    if (!r) return NULL;
    if (category == 'R' && !strcmp(key, "here")) return r->flags;
    if (category == 'X')
        for (x = r->first_ext; x; x = x->next_tag)
            if (x->ext && !strncasecmp(key, x->ext->name, sizeof x->ext->name)) return x->ext->flags;
    if (category == 'M')
        for (m = r->first_mon; m; m = m->next_tag)
            if (m->crt && !strncasecmp(key, m->crt->key[0], sizeof m->crt->key[0])) return m->crt->flags;
    return NULL;
}

/* Exact local room and single-word exit identities, never a remote edit.
 * Ambiguous exit names cannot be assigned a policy. */
static int flag_world_key(creature *p, char category, const char *target, char key[80])
{
    room *r = p->parent_rom;
    xtag *x;
    exit_ *found = NULL;
    if (!r || r->rom_num <= 0 || r->rom_num >= RMAX) return 0;
    if (category == 'R' && !strcmp(target, "here")) return hd_room_key(key, r->rom_num);
    if (category != 'X') return 0;
    for (x = r->first_ext; x; x = x->next_tag) {
        if (!x->ext || !memchr(x->ext->name, 0, sizeof x->ext->name) ||
            strcasecmp(target, x->ext->name)) continue;
        if (found) return 0;
        found = x->ext;
    }
    return found && hd_exit_key(key, r->rom_num, found->name, sizeof found->name);
}

static int flag_world_edit(creature *p, char category, char token[5][32])
{
    char key[80];
    const char *symbol = category == 'R' ? "no_entry" : "no_passage";
    unsigned bit = 1;
    const char *display = category == 'R' ? "NO_ENTRY" : "NO_PASSAGE";
    if (category == 'R' && !strcmp(token[2], "sanctuary")) {
        symbol = "sanctuary"; display = "SANCTUARY"; bit = HD_ROOM_SANCTUARY;
    } else if (!strcmp(token[2], "no_mounts")) {
        symbol = "no_mounts"; display = "NO_MOUNTS";
        bit = category == 'R' ? HD_ROOM_NO_MOUNTS : HD_EXIT_NO_MOUNTS;
    }
    if (p->class < DM || F_ISSET(p, PALIAS)) {
        print(p->fd, "Native DM required for world policy editing.\n");
        return 0;
    }
    if (strcmp(token[2], symbol) || (strcmp(token[3], "on") && strcmp(token[3], "off")) ||
        !flag_world_key(p, category, token[1], key)) {
        print(p->fd, "Use *rflags here NO_ENTRY|SANCTUARY|NO_MOUNTS on|off or *xflags <exact-exit> NO_PASSAGE|NO_MOUNTS on|off.\n");
        return 0;
    }
    if (!hd_bank_update(category, key, bit, !strcmp(token[3], "on"))) {
        print(p->fd, "World policy unavailable. No change saved.\n");
        return 0;
    }
    print(p->fd, "Updated %s %s on %c-%s.\n",
          display, token[3], category, key);
    return 0;
}

static int hd_flags(creature *p, int count, char token[5][32])
{
    char category = 0;
    int exact = 0, page = 1, total = 0, color, active = 0;
    const char *term = NULL, *bits = NULL;
    size_t i;
    hd_bank prefs = {{0}};
    char policy_key[80];
    if (!hd_native_command_allowed(p, 95)) return 0;
    color = F_ISSET(p, PANSIC);
    if (!strcmp(token[0], "*flags")) {
        if (count == 1) goto usage;
        exact = !strcmp(token[1], "info");
        if ((!exact && strcmp(token[1], "search")) || count < 3 || count > 4) goto usage;
        term = token[2];
        if (count == 4) page = page_number(token[3]);
    } else {
        category = toupper((unsigned char)token[0][1]);
        if (!strchr("OMPRX", category) || strcmp(token[0]+2,"flags")) goto usage;
        if (count == 4 && (category == 'R' || category == 'X')) return flag_world_edit(p, category, token);
        if (count > 3) goto usage;
        if (count == 2 && isdigit((unsigned char)token[1][0])) page = page_number(token[1]);
        else if (count > 1) {
            if (p->class < DM && category != 'P') {
                print(p->fd, "Native DM required for world inspections.\n"); return 0;
            }
            bits = flag_target(p, category, token[1]);
            if (!bits) { print(p->fd, "No local match. Use the first keyword, here or self.\n"); return 0; }
            if (category == 'P' && !hd_bank_read(&prefs, 'P', p->name)) {
                print(p->fd, "Player preferences unavailable.\n"); return 0;
            }
            if ((category == 'R' || category == 'X') && flag_world_key(p, category, token[1], policy_key) &&
                !hd_bank_read(&prefs, category, policy_key)) {
                print(p->fd, "World policy unavailable.\n"); return 0;
            }
            if (count == 3) page = page_number(token[2]);
        }
    }
    if (!page) goto usage;
    for (i = 0; i < sizeof hd_catalog / sizeof *hd_catalog; ++i) {
        const struct hd_flag_entry *f = hd_catalog + i;
        unsigned n = f->bit;
        if (category && f->category != category) continue;
        if (term && (exact ? strcasecmp(term, f->name) :
            (!flag_contains(f->name, term) && !flag_contains(f->description, term)))) continue;
        if (bits) {
            if (category == 'O' && n >= 64) {
                const object *obj=(const object *)(bits - offsetof(object,flags));
                active=hi_mask(obj)!=HI_INVALID && (hi_mask(obj)&(1u<<(n-64)));
            }
            else if ((category == 'P' || category == 'R' || category == 'X') && n >= 64) active = hd_bit(&prefs, n-63);
            else if (category == 'R' && n == RTRAIN) active = (bits[0] >> RTRAIN) & 15;
            else active = n < (category == 'X' ? 32u : 64u) && (bits[n/8] & (1u << (n%8)));
            if (!active) continue;
        }
        if (total++ / 12 != page-1) continue;
        if (n >= 64) print(p->fd, "%c ext%d ", f->category, (int)n-63);
        else if (f->category == 'R' && n == RTRAIN) print(p->fd, "R 4-7 ");
        else print(p->fd, "%c %d ", f->category, (int)n+1);
        print(p->fd, "%s%s%s - %s\n", color ? (bits ? "\033[1;32m" : "\033[36m") : "",
              f->name, color ? "\033[0m" : "", f->description);
    }
    if (!total) print(p->fd, "No matching flags.\n");
    else if (page > (total+11)/12) print(p->fd, "Choose a page from 1 to %d.\n", (total+11)/12);
    else print(p->fd, "%s flags: %d | Page %d/%d\n", bits ? "Active" : "Matching", total, page, (total+11)/12);
    return 0;
usage:
    print(p->fd, "*flags search <text> [page] | *flags info <symbol>\n");
    print(p->fd, "*oflags *mflags *pflags *rflags *xflags [page] | help dmcommands\n");
    return 0;
}
