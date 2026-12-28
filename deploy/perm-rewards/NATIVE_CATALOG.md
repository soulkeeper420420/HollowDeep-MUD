# Proposed permanent reward native catalog

This is a detached native record factory for isolated balance testing,
not live item records, IDs, or trusted metadata. The previous source-stage
reward, origin, consumable effect, NOSAVE and lease adapters must be
integrated with the real private engine before issuance. The catalog never
makes an artifact persistent or sends it to a player.

The original public 32-bit native item archive uses 352-byte object
records (see the trusted layout check in
`deploy/release-studio/native_layout.c`). A read-only scan of the prepared
original distribution's ten numbered object files, excluding blank and
non-weapon records, found a highest valid nonnegative base weapon mean of
15 (lightning javelin, 6d4; heavy wine bottle, 15d1); other strong examples
include a 5d3+4 hammer at mean 14 and 3d6+3 sickle at mean 13.5.
The strongest observed shield contributes 11 armor (spiked shield).
Oceancrest's checked source includes Blacktide sabre at 1d10+3 and
Coalheart warhammer at 1d11+3. These are source observations, not the current
live item's entire damage formula, private world catalog or an Atlas rate.

Proposed initial temporary items:

| Artifact | Native item type / slot | Base damage range and mean | Other stats | Classes |
|---|---|---|---|---|
| Aetherwake Blade | Sharp / wield | 6d6+8, 14–44 (29 mean) | +5 weapon adjustment | Fighter, Barbarian, Paladin, Ranger |
| Wyrmglass Bulwark | Armor / shield | None | 25 armor contribution | Fighter, Barbarian, Paladin, Ranger, Cleric |
| Stormglass Oracle | Blunt staff / wield | 4d8+6, 10–38 (24 mean) | +4 weapon adjustment | Mage, Cleric, Bard |

These intentionally exceed strong ordinary gear, with rarity constrained
by the reviewed 0.25% combined artifact roll and realm-unique leases.
Each gear prototype has 180 durability, no base sale value, no repair
(native ONOFIX plus private lifecycle refusal), ordinary class restrictions,
and no random enchant or auto-critical flag. No new spell is attached to
the Oracle; its base damage makes it an unusually strong mage- or
cleric-friendly staff. Any actual magic multiplier is a separate balance
change. No new class access is granted or normal item changed. No claim
that a weapon's mean base roll equals final combat damage: class,
proficiency, strength, criticals, bonus and target modifiers still matter.

The consumable templates are single-use MISC items, candy cane and
festival firework, with no magicpower or new native opcode. The real
private `use` adapter must classify exact factory metadata and route to
the tested effects, not to the ordinary unrecognized MISC handler. No floor
use, merchant price, persistent gear flag or template ID is guessed.

Original item names/description are only for display; native identity must
come from the private trusted factory, not the catalog names or mutable
fields. The private factory must reserve the realm-wide lease *before*
allocating an artifact, bind the exact created corpse instance, and ensure
no native serialization or template load can bypass it. Consumable items
are independent of the temporary artifact registry. Preview results
must never be materialized as a standard world template.

Run `sh deploy/perm-rewards/test_native_catalog.sh /path/to/prepared/native/src_3.00`.
Tests verify all five detached item records, native class masks, absence of
unreviewed IDs/markers/charges or durable flags, exact bounds, and actual
public native compute_ac/compute_thaco before/after equipping/removing the
shield and weapons. Native global constant tables are linked without
sanitizer instrumentation to discard legacy unrelated command tables;
the derived-stat functions and fixture are instrumented. Private isolated
combat replay must still verify durability, all class restrictions,
damage calculations, critical effects, repair/enchant, actual wear stats,
PvP balance, removal on logout/death and persistence exclusion before
live use.
