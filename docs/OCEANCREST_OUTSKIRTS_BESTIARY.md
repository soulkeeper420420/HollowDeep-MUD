# Oceancrest Outskirts Bestiary and equipment

This source candidate follows the four-district world expansion (PR #59).
It is not a live release. The existing 18-entry Bestiary, discoveries,
equipment records, title thresholds, and save file remain unchanged.

## Proposed player commands

- `bestiary outskirts` — 29-monster progress, four district totals and title.
- `bestiary outskirts dunes`, `piers`, `marsh`, `ruins` — discovered monsters, locations and kill counts in the chosen district.
- `bestiary outskirts drops` — observed equipment grades, with exact item names available by monster keyword.
- `bestiary outskirts brassback` — one discovered monster and known equipment.
- `bestiary outskirts rewards` — new collection titles.

The separate book unlocks Dune Wayfarer at 5 discoveries, Harbor Tracker at
12, Coastwarden at 21, and Outskirts Chronicler at 29. Titles are collection
labels; no extra XP, gold, combat bonuses or set bonuses are granted.

## Equipment

Only an eligible finishing player who contributed damage receives a recorded
kill. The monster's room, name, keyword, level, permanent state and native
flags must match the reviewed roster. The normal death hook creates loot on
the existing corpse; staff kills, unrelated creatures and followers do not
qualify. Existing trail rolls are not changed.

| Source | New item pool | Chance per eligible kill |
|---|---:|---:|
| Ordinary wanderer | 15 level-tier trail pieces | 20% |
| Ordinary wanderer | 4 district rare pieces | 5% |
| Named guardian | 8 unique signature pieces | 2% |

An ordinary kill yields at most one of the two rewards. A named guardian
rolls once for its unique signature; there is no guaranteed drop or extra
roll. The 98% of guardian kills without equipment still give normal XP,
gold and Bestiary kill credit. The original live trail remains unchanged.
The existing rarity
and enchantment rules are reused; the new gear keys do not activate the old
armor sets. Initial armor and weapon values are proposed balance values,
not a full level-15 class benchmark.

Signature pieces: Brassback carapace, Wickbane lantern charm, Keelpinch
gauntlets, Lockjaw pier sabre, Fenwick toll ring, Rootmaw barkguard,
Coalheart warhammer, and Stormreave crown.

## Native compatibility

Outskirts book records use a separate version-1 file per character with
29 stable registry slots. The old 18-slot book is never migrated or rewritten
by new-region kills. Invalid or corrupt books are refused rather than
reset. If the new book cannot be written, the normal corpse reward is still
created. No native character, creature or object layouts change.

Native CI compiles the actual old and new death handlers using original
ELF32 headers, checks all 2,900 possible valid equipment rolls across the
29 entries, 87 eligible kills, exact 2% signature odds, legacy book
preservation, rarity keys, ownership separation, title
thresholds and invalid/corrupt record handling. This is not evidence of a
private multiplayer release.

## Stage-only handoff

The source build can be prepared against the retained reviewed Bestiary
manifest and the exact live Bestiary executable hash. Supply its
independently reviewed SHA-256:

```sh
python3 -B deploy/stage_outskirts_bestiary.py "$BESTIARY_PARENT_MANIFEST" "$NEW_CANDIDATE" \
    --parent-sha256 "$REVIEWED_PARENT_SHA"
```

This produces a private successor with only global.c, creature.c and the
native executable changed. It does not install the world or executable.

## City population

For the combined street release, stage the world with `--city` in addition to the reviewed entrance pins. The world inventory then has 41 files, including 15 additional original street records. The combined installer checks 44 targets. Slots 930–948 supply separate city wildlife. See the [player guide](PLAYER_GUIDE.md#hunting-around-oceancrest). The street release requires the combined replay and installer. The original district-only verification below remains available for comparison.

## Combined release handoff

Full website and native CI, including all 2,900 equipment-roll cases and
87 eligible kill records, passed for the 2% drop-rate candidate in run
49430285042. The follow-up combined release gate must also pass CI and
private host replay.

Stage the four-district world separately using the independently reviewed
entrance pins documented in OCEANCREST_OUTSKIRTS.md. Both candidates must
match the same live Bestiary predecessor. Do not activate the world first
if using the combined procedure. Independently review the exact world and
engine manifest SHA-256 values.

From the authorized private native host, run the combined replay:

```sh
python3 -B deploy/replay_outskirts_combined.py \
    "$BESTIARY_PARENT_MANIFEST" "$WORLD_CANDIDATE" "$NEW_CANDIDATE" "$REPLAY" \
    --parent-sha256 "$REVIEWED_PARENT_SHA" \
    --rooms-sha256 "$WORLD_MANIFEST_SHA" \
    --engine-sha256 "$ENGINE_MANIFEST_SHA"
```

The driver creates a fresh mount/network/PID namespace and a loopback-only
disposable realm. It checks all four route walks, natural pack arrival,
all eight guardians, representative native melee rewards, death timer,
single respawn and collection persistence. A synthetic original Bestiary
record must remain byte-identical. New kills and observed gear must belong
only to the test character and persist across restart. No real player's
records are copied. The exact 2% odds are checked by the native harness;
the actual gameplay replay does not force a signature to drop.

Independently review the resulting receipt and its SHA-256. Then verify
the whole 29-file release without making changes:

```sh
python3 -B deploy/activate_outskirts_combined.py \
    "$BESTIARY_PARENT_MANIFEST" "$WORLD_CANDIDATE" "$NEW_CANDIDATE" \
    "$REPLAY/result.json" "$HELPERS" \
    --parent-sha256 "$REVIEWED_PARENT_SHA" \
    --rooms-sha256 "$WORLD_MANIFEST_SHA" \
    --engine-sha256 "$ENGINE_MANIFEST_SHA" \
    --receipt-sha256 "$RECEIPT_SHA"
```

Only after private replay and release review may the authorized operator
add --apply. This delegates to the existing locked empty-realm installer,
checks both candidates and the replay again under the lock, and uses one
backup/rollback-protected installation for the 26 world files and three
native targets. A stale world or executable, incomplete receipt or active
realm is a hard stop. Verify the installed hashes and server operation
before publishing website and Discord live notices. No private replay
or activation is claimed by this source candidate.
