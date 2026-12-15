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
Before activation, complete the private outskirts world replay and guarded
installation, then verify the actual installed world and new executable
with separate disposable character kill, loot, restart, and old/new
collection checks. A receipt-gated native activation adapter and publication
must follow that evidence. Never publish these commands as live before then.
