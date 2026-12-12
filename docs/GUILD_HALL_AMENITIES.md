# Oceancrest guild hall amenities

Guild leaders can preview purchases in their hall commons. Use `hclan hall upgrades` to see the requirements and vault shortfall. Use `hclan vault history` to review purchases and transfers.

| Upgrade | Requirement | Vault price | Use |
| --- | --- | ---: | --- |
| Quartermaster Workshop | 5 clan renown | 150,000 gold | Members use `repair <item>` in their commons at 15% off the normal repair price. Normal eligibility and repair risks apply. |
| Warden's Sanctuary | 8 clan renown and the Workshop | 300,000 gold | Members use `hclan hall restore` in their meeting room while out of combat. It refills HP, MP and Breath once per character per hour. |

The leader can preview `hclan hall buy workshop` or `hclan hall buy sanctuary`, then add `confirm` to buy. A purchase charges the clan vault once. Sanctuary recovery and its cooldown save in the same character record and carry across reconnects.

## Deployment

Stage with `deploy/stage-guild-hall-amenities.py` against the verified Wardens manifest. Run the 32-bit reward and vault suites plus `deploy/replay-clan-expeditions.py` on the staged candidate. The replay exercises both purchases, native repair pricing and an actual Sanctuary refill and cooldown across restart.

Install the Admin World Atlas exporter before the game rollout so it recognizes clan ledger version 5. The first successful purchase writes version 5. After that point, any replacement game binary must retain that reader and the Sanctuary receipt. The older Wardens executable does not read the purchase ledger. Use the tested receipt during an empty-server activation window.
