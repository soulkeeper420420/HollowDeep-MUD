# Regional Bounty Boards — development candidate

**Not installed or released.** This candidate provides six permanent,
one-time contracts (two scouting routes and four elite hunts), plus four
repeatable contracts. It does not
grant gold, XP or additional monster drops. Regional reputation unlocks
four one-time equipment rewards through a candidate native award adapter.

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

Reputation is derived from the claimed records and lifetime earned counters.
The original six contracts and their journal IDs/suffixes remain unchanged.

## Repeatable contracts

| ID | Issuing board | Objective | Reputation |
| --- | --- | --- | ---: |
| daily-scout | Kista | Two ordered scouting checkpoints | 1/day |
| daily-hunt | Oceancrest | Five eligible ordinary monster defeats anywhere in the realm | 1/day |
| weekly-kista | Kista | Alternating Red/Adamantine Dragon | 3/week |
| weekly-ocean | Oceancrest | Alternating Frost Giant/Blue Dragon | 3/week |

Use `bounty daily` and `bounty weekly` to view current repeatable contracts.
The same accept, survey and claim verbs apply. The existing active/history
views continue to show the permanent contracts. Daily periods start at
midnight UTC; weekly periods start Monday at midnight UTC. Unclaimed
progress expires, while claimed reputation persists. A weekly target is
selected deterministically from the two verified bosses per board.

Ordinary kill credit comes from the single native monster-death hook,
requires positive recorded damage by the living non-staff final attacker,
and excludes permanent monsters, tradespeople, staff-controlled followers
and zero-XP monsters. The hunt is realm-wide because local ordinary spawn
coverage has not been verified. No monster names or new spawns are invented.
A one-time elite and an accepted weekly contract can credit the same defeat.
The ordinary hook does not maintain persistent monster-instance receipts;
native replay must demonstrate one invocation per death.

Each repeatable contract uses a separate bounded per-character ledger
containing period, accepted state, progress, claim and lifetime reputation.
Writes use a same-directory temporary file, file fsync, rename and directory
fsync. The parser rejects malformed, oversized, symlink and future-period
records; no reset moves a saved period backward. This assumes a single
native writer. Directory-sync failure after rename is uncertain; re-read
the ledger before retrying. Power-loss testing remains a release gate.

Ranks: Unranked (0), Recognized (1), Hunter (3), Warden (5), Veteran (10),
Guardian (20), Champion (50), Exalted (100).

## Regional reputation merchants

Use `bounty merchant` anywhere to browse the catalog. At the issuing board,
use `bounty redeem <id>` to request an eligible one-time item.

| Reward ID | Name | Regional reputation | Wear slot | Native armor value |
| --- | --- | ---: | --- | ---: |
| trailguard | Kista Trailguard Cloak | 10 Kista | Body | 2 |
| ridge-seal | Kista Ridgekeeper Seal | 20 Kista | Finger | 1 |
| saltwatch | Oceancrest Saltwatch Mantle | 10 Oceancrest | Body | 2 |
| tide-seal | Oceancrest Tidekeeper Seal | 20 Oceancrest | Finger | 1 |

All items are ARMOR, weight 1, durability/charges fields 100, with no
additional magical effect or gold value assigned. Armor values are native
item fields, not a promise of an exact damage reduction. Reputation is
an unlock threshold and is not spent. Claim once per character and item.
The catalog shows rank eligibility only; it does not inspect receipt status.

The adapter derives its award path from the reviewed Artifact Night store,
rechecks current region rank, location and non-staff eligibility, checks
inventory capacity and writes the item and its permanent receipt in a single
native atomic player snapshot. It retains the existing no-save disconnect
fence for uncertain or conflicting writes. Four proposed receipt IDs
(ending 8b through 8e) must be checked against the private reserved-ID
registry and existing saved receipts before activation. The source adapter
rejects collisions visible in the source snapshot and requires the exact
reviewed artifact award implementation.

Merchant authorization and item construction are exercised with a stubbed
native award interface; the transform test checks the generated receipt
registration and atomic-store call. This is **not** proof of native
transaction correctness. Before activation, exercise actual award success,
full inventory, duplicate and concurrent attempts, write failure, uncertain
commit, reconnect, restart, receipt capacity, remort, rollback-reader
compatibility, and ordinary inventory transfer/sale rules. Preserve receipts
in every supported save path; verify whether items can be traded or sold
before claiming that they are character-bound.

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
exercise both routes, all four bosses, ordinary kill uniqueness and reset
boundaries, exact command parsing and help, two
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
- The six-contract elite build d6d7d29fa8f4324bf30c508071e5c0b3addd032f
  passed Verify and package: https://github.com/soulkeeper420420/HollowDeep-MUD/actions/runs/49048268741.
- Repeatable-contract fixture tests are added (controlled clock, real ledger I/O,
  eligibility, claim caps, daily/weekly rollover, rollback and malformed records).
  Fresh CI and exact ELF32 native replay remain unverified. The previous
  repeatable-only run 49048872350 was canceled when the branch advanced.
- Merchant command and store-transform fixtures have been added; actual
  native award transaction validation remains outstanding. No activation,
  production changes or announcements.

## Future phases

Add collection/delivery objectives, regional spawn-specific contracts,
party credit, and additional merchant equipment after native verification. Use the existing native
atomic reward receipt pattern for any gold, XP or item awards; test crash
boundaries and preserve receipts through rollback. Do not add a reward or
rotating contract reset until its persistence and duplicate-credit rules are
verified. Update native help, website/Codex, and Discord after the tested
release is installed.
