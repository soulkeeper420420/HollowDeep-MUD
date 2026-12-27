# Repeatable Treasure Hunts

Native development milestone for the HDTR4 reader foundation. The original
physical-map/door handlers are preserved; the new feature is explicitly
compiled and requires a fully reviewed real catalog. In this release a
character-bound **Treasure Map** is a persistent issue shown by
`locate treasure`, not a tradable inventory item. It cannot be shared or
rerolled. The player visits the designated real room, defeats the named
guardian there, and uses `open chest`. Only the character who makes
the qualifying kill earns credit. Guardians are the existing native
respawning encounters, not artificially created copies.

## Tier profiles and repeat window

| Tier | Character level | Guardian kills | Gold | Unique relic chance |
| --- | --- | ---: | ---: | ---: |
| Common | 1–3 | 1 | 25–75 | 0.05% |
| Uncommon | 4–6 | 2 | 75–175 | 0.10% |
| Rare | 7–9 | 3 | 175–350 | 0.20% |
| Epic | 10–12 | 4 | 350–650 | 0.35% |
| Legendary | 13+ | 5 | 650–1000 | 0.50% |

The initial catalog covers fifteen existing, documented Oceancrest sites
through level 15. Sites are limited to recommended levels no higher than the
character's level; higher-level characters use Legendary sites. One issued
map per fixed six-hour UTC window, one claim per issue. A completed issue
stays claimed until the next window, and an unclaimed issue expires at the
next window. No forced rerolls. This is not a six-hour timer from claim time;
the windows have fixed boundaries. New rolls use the kernel RNG with
rejection sampling; all outcomes are persisted before showing the map.

At most one item is granted, selected from gold-only, material, equipment,
and deliberately rare named relic. The material variants have bounded
resale values, 5/15/25/40/60. A unique relic is an original named
variant of a verified native equipment template with a +1 native adjustment
relative to its base; ordinary equipment reads exactly the pinned record.
No quest, container, special or magical templates accepted. Reward templates
are pinned by SHA-256, and the whole catalog fingerprint binds the immutable
issue. No client-supplied template, tier roll, reward value, or kill credit
is accepted.

## Durable checkpoint and recovery

A reserved HDTR4 entry stores a compact, hex-encoded issue checkpoint:
version, monotonically increasing issue window, site, tier, guardian
progress, gold, reward code, active/paid state, and 112-bit catalog digest.
This one entry is updated only by an explicit compare-and-swap under the
existing native writer lock. It preserves the other 255 treasure entries and
all legacy progression records. Existing reader-only HDTR4 engines can
round-trip it as opaque data. Do not downgrade to a pre-HDTR4 reader.

Before each issue/progress/payout transition a durable exclusive intent file
is written and synced. A definitive pre-replacement failure with verified
unchanged checkpoint can clear the marker. A known replacement applies the
preallocated reward in memory; uncertain sync/readback retains the marker
and prevents further hunts, including after restart. A successful verified
save clears it. **Never automatically remove an ambiguous intent.** A
qualified operator must verify the actual saved checkpoint, inventory/gold,
service state and any broader effects before deciding to reconcile. This
is fail-closed operational recovery rather than guaranteed physical
power-loss recovery. No public production configuration, raw room or item
records, private binaries, or player data are included.

## Strict catalog format

One regular server-owned file, first line `HDHUNTS1`, then tab-separated
rows:

- `S <room> <tier 0–4> <recommended level> <guardian exact name> <place> <clue>`.
- `R <tier 0–4> <kind 1 material, 2 equipment, 3 unique> <item template ID> <64 lowercase hex native record SHA-256> <variant name for material/relic, "-" for ordinary equipment>`.

Every tier must have a site at its entry level (1/4/7/10/13) and exactly all
three reward categories. Duplicate/malformed records fail closed. Never put
synthetic fixtures in production.

## Tests

`sh deploy/treasure-hunts/test.sh` verifies thousands of repeat windows,
checkpoint CAS and full book preservation, malformed catalogs, and persistent
exclusive intent behavior. The existing treasure transaction CI also checks
all 50,000 draft tier weight outcomes. Native integration must separately
verify real room/monster and object records, persistence, role/ownership
and actual fault injection on the exact candidate.

**Activation gate:** exact private build and real-catalog replay, existing
gameplay regressions, backup and rollback dry run, empty-realm/admission
control, and production receipt verification. Keep the reward-disabled
HDTR4 reader as the rollback target.
