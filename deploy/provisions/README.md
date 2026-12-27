# HollowDeep adventurer provisions — portable policy candidate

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
An uncertain save stops the clock until recovery. The native gameplay hooks,
atomic inventory consumption and actual provision item registration must
still be integrated.

This directory is an independently tested portable policy, not a native
implementation or live update. Native integration and world content must
be reviewed and tested before activation. These are fictional adventure-game mechanics.

Run `sh deploy/provisions/test.sh`.

## Native pilot design (not enabled on the live realm)

The staged station design uses free, personal single-use trail rations and
sealed waterskins, at safe starter/settlement/respawn locations. The portable
ledger permits a revision-only supply-pack operation so the complete native
inventory snapshot can be committed once without altering the reserve totals.
Actual item identity, supply station availability and native consumption
remain release gates. The tick-damage helper evaluates the state **before**
a batched online tick, counts complete minutes after grace, and never adds two
critical penalties. Natural-regeneration scaling is separate from spells,
potions and environmental damage.
