# Regional Bounty Boards — development candidate

**Not installed or released.** This candidate provides six permanent,
one-time contracts: two scouting routes and four elite hunts. It does not
grant gold, XP, equipment, or additional drops.

| Contract | Issuing board | Objective | Reputation |
| --- | --- | --- | ---: |
| `kista-scout` — Ridge reconnaissance | Kista Stables (2002) | Trailhead (8940), Old Survey Lookout (8946) in order | 1 |
| `red-dragon` — Ember hunt | Kista Stables | Red dragon, Red Dragon's Habitat (804; monster 93) | 2 |
| `adamantine-dragon` — Stone hunt | Kista Stables | The Adamantine Dragon, Adamantine Dragon's Cave (2090; monster 232) | 2 |
| `oceancrest-watch` — Circle patrol | Oceancrest Guild Registry (8600) | Southeast (758), south (760), southwest (759) rim in order | 1 |
| `frost-giant` — Winter hunt | Oceancrest Guild Registry | Brumfundl the Frost Giant, Great Frost Giant Throne Room (2498; monster 364) | 2 |
| `blue-dragon` — Storm hunt | Oceancrest Guild Registry | Annetol the Blue Dragon, Annetol's Cave (977; monster 330) | 2 |

The boards commission the hunts; the target is not necessarily inside the
issuing region. Boss names and room/monster IDs match the existing verified
elemental mastery release.

Use `bounty` or `bounties` to see both boards, `bounty active` for accepted
contracts, `bounty history` for claimed contracts, and `bounty rank` for
regional reputation. Accept and claim at the issuing board. Survey only the
scouting checkpoints with `bounty survey <id>`.

Elite hunts use the existing native elemental boss death eligibility check
before the loot roll. The new hook also checks boss name, room, permanent
monster status, positive XP, a living playable non-staff final attacker in
the same room, and positive recorded damage from that attacker. Only a
previously accepted, incomplete contract is credited. A command cannot
fabricate a kill. The current design credits the final eligible attacker,
not every party member; native replay must verify this behavior. The existing
permanent-spawn/name/room gate is not a unique persistent monster-instance ID.
No changes to normal combat damage, XP, or loot chances are intended.

Reputation is derived from the claimed records, not a separate balance. Each
region has five available reputation points, with ranks Unranked (0),
Recognized (1), Hunter (3), and Warden (5). There are no rank perks yet.
The original scouting journal IDs and suffixes are unchanged.

## Native candidate verification

Obtain the independently verified SHA-256 of the active Character Record
release manifest from the private deployment records. The build-only adapter
refuses a mismatched source/binary baseline, existing command ID or help page,
missing room input, or output directory inside the original world. Its
predecessor verification also checks the established elemental boss room and
monster records. The source anchor for the boss death hook must match once
and precede the random loot roll.

```sh
python3 deploy/stage-bounties.py /path/to/world /path/to/fresh-candidate \
  /path/to/sheet-manifest.json --sheet-sha256 REVIEWED_SHA256
CC=/path/to/gcc32 python3 deploy/test-bounties.py \
  --source /path/to/fresh-candidate/src_3.00
```

The adapter deliberately has no activation mode. Native socket replay must
exercise both routes and all four bosses, exact command parsing and help, two
separate characters, final-hit credit and staff rejection, reconnect and full
process restart, malformed/unwritable journal handling, and unchanged
Character Record, effects, combat, loot, clan, and home systems.
Confirm the active binary, source, rooms, and player saves remain untouched.
Test directory durability across abrupt power loss separately: the inherited
journal helper fsyncs the file before rename but does not fsync its parent.

## Verification

- The initial scouting-only commit a30a7177f5088a66b0a110adb0e58c48f1a8ada3
  passed the Verify and package workflow:
  https://github.com/soulkeeper420420/HollowDeep-MUD/actions/runs/49047588187.
- The expanded real-journal test suite covers all four elite targets and
  additional rejection and repeated-credit cases. It uses controlled C
  fixtures and a stubbed staff-role lookup. This does not substitute for a
  real native death replay or staff integration.
- The expanded commit still needs its own successful CI run and exact
  ELF32 candidate replay. No activation, production changes, or announcements.

## Future phases

Add server-authoritative ordinary-monster extermination counters, repeatable
contracts, and collection/delivery objectives. Use the existing native
atomic reward receipt pattern for any gold, XP or item awards; test crash
boundaries and preserve receipts through rollback. Do not add a reward or
rotating contract reset until its persistence and duplicate-credit rules are
verified. Update native help, website/Codex, and Discord after the tested
release is installed.
