# Private world reservation plan and legacy-room diagnostics

This is a **source-only staging gate**, not a world materializer or an installer.
The reviewed input and its exact output mapping contain private, undiscovered
content. Keep them outside the public checkout and do not upload them to GitHub.

## First address the legacy warnings

The pinned original Mordor distribution
(`05fa24e9d475636bb77020e00a3c2b77a21516af63eef7baf6779ffc1f75e0c0`)
itself contains 39 room records that fail the strict framing audit: 29 with
trailing bytes, eight with a different or zero header room number, and two
truncated headers. On the original archive all 39 compare byte-for-byte.
That **does not** establish that the private world's 39 warnings are the same.

On a protected, consistent offline copy of the actual private world, use:

```sh
python3 -B deploy/world-expansion/foundation/legacy_room_review.py \
  "$WORLD_COPY" "$INSTALLED_SOURCE_COPY" "$PINNED_ORIGINAL_ARCHIVE" \
  --private-output "$PRIVATE_DIR/legacy-room-review.json"
```

The CLI displays only aggregate categories and hashes. Its optional mode-0600
private file identifies exact warning records and original/current hashes.
It never extracts archive paths, changes a room, waives warnings or
authorizes allocation. Compare the actual private implementation of
`read_rom` and `load_rom` against the reviewed native ABI: the original loader
consumes the declared fields, ignores trailing bytes and sets the live room
number from the filename after read. The actual current engine may differ.
Do not fix or discard a historical room by interpreting trailing data as
irrelevant without that review. Short native records require separate
classification, reference reconciliation and protection from reuse. Resolve
unknown/dormant references and preserve all existing records. The reservation
tool stops on **any** remaining strict audit warning; no manual waiver or
force switch exists.

## Separate private inputs

1. Verify an immutable actual world copy and retain the aggregate digest
   from `audit_world.py`. Reconcile the full room, object and monster
   population with source/extension references and native persistent
   records (including dormant records and operator reservations), not just
   their visible names or the online player roster. The enhanced scanner
   also includes trap exits, creature room fields and numeric item template
   references. It still is not a full save or source cross-reference parser.
2. Independently review the actual native source manifest and compile the
   standalone expanded capacity candidate. Use the actual private header
   ABI, not the original public fixture header. Preserve every ABI field
   other than CMAX 2048 and OMAX 4096; keep `RMAX` unchanged. Verify all
   native indexing/storage limits before selecting real IDs.
3. Prepare `references.json` as a private operator-reviewed inventory,
   including every relevant ID **not safe to use** outside the audit's
   own reference scan:
```json
{
  "schema": 1,
  "native_source_manifest_sha256": "REPLACE_WITH_REVIEWED_SHA256",
  "scope": ["native-source", "extensions", "dormant-world", "persistent-references", "operator-reservations"],
  "excluded": {"room": [], "monster": [], "item": []}
}
```
   Empty arrays are valid only where independently verified. A hash or
   populated schema alone never proves completeness. Retain the actual
   reviewed source manifest and inspect any unclassifiable references.
4. Prepare the exact review JSON with the region key, original private
   manifest SHA-256, audited world snapshot SHA-256, canonical candidate
   ABI SHA-256, SHA-256 of the exact reference file bytes, exact contiguous
   room range and the explicit whole absent monster/item shard numbers.
   Obtain the candidate ABI from the compiled `get_abi` probe and hash its
   sorted compact JSON plus one LF with the reservation helper's
   `canonical` function. The operator supplies the actual range and shards;
   there are **no** live defaults in the tool.

The review schema is:

```json
{
  "schema": 1,
  "region": "blackthorn",
  "manifest_sha256": "REPLACE",
  "world_sha256": "REPLACE",
  "candidate_abi_sha256": "REPLACE",
  "references_sha256": "REPLACE",
  "room_range": ["REVIEWED_FIRST_ROOM", "REVIEWED_LAST_ROOM"],
  "monster_shards": ["REVIEWED_SHARD"],
  "item_shards": ["REVIEWED_SHARD"]
}
```

Replace range/shard placeholders with reviewed integers. The review itself
is pinned by its exact byte SHA-256. Do not use example or fixture numbers on
the live realm.

## Produce and independently verify a private mapping

```sh
python3 -B deploy/world-expansion/foundation/reserve_region.py \
  "$WORLD_COPY" "$INSTALLED_SOURCE_COPY" "$EXPANDED_SOURCE_COPY" \
  "$PRIVATE_MANIFEST" "$REVIEW_JSON" "$REFERENCES_JSON" "$PRIVATE_PLAN" \
  --review-sha256 "$REVIEW_SHA"
```

The plan uses exactly the manifest's room count; no occupied, referenced or
builder-reserved room can be assigned. It assigns unique monster and NPC IDs
from explicitly reviewed **whole absent shards** in the expanded namespace
(above the historical 1000-ID boundary) and item IDs from independent
whole absent shards. It refuses an existing shard, even if empty or
partially zero-filled, and refuses any referenced/reserved ID anywhere in a
selected shard, including its unused tail. Unused slots are recorded as part
of the reservation, not made available for automatic reuse. All output plans
are disconnected from the live world and written to a new mode-0600 file
outside the world directory. Standard output only provides counts and plan hash.

Repeat with the same inputs and `--verify-sha256 "$PLAN_SHA"` to regenerate
and compare the exact plan without writing. Any manifest, world, reference,
header ABI or review drift requires a newly reviewed plan. The operator must
cross-check canonical names, actual file inventory and committed reservations
again on the final frozen protected copy.

Next materialize only the reviewed mapping in a disposable source/world
copy. Verify native room/monster/item round trips, NPC services, spawn and
permanent timers, loot and party XP, hidden-route and quest behavior, no
overwriting or existing world regression. A reservation does not authorize
native records, connecting the area, installing a build or restart. No
public release or announcement until actual private playtesting and
guarded empty-realm activation.

The public fixture tests use synthetic content and the public stock archive;
they do not check live vacancy or reveal any private Blackthorn content.
