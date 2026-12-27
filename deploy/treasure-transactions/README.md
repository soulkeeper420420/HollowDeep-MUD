# Treasure transaction foundation

This source-only development kit keeps treasure rewards disabled in regular builds. It contains the HDTR4 receipt codec, native adapter reference, strict reward-manifest parser, and deterministic tier policy tests. It does **not** install or enable any live treasure content.

## Capacity and compatibility

- Preserve the original 64 progression receipt slots and add a separate 256-entry treasure receipt book.
- Characters with no new treasure entries continue to use the original save trailer. HDTR4 embeds the full existing legacy trailer and validates length, format, duplicates and checksum before decoding it.
- Do not evict receipts automatically. Full books fail closed; an existing exact receipt remains idempotent.
- The old reader cannot read HDTR4. Deploy and verify a reader-compatible, reward-disabled engine first and retain that compatible binary for any future reward rollback. Never downgrade a character holding HDTR4 to the old reader.

## Development-only pilot

The native adapter is intended for an explicitly enabled, isolated build, not a default production installation. It accepts exactly one trusted server-defined map reward. The map identity remains unchanged across manifest revisions; changed manifests conflict with a prior receipt rather than grant again.

`HDGOLD1` contains the map ID and gold amount. `HDITEM1` additionally includes the template ID and SHA-256 digest of the exact native template record. Gold is bounded at 1–1000 during this pilot; a simple non-magical equipment or material item is optional. Unapproved or changed templates, unsupported flags, inventory constraints and save failures are rejected. Staged gold, item and receipt are written as one atomic native player replacement, with live changes applied only following a known replacement. An uncertain post-replacement result stops further claims pending verification. The in-process fence is not a demonstrated durable power-loss recovery mechanism.

No live map IDs, player records, item templates, native server binaries, or production configurations are included.

## Proposed tier policy (not approved production loot rates)

| Tier | Guardians | Gold | Unique chance |
| --- | ---: | ---: | ---: |
| Common | 1 | 25–75 | 0.05% |
| Uncommon | 2 | 75–175 | 0.10% |
| Rare | 3 | 175–350 | 0.20% |
| Epic | 4 | 350–650 | 0.35% |
| Legendary | 5 | 650–1000 | 0.50% |

These are deterministic test profiles, not active rates. Real issued hunts need immutable server-defined roll inputs and unique issue identities. The current single-map pilot is intentionally one claim per map.

## Verification

Run `sh deploy/treasure-transactions/test.sh` from the repository root. Existing Party Finder CI invokes it as well. It tests receipt capacity and malformed/corrupt messages, duplicate handling, SHA-256 and manifest validation, transaction result handling and all 50,000 tier loot outcomes.

Separate isolated native testing validated legacy wire preservation, full receipt capacity, the reward-disabled reader rollback and re-upgrade, and a real synthetic gold-and-item claim with map/guardian denial, altered manifest rejection, duplicate denial, regular save and restart. The reward-disabled reader build passed the existing broad multiplayer Party Finder / Hunting Guide / staff replay and native command wrapper tests. The exact native gold/item candidate also passed rejection of a bad template digest and an overweight reward, and three actual injected I/O failure replays: before rename, directory fsync after rename, and receipt read-back after rename. They verified the item and gold were both absent before a failed replacement, both present after a known replacement, and exactly one item and gold award persisted through a controlled save/restart. This does not verify physical power loss or every inventory combination. These separate native replays are not part of portable CI.

## Activation gate

This is a source milestone, not a production release. Require exact private native integration, broad native compatibility checks, receipt-safe rollback, verified backup/rollback dry run, an empty realm with admission controlled, and separately reviewed real content. Complete durable recovery, repeatable-hunt issuance and inventory capacity/weight testing before enabling live rewards. Do not install a test map or item manifest in a real world.
