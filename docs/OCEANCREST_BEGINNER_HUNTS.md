# Oceancrest Beginner Hunting Grounds

World-only expansion for characters progressing from levels 1 to 10. From
Oceancrest Memorial Fountain, use `go hunttrail`. Move east toward higher
tiers, west toward earlier tiers, or `out` to the fountain from every
hunting room. All encounters are nonaggressive. Player killing is disabled
on the trail; ordinary combat and beneficial/offensive magic retain their
native rules. No old monsters, bounties, shops or trainer rooms are changed.

| Tier | Area | Wandering | Permanent |
|---|---|---|---|
| 1 | Wharfside Walk | Wharf rat | — |
| 2 | Sandy Cove | Sand crab | Rustclaw |
| 3 | Tidepool Crossing | Shoreline crawler | — |
| 4 | Brine Pools | Saltwater slime | Brinebelly |
| 5 | Clifftop Path | Coastal bandit | — |
| 6 | Reef Approach | Reef serpent | Fangscale |
| 7 | Smuggler's Landing | Smuggler scout | — |
| 8 | Wreckage Strand | Drowned marauder | Captain Blacktide |
| 9 | Stormfang Ridge | Stormfang wolf | — |
| 10 | Saltwatch Point | Tideborn raider | The Saltwater Warden |

The data file `content/oceancrest-beginner-hunts.json` defines the initial
level, HP, base XP/gold, damage dice, armor and accuracy for every template.
Wanderers use the native random population table (35% traffic, one creature
per eligible spawn event). Permanent means a fixed-room respawning enemy,
not an invulnerable creature. Named permanent timers range from 660 to 900
seconds and have higher HP and rewards than same-tier ordinary monsters.
The initial roster has no poison, drain, special spellcasting or exit blocks;
fine-tune rewards and difficulty after actual beginner gameplay.

## Stage and verify

The original-world audit confirmed that the stock fountain has four exits
and the proposed room IDs 8920–8929 are vacant. The stage-only writer also
reserves an entire unused monster table `objmon/m08` with templates 801–815.
Actual current-world reservations may differ. Stop if the native limits,
source layout, existing fountain, room IDs, template file, existing spawn
references or builder ranges conflict; do not overwrite existing records.

```sh
python3 -B deploy/stage-oceancrest-beginner-hunts.py "$REVIEWED_WORLD" \
    "$REVIEWED_NATIVE_SOURCE" "$NEW_CANDIDATE"
```

This compiles a standalone 32-bit record serializer, reads the world without
changing it, and writes only 12 files plus their hash manifest to a fresh
candidate directory. The entrance edit preserves all original room header,
entity and exit bytes; only the new named exit is appended. The native
test workflow checks exact templates, spawn tables, permanent timers,
collisions and disposable realm traversal. CI on the original engine does
not certify the private live native executable.

The stage tool defaults to the stock fountain SHA-256. If the retained
private world has a legitimately changed fountain record, independently
review its current identity, exits and contents, then explicitly pass
`--entrance-sha256` with that reviewed checksum. This stages a fresh
candidate; it never approves an older candidate against a new world.
Verify an existing candidate read-only:

```sh
python3 -B deploy/stage-oceancrest-beginner-hunts.py "$REVIEWED_WORLD" \
    "$REVIEWED_NATIVE_SOURCE" "$NEW_CANDIDATE" \
    --entrance-sha256 "$REVIEWED_FOUNTAIN_SHA" --verify-sha256 "$CANDIDATE_SHA"
```

The verifier independently regenerates every target byte and manifest
field; merely changing a candidate and its checksums is not sufficient.
No file is installed and no server is restarted by this command.

## Combat and permanent respawn regression

The disposable native replay now uses the original level-one fighter to
defeat the naturally spawned Wharf rat and the level-two Rustclaw. The
founder can restore the synthetic character's health and mana, but does
not damage the monsters, change the character's level or grant rewards.
The native saved player record is read to verify exact base XP and gold;
gold is collected through the game's normal loot command.

After Rustclaw dies, the native room writer saves its permanent death
timestamp. The replay restarts the disposable server and checks that the
monster remains absent and player XP/gold persist. After stopping the
test server, only that synthetic room's last-death timestamp is aged to
make the existing respawn interval eligible. A second restart must
restore exactly one Rustclaw. The reviewed world package and all five
actual respawn intervals remain unchanged. This checks the normal timer
condition without waiting the full interval; it is not a full balance
benchmark for every player class or all fifteen monsters.

## Private native verification

Run deploy/replay-oceancrest-beginners.py in fresh mount, network and
PID namespaces with the reviewed manifest and executable SHA-256 values.
Only starter templates, two existing rooms, the reviewed world changes
and the pinned binary enter the disposable game. The synthetic fighter
selects plain status, saves at the fountain after teleport, and uses
the displayed corpse ID to release the loot before picking up gold.
The portable test uses the stock direct ground drop.

The separate activate-oceancrest-beginners.py verifier checks the receipt,
manifest, running installation on disk and re-derived world records.
Its default mode performs no activation. Explicit --apply delegates to
the existing empty-realm installer with rollback backups. It passes the
identical binary on both sides and repeats the collision checks under
the update lock. Never copy the world package directly over the realm.
