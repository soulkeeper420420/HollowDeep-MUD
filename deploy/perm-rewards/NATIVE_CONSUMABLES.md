# Permanent reward consumables: native effect preview

Proposed actual behavior for the rare bonus loot. No template IDs, production
item records, command routing or native issuance gates are installed by this
source package. It uses the public native structures with fixture callbacks
for authenticated identity, item classification, consumption and output.

- **Candy cane (5% proposed bonus roll on eligible permanent deaths)**:
  single use; restore up to 40 HP to each eligible living player in the same
  room, including the user and non-party guests. Cap at maximum HP. No mana,
  XP, gold, revival, monster healing, or changes to the cleric room-heal
  spell (whose current private source should be inspected separately).
  Preserve the candy if nobody needs healing; deny in no-magic or no-potion
  rooms and respect the native eligibility adapter. The 40 HP amount is a
  starting HollowDeep balance choice based on the public room-heal extension,
  not an asserted Atlas value.
- **Festival firework (3% proposed bonus roll)**: single-use harmless local
  celebration. ANSI magenta sparkle message only for players opting into
  color, reset afterward. Plain text for non-ANSI; auditory description for
  blind players. No damage, status, experience or global broadcast.

The real native `use` command in the public baseline resolves a specific
inventory object, otherwise may resolve an OUSEFL room item, and routes by
object type. A private adapter should intercept the exact recognized reward
*after* ordinary inventory resolution but *before* the stock item switch.
Do not make existing scroll/potion/wand paths treat these as spells; use
the actual private command grammar to implement `use candy` and
`use firework` without a target, with normal keyword/ordinal selection.
An unrecognized object must return to the regular native command unchanged.
No guessed item type or magic-power assignment.

The preview validates a living non-alias holder, one exact root inventory
instance with one charge, current room membership, finite nonduplicated list,
and verified descriptor eligibility. An exact trusted classifier must
recognize the item by true server template/instance metadata, never by name.
Recipients must be authenticated, in this room, living, and approved by the
existing native eligibility adapter (which must implement actual restrictions
such as protected staff or hidden sessions). No player can supply the callback.
No effect runs until the native consume transaction confirms removal; a
rejected removal changes no HP or output. Private integration must use a
single engine critical section and guarantee that consumption does not
reenter the command loop or invalidate the selected room membership or
character pointers. Uncertain or unverified consumption must not produce
the effect, and its recovery behavior must be tested. No private native
callback or object template is provided here.

Test:
`sh deploy/perm-rewards/test_native_consumables.sh /path/to/prepared/native/src_3.00`.
Tests include the sender, unrelated same-room player, full HP, low HP cap,
other room, dead, monster, alias, disconnected, blocked player, no-magic /
no-potion room, empty healing need, failed removal, duplicate roster,
malformed inventory, worn item, unauthorized target, ordinary item, repeated
use, and ANSI/plain/blind firework output. Verify actual private command
routing, real dropped templates, inventory capacity, real successful/failed
consumption, character save/reconnect and two players in an isolated realm
before admitting any live change.
