# HollowDeep adventurer provisions — draft candidate

Follow [AtlasMUD's public help](https://www.atlasmud.com/) as a gameplay reference when considering
future HollowDeep features, while implementing original world content,
commands and code. Its public food help describes hunger weakening
adventurers. HollowDeep additionally introduces a distinct thirst meter
as requested. Existing potion effects must remain unchanged.

## Proposed original balancing (not installed)

- A full food reserve lasts 120 minutes of online adventuring; a full water
  reserve lasts 90 minutes. Existing/new characters start full.
- At 25% remaining, natural HP/MP regeneration is reduced by half. At zero,
  natural regeneration stops. Warnings precede the critical threshold.
- After fifteen **online** minutes at zero, the user approved prolonged
  starvation/dehydration eventually killing the in-game character. The
  portable policy computes gradual damage at 2% maximum HP per full online
  minute (at least 1 HP), not twice for simultaneous hunger and thirst.
  Offline elapsed time does not count.
- Food replenishes only food; water replenishes only water. Existing
  potions remain their own consumables. Full meters reject unnecessary
  consumption. Reserve capacities, transitions and serialization are
  bounded and checked.
- Native delivery must first guarantee obtainable food and water
  (starter supplies, verified vendors and drinking sources), persistent
  player state, atomic consumption, countdown/score status, warnings,
  ordinary native damage/death handling and staff exemptions. Do not reuse
  unverified player timer fields or enable lethal damage without actual
  consumable availability and isolated restart/recovery tests.

The separate reserved HDTR4 receipt and narrow compare-and-swap policy
preserve all other records, reject unreviewed refill amounts and stale
transitions, and support repeated online ticks without allocating new
receipt slots. The independently tested ephemeral session clock charges only complete online
minutes, resets on each authenticated session, rejects discontinuities and
does not advance its committed timestamp until the native save succeeds.
An uncertain save stops the clock until recovery. The independently
tested portable policy supports the separately gated native gameplay
module below. The complete candidate is not installed on the live realm.
These are fictional adventure-game mechanics.

Run `sh deploy/provisions/test.sh`.

## Native pilot design (not enabled on the live realm)

The staged station design uses free, personal single-use trail rations and
sealed waterskins, at safe starter/settlement/respawn locations. The portable
ledger permits a revision-only supply-pack operation so the complete native
inventory snapshot can be committed once without altering the reserve totals.
The private isolated native fixture validated item identity, supply station
availability, and atomic native consumption. Combined release checks and
guarded deployment remain release gates. The tick-damage helper evaluates the state **before**
a batched online tick, counts complete minutes after grace, and never adds two
critical penalties. Natural-regeneration scaling is separate from spells,
potions and environmental damage.

## Native gameplay module (draft)
 
`native/provision_native.c`, `provision_native.h` and the independent
`provision_fence.inc` are the original module prepared for the reviewed
private engine. They depend on its native creature, save, staff and world
APIs and are not a standalone engine. The explicitly selected
`HD_PROVISIONS_PILOT` and `HD_PROVISIONS_EFFECTS` builds require separate
operator integration, isolated tests and guarded deployment. The fallback
reader uses neither gameplay selector, preserving the new records.
Help files are staged separately and the existing drink help must be
extended, not replaced. No live release is represented by this draft.

Native tests on the survival candidate passed physical supply consumption,
failure retry, uncertain-save fencing and restart recovery, authenticated
online ticks and offline pause, grace, lethal native death and access to
food/water after respawn. The disabled reader preserved the new map and
provisions state while normal saves continued. Real world records for
the three provision stations were validated in a disposable instance;
the existing native vigor potion restored missing HP while depleted.
