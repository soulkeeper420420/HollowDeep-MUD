# Native NOSAVE / NODROP safety preview

This is a **detached fixture, not a deployed native patch**. The source-stage
permanent rewards policy has no new native flags or actual drops. This
follow-up uses the existing prepared public native structures and actual
legacy file and memory serialization entry points to test preservation of
normal equipment while excluding exact classified temporary artifacts. No
production path is read or written.

## Public native audit

- The original permanent spawn loop in `room.c:add_permcrt_rom` walks ten
  registered slots, loads a template and sets MPERMT on the real spawned
  instance. The death path in `creature.c` uses MPERMT for respawn, but
  original code also compares by display name. That flag/name alone does
  not establish a trustworthy slot, instance or death claim.
- The old `creature.c` drops ordinary gold and monster inventory directly
  to the room. The deployed corpse integration is newer than this public
  baseline. Do not graft a new death grant onto that obsolete direct-drop
  path or count each XP recipient as a separate death.
- `files1.c` writes object counts, raw object structs and nested objects,
  and writes creatures and rooms. `files3.c` provides a separate recursive
  memory serializer. The old `files2.c:save_ply` has both a raw and a
  compressed branch; login reconstructs inventory and clears ready pointers.
  Both native serializer forms must see the same filtered tree. Do not set
  a flag and assume that either writer excludes an item automatically.
- Normal disconnect calls `uninit_ply`, then saves and frees the player.
  Other calls to save can occur without this sequence. The public housing
  store also serializes objects directly, while its character snapshot
  separately normalizes worn gear. Inspect actual private home, clan vault,
  room, world/template, player, corpse, auction/trade and all backup/restore
  writers and readers before enabling artifacts.
- Existing internal HDO1 item metadata occupies part of `use_output` and
  validates a limited bitmask. No new persistent bit or metadata reservation
  is assigned here. Existing HI_DROP does not imply NOSAVE. No existing
  artifact or normal gear is reclassified by display name or flags.

## Preview contract

The trusted private classifier must identify the exact runtime artifact
instance against the lease registry; unclassifiable state fails closed.
The snapshot operates only on a detached, already normalized player, not
a live inventory/list. Ordinary root and nested items are copied without
altering content or the original graph, temporary leaves excluded. Unknown
classification, duplicate identity/cycle, null node, oversize/deep tree,
impossible temporary container, live worn pointers or native size/count
overflow rejects the *whole* snapshot. A separate strict subtree check
denies transferring any temporary or unknown nested item into persistent
storage. This is not a full storage or save adapter.

The caller holds the engine lock, uses an authentic instance classifier,
normalizes equipment and all derived stats on a detached player, and
verifies successful serialization before replacing any file. Do not fail
a normal save and discard the only current character copy; preserve the
old durable record on failure and solve the incompatibility before launch.
Neither the preview nor the tests normalizes worn equipment, handles
private compression or atomic transaction recovery, retires leases, or
creates a real native item. The existing persistent Artifact Night
remains outside the scope.

## Test and remaining gates

Run `sh deploy/perm-rewards/test_native_save.sh /path/to/prepared/native/src_3.00`.
The test links actual public `write_crt/read_crt` and
`write_crt_to_mem/read_crt_from_mem` and reads back synthetic ordinary
inventory, including a normal gem held in a container, while excluding
temporary root/nested items. It verifies original graph immutability,
same-name normal items, fail-closed states and count/depth bounds. PR CI
will repeat using native ELF32.

Next: inspect exact private death generation, corpse/floor/pickup paths,
all durable writers and restore paths. Implement the trusted artifact
identity and actual equip/use/transfer/removal gates. Verify actual worn
stats recalculation, disconnect, save, crash/restart, cap/rollback, and
existing Artifact Night in an isolated private native replay. No native
activation or live restart is approved by this source preview.
