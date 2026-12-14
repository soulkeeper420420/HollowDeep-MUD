# Oceancrest starter axe comparison

At level two, the starting-room axe raised Rustclaw victories from 386 to 1,068 across 1,200 trials per setup. Every class won at least 81 of 100 equipped fights there. Check whether new players can reliably find and acquire appropriate gear before weakening Rustclaw.

The benefit changes along the trail.

- **Monk** won 41 times unarmed against the Tideborn raider and 27 with the axe. A universal instruction to wield the axe would be misleading.
- **Mage, Necromancer and Warlock** each won 81 equipped fights against Rustclaw and 18 against Fangscale. Evaluate affordable, learnable spells and starting mana before tuning these classes for melee.
- **The Saltwater Warden** fell in 37 of 1,200 axe trials. Only Barbarian and Fighter recorded wins. Test level-ten gear, trained abilities and groups before treating this as evidence about solo difficulty.

## First-use timers

The native login code in `player.c` advances saved action timestamps by elapsed offline time. The loop includes haste (slot 16) and prayer (slot 19). When both the hours timestamp and an unused action timestamp start at zero, that adjustment sets the action timestamp to login time. In `command9.c`, both commands check 600 seconds since that timestamp. This explains the [observed first-use delay](OCEANCREST_STARTER_AUDIT.md) without requiring a previous cast.

A targeted follow-up should test first creation, immediate reconnect, successful use and failed attempts separately. Preserve existing cooldowns across reconnects. No timer changes were made in this audit.

## Wins per 100 paired trials

Each cell gives **unarmed / axe** wins. The level is shared by the player and opponent. Each half of the table uses the same encounters.

| Level | Opponent | Assassin | Barbarian | Bard | Cleric | Fighter | Mage |
|---:|---|---:|---:|---:|---:|---:|---:|
| 1 | Wharf rat | 100 / 100 | 100 / 100 | 100 / 100 | 99 / 100 | 99 / 100 | 87 / 100 |
| 2 | Sand crab | 99 / 99 | 100 / 100 | 99 / 100 | 87 / 99 | 99 / 99 | 45 / 98 |
| 2 | Rustclaw | 62 / 95 | 66 / 98 | 55 / 92 | 7 / 89 | 51 / 96 | 0 / 81 |
| 3 | Shoreline crawler | 90 / 100 | 94 / 100 | 87 / 99 | 56 / 96 | 94 / 100 | 13 / 94 |
| 4 | Saltwater slime | 87 / 98 | 97 / 100 | 78 / 98 | 15 / 91 | 87 / 100 | 2 / 86 |
| 4 | Brinebelly | 5 / 75 | 8 / 84 | 0 / 69 | 0 / 61 | 7 / 81 | 0 / 53 |
| 5 | Coastal bandit | 48 / 90 | 75 / 96 | 40 / 88 | 1 / 77 | 54 / 92 | 0 / 73 |
| 6 | Reef serpent | 27 / 86 | 49 / 98 | 17 / 82 | 0 / 75 | 30 / 96 | 0 / 72 |
| 6 | Fangscale | 0 / 57 | 0 / 82 | 0 / 41 | 0 / 35 | 0 / 80 | 0 / 18 |
| 7 | Smuggler scout | 1 / 72 | 3 / 92 | 0 / 63 | 0 / 63 | 0 / 89 | 0 / 37 |
| 8 | Drowned marauder | 0 / 78 | 0 / 87 | 0 / 60 | 0 / 50 | 0 / 85 | 0 / 29 |
| 8 | Captain Blacktide | 0 / 1 | 0 / 47 | 0 / 0 | 0 / 0 | 0 / 35 | 0 / 0 |
| 9 | Stormfang wolf | 0 / 47 | 1 / 83 | 0 / 21 | 0 / 23 | 0 / 80 | 0 / 3 |
| 10 | Tideborn raider | 0 / 36 | 0 / 74 | 0 / 19 | 0 / 8 | 0 / 68 | 0 / 0 |
| 10 | The Saltwater Warden | 0 / 0 | 0 / 24 | 0 / 0 | 0 / 0 | 0 / 13 | 0 / 0 |

| Level | Opponent | Monk | Necromancer | Paladin | Ranger | Thief | Warlock |
|---:|---|---:|---:|---:|---:|---:|---:|
| 1 | Wharf rat | 100 / 100 | 87 / 100 | 100 / 100 | 100 / 100 | 100 / 100 | 87 / 100 |
| 2 | Sand crab | 99 / 100 | 45 / 98 | 98 / 99 | 97 / 100 | 99 / 100 | 45 / 98 |
| 2 | Rustclaw | 52 / 85 | 0 / 81 | 20 / 89 | 31 / 89 | 42 / 92 | 0 / 81 |
| 3 | Shoreline crawler | 100 / 100 | 13 / 94 | 75 / 98 | 89 / 99 | 91 / 99 | 13 / 94 |
| 4 | Saltwater slime | 93 / 100 | 2 / 86 | 37 / 93 | 70 / 95 | 74 / 98 | 2 / 86 |
| 4 | Brinebelly | 22 / 59 | 0 / 53 | 0 / 67 | 0 / 73 | 0 / 71 | 0 / 53 |
| 5 | Coastal bandit | 100 / 97 | 0 / 73 | 6 / 86 | 29 / 89 | 40 / 90 | 0 / 73 |
| 6 | Reef serpent | 100 / 98 | 0 / 72 | 1 / 77 | 7 / 81 | 12 / 83 | 0 / 72 |
| 6 | Fangscale | 23 / 32 | 0 / 18 | 0 / 55 | 0 / 55 | 0 / 31 | 0 / 18 |
| 7 | Smuggler scout | 92 / 84 | 0 / 37 | 3 / 79 | 0 / 73 | 6 / 75 | 0 / 37 |
| 8 | Drowned marauder | 64 / 69 | 0 / 29 | 0 / 74 | 0 / 72 | 1 / 68 | 0 / 29 |
| 8 | Captain Blacktide | 2 / 3 | 0 / 0 | 0 / 16 | 0 / 1 | 0 / 5 | 0 / 0 |
| 9 | Stormfang wolf | 65 / 56 | 0 / 7 | 0 / 60 | 0 / 64 | 0 / 43 | 0 / 3 |
| 10 | Tideborn raider | 41 / 27 | 0 / 1 | 0 / 36 | 0 / 36 | 0 / 16 | 0 / 0 |
| 10 | The Saltwater Warden | 0 / 0 | 0 / 0 | 0 / 0 | 0 / 0 | 0 / 0 | 0 / 0 |

## What a new character can do

Each class was created separately in an isolated copy of the realm using a lawful human with Sharp proficiency and attributes `14 10 12 10 8`. All twelve reported empty inventory, no equipment and no known spells. In each fresh room, `get axe` followed by `wield axe` put the two-handed axe in the wielded slot. This does not establish availability when several newcomers share a room.

| Class | Command | First response after equipping |
|---|---|---|
| Assassin | `hide` | Attempted to hide |
| Barbarian | `bash` | Asked for a target |
| Bard | `charm` | Asked for a target |
| Cleric | `pray` | About ten minutes remaining |
| Fighter | `circle` | Asked for a target |
| Mage | `teach` | Asked for a student and spell |
| Monk | `meditate` | Spirit was not at peace |
| Necromancer | `teach` | Asked for a student and spell |
| Paladin | `pray` | About ten minutes remaining |
| Ranger | `haste` | About ten minutes remaining |
| Thief | `peek` | Asked for a target |
| Warlock | `teach` | Asked for a student and spell |

These probes check command responses. They do not establish that a targeted ability succeeds or that a cooldown expires correctly. The caster professions share the Mage base class in this melee test.

## Reproducing the benchmark

Use a trusted private build tree with matching 32-bit object files, the reviewed candidate and a new output directory outside the realm. The runner requires the reference starter room and object templates on the host. It copies no player saves. Run in a disposable test environment.

```sh
unshare --mount --net --pid --fork --kill-child=KILL --mount-proc \
  python3 -Bu deploy/oceancrest_tiers.py "$ENGINE" "$CANDIDATE" "$OUTPUT"
```

The runner checks the game executable and world manifest hashes, starts a loopback-only game for each class and saves a synthetic character. The separate fixture links the build tree's combat objects. The executable hash alone cannot verify the identity of those objects. Keep the build tree and binary together.

The fixture advances through levels using `up_level`. Each fight starts at full HP with the player attacking first. Each subsequent enemy turn allows an immediate auto-attack response by clearing the player's attack timer. Each pair starts with the same seed (monster slot × 1,000 plus 0–99). An equipped trial starts with a fresh copy of the saved axe. Damage and proficiency changes within a fight do not carry over to the next. The fixture stops at the death callback, before loot and XP processing.

These results isolate melee under fixed timing. They omit normal elapsed time, resting, additional gear, spell rotations, party support and progression through actual kills. They cannot predict a live player's win rate.

All 180 unarmed win counts reproduced the previous run. Each synthetic character's equipment display confirmed the two-handed axe before saving. The 24 result lines in class order, each terminated by a newline, have SHA-256 `0d04ea151d30270f60ebf1b715b4a99067176bae0d6ff6cd93d75c406ba070f2`.
