# Oceancrest starter and melee audit

See the [paired axe comparison](OCEANCREST_PAIRED_TRIALS.md) for all twelve classes and the updated runner.

The first permanent encounter is a sharp increase in difficulty for unarmed characters. At level two, the Fighter won 99 of 100 Sand crab trials and 51 of 100 against Rustclaw. The Cleric went from 87 wins to 7. Test the starting axe and access to spells before changing monster health or damage.

## Unarmed results

The isolated run at `7b4baa6` completed 18,000 fights across 12 classes and 15 monsters. The table gives selected verified counts from the run logs. Each entry is wins out of 100 at the opponent's level.

| Class | Wharf rat (1) | Sand crab (2) | Rustclaw (2) | Saltwater slime (4) | Brinebelly (4) | Coastal bandit (5) | Reef serpent (6) | Fangscale (6) |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| Assassin | 100 | 99 | 62 | 87 | 5 | 48 | 27 | 0 |
| Barbarian | 100 | 100 | 66 | 97 | 8 | 75 | 49 | 0 |
| Cleric | 99 | 87 | 7 | 15 | 0 | 1 | 0 | 0 |
| Fighter | 99 | 99 | 51 | 87 | 7 | 54 | 30 | 0 |
| Monk | 100 | 99 | 52 | 93 | 22 | 100 | 100 | 23 |
| Necromancer | 87 | 45 | 0 | 2 | 0 | 0 | 0 | 0 |
| Ranger | 100 | 97 | 31 | 70 | 0 | 29 | 7 | 0 |
| Thief | 100 | 99 | 42 | 74 | 0 | 40 | 12 | 0 |

Of these eight, only the Monk defeated the level-ten Tideborn raider in any unarmed trial (41/100). None defeated the Saltwater Warden unarmed.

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

The fixture advances through levels using `up_level`. Each fight starts at full HP with the player attacking first. Each subsequent enemy turn allows an immediate auto-attack response by clearing the player's attack timer. Each trial starts with the same seed (monster slot × 1,000 plus 0–99). The fixture removes equipment before combat. Damage and proficiency changes within a fight do not carry over to the next. The fixture stops at the death callback, before loot and XP processing.

These results isolate melee under fixed timing. They omit normal elapsed time, resting, additional gear, spell rotations, party support and progression through actual kills. They cannot predict a live player's win rate.
