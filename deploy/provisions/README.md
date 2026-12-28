# HollowDeep merchant provisions — proposed upgrade

The live PR #107 survival release supports online hunger and thirst,
original physical treasure maps, and safe station provisions. This
candidate changes the acquisition path to original HollowDeep
merchandise, using the native list, buy, eat and drink workflow.
AtlasMUD's [public help library](https://www.atlasmud.com/) is a gameplay
reference for food, drink and shops, not a source of copied game content.

## Eight original consumables (unchanged predecessor stock)

| Item | Command key | Points restored | Gold | Weight |
|---|---|---:|---:|---:|
| Oat bread | bread | +1 food | 5 | 1 |
| Trail cheese | cheese | +3 food | 12 | 1 |
| Smoked riverfish | fish | +4 food | 20 | 2 |
| Hearth stew | stew | +5 food | 28 | 2 |
| Springwater flask | water | +2 water | 3 | 1 |
| Berry cordial | cordial | +3 water | 9 | 1 |
| Mint infusion | tea | +5 water | 15 | 2 |
| Springwater jug | waterjug | +7 water | 21 | 2 |

Stock is materialized in existing native merchant depot room records as
ordinary permanent single-use merchandise; the stock planner inserts
records without changing existing merchandise, exits, or text. No grant
command creates carried supplies. Stock is listed and purchased from
Oceancrest Mountaineer's Supply, Bysantal's General Goods, Angry Camper
Hunting Supplies, and Nowhere Fast Traveler's Guild. Prices and restoration
values are original candidate tuning. The stock is not yet installed.

The native module identifies items by strict metadata (not just a name).
It copies a real purchased stock object into the buyer's inventory, removes
its permanent-stock flag, debits exact gold, and commits the complete
native snapshot and monotonic provision revision together. Consumption
removes only the selected inventory object and updates its reserve in the
same snapshot. Rejected transactions leave the inventory and gold intact;
uncertain commits retain the persistent recovery fence. Standard objects
and potion dispatch remain outside these provision-specific hooks.

Legacy, previously granted personal rations and waterskins can still be
consumed; the old provisions pack command no longer issues them. The
Tree of Life, respawn room and Oceancrest Main Street offer 7m 30s of
direct emergency relief at an empty meter only, with no inventory grant.
This avoids a zero-gold recovery trap.

Online-only depletion, regeneration reduction, 15-minute
grace, gradual in-game damage, existing native death handling, staff exemption
and the original HDTR4 storage format are unchanged. The ledger accepts only audited kind-specific item restoration sizes,
with proportional 7m30s empty-only emergency relief handled separately. The
current reserve capacities and versioned compatibility are described below.

## Integration and release gates

provision_items.def is the shared original item catalog;
merchant_stock.py is a read-only binary record planner, not a world
installer. The private native engine needs its narrowly scoped shop-buy
hook and source build selectors. Do not run a generic installer over the
live realm; the exact existing merchant/depot records must be reviewed,
checksummed and backed up under the separate operator release process.
The proposed native copies are not original object-template ID allocations.

Run sh deploy/provisions/test.sh for portable policy, journal, clock,
catalog and stock-plan tests. Private native gameplay, purchase fault,
legacy item, potion, restart, prior-feature regression, compatible
reader, backup and guarded empty-realm installation are separate
release gates. Website and Discord publication follow verified activation.

## Wilderness crafts — proposed follow-on

The live merchant update is the predecessor. This candidate adds original
fishing, foraging and cooking content, informed by AtlasMUD's public
food, herbs and merchant gameplay (not a reproduction of its world).
The existing eight provision item identities remain unchanged. One additional real
merchant stock item, the shoreline fishing rod (key rod, 25 gold,
weight 2), is added to each of the four reviewed depots by craft_stock.py.

* Fish at Wharfside Walk, Sandy Cove or Reef Approach to catch one rawfish.
* Forage berries, herbs or mushrooms at the reviewed shore and woodland
  sites listed by crafts. Berries can be eaten or cooked; raw fish, herbs
  and mushrooms require cooking.
* Cook at Oceancrest Main Street or the Dragon's Claw Tavern and Grill:
  roastfish = rawfish + herbs (+4 food points); wildstew = mushrooms + herbs
  (+5 food points); wildbrew = berries + water (+3 water points); compote = two
  berries (+2 food points).

Fishing requires a carried rod, no bait. One reliable gathering per
three online minutes, shared between fishing and foraging, persists
in the native character checkpoint. No gold, XP, skill levels, rarity
rolls or recipe gold values are introduced. Cooking is a two-input
one-output native transaction. It does not have a separate cooldown.
Gather and cook refuse combat, incorrect locations, insufficient
inventory space or missing inputs. A known rename adopts the entire
inventory transition once; uncertainty retains the durable intent with
input and output counts and fences further transactions.

The existing 64-character provision receipt remains v1 when no
gathering cooldown is active; a v2 form uses four formerly reserved
hex characters for the remaining online seconds. Both forms are
canonically decoded and validated. A new disabled rollback reader
must preserve v2 and purchased/gathered items. Never install the
previous binary against v2 receipts. Gathered items are strict native
inventory records rather than numeric world template IDs.

Run the expanded portable tests with sh deploy/provisions/test.sh.
Private native replays and guarded empty-realm deployment are separate
gates; the new stock and commands are not claimed live by this source.


## Personal hunger and thirst display

The separate display-only candidate adds hunger (food reserve) and thirst
(water reserve) to `info`/`information` and `score`/`health`/`sc`.
For example:

    Hunger (food): 7.40/10 (normal)
    Thirst (water): 0.00/10 (empty; 14m 59s grace)

Status is calculated from the existing decoded native provision receipt and
the actual normal/low/empty/critical policy. The view reads the latest
committed online counters, not a guessed wall-clock countdown. Staff,
missing receipts, invalid data, and pending recovery report exemption or
unavailability rather than inventing full reserves. It never calls tick,
ready/init, a save, a regeneration hook, or a death handler. Existing staff
exemption, effects, transactional consumption, persistence and broadcaster
behavior remain unchanged. The room-wide REPORT stays unchanged: it does not disclose
private survival information to observers. The established `provisions` command uses the same scale and remains the
full supply guide.

The guarded source-only adapter is `stage_status_display.py`. Pass the
reviewed private command4.c SHA-256 and a fresh OUT directory outside the
native input folder. It refuses changed anchors, duplicated hooks, and
checksum mismatch; it preserves the prior sheet-body bytes and score
blindness return. Example (on a disposable private source clone only):

    python3 stage_status_display.py /reviewed/source/command4.c /tmp/hd-survival-view \
        --expected-sha256 <reviewed-sha256>

For the display-only predecessor, copy the updated provision sources and
the staged command4.c only into a fresh private engine candidate; for the
point-scale update, review/commission the full changed source list and ledger
transition implementation below. Review their current private predecessors. Add the help guidance
to the existing provision help file. No change to native creature/object record layouts, build flags, room records
or object records is intended. The point-scale update versions the existing
fixed-size provision receipt in place, without changing player structure layout.
Actual private build and parser/command replay, rollback compatibility,
release approval, verified backup and empty-realm installation remain
separate checks. Do not use a previous portable source file to overwrite
a newer private native implementation without review.

Run `sh deploy/provisions/test.sh` and
`python3 -B deploy/provisions/test_status_stage.py --source <disposable-public-src_3.00>`.
The latter compiles the actual original info and health handlers, the
guarded transform, and the live provision adapter against synthetic
authenticated sessions with a controlled private checkpoint declaration
shim. It verifies precise values, low/empty/critical boundaries, personal
visibility, pager retention, blindness, recovery fences, unavailable state,
staff, and no save/player mutations. The actual current private engine and
store were not used in this source-only test.


## Ten-point reserves and varied doses

Food and water still persist in exact online seconds in the existing 64-character
receipt. The full time is now **60 online minutes food (3600 seconds)** and
**45 online minutes water (2700 seconds)**. One hunger/food point is 360 seconds
(6 minutes); one thirst/water point is 270 seconds (4 minutes 30 seconds).
The 15-minute empty-reserve grace, regeneration multiplier thresholds, death
dispatch, normal tick cadence and gathering cooldown remain unchanged. The same
0–10 reserve fullness now decreases twice as fast while online. Decimal
hundredths are truncated only for display: empty is 0.00, a tiny remaining
positive reserve shows <0.01, and 10.00 requires exact full capacity.
Fractional reserves survive depletion, consumption and reconnect; using an
item never rounds the stored values.

An old v1/v2 receipt retains its exact raw legacy seconds until the first
authenticated native provision transaction. The v1/v2 reader accepts the
original 7200/5400 capacity and v1/v2 gathering semantics; the v3/v4 reader
accepts the new 3600/2700 capacity with the exact same receipt layout. Odd
versions exclude the gathering cooldown, even versions carry it. A
read-only info/score view projects an old receipt without modifying it.
A separate native CAS migration advances the revision once and maps each
legacy reserve to its proportional new value, preserving empty grace and
gathering countdown exactly. Odd seconds round up to the closest new whole
second, except the last partial second below full rounds down, so positive
never becomes empty and partial never becomes full (at most 0.5 new second
rounding). A failed/stale/uncertain migration cannot authorize item
consumption or tick advancement. Unknown versions or invalid records fail
closed, and migrated receipts cannot convert back to legacy through the
new CAS. No offline depletion is introduced.

| Food / drink | Points | Seconds restored |
|---|---:|---:|
| Oat bread | +1 food | 360 |
| Trail cheese | +3 food | 1080 |
| Smoked riverfish | +4 food | 1440 |
| Hearth stew | +5 food | 1800 |
| Dune berries | +1 food | 360 |
| Saltleaf roasted fish | +4 food | 1440 |
| Wilderness stew | +5 food | 1800 |
| Dune berry compote | +2 food | 720 |
| Legacy trail ration | +2 food | 720 |
| Springwater flask | +2 water | 540 |
| Berry cordial | +3 water | 810 |
| Mint infusion | +5 water | 1350 |
| Springwater jug | +7 water | 1890 |
| Dune berry infusion | +3 water | 810 |
| Legacy sealed waterskin | +3 water | 810 |

Cap at 10 without discarding fractional existing reserves; an already-full
character retains the item and receipt. The committed actual gain is displayed,
not an exaggerated nominal item gain (e.g., a +3 food item at 9.75 displays
+0.25 food points and 10.00/10). Emergency relief also halves from 15 minutes to 7m30s (450 seconds),
only for an empty reserve. It retains its original relative 1.25 food or
1.66 displayed water points and does not alter the separate 15-minute grace. Native checkpoint CAS checks the same kind-specific
integer point doses and the separate empty-only emergency path. Item keys,
metadata, purchase prices and weights are unchanged, and the existing native
HDP2 object serialization does not include restoration seconds. New semantics
therefore apply to already-held provisions; no depot or bulk account rewrite.
Legacy receipts migrate individually through the existing native atomic store.

## Additional trail food stock — next release

| Item | Buy/eat key | Food restored | Gold | Weight |
|---|---|---:|---:|---:|
| Beef jerky | jerky | +1 (6 online minutes) | 6 | 1 |
| Turkey sandwich | sandwich | +3 (18 online minutes) | 14 | 1 |

The same four existing supply shops above offer both after activation.
Use `list`, `buy jerky` / `buy sandwich`, then `eat jerky` /
`eat sandwich`. Actual reserve gain is capped at 10; already-full
consumption preserves the item. No free grants, new shop locations, or
changes to the survival rules, ledger, receipt layout, legacy migration,
prices or bytes of the nine predecessor stock items.

`trail_food_items.def` adds two inline HDP2 merchandise identities, not
numeric object-template IDs. No native object ID is allocated: merchant
depot records contain the full permanent merchandise object; the native
purchase adapter copies it, removes only the permanent flag and commits
the gold debit, carried object and provision receipt together. The food
keys and names did not collide in the four disposable original depots
after reconstructing the exact eight-provision and rod predecessor.
The actual live private depots are not verified by this source candidate.

`trail_food_stock.add_trail_food` returns candidate depot bytes only.
It requires operator-reviewed SHA-256 pins for both shop and depot and
the exact nine pre-existing provision records, each once; it refuses
unreviewed HDP2 stock, duplicate or prefix-colliding keys/names, wrong
room flags/level restrictions, nested or malformed stock, changed
predecessor, and repeat addition. Only the object count and the two
appended 356-byte records change. Shop records, existing stock, exits,
and descriptive tails remain byte-for-byte identical. The reviewed
shop/depot pairs are 2252/2253, 1888/1889, 1885/1886, and 2316/2317.

The ordinary portable suite covers stock shape, failure and collision
cases; the native source replay checks the actual purchase and eat
adapter in all four shops against a synthetic store and checks the
four pinned original distribution depots reconstructed in memory.
Private commissioning must independently inspect and pin the actual
depot pairs, confirm live predecessor and collision-free native selection,
test `list` / `buy` / `eat` in an isolated native realm against the real
checkpoint API, verify purchase rollback/retained ownership, and back up
all changed records before the separate empty-realm installation. If
the predecessor is not present, stop rather than bypassing the checks.
A rollback after sale must retain both additional catalog definitions
so previously bought items stay edible even if the two depot stock
additions are removed. Do not restore old player files. All source
and stock changes here are proposed, not live.

Before private installation, review the native store's embedded provision ledger
implementation alongside all changed provision files. The same receipt length and field layout
are retained, but the candidate enforces the new restoration and scale migration
rules. **The former v1/v2-only binary cannot safely read v3/v4.** A compatible
rollback build must first be prepared and tested against migrated and unmigrated
records; it must retain v3/v4 data, or safely convert through a separately
reviewed reverse migration, rather than reinstalling an unmodified old binary
or restoring stale player files. Verify actual private store CAS/readback,
one-time migration through login/tick/consumption, interrupted migration fence,
new consumes/rollback-reader compatibility, unchanged old carried item
identity, no player/item/currency loss, and guarded empty-realm backup/rollback
on a disposable clone before enabling or publishing this update. Do not replace
unchecked private code.
The public fixture exercises the actual info, score, provisions, eat and drink
handlers with a synthetic private checkpoint API and deterministic monotonic clock;
the real private engine, player files, and deployed world are not accessed.
