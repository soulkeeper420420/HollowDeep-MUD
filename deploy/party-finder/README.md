# Adventurer's Party Finder — stage 1

This milestone adds an original, bounded C command engine and lifecycle adapter for voluntary group recruitment. It builds on HollowDeep's existing `hparty` and party XP improvements, without changing combat, clan scoring, the native group roster, player saves or world files. This is a reviewed-source staging candidate, **not an installed native command**. The exact private native integration and replay remain a separate release gate.

## Player commands (after native activation)

| Command | Purpose |
| --- | --- |
| `hparty finder` | Display finder help. |
| `hparty offer hunt oceancrest` | Post a 15-minute recruitment listing. |
| `hparty offer bounty kista` | Change activity/region after 30 seconds. |
| `hparty find` | Browse all current listings, 10 per page. |
| `hparty find elite` | Filter by activity. |
| `hparty find all 2` | Browse a later page. |
| `hparty off` | Remove one's own listing immediately. |
| `hparty` | Existing party roster and reward explanation, unchanged. |

Activities: hunt, quest, bounty, elite, explore, training. Planned regions: Oceancrest, Brownhaven, Kista, or any. The chosen region is a recruiting preference, not the character's real location. Listings show an opted-in visible name, current level, activity, region preference and rounded-up remaining minutes. No free text, location ID, inventory, account data, auto-follow, invitation, automatic chat, reward, currency, or change to party membership. Players use existing `tell` and `follow` commands after arranging a group. The board supports 64 simultaneous listings and has no persisted records. Restart and logout clear listings; reauthentication, even with the same slot/name, invalidates the old session.

## Native bridge contract

`finder.c` implements the command parser, clock, filtering, listing lifetime and bounded board. `adapter.c` implements process-unique session generations tied to authenticated connection slots. Keep these four source/header files together. Compile them in GNU99 or newer mode (compatible code can be linked to the GNU89 native engine); do not change native creature/room structs or the existing Workshop archive. `test.sh` compiles and runs the isolated adapter tests.

Use the **actual verified private predecessor**, not a downloaded old Mordor source or public approximate native files. Inspect the effective native command table, `hparty`/`hd_group`, connection authentication/disconnect/character switch paths, current WHO visibility, mute status, death and parser buffer. The public repository's current `hparty` implementation delegates to `party_view`, which should remain the fallback. Do not register a new command ID or repurpose `group`, `party`, `tell`, `follow` or `gtalk`.

The activation patch must:

1. Add the compiled finder/adapter objects and one process-global `hd_finder_adapter` initialized once, with a `read_slot` bridge that checks the current authenticated character, exact canonical character name, current level and **public WHO visibility**. It must exclude disconnected/not-yet-authenticated, nonplayer, dead, staff/native hidden, otherwise non-public WHO and muted characters. Use current native checks, not remote PHP or user-supplied identity. Confirm the native descriptor bound fits `HD_FINDER_SESSIONS` (512), or fail closed until reviewed. No production filesystem or network access is required by these components.
2. Call `hd_finder_adapter_login` after each successful native login/character selection, before accepting gameplay input. Invoke `hd_finder_adapter_logout` on every disconnect/slot teardown/character replacement before recycling the slot. If login registration fails, Finder denies that character without disrupting ordinary gameplay. Call `hd_finder_adapter_withdraw` on death, mute or loss of public WHO eligibility. The sweep revalidates public eligibility before exposing every listing; withdrawal events also prevent an old listing from reappearing after eligibility returns.
3. At the start of the **extended `hparty` handler only**, dispatch `hd_finder_adapter_command` with the authenticated player's current slot, `command->fullstr` and actual array size (not a guessed capacity), process-monotonic seconds, a safe output wrapper, and caller context. When it returns 1, return from the native handler; when it returns 0, preserve the original `party_view` path. Never forward finder text as a format string: use the existing native `print(fd, "%s", text)` convention. If monotonic clock acquisition fails, disable finder for that command; do not substitute wall clock. The native bridge must run on the game thread, without concurrent callback mutations.
4. Add help to the native hparty help page only after the command is wired and compiled. Update website command guides and announcements only after official native replay and activation. Keep current Admin Room Publishing Pilot independent.

`read_slot` receives a trusted registered slot and its copied canonical name, and returns `1` only for a current authenticated exact match. Eligibility must be `1` exactly, with a current positive level. Do not trust a stale socket FD or raw pointer as session identity. Generation values are maintained by the adapter and never accepted from player input. A second authentication of the same character invalidates any previous listing. A missing bridge returns no eligible snapshot. If native WHO has per-viewer restrictions, use the strictly public intersection (or keep Finder disabled until a reviewed viewer-aware bridge exists).

## Proof of scope and tests

Run `sh deploy/party-finder/test.sh`. The harness runs authenticated synthetic slots, plain command fallback, activity filtering, update cooldown, expiration boundary, malformed input, pagination, capacity, withdrawal, hidden/dead/muted eligibility (modeled as the authoritative bridge's eligibility bit), disconnected slots, slot/name reuse, reconnect, generation exhaustion, and a near-maximum monotonic timestamp. It operates entirely in memory with no live player data or privilege.

The harness is **not** a proof that the private native login/visibility hooks are correct. Required gate: compile the exact private ELF32 build without test bypasses; replay three authenticated synthetic players (including same-slot reconnect and a hidden/muted player); verify the normal `hparty`, `party`, `group`, `gtalk`, `tell`, `follow`, party XP, bounty credit and clan features remain unchanged; verify timer and visibility behavior against active native state; stop and discard the replay. Preserve old saves and check that Finder creates no game data files. Install only after rollback backup, checksum verification, and empty realm, then test native and browser clients before announcing to the site and Discord.

## Stage 2: source-only native wiring and public ELF32 replay

The staging transform now implements the reviewed public-source hooks described above. It reads only regular C/H/include files and the Makefile from a supplied source directory, and creates a **new, source-only** output directory with a before/after SHA-256 manifest. Existing input files are not changed. It rejects pre-existing Finder files, changed dispatch/login/death/mute/role anchors, unreviewed visibility writers, symlinks and unexpected Makefile layout. An anchor match does **not** authenticate the private predecessor: an operator must still verify the exact live source and binary identity before considering live integration.

The staged native bridge checks real `Ply` slot identity, authenticated descriptor, player type, loaded room, living HP, positive level, strictly public visibility, staff role and silent validated mute state. Successful login, creation, disconnect, death, invisibility, role and mute transitions are explicitly hooked. A cheap post-command and game-tick body-state reconciliation also removes offers invalidated by generic flag edits. It performs no staff database I/O during ordinary command/tick reconciliation; Finder queries alone consult the existing staff validation, fail closed, and never print to other characters. No native data structure or gameplay payout is changed by Finder.

To verify a **disposable public** prepared source tree:

```sh
python3 deploy/party-finder/test_stage.py --source /path/to/disposable/src_3.00
python3 deploy/party-finder/stage_native.py --source /path/to/disposable/src_3.00 --output /new/path/finder-stage
sh deploy/party-finder/test_native.sh /new/path/finder-stage
```

For the end-to-end native replay, supply only the original checksum-pinned authorized archive. The replay creates a new temporary world and source stage, builds the staged ELF32 executable and starts it on an unused loopback port. It creates synthetic characters, tests Finder, existing group behavior, staff mute/role transitions, logout and authentication, and removes the world and game process afterward:

```sh
python3 deploy/party-finder/replay_native.py --archive /path/to/Mordor_3.00.tar.gz --cc gcc
```

The portable bridge and staging unit tests are separate from the full replay. The latter needs a working 32-bit C compiler/runtime and localhost sockets. A passing public replay is **not authorization or evidence of live deployment**, and the private build may differ. Verify private hook coverage (including dynamic flag writers, connection replacement and all death paths), restrictions, binary identity, replay, backup, empty-realm activation, and post-install native/browser testing before publishing the feature as live. Do not install the public replay binary on the live realm.

## Stage 3: Staff gameplay observation (`spy` / `*spy`)

* `spy <full character name>` (or `*spy <name>`) — start a bounded, notified gameplay observation of one authenticated ordinary player.
* `spy status` — show current target; `spy off` — stop. Admin and Owner roles only; native class alone, Moderator, Implementor and Builder are insufficient. One observer per target, one target per observer; never observe other staff.
* Successful starts are required to write a metadata-only `powertry` / `spystart` entry to the existing staff audit, and explicit stops attempt a `spystop` entry. No conversation transcript or raw output log is created. The target is notified before observation and when it ends. No invisibility or persistent flags are set.
* The observer receives recognized gameplay command input and synchronous rendered replies (e.g. move, look, inventory, equipment, attack/cast), plus reviewed gameplay activity from nearby players and the active-monster combat update. Other resolved commands are name-only, unknown/ambiguous input is omitted, and private tells, chat, mail, password changes, login/create input, other prompts and arbitrary socket/background bytes are not mirrored. This is not a byte-for-byte remote terminal. It deliberately does not capture private communications, passwords, or gameplay in private housing rooms. Entering a private room ends observation before any private room view is copied; leaving never resumes it. A private/paging prompt, either disconnect, loss of role or ten-minute monotonic expiry ends observation; no resume on reconnect.
* The original raw `Spy[]` input forwarding and duplicate socket write are removed. The exact legacy handler and hook shapes are checked; a changed private predecessor requires review. Both help aliases and the role-specific DM command list describe the new behavior.
* `test_native.sh` exercises synthetic slots, roles, notification and audit denial, gameplay output, private redaction, recursion, timeout, private prompt, role changes and FD reuse; `replay_native.py` adds synthetic network clients to verify real command and view delivery, private inputs/outputs, start/stop, and reconnect cleanup. No deployment is authorized by the public replay.

## Stage 4: Party Ready Check (release candidate)

A ready check helps a hunting party coordinate before travel, elite encounters,
or bounties. It does not change group membership, XP distribution, combat,
movement, or quest rewards.

| Command | Behavior |
|---|---|
| `hparty readycheck` | Leader starts a 60-second check for 2–8 eligible same-room party members, with the leader marked ready. |
| `hparty ready` | Explicitly mark yourself ready. |
| `hparty notready` | Explicitly mark yourself not ready or withdraw a ready response. |
| `hparty readystatus` | Show the current check and each participating member's response. |
| `hparty readycancel` | Leader cancels the current check. |

The check is shared only with the authenticated party members at start. The
leader receives the status on each request and other players receive a single
start notice. Responses are voluntary; nobody is marked ready merely by
being present. All responses can be changed before the deadline. A new check
may not start until 60 seconds after the previous start. Repeating the start
command while active displays status rather than creating new notifications.
If even one member leaves the room, changes the roster, dies, logs out, becomes
hidden or otherwise ineligible, the entire check is invalidated. New logins
never inherit a previous check. No hidden names, arbitrary text, passwords,
private messages, player records, or ready-check history are stored. Readiness
does not automatically begin combat, move players, or authorize another action.

The native bridge uses the existing authenticated session generations, verified
direct-follow relations, room identity and silent staff eligibility checks.
The normal post-command/tick observer expires or invalidates checks using
monotonic time and current body state; committed mute/role changes and logout
or death hooks also invalidate participation. The source staging transform
adds discoverable help to the staged engine only; no Workshop archive or live
world is changed. Native fixture tests cover leader authorization, remote and
hidden members, unrelated users, explicit responses, exact expiry, suppression
of duplicate alerts, cancellation, cooldown, movement, departure and login
reuse. The existing isolated ELF32 multiplayer replay also exercises the new
commands. Private native verification and guarded empty-realm approval remain
required before actual deployment.

## Stage 5: Share an item ID in chat (release candidate)

Players can share their actual carried or equipped item's identification with
other adventurers without copying text from their terminal:

- `showid say blade` — room chat, with the ordinary SAY sender echo.
- `showid broadcast blade 2` — game-wide broadcast of the second visible
  matching item, subject to ordinary broadcast authorization and daily limits.
- `showid gtalk blade` — existing party chat (the `group` channel name is an
  alias). Channel-last forms such as `showid blade 2 say` also work.

The compact `[ID]` card contains the item's actual name, type, equipment slot,
adjustment, durability, applicable AC or damage/uses, gold value, weight and
public item flags/marks that fit a single native chat message. The full private
`id` / `identify` command remains available for class/size restrictions and
details that do not fit. No object is copied, inspected from another player's
inventory, transferred, edited, or re-rolled. No template number is invented:
the original object structure does not provide a reliable numeric template ID,
and its internal marker keys are not published.

The stage calls the existing channel moderation gate and the exact native
SAY, BROADCAST and GTALK handlers; those handlers retain all their existing
visibility rules, ignore preferences, silence, authentication and quotas.
Control characters and ambiguous quoting are sanitized and unsafe modem
escape patterns or invalid items are refused. No arbitrary destination is
accepted. Private native rarity and any additional ID fields must be checked
against the actual server implementation before activation; the public card
reports only fields verified in the portable predecessor. The isolated
multiplayer replay exercises real channels, ordinary permissions, the second
item selector in native fixtures, and mute restrictions; production is unchanged.

## Stage 6: Adventurer's Event Board (release candidate)

Small populations benefit from arranging a hunt in advance rather than
waiting for the right people to happen to log in and see a Finder listing.
The Event Board lets eligible online adventurers schedule a short meetup
and accept voluntary reservations independently of existing parties.

| Command | Behavior |
|---|---|
| `hparty events [page]` | Browse up to eight entries per page, in chronological order. Host, activity, region, time until start and seat count are public. |
| `hparty schedule hunt oceancrest 15` | Schedule a meetup 5–60 minutes from now. Six activities and four region choices match the Finder. |
| `hparty rsvp <host>` | Reserve one of seven guest seats before start. |
| `hparty eventstatus` | View your listing or reservation. Only the organizer can see RSVP names. |
| `hparty unrsvp` | Release your guest seat. |
| `hparty eventcancel` | Organizer cancels their listing and all reservations. |

A character may host or RSVP to one event at a time; the board holds 16
events, each with up to eight people including the organizer. Organizers may
create a new listing once per 60 seconds. New RSVPs close at the start time;
listings disappear ten minutes after the start. There is no automated invite,
broadcast, join, teleport, combat or reward. Players meet and use normal
group commands; a reservation is not party membership. This is an online-only
board: logout, death, visibility or eligibility loss removes commitments
immediately; an ineligible organizer cancels the event and all reservations.
Nothing survives a process restart. The monotonic clock protects starts and
expiry from wall-clock adjustments.

The source-only native stage uses the same Finder authenticated session
generations and current eligibility checks, with no additional player/world
data writes. The command/tick observers remove stale commitments; staff
mute/role changes and disconnect/character-replacement hooks also withdraw
them. Full eligibility is revalidated before each command renders anything,
and public viewers see only aggregate seat counts, never guest identities.
Tests cover bounds, chronological pagination, duplicate commitments, seats,
exact start/expiry, host/guest restrictions, cancellation, hidden/muted
characters, reconnect/slot reuse and clock rollback. The disposable native
multiplayer replay checks actual game commands, host-only RSVP visibility,
and no automatic party membership. This is not a live installation receipt;
the exact private native engine still requires independent verification.

## Stage 7: Native skill cooldowns (release candidate)

Use `cooldowns` or `skills cooldowns` to see your own real native
countdowns. `help cooldowns` and `skills` advertise the new view. For example:

```text
YOUR NATIVE COOLDOWNS
  attack (shared physical): 5 seconds remaining
  cast (shared magic): timer clear
  read scroll: timer clear
  hide: 2 seconds remaining
  search: 6 seconds remaining
  prepare: timer clear
  track: timer clear
  haste: 500 seconds remaining (effect active)
```

Everyone sees the shared physical/magic timers and read, hide, search and
prepare gates. Rangers see track and haste; clerics and paladins see pray and
turn; thieves see peek, steal and pick; monks see pick, meditate and touch
(at level 10). Native caretaker/DM class eligibility follows the reviewed
handlers. Haste, pray and touch use their actual 600-second reuse gates, not
the stored effect interval. Haste, pray and prepare separately indicate
their active flags. A failed attempt can therefore have a shorter wait; an
active buff may still prevent reuse even when the timer is clear.

The command reads the requesting player's existing timers and clock, never
resets a timer, advances a spell, consumes an action, changes a flag, writes a
save, sends a party message, or accepts another player as its target. It
prints only audited timer gates. Daily quotas, conditions, equipment, class
abilities without dedicated timers, private extensions, item abilities and
artifact cooldowns are not inferred. "Timer clear" is deliberately not
"ready to use"; existing native handlers are authoritative. Invalid timer
arithmetic or clock failures produce unavailable status, not false readiness.

The source-only transform verifies reviewed public handler checksums before
adding the read-only view. The exact private predecessor may use different
reuse gates and must be re-audited before activation, preserving all existing
corpse/loot and native XP-banking changes. Unit tests link the actual staged
skills dispatcher with a deterministic clock: cover class/level visibility,
failure/success intervals, effect-vs-reuse timing, exact expiry, overflow,
invalid clock, argument refusal and unchanged character/command bytes.
The isolated ELF32 replay also invokes native search and checks the actual
countdown, another player's independent timer, commands and help. No Workshop
archive or production files were modified by this source stage.

## Stage 8: Equipment comparison (release candidate)

`compare <item keyword> [number]` shows a visible item you already carry or
wear beside the actual currently equipped item(s) in its native slot. Use
`help compare` for syntax. The item selection uses the same visible owned
inventory/equipment ordering as `id`.

```text
EQUIPMENT COMPARISON (read-only)
Candidate: silver mail [body]
  Protection: 8 | Modifier: +2 | Weight: 3 lb
  Condition: 15/20
Slot body: dented bronze mail
  Protection: 3 | Modifier: +0 | Weight: 5 lb
  Condition: 10/20
  Change: protection +5 | modifier +2 | weight -2 lb
  Condition change: current +5 | maximum +0
```

Each neck (2) or finger (8) slot is shown individually, including empty
slots, so the command does not guess which jewelry should be removed.
Already-equipped items are marked; invisible gear that the caller cannot
see is shown as occupied with no details. Only canonical native equip slots
are accepted. Weapon dice and base roll ranges (before combat modifiers), protection, modifier, weight, condition
and held-item uses come from the actual native objects, not a template.
Cursed equipped items are flagged because removal may be blocked; broken
weapon/armor condition is identified. No claim is made about final
character AC, damage, proficiency, set effects, level/class/size restrictions
or whether equip will succeed. Use the existing full `id` for restrictions.

This read-only command performs no equip/remove/bind operation, saves,
inventory transfers, broadcasts, stat computations or world edits. It does
not inspect another player's belongings, ground objects or container
contents. It reuses native visible item selection and safe display names;
unknown slots/types, blind players and invalid/overflowing selectors are
handled without side effects. Native fixtures test raw differences,
duplicate ordinals, weapons, rings, neck slots, empty/cursed/broken and
invisible slots, malformed arguments and byte-identical character and object
state. The disposable ELF32 multiplayer replay creates two ordinary
synthetic armor templates, wears one and verifies the actual comparison to
the other without swapping, plus another player's access denial and help.
Before real activation, verify the private slot mapping and full identify
fields in the post-corpse predecessor. This source stage does not rebuild
the Workshop archive or install anything on the realm.

## Stage 9: Oceancrest hunting guide (release candidate)

A new level-based, personal in-game route guide makes the documented
Oceancrest hunting districts and ordinary street encounters easier to find.

| Command | What it shows |
|---|---|
| `huntguide` | District level bands covering your saved level and documented street encounters at that level. |
| `huntguide all` | All five district/trail bands and directions from the Memorial Fountain. |
| `huntguide trail`, `huntguide dunes`, `huntguide piers`, `huntguide marsh`, `huntguide ruins` | A single route, recommended levels, public encounter reference, public room IDs and travel commands. |
| `huntguide streets` | Fifteen documented ordinary street encounters, sorted by level. |
| `huntguide here` | A current-room guide match, if the loaded room's ID and name match the documented location. |
| `help huntguide` | Command syntax. |

The documented level ranges are trail 1–10, dunes 1–5, piers 2–6,
marsh 5–9 and ruins 10–15. The guide covers 46 publicly documented
encounter locations, using the existing content sources rather than
creating new monsters or rooms. When no band covers the current level it
suggests existing progression, journal, bounty and party tools, not a
made-up level 16+ route. Recommended levels are guidance, not access gates.

Directions are descriptive walks from the Memorial Fountain, not a
path from the caller or an automatic navigation action. Only if the caller
is at a documented entrance with matching room ID/name and exactly one
visible matching live exit to the expected first room can the guide say
the entrance is visible here. Secret, invisible, no-see, duplicate,
wrong-destination or malformed lists do not qualify; blind characters
receive public reference guidance but no current-room identification.
A guide reference is never a claim about current spawn availability,
combat safety or accessibility. The exact private content must be checked
before commissioning.

`huntguide_catalog.py --check` regenerates and compares the source-only
catalog from the existing beginner JSON, outskirts literal route constants
and city street literal data without importing the world writers or reading
live data. CI rejects data drift rather than publishing a stale guide.
Fixtures cover level boundaries, all routes, named street/room matches,
missing/hidden/duplicate/mismatched exits, blindness and unchanged bytes.
The native multiplayer replay exercises the real command and help against
a stock disposable world that does not contain the private hunting
entrances. Existing Oceancrest route replays independently test the public
world candidates. No player or world changes, package rebuild or production
installation are included in this stage.

## Stage 10: First Steps (release candidate)

A personal in-game onboarding checklist teaches beginners to use the
existing game systems. It is also available after reconnect or remort.
It never records a completion flag, creates gear, changes a timer, or
awards experience, gold, spells or equipment.

| Command | What it shows |
| --- | --- |
| `firststeps` | Current level, HP/MP, weapon-slot guidance, and shortcuts to the five lessons. |
| `firststeps gear` | Wielded slot status, monk-specific guidance, inventory, identification and comparison. |
| `firststeps combat` | Current health and signs of danger, the hunting guide, targeting, fleeing and corpse-loot guidance. |
| `firststeps magic` | Spellbook, skills, cooldowns, active effects, learning from scrolls and safe Burn targeting. |
| `firststeps progress` | Actual progression and trainer commands, quest goals, saving and quitting. |
| `firststeps party` | Room chat/status, WHO, party roster, finder, events and ready checks. |
| `help firststeps` | The lesson selector. |

The status hints read the caller's existing HP/MP, poison/blindness flags,
wielded and held slots, and native Vigor/Burn spell bits. The command
distinguishes unusual values from ordinary health and an occupied slot
from a combat-readiness guarantee; a clear cooldown, known spell or
matching hunting level does not establish action eligibility. It does
not display names of items, other characters, private rooms or enemies.
It takes no actions and accepts no character target or free text.

Staging reserves reviewed command number 265, rejects existing name/ID
collisions and adds discoverable help without touching the existing Spy
gameplay allowlist. No new Spy capture path is introduced. The public
fixture checks every native adventurer class, unusual HP/MP, empty and
spent wield slots, monk hands, poison, blindness, native spell flags,
topic parsing, nonplayers and byte-identical caller/object/command state.
The ELF32 replay verifies real dispatch, personal topics and help. Private
integration must verify the command number, actual starter kit/class
behavior and current corpse/party commands against the installed
predecessor before any activation. No private replay, packaging, or live
change is included here.

## Stage 11: Party Hunt Planner (release candidate)

`hparty huntplan` makes the existing Oceancrest guide useful for mixed-level
groups. It reads the same eligible, online, living, same-room direct-follow
roster used by Ready Check; both the leader and an eligible member may ask.
An RSVP, Finder listing or merely sharing the room is not membership.

- Shows only aggregate group size and minimum/maximum levels. Lists
  district bands that include **every** member's level.
- Suggests exact documented encounters at the lowest member's level, not
  the highest. For example, levels 9 and 10 share Hunting Trail, while
  levels 10 and 11 share Ruins.
- If no band covers the full range (e.g. level 1 grouped with level 11),
  clearly says so and offers low-level reference stops for consensual
  support. If everyone exceeds level 15, refers players to journal/bounty
  goals rather than manufacturing another route.
- `huntguide <district>` supplies the existing public route directions.
  No spawn information, access gate, XP, combat safety or movement
  guarantee is implied.

The command checks reciprocal roster links, authenticated slot generations,
coherent loaded room identities, visible living players, staff/mute
eligibility, and the existing 2–8 member limit. Blind, aliased, ineligible,
disconnected, mismatched or malformed rosters receive only the generic
gather-party response (no partial aggregate or names). Output is personal,
not group chat; no player names, private or actual room locations, invite,
readiness, saved progress or rewards change. The catalog bytes are shared
with the personal Hunt Guide via a common immutable header, and the
existing generator check continues to reject drift. No new command ID or
Spy allowlist entry is needed.

Native synthetic fixtures cover every ordered level pair 1–16, mixed and
out-of-range groups, follower access, outsider denial, hidden/blind/alias,
dead/muted/staff, inconsistent room identity, stale and cyclic roster,
reconnect and capacity, and unchanged caller/roster/room bytes. The
ELF32 replay checks actual follow-based group dispatch, help and outsider
isolation. Private predecessor compatibility and deployment remain
separate from public source CI.

## Stage 12: Native daily uses (source candidate)

Use `daily` or `skills daily` to view your own verified native daily
quotas: broadcast, enchant, full heal, magic track, bard charm, and the
legacy level-4 social action. Existing `skills` and `cooldowns` remain
unchanged except for discovery text. The quota display separates class,
spellbook, level and native-staff casting bypasses from the counter;
a role-granted staff title alone does not infer the native class bypass.
The native staff bypass permits eligible casts without uses remaining,
but the handler can still decrement a nonempty counter.
Magic track is the spell, not the ranger's track movement skill.

The public original-engine `dec_daily` uses the server's local
`tm_yday` comparison. It refreshes a differing day-of-year lazily when
an action calls the existing consumer, not at UTC midnight or exactly
24 hours after use. A matching day-of-year in a different year does not
trigger the current native refresh. `daily` projects the next actual
counter without touching it, and labels a pending refresh. It deliberately
does not correct legacy date, decrement, login, training or remort rules.
A remaining value above today's stored maximum can occur when a native
limit changes; show the stored count rather than falsely clamp it.
For invalid counter values or clock conversion failures, display unavailable.
Failed attempts may consume quotas: bard charm checks quota before target
resolution; broadcast checks silence after the decrement. Heal and magic
track also invoke the native counter on eligible spell-item use; the cast
class and quota gates do not establish item eligibility. No new game
currency, save layout, refill, spell, skill, limit or ability is added.
Unknown private quota extensions need a separate handler audit.

Staging verifies exact public counter definitions/writers, initialization
and remort/reset source checksums. It rejects a changed source, unknown
quota references and a duplicate command name. The staged command is
tested against the actual native consumer using synthetic counter copies
and a fixed local-time clock; parity checks include exhausted counters,
local versus UTC boundaries, year/day-of-year changes and DST. The
disposable ELF32 replay exercises the command/alias, help, real broadcast
consumption, rejected attempts, independent players and saved reconnect.
Private cumulative predecessor compatibility and guarded empty-realm
activation remain separate steps; source tests are not a live release.

## Stage 13: Skillmaster preview and confirmation policy (source candidate)

Use `skillmaster` or `skills trainer` to inspect the proposed permanent skill catalog; append `darkvision` for the first proposed lesson. Shows personal native level, gold and existing innate sight in the detailed view, with points explicitly unavailable. Purchasing is intentionally disabled. No trainer location, unlock, new balance or skill is granted in this preview. See [Skillmaster policy and next private integration](../skillmaster/README.md). The real staged native handler and disposable ELF32 replay verify discovery, input rejection and no mutation. Staging pins the reviewed public darkness behavior and copies the exact shared policy header. Private cumulative predecessor audit and activation remain separate.

## Atlas-style proficiency inspection

`proficiencies` (short form `prof`) is a read-only native command, based on
the classic Atlas help-library concept of showing raw skill progress alongside
class-dependent proficiency percentages. It uses HollowDeep's own existing
native combat data and calculations, not Atlas progression curves.

- Lists all five native weapon skills (sharp, thrust, blunt, pole, missile)
  and the four base magic realms, with stored points and current percentages.
- Marks the active weapon category and displays the actual class-dependent
  proficiency component of accuracy (not final hit probability).
- The public baseline has no Void realm. In the reviewed private build,
  enable `HD_PROFICIENCY_VOID` only with the existing `VOID_REALM` definition,
  `hd_voidrealm_xp` reader and `mprofic` support; the same command then shows
  the real Void points and percentage. An isolated source variant using the
  repository's existing Void extension tests this exact path.
- Invalid negative or greater-than-200-million raw values remain visible,
  but their percentage is marked unavailable rather than calling the
  legacy 32-bit native interpolation outside its reviewed arithmetic range.
  Nothing is clamped or written. The existing native functions are unchanged.
- This is not an armor-absorption mechanic, a new weapon XP rate, an XP cap,
  a mastery perk, or a class balance change. Native remort retention, combat,
  spells, armor, artifact rules, and saves are untouched.

The source transform refuses a preexisting command name or command number
266. It still requires the reviewed legacy public predecessor. Tests compare
the actual native percentage and modifier routines for every native class and
a range of raw point values, verify the public and Void source variants,
reject another character as a target, and check byte-for-byte unchanged
character, gear and command state. The existing CI replay adds command-parser
and help checks in the disposable ELF32 realm. Current private integration
must recheck live source/command-number compatibility, actual Void storage,
and replay normal characters before a guarded live installation.
