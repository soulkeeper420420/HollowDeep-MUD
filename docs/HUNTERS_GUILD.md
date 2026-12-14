# From first survey to Master of the Nine

## 1. Quest Journal

Type `hquest journal` to see your four Chronicles and the Kista Expedition. Add `available`, `active`, `ready` or `completed` to filter. Active includes tasks ready to claim. Survey new rooms with `hquest survey`. Reopen the journal after travel or training for the remaining objectives and exact claim commands. Use `bounty active` for your separate hunting contract.

## 2. Regional Bounty Boards

| Command | Board | Reward at 10 standing | Reward at 20 |
| --- | --- | --- | --- |
| `bounty brownhaven` | Town Square | Lantern Cloak | Watch Ring |
| `bounty oceancrest` | Memorial Fountain | Saltwatch Mantle | Tide Ring |
| `bounty kista` | Stables and Exercise Yard | Trailguard Cloak | Ridge Ring |

Browse anywhere. Accept one contract with `bounty accept <id>` and turn it in with `bounty claim` at its board. Daily offers rotate at midnight UTC. Each party member needs an eligible contract and must contribute damage and earn kill XP while alive in the same room. Local views include outstanding standing costs and redemption keys. Collect each reward once without spending standing.

## 3. Hunter’s Guild

Your first claim earns a charter. Check `bounty guild` for your rank, seals, trophies and suggested contract. Dispatch favors unclaimed targets you can take, then higher reputation. If you already have a contract, it shows your progress instead. Previous claims count. You can remain in your player clan.

Claim both daily contracts in each region to earn its seal. All three seals earn **Three Roads**. Check `bounty rank` for Tracker at 10 reputation, Hunter at 30, Veteran at 75 and Warden at 150.

### Guild desk services

**Candidate enhancement:** the following services require native host staging
and live verification before announcement. They extend the existing charter,
seals, trophies and dispatch system.

| Command | Behavior |
| --- | --- |
| `bounty services` | Show dossier access, branch locations, and the existing six outfitter rewards with their current availability. |
| `bounty dossier <id>` | At any Guild desk, chartered hunters with Tracker rank inspect verified base-creature facts. |

The `bounties` alias also works. Services can be read anywhere. Dossiers need
an earned charter, at least **10 global reputation**, and physical presence
at one of the three existing board locations:

| Branch | Desk location | Native room |
| --- | --- | ---: |
| Brownhaven | Town Square | 2 |
| Oceancrest | Oceancrest Memorial Fountain | 1000 |
| Kista | Kista Stables and Exercise Yard | 2002 |

These desks share the existing boards. No new room or NPC is created. All nine
contract IDs work, even outside their posted rotation: `mansion-rats`,
`sewer-sweep`, `goblin-patrol`, `goblin-guards`, `moat-alligators`,
`moat-crocodiles`, `crypt-keeper`, `pirate-captain`, and `paranoid-wizard`.

In browser play, open **Hunter’s Guild** to prepare a Guild record, services
view or a dossier from the nine-target picker. Each button fills the existing
command line; sign in to your character and press Enter to send it. Saved
eligibility and dossier facts appear in the realm output. The command palette
and Codex also list the service commands. New desk services remain marked as
release candidates until their live verification is complete.

A dossier checks the authoritative creature template's type, target name,
positive level and maximum HP, then reports base level, maximum HP and present
combat flags. It reports no guessed weaknesses or live monster health. An empty
trait list means that none of the listed flags is set; other behavior may exist.
Wandering `[Elite]` variants retain the established bonus, so their encounter
stats can exceed these base facts. An unavailable or invalid template produces
an explanation, and every allocated template copy is freed.

Services reuse the same outfitter catalog and claimed/available/locked display
as `bounty merchant`. Global rank does not replace local standing: body armor
still needs 10 standing in its region, a ring needs 20, and each item can be
redeemed once. Redemption remains an explicit `bounty redeem <key>` at the
issuing board, without spending standing.

Both new commands are read-only and private to the signed-in character. They
cannot accept work, change progress, claim rewards or redeem equipment. Staff
and dead characters can read their own earned records, matching existing
bounty reads; staff receive no rank bypass. Pending reloads use the existing
reconnect fence before reads or template loads. Corrupt records fail closed.
The services and dossier views remain available if the rotation clock is
unavailable. Earned access survives remort without a new level requirement.

Membership still derives from the saved successful-claim count. This enhancement
adds no currency, receipt, rank, equipment, contract ID or save-format migration.
The existing nine contracts, four HDB1 receipts, regional companion receipt and
six outfitter reward bits remain unchanged.

Focused checks in [`bounty_guild_test.inc`](../engine/tests/bounty_guild_test.inc)
run through the real bounty dispatcher and native structural validator. They
cover rank and location gates, all nine target IDs, the three desks, refreshed
template facts, malformed templates, allocation cleanup, strict syntax,
session privacy, staff reads and reload fences. Existing charter, seal,
dispatch, elite, contract, reward and regional-transition checks also run:

```sh
python3 engine/tests/test_bounty.py --source /path/to/prepared/src_3.00
python3 engine/tests/test_bounty.py --source /path/to/prepared/src_3.00 --sanitize
```

Before publication, run the production 32-bit harness and verify branch
discovery, pre-Tracker denial, at-desk facts, reconnect persistence and existing
outfitter redemption in the isolated native replay. Runtime implementation is
in [`hollowdeep_bounty.c`](../engine/extensions/hollowdeep_bounty.c), with in-game
guidance in [`help.249`](../engine/extensions/help.249).

### Verified native predecessor chain

The desk-services candidate extends the approved Flag Atlas release, which
followed Bonus Banners and the live Quest Journal. All three original
manifests are required. Each successor has a narrow manifest and does not
claim every feature or help file inherited from its predecessor.

| Release | Exact manifest SHA-256 | Verified executable SHA-256 |
| --- | --- | --- |
| Quest Journal | `74402875707ae0b121d2178581201a31c9845ae5d4896602bab1c7d978530e95` | `d2a615ac94a95bd6070e53a8753174009864b8a0648ca49c516f0310a3dcef53` |
| Bonus Banners | `680aa83bb5d7b642cfe6443364934a04406841c9b183f009b191804b3104aee9` | `83e81c67dfe72090f15e74268b337c9a53fad53d704f7750badbad65f96af79d` |
| Flag Atlas | `c49f41d1543894dbb9b1f876fd386565c365013efbdbfe241cbaf3ce2b10de2c` | `0226c97e1f76c74c5909fcbde7c9fb72910067c190bd6214b9f4f11d1882ccdf` |

Supply the Flag manifest as the positional predecessor and the two earlier
original manifests explicitly:

```sh
python3 deploy/stage-hunter-services.py WORLD OUTPUT FLAG_MANIFEST \
  --journal-manifest JOURNAL_MANIFEST --bonus-manifest BONUS_MANIFEST
```

Guarded activation requires the same three manifests. Staging checks their
exact original bytes, executable bindings, and both full source transitions.
Bonus Banners changed exactly `hollowdeep_bonus.c`, `hollowdeep_bonus.h`,
`update.c`, `hollowdeep_help.c`, and `global.c`. Flag Atlas then changed exactly
`command7.c`, `global.c`, `hollowdeep_bonus.c`, and `hollowdeep_help.c`.
The source path set stays identical across all three releases. Every other
source hash remains bound to the preceding proof. Help 94 and 95 follows the
separate Bonus and Flag target bindings in order.

The candidate retains all three original manifests in its private
`predecessors/` directory. Replay and activation revalidate those raw proofs,
the complete source inventory, and all 17 inherited help files. Guild
activation replaces only the executable, `hollowdeep_bounty.c`, and help 249;
it retains the empty-server check and exact live-file comparisons. Its
rollback binary must match Flag Atlas. Earlier Journal-based and Bonus-based
Guild candidates cannot authorize this release.

### Candidate verification status

The Bonus-based source checkpoint
`f15fc39825366265dcb0916ced7b1d2c959cc4cc` passed all 24 exact native replay
scenarios with candidate manifest
`16bbb15c942fa3f4ce46f776bfe59d2715ed25737440f223888be6fb53fd72ba` and binary
`1cad9f6596dd5fca47f5b94520969bc8dbd199189e9290789efd357c379d194b`.
Flag Atlas became live before that candidate was activated. This earlier
replay is retained as historical verification; the new candidate requires
its own exact replay against the current Flag predecessor.

The three-manifest adapter passes 28 local guards, including original-byte
mutation, missing predecessor proofs, source keyset changes, unexpected
source deltas, help/binary linkage, fabricated inherited feature flags, and
candidate files rehashed against forged bindings. Independent peer review
reran those guards and found no correctness blocker.

The current source checkpoint is `993c11e4b219126b396f0681790e42a9181b1e35`.
Its matching Guild + Flag Atlas kit includes 148 maintained source and test
files, and its Workshop index exposes 100 editable files. Independent runs
under umasks 022 and 077 produced identical hashes:

| Artifact | SHA-256 |
| --- | --- |
| Server kit | `d1227c80b7f69737ea6b9680cfa84e0bf6ba1ae56093274b173ba77b7f19e5e3` |
| Workshop index | `6e7e9139790fb2750818ad8b64492f85fb6d60079edbe2c81130649ce458d69d` |

Every archived file was compared with the maintained public source or the
pinned original distribution. No additional files were present. All three
historical native installer variants embed the same maintained engine, with
matching Journal, Bonus and Flag source and help updates. The exact installer
file and payload hashes are recorded in
[`RELEASE.json`](../deploy/artifacts/RELEASE.json) and
[`SHA256SUMS`](../deploy/artifacts/SHA256SUMS).

Local verification passed 88 client tests, 30 bridge tests, 84 installer tests,
TypeScript checking, and the production browser build. The complete matching
package tree was published in commit
`353bc8adda36542b536f227ff64734c7c3ff5b4b`.

The current Flag Atlas based Guild candidate passed all **24 isolated native
replay scenarios** against its exact staged executable:

| Candidate proof | SHA-256 |
| --- | --- |
| Manifest | `6bf751c08ba889ae22602c4e52d5afc2d7f66437e9979fad18455730de72e800` |
| Executable | `cac84895260424651407ae219a760316aae985085f199c6d27f21bb84e72a7ca` |

These are the current candidate proofs. Guarded activation remains pending,
and Guild services retain their candidate status. Historical native
installers must not be run over the current realm.

## 4. Elite Monsters

Every eighth eligible wandering spawn of each daily target in its region gains an [Elite] suffix, 25% more HP and 50% more base XP, rounded down. The original targeting keywords still work. These encounters grant one kill credit and leave contract payouts unchanged.

Use `bounty elite` to track the Crypt Keeper, Pirate Captain and Paranoid Wizard. Weekly hunts rotate on Monday at midnight UTC. Accept and claim at any regional board. An accepted hunt survives rotation. Claim all three weekly trophies to earn **Crown of the Hunt**. Complete all nine distinct contracts for **Master of the Nine**. These honors display in the guild record.
