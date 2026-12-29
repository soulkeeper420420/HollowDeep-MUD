# Regional faction progression

HollowDeep's Regional Factions connect three independent Hunter's Guild standings to the existing daily contract ledger and regional outfitters. They do not create a new currency, allegiances, player-store records, or reward issue path.

| Region | Faction | Desk |
| --- | --- | --- |
| Brownhaven | Brownhaven Ward | Town Square |
| Oceancrest | Oceancrest Tidewatch | Oceancrest Memorial Fountain |
| Kista | Kista Trailwardens | Kista Stables and Exercise Yard |

| Standing | Rank |
| ---: | --- |
| 0 | Visitor |
| 1 | Recognized |
| 10 | Trusted |
| 20 | Honored |
| 50 | Venerated |
| 100 | Paragon |

- `bounty factions` compares your standings, next ranks, and reward progress.
- `bounty faction brownhaven`, `bounty faction oceancrest`, and `bounty faction kista` detail the associated board, guild desk, contracts and gear.
- Existing daily regional claims earn local standing. Weekly elite contracts award global reputation only. Successful claims re-read committed state before reporting rank advancement.
- The two original outfitter rewards per region still require 10 and 20 local standing, respectively. They still use `bounty redeem <key>` at their issuing desk. No new items, extra grant routes, random drops, artifact expiration, stat buffs or global rank requirements are introduced. Higher ranks are honorary.
- The private linked-character dashboard displays each faction's last recorded standing, next rank and reward eligibility/redemption. It is not an authoritative live inventory or item claim interface.

## Snapshot compatibility

The generation-bound native writer emits `HDBOUNTY2`, adding three unsigned standings and a bounded six-bit redemption mask to the existing `HDBOUNTY1` record. The native ledger remains unchanged. Both native and website validators enforce the total-standing and redemption-threshold invariants. Old HDBOUNTY1 snapshots still show their original global record; local standing is explicitly not recorded, never fabricated as zero. The website decoder validates both versions. No cross-character lookup, player save, generation token or raw receipt is exposed through the dashboard.

## Staging and release

The existing exact public projection stage validates native core pins and applies deterministic anchored edits; its original private installed predecessor is the public core plus the existing projection include. Validate the actual private baseline independently before compiling. The stage does not modify its source tree. Run the native projection, faction display, bounded snapshot, linked account, combined distinct-UID and field-guide replays. Live deployment requires an empty realm, backed-up native and website files, integrated rollback validation and verified authenticated service restart. Do not roll back player data or delete newly written HDBOUNTY2 snapshots; a released older reader must be assessed for compatibility before any rollback. At worst the old read-only card is temporarily unavailable until a fresh native V1 view, not a loss of earned game standing.
