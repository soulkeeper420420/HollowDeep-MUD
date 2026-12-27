# HollowDeep wilderness surveys — candidate

The prior live release uses a six-hour character-bound virtual map. This
candidate replaces automatic issue for new hunts with original physical,
monster-earned wilderness survey maps. It uses common adventure mechanics
documented by AtlasMUD as a reference, not its maps, code, artwork, text or
reward content. All locations and named rewards remain HollowDeep originals.

## Player loop

- Eligible native Oceancrest wilderness encounters have a proposed 5% chance
  to yield one physical wilderness survey map directly to the adventurer who
  defeats the monster (no free issuing). The monster must be within three
  levels of the player's level, capped at the initial level-15 region.
- `look map` displays a schematic of the real assigned trail, with X at the
  destination. `hold map` equips it in the native held slot.
- The new standalone `compass` command estimates direction and distance on
  the reviewed trail only while the matching physical map is held. It does
  not invent bearings between separate regions. Use the original clue outside
  the surveyed trail. `locate treasure` reports progress and clue but does
  not issue maps.
- Holding the matching map is required for guardian progress and chest claim.
  Allies may assist in existing group combat; the map holder must land the
  qualifying kill. `open chest` atomically consumes the held map and grants
  its one preselected reward. Maps cannot expire or be rerolled. If lost,
  `locate treasure abandon confirm` retires the issue without rewards.
- Earlier virtual-map issues retain the original expiry and claim rules,
  avoiding stranded active hunts during migration.

## Reward tiers

| Tier | Level | Kills | Gold | Unique |
|---|---:|---:|---:|---:|
| Common | 1–3 | 1 | 25–75 | 0.05% |
| Uncommon | 4–6 | 2 | 75–175 | 0.10% |
| Rare | 7–9 | 3 | 175–350 | 0.20% |
| Epic | 10–12 | 4 | 350–650 | 0.35% |
| Legendary | 13+ | 5 | 650–1000 | 0.50% |

Map chance is distinct from the original deliberately low unique relic
chance. The reward outcome is immutable and hidden at issue; each completed
hunt grants gold plus at most one salvage material, gear or rare named relic.
There are 15 reviewed Oceancrest sites. Existing exact template digests and
catalog validation remain unchanged.

## Persistence and safety

The existing HDTR4 reserved entry accepts legacy version 1 and survey
version 2. Survey issue serial is monotonically increasing, not a timed
expiry. A live survey cannot be replaced, even if the UTC window changes.
Map item identity binds the owner's character name, issue serial, site,
tier and reviewed catalog fingerprint; the hidden reward is excluded.
A copied or old stale map cannot authorize payout. Map acquisition,
guardian credit, abandonment and held-map consumption use existing
durable intent fencing plus the native compare-and-swap player save.
An ambiguous save retains the marker for qualified operator recovery.
Never clear a production marker without exact reconciliation.

Native integration uses a staged transform for `look` and command table
registration, only with the existing explicitly enabled hunt build.
The map source candidate is not production-ready merely because portable
tests pass. Verify exact native item persistence, held-map removal,
actual combat, duplicate protection, compass visibility, pre/post-rename
fault injection, existing v1 issue migration, broader native regression,
verified backup and rollback, and empty-realm activation before publishing.
Retain the compatible reader baseline; an older v1 hunt engine cannot
interpret v2 state and must not be treated as a full survey rollback.

Portable tests: `sh deploy/treasure-hunts/test.sh`.
