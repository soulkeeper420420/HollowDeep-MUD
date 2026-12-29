# Regional world-expansion foundation (commissioning only)

This toolkit is not a production installer and does not allocate IDs, write world records, or grant loot. It supports original regional content, validated separately for each region.

## Scope and deployment gates

1. Run `audit_world.py WORLD SRC` against the *installed* native headers and world files by authorized staff. It emits aggregate inventory and an audit digest; it does not export player records. Unknown formats are errors. A zero-filled slot is only a candidate: reconcile source and extension references, reserved builder ranges, persistent IDs and existing dormant data before allocating.
   [Reservation and legacy review](RESERVATION.md) provides exact private dry-run ID mapping and a pinned stock-room comparison. The 39 known stock anomalies are diagnostic evidence, not a waiver.
2. `prepare_capacity.py` prepares a proposed header for an isolated source copy (monster ceiling 2048, item ceiling 4096). No live header or executable is altered. Resolve existing deposits, missing/partial shards, hard-coded ceilings, indexes, signed/unsigned conversions, save compatibility and caching behavior before compiling. Existing loaded and dormant records must never be overwritten. Verify the 32-bit ABI remains unchanged and rerun all current gameplay regressions.
3. `region_spawn.c` is an engine-independent native decision policy: current authoritative counts, valid occupied non-safe rooms, full pack capacity, per-rule/room/zone limits, independent clocks, no catch-up bursts. The native adapter must serialize count/reservation/create, use the canonical spawn/loot pipeline, and persist permanent and apex clocks safely with a recoverable transaction. The pure policy itself does not write clocks. The optional commissioning modules below provide a durable clock store and a host-adapter contract; they are not wired into the native engine. Calibrate 20–45s dedicated hunting loops, 45–90s normal populations, slower elite packs and persistent fixed respawns against the actual update cadence.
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


## Durable population adapter (not installed)

- `region_clock_store.[ch]`: operator-commissioned private directory, sorted stable rule IDs, process locking, atomic replacement with file and directory fsync, independent WAIT/ACTIVE/DEATH_PENDING generations. Missing/corrupt/uncertain state fails closed. An ACTIVE or DEATH_PENDING generation after restart blocks new spawns until authoritative native recovery. Never reset a live ledger just because it is unavailable.
- `region_population.[ch]`: a serialized host contract for authoritative counts and all-or-none native pack attachment, disabled by default at the call site. Native snapshot must account for every reservation and existing creature. Rare variants require separately commissioned templates; disable rare variants until that mapping is verified. Native must identify actual persistent generation on death before the clock gate. Uncertain attach or timer operation freezes the rule. For new reward-bearing permanent/apex events, prepare the exact generation and original due time as DEATH_PENDING before invoking the canonical reward authority. **This is not a complete reward transaction**: the host must journal and reconcile canonical death, XP, gold, corpse and item delivery, including crashes between preparation and receipt publication.
- Synthetic C tests cover disabled state, safe rooms, no players, pack and zone limits, rare bindings, retry pacing, concurrent claims, independent durable timers, replay denial and restart blocking. There is no existing-engine hook, world content, actual loot or installer in these modules. Native integration and the full release gates above are still required.

### Bounded roaming policy (source-only)

`region_roam.[ch]` provides a serialized, ID-free host contract for independently paced creature movement. The host must authorize the exact compiled ordinary corridor, inspect live exits and authoritative counts, reject closed/optional routes and safe rooms, stay inside the region, and block combat/controlled creatures. It must reserve and transfer an instance all-or-none, verifying native identity and destination counts. A failed transfer that proves the original instance remains in place is paced; uncertain movement, duplicate destination records or mismatched post-transfer identity/counts freeze the adapter. No catch-up movement, new world records, map data, player state or native integration are included. The native engine must implement and test all callbacks before enabling anything.

### Durable pending-death fence (source-only)

`hd_population_death_prepare` authorizes only the first verified lethal event for the exact ACTIVE generation. The durable DEATH_PENDING state blocks respawn regardless of elapsed time and persists across restart. Do not reroll or invoke delivery again after an uncertain crash. `hd_population_death_confirm` requires an authoritative exact-generation canonical receipt and proven native creature absence; it preserves the original due time. These functions create no receipt and deliver no reward. Existing timer-only APIs are retained for disarmed compatibility, never for newly commissioned reward-bearing events. Existing WAIT/ACTIVE records remain readable; older readers refuse the new state and must not be used to downgrade, reset or silently discard a pending ledger. Native receipt authority, operator recovery, exact rollback compatibility and fault-replay integration remain required before activation.

### Immutable reward plan coordinator (source-only)

`region_receipt.[ch]` stores a bounded, immutable, checksummed plan for the exact rule, generation, original due, canonical recipient snapshots and corpse disposition. The native owner must stage outcomes before any reward is visible and keep affected players and the corpse fenced until reconciled. Plan creation is once-only; an existing, uncertain, malformed or conflicting plan never authorizes another roll or payout. Read-only host callbacks must prove each exact receipt **inside its authoritative atomic player save**, the exact native corpse escrow or transfer outcome (including no-item outcomes), and authoritative creature absence. The coordinator creates no player or corpse receipt and does not deliver rewards. Only when all proof is present does it confirm the original clock due. The guarded claim wrapper also tests proof on every later WAIT generation, including after an uncertain clock commit; a missing manifest for a noninitial generation blocks rather than assuming no reward. An authoritative cancellation/no-attachment recovery policy, actual native save/receipt codec, corpse ownership and durable transfer recovery, stable actor identity, capacity and receipt retirement, single-owner integration, native fault replay and compatible rollback are still required. Never activate the timer-only claim for these reward-bearing rules.

`region_loot.[ch]` is a pure bounded selection rule: signature gear only for apex rules, capped at 50 permyriad (0.50%), and invalid rolls/rules cannot return an item. The host owns the RNG, canonical reward policy and save authority. Neither module includes native engine changes, private world records, production IDs, player data, item expirations or a release installer. Synthetic tests exercise split party save evidence, corpse/absence proof, immutable manifest race/crash, injected directory-sync uncertainty, malformed evidence, exact next generation, and exhaustive 10,000-roll boundaries. Synthetic proof is not native receipt authority, and process exit/syscall fault tests are not physical power-loss proof.
