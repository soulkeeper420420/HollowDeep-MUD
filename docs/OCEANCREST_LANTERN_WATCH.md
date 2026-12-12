# Oceancrest Lantern Watch

The clan leader starts Lantern Watch in the Oceancrest guild hall meeting room with `hclan expedition start`. Use `hclan expedition` to see the current objective.

1. From the Guild Registry, take `out` to the north rim of Oceancrest Circle. Form a follow group with at least one living clanmate.
2. Visit the southeast, south, and southwest rims of the circle in order. Either clanmate can enter `hclan expedition survey` at each checkpoint while the group is together.
3. Followers use `follow <own name>` to stop following. Return individually to the hall, meet in the meeting room, then enter `hclan expedition report`.

A completed expedition earns **one clan renown**. The first completion unlocks the guild vault in the commons. Progress is shared by the clan and persists across restarts. A new expedition opens Monday at 00:00 UTC. Any unfinished run expires at that reset.

| Vault command | Access |
| --- | --- |
| `hclan vault` | Current members can check the balance and renown. |
| `hclan vault deposit <gold>` | Current members can deposit carried gold. |
| `hclan vault withdraw <gold>` | Only the current clan leader can withdraw. |
| `hclan vault history` | Current members can view the last six transfers, including actor, UTC time and balance. |

Use the vault in the hall commons. The vault holds up to 10,000,000 gold. Empty it before disbanding.

## Native rollout

This feature uses the original native guild halls and the shared player save store. Stage with `deploy/stage-clan-expeditions.py` using the verified Oceancrest and Compact Identify manifests. The adapter builds a separate ELF32 candidate from the pinned source tree and validates the public symbols and checkpoint files.

Before activation, run `engine/tests/test_rewards.py --clan-expeditions --source <candidate>/src_3.00` and `engine/tests/test_home_store.py --clan-vault --source <candidate>/src_3.00` using the 32-bit compiler wrapper. Run `deploy/replay-clan-expeditions.py <candidate> <fresh-replay-directory>` on the native host. It exercises the exact binary with two disposable characters and checks the balance and history after a restart. Supply the resulting `replay.json` and the reviewed helper directory to the staging adapter’s `--apply` option during an empty-server window. Update the Admin World Atlas exporter before enabling the feature so the atlas can still read plot assignments from the version 4 clan ledger.

The vault stores an intent before the player save and settles it from the player's serial receipt. A rollback after the first expedition write must keep a reader for clan ledger version 4 and preserve the vault receipt. A rollback that discards either record can lose track of an outstanding transfer.
