# Oceancrest Wardens and the War Table

Each weekly Lantern Watch completion earns one clan renown. At **3 clan renown**, an Oceancrest clan reaches the **Oceancrest Wardens** milestone and automatically unlocks its **War Table**. Previous completions count. The upgrade costs no gold.

- Use `hclan hall upgrades` to check the vault, renown, and War Table status.
- Use `hclan hall wartable` while in your own hall's meeting room to read the unlock and reward details.
- Eligible Wardens each earn an extra **10% of their base kill XP** when at least two clanmates in the same party contribute to that kill and earn XP. Existing party, event, and clan-ranking bonuses still apply. The existing XP caps apply to the total.
- Renown is permanent for the clan and independent of monthly rankings. Disbanding forfeits the clan's hall and renown.

## Native release verification

Stage with `deploy/stage-oceancrest-wardens.py` using the verified Lantern Watch manifest. The release uses the existing clan ledger and hall room IDs. Rollback to Lantern Watch keeps renown and vault state.

Run `engine/tests/test_rewards.py --clan-expeditions` and `engine/tests/test_home_store.py --clan-vault` against the isolated ELF32 candidate source using the 32-bit compiler wrapper. Run `deploy/replay-clan-expeditions.py` on that candidate. The replay checks the old expedition and vault behavior first, then simulates a clan with two prior completions and verifies the third turn-in unlock and persistence. Use the resulting receipt with the stage adapter's `--apply` during an empty-server window.
