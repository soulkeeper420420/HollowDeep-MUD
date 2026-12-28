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
