# Regional world-expansion foundation (commissioning only)

This toolkit is not a production installer and does not allocate IDs, write world records, or grant loot. It supports original regional content, validated separately for each region.

## Scope and deployment gates

1. Run `audit_world.py WORLD SRC` against the *installed* native headers and world files by authorized staff. It emits aggregate inventory and an audit digest; it does not export player records. Unknown formats are errors. A zero-filled slot is only a candidate: reconcile source and extension references, reserved builder ranges, persistent IDs and existing dormant data before allocating.
   [Reservation and legacy review](RESERVATION.md) provides exact private dry-run ID mapping and a pinned stock-room comparison. The 39 known stock anomalies are diagnostic evidence, not a waiver.
2. `prepare_capacity.py` prepares a proposed header for an isolated source copy (monster ceiling 2048, item ceiling 4096). No live header or executable is altered. Resolve existing deposits, missing/partial shards, hard-coded ceilings, indexes, signed/unsigned conversions, save compatibility and caching behavior before compiling. Existing loaded and dormant records must never be overwritten. Verify the 32-bit ABI remains unchanged and rerun all current gameplay regressions.
3. `region_spawn.c` is an engine-independent native decision policy: current authoritative counts, valid occupied non-safe rooms, full pack capacity, per-rule/room/zone limits, independent clocks, no catch-up bursts. The native adapter must serialize count/reservation/create, use the canonical spawn/loot pipeline, and persist permanent and apex clocks safely with a recoverable transaction. The module **does not** yet write or restore those clocks. Calibrate 20–45s dedicated hunting loops, 45–90s normal populations, slower elite packs and persistent fixed respawns against the actual update cadence.
4. `validate_region.py` checks an ID-free private commissioning manifest: counts, ordinary connectivity, alternate exploration routes, safe rooms, rarity, non-expiry, independent fixed clocks and public-data allowlist. Do not publish private maps, hidden clues, drop tables or undiscovered bestiary records.
5. [Disconnected native navigation materialization](NAVIGATION.md) provides the first isolated room stage from an exact private reservation. Integrate native local/wandering/pack/permanent/apex populations, safe NPC services, quests, exploration skills and class-optional routes. Reuse canonical death, loot, item flag, party XP and save behavior. Do not add artifact expiration. Review actual spell IDs, class/mana checks, scroll encoding and save widths. Validate high-level progression before new level 50+ content.
6. Verify private integration and isolated native gameplay, reconnects, concurrent players, population cadence, permanent timers, low-rate signature loot, backup/rollback and all installed feature regressions. Only with approved exact CI and a freshly fenced empty realm may an authorized operator install. Verify production and only then publish release notes.

## Sequential targets

| Region | Recommended levels | Rooms | Local | Wandering | Permanents | Apex |
|---|---:|---:|---:|---:|---:|---:|
| Blackthorn Forest | 10–20 | 50 | 30 | 12 | 12 | 2 |
| Ironreach Mountains | 18–30 | 75 | 42 | 18 | 16 | 2 |
| Duskmire | 25–35 | 50 | 32 | 14 | 14 | 2 |
| Emberfall Depths | 30–45 | 75 | 45 | 18 | 18 | 2 |
| Frostveil Highlands | 40–55 | 75 | 42 | 18 | 18 | 2 |
| Shattered Citadel | 50–60+ (verify) | 100 | 55 | 24 | 24 | 2 |
| Total | | 425 | 246 | 104 | 102 | 12 |

NPC service records are additional to the 464 combat templates. Each region has 20–30 original items. No native IDs are allocated by this toolkit.
