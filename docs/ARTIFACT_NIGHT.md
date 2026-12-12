# Artifact Night

Artifact Night is a realm-wide hunt for three original HollowDeep items. Admins can open a hunt for 1–180 minutes with `artifact start <minutes>` and close it with `artifact stop`. The playable window does not alter monster XP or gold.

| Artifact | Existing boss | Worn ability |
| --- | --- | --- |
| Cinderwake Mantle | Crypt Keeper, The Crypt | Hourly ward absorbs one monster melee hit in the recovery window after a successful cast. |
| Oathglass Signet | Pirate Captain, The Widow Maker Aft Deck | Hourly ward redirects up to half of a party member's next monster melee hit. The wearer stays at or above 1 HP. |
| Ledger of Lost Roads | Paranoid Wizard, Wizard's Lair | Once per day, points out a searchable secret exit without opening it or changing the room. |

An eligible player who personally contributed damage and strikes the killing blow gets the first reservation for that boss's artifact. Use `artifact claim mantle`, `artifact claim signet` or `artifact claim ledger` to collect it, even after the hunt closes. The realm sees the find once the claim is saved. Inventory marks the item as **An artifact**, and `identify` shows its ability and cooldown.

Use `artifact invoke mantle`, `artifact invoke signet <party member>` or `artifact invoke ledger` while wearing the corresponding artifact. The two combat wards arm for 30 seconds. Only the original claimant can invoke each award. The three copies are the entire pilot set. Reopening the hunt resumes its remaining awards, and the realm ledger tracks each artifact's cooldown.

## Native rollout

Stage against the verified staff-event binary with `deploy/stage-artifact-night.py`. The adapter checks boss identity and placement before compiling and again before activation. Run `engine/tests/test_artifact_night.py` with the 32-bit compiler wrapper and run `deploy/replay-clan-expeditions.py` against the exact candidate. The replay verifies native claim delivery, identification and persistence using only disposable characters. Supply the passing receipt to the activation adapter during an empty-server window. Activating the code leaves the hunt closed.
