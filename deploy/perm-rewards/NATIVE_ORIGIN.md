# Native permanent spawn origin and one-death reward guard

This source-stage fixture uses the prepared public native room, creature
and flag structure with a trusted callback contract, but does not patch
actual spawn or death functions. No live changes.

The original public `add_permcrt_rom` in room.c groups matching template
IDs in ten permanent spawn slots and counts matching names already in the
room. `die_perm_crt` in creature.c may also be called on non-death events
and identifies a respawn by template display name. Neither proves a specific
instance came from a reviewed permanent slot or a genuine combat death.
A native private adapter must establish the exact allocated template ID,
room and actual eligible slot during creation, including repeated template
IDs and same-name different templates. If a private load, clone, spawn,
room reload or rename cannot establish that identity, skip the bonus; do
not infer it from name or MPERMT. No changes to original spawn/respawn
behavior in this preview.

The trusted hook records one active native instance per exact room and
slot, and one generation per instance; identical names in separate slots
are allowed. Stale generation, duplicate registration, capacity exhaustion,
or invalid/mismatched room, template or slot refuses new bonus eligibility.
The native lifecycle must retire the exact generation once removal is
verified. No reinitialization in the same process. Never persist the
registry or accept client-provided pointers or generations. Native engine
lock, real spawn authority, and trusted lifecycle callbacks are required.

A terminal-death hook must claim while the exact monster remains linked
and has reached zero HP, before corpse creation and before extracting
it. A verified terminal event consumes the claim even when no eligible
reward is issued. Require genuine combat, credited living same-room
adventurer, no alias/staff/merchant/summoned or charmed actor, current slot
and template identity. Additional private role and summon provenance must
be checked by the adapter. Charmed, moved, noncombat, or staff-killed
registered instances get no special reward. A positive-HP death path
requires private review, rather than treating it as verified. An ordinary
monster or restored snapshot with no exact registration receives no bonus.

A valid death draws one bounded roll; only an artifact selection draws a
separate artifact identity. Occupied identity, failed factory or invalid
RNG produces no substitute or retry. The return value is not an issuance
receipt; the native adapter must consume the result once, reserve the
artifact lease before creating its object, and add at most one extra
reward to the actual corpse; preserve existing XP, gold and signature
drops. The existing persistent Artifact Night remains separate. An
eligible result may later drive a single valour notice independently of
the bonus roll after implementing player preference and room visibility;
this preview sends no notices. All callbacks must be non-reentrant and
run under the engine lock.

Run `sh deploy/perm-rewards/test_native_origin.sh /path/to/prepared/native/src_3.00`.
The test exercises every possible roll through the claim gate, duplicate
kills and party credit, fake provenance, matching names in different slots,
wrong template/slot, stale pointer-generation reuse, staff/merchant or
charmed deaths, another room, missing credit, capacity limits and RNG
bounds. Actual private registered slots, death/loot hook ordering, native
corpse/floor/held lifetime and normal reward preservation still require
review and isolated multiplayer replays.
