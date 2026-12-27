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
