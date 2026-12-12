# Staff review and realm event presets

- `hmoderate review <name>` lets moderators and higher staff check a saved lower-role character's current chat mute and up to ten recent mutes, unmutes, or kicks. It works for offline characters and leaves the character and audit unchanged.
- `hstaff audit <name>` lets admins and owners find up to ten records that name the character as actor or target. The unfiltered audit is still available.
- `hbonus presets` lists the options for staff. Use `hbonus start <preset>` to activate one and `hbonus status` to check the remaining time. Existing rank limits, non-stacking, audit records, and saved end times still apply.

| Preset | Command | Monster rewards | Duration |
| --- | --- | --- | --- |
| Lantern Night | `hbonus start lantern` | Double XP | 30 minutes |
| Miner's Payday | `hbonus start payday` | Double gold | 30 minutes |
| Realm Festival | `hbonus start festival` | Double XP and gold | 20 minutes |

## Next event ideas

- **Oceancrest Beacon Relay.** Players visit three public waypoints and relight beacons toward a shared realm goal. Credit the first visit to each waypoint per character, then award a cosmetic title when the realm fills the meter.
- **Kista Caravan Watch.** Announce a caravan route with two encounter stops and one arrival window. Give each qualifying participant one reward per run, with credit for supporting the party as well as dealing damage.
- **Relic Recovery Weekend.** Add clues at public landmarks that rotate daily so solo players and parties can both participate. Limit the reward to one claim per character and keep the relics out of player-owned rooms.

## Native verification

Stage with `deploy/stage-staff-event-operations.py` against the verified guild amenities manifest and run `deploy/replay-clan-expeditions.py` against the staged executable. Its staff fixture uses disposable accounts to verify review and audit permissions, preset conflicts, and persistence after restarting. Run the staff and rewards suites with the 32-bit compiler wrapper before using the replay receipt to activate during an empty-server window. The existing staff and event ledger formats stay compatible.
