# Regional reputation v2 — integration contract

Development only; no live activation. Base: merged PR #30, d1c83493b51851b04643e8e8343bd4a0ca28dcbd. Do not merge PR #29's independent command/store implementation into this release.

## Persistence and migration

Keep the existing four v1 bounty receipts (suffixes 8b–8e) and all global reputation intact. The v1 wire has 28 occupied words and four reserved zero words; old readers reject nonzero trailing words, so do not repurpose them without a coordinated reader migration. Prefer a separately reserved, versioned regional receipt after checking the private registry and saved player records. Missing regional receipt means zero regional reputation; malformed or conflicting receipt fails closed. No reconstruction from the five-entry history. Preserve the receipt across all ordinary saves, remort and rollback; demonstrate that old binaries preserve it before approving rollback.

## Earning policy (proposed)

Credit daily contract reputation to its issuing board: IDs 1–2 Brownhaven, 3–4 Oceancrest, 5–6 Kista. Weekly IDs 7–9 continue to award global reputation only because they can be claimed at any board; avoid arbitrary regional attribution or claim-location shopping. New regional credit must commit atomically with the existing global reward and claim receipt under the native player-directory lock. Compare expected regional and global records, reject overflow and preserve unrelated receipts. Acceptance, progress and abandonment must not change regional reputation. Existing global ranks and payouts remain unchanged.

## Merchant phase

Add read-only regional rank display first. Candidate equipment unlocks at 10/20 regional reputation from PR #29 remain proposals. Merchant redemption must use separately audited receipt IDs or a versioned bitset, never 8b–8e. Item and redemption marker commit atomically, with full inventory, duplicate redemption, staff eligibility, location and uncertain-save fencing tested. Do not advertise items as character-bound before trade/sale verification.

## Release gates

- Decode legacy v1 records with zero regional totals; preserve every existing reward, active contract and unrelated receipt.
- Test all nine contract mappings, exact regional increments, weekly global-only credit, overflow, stale expected state, malformed regional data and receipt capacity.
- Inject pre-rename failure, uncertain post-rename result and concurrent stale claims; verify no partial reward or duplicate claim after reconnect.
- Verify ordinary save, remort, restart, rollback reader and native private registry collisions.
- Run CI and exact native ELF32 staging/replay before activation; retain rollback backup and empty-server gate.

This document is a design and test contract, not an implementation or proof of native behavior.

## Claim preparation

`hd_bounty_regional_prepare.inc` validates a proposed change against the expected and locked player snapshots. It reuses the native record, equality and transition checks. Daily claims update one region. Weekly claims preserve the existing regional counters and receipt presence. The caller must still verify eligibility, gold, XP and receipt capacity, then commit the complete snapshot under the same lock.

The regression harness compiles this helper against the store's actual functions. The helper is currently test-only. It allocates no receipt IDs and writes no player data.
