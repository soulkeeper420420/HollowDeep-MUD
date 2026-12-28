# HollowDeep merchant provisions — proposed upgrade

The live PR #107 survival release supports online hunger and thirst,
original physical treasure maps, and safe station provisions. This
candidate changes the acquisition path to original HollowDeep
merchandise, using the native list, buy, eat and drink workflow.
AtlasMUD's [public help library](https://www.atlasmud.com/) is a gameplay
reference for food, drink and shops, not a source of copied game content.

## Eight original consumables

| Item | Command key | Minutes restored | Gold | Weight |
|---|---|---:|---:|---:|
| Oat bread | bread | 15 food | 5 | 1 |
| Trail cheese | cheese | 30 food | 12 | 1 |
| Smoked riverfish | fish | 45 food | 20 | 2 |
| Hearth stew | stew | 60 food | 28 | 2 |
| Springwater flask | water | 15 water | 3 | 1 |
| Berry cordial | cordial | 30 water | 9 | 1 |
| Mint infusion | tea | 45 water | 15 | 2 |
| Springwater jug | waterjug | 60 water | 21 | 2 |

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
Tree of Life, respawn room and Oceancrest Main Street offer 15 minutes of
direct emergency relief at an empty meter only, with no inventory grant.
This avoids a zero-gold recovery trap.

Reserve capacity, online-only depletion, regeneration reduction, 15-minute
grace, gradual in-game damage, existing native death handling, staff exemption
and the original HDTR4 storage format are unchanged. The ledger accepts
only audited restoration sizes (15, 30, 45 or 60 minutes).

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
The existing eight provisions stay unchanged. One additional real
merchant stock item, the shoreline fishing rod (key rod, 25 gold,
weight 2), is added to each of the four reviewed depots by craft_stock.py.

* Fish at Wharfside Walk, Sandy Cove or Reef Approach to catch one rawfish.
* Forage berries, herbs or mushrooms at the reviewed shore and woodland
  sites listed by crafts. Berries can be eaten or cooked; raw fish, herbs
  and mushrooms require cooking.
* Cook at Oceancrest Main Street or the Dragon's Claw Tavern and Grill:
  roastfish = rawfish + herbs (45 food); wildstew = mushrooms + herbs
  (60 food); wildbrew = berries + water (30 water); compote = two
  berries (30 food).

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

    Hunger (food): 120m 00s / 120m (normal)
    Thirst (water): 0m 00s / 90m (empty; 14m 59s grace)

Status is calculated from the existing decoded native provision receipt and
the actual normal/low/empty/critical policy. The view reads the latest
committed online counters, not a guessed wall-clock countdown. Staff,
missing receipts, invalid data, and pending recovery report exemption or
unavailability rather than inventing full reserves. It never calls tick,
ready/init, a save, a regeneration hook, or a death handler. Existing staff
exemption, effects, consumption, persistence and broadcaster behavior remain
unchanged. The room-wide REPORT stays unchanged: it does not disclose
private survival information to observers. The established `provisions`
command remains the full supply guide.

The guarded source-only adapter is `stage_status_display.py`. Pass the
reviewed private command4.c SHA-256 and a fresh OUT directory outside the
native input folder. It refuses changed anchors, duplicated hooks, and
checksum mismatch; it preserves the prior sheet-body bytes and score
blindness return. Example (on a disposable private source clone only):

    python3 stage_status_display.py /reviewed/source/command4.c /tmp/hd-survival-view \
        --expected-sha256 <reviewed-sha256>

Copy the four updated provision source/header files (provisions.c,
provisions.h, native/provision_native.c, native/provision_native.h) and
the staged command4.c only into a fresh private engine candidate
after reviewing their current private predecessors. Add the help guidance
to the existing provision help file. No change to native structs,
build flags, serialized player data, room records or object records is intended.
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
