# Combined permanent reward lifecycle replay

This source-only replay links every permanent-reward implementation plus
the existing corpse/ground-loot timer policy in one executable. It uses native
`mstruct.h` objects and the public engine's actual `compute_ac`, `compute_thaco`,
`write_crt`, `read_crt`, `write_crt_to_mem` and `read_crt_from_mem`. It does
not launch the MUD, use production records or install anything. Build from a
disposable native source tree:

    sh deploy/perm-rewards/test_native_replay.sh /path/to/src_3.00

The CI job uses the existing 32-bit compiler wrapper. Ordinary and fortified
builds, and ASan/UBSan builds can be exercised using CFLAGS. Only the legacy
constant global tables are uninstrumented in sanitizer builds.

## Scenarios exercised
- Wandering and non-combat kills do not receive a permanent bonus; a normal
  no-bonus roll and a claimed death cannot be retried.
- All three artifacts enter a corpse before the 60-second idle timer releases
  contents to the floor. Same-identity rolls while in the corpse or held do
  not redraw and produce no bonus. Direct corpse pickup leaves ordinary loot.
- A successful corpse interaction extends the deadline. The same corpse
  cannot be released by both a manual and delayed timer action. At 300 seconds
  after ground placement an unclaimed artifact retires; a collected artifact
  cancels the ground timer. Rejected removals retain the lease; uncertain
  removals block both decay and artifact reissue.
- All three artifacts reject drop, transfer, storage, save, sacrifice,
  enchantment, repair and similar actions. The fixture equips only a permitted
  class, checks real armor/THAC0 changes, refuses a non-normalized save,
  normalizes the test character and verifies actual native file and memory
  save roundtrips omit the artifact but retain ordinary loot, gold, XP and
  baseline derived stats. Worn artifact removal clears the slot and restores
  stats. Session mismatch does not release ownership.
- Candy and fireworks travel through the same origin, catalog and loot path.
  Failed consumption has no effect. Candy heals the two living room occupants
  (including the sender); fireworks reach both, not the adjacent room. Neither
  changes XP, mana or gold; repeated consumption is rejected.

## Commissioning handoff (not implemented by this replay)
The sidecar identity, spawn claims, physical list mutation, normalized
equipment, timer scheduling, class selection and removal callbacks are
fixture adapters. Private HollowDeep engine integration must identify the
actual exact spawn slot, kill-credit/terminal path, corpse ownership and
ordinary loot save paths. Never infer a permanent from its name or flags
alone. Existing native structures do not have header guards: modules use
`native_types.h`; if a private host already included `mstruct.h`, define
`HD_PERM_NATIVE_TYPES_H` before reward includes, without altering the
serialized layout.

Required private verification before enabling rewards:
1. On a disposable clone of the current private engine, trace every spawn,
   kill (including party/spell kills), despawn and corpse/loot interaction.
   Reserve each unique lease before creating the trusted native item. If
   creation or linking is uncertain, block instead of rerolling.
2. Audit all actual equipment, inventory, split, trade, guild vault, home,
   shop, repair, sacrifice, corpse/death, logout, link-loss and persistence
   commands. Use exact template and generation metadata; no guessed bits or
   world object IDs. Normal native equip restrictions must still apply.
3. Prove offline restoration and autosave cannot recover the temporary
   equipment or its derived benefits. Confirm a clean boot excludes all
   persisted copies and that ordinary worn gear and containers survive.
4. Replay ordinary mobs, real permanents, two players in a room and an
   adjacent player, full party XP/ordinary loot, 60s/300s decay, class allow
   and deny paths, refusal/uncertainty and death/logout/reconnect. Include
   a real command-parser test and native persistence formats.
5. Stage a private candidate with rewards disabled by default; independently
   verify package checksums, backup and rollback, exact native candidate and
   empty realm before any approved installation. Publish website and Discord
   notes only after a successful live verification.

The replay does not implement the private hooks, real native command/parser
behavior, native logout/death events, database persistence or actual live
world timing. It cannot authorize activation.
