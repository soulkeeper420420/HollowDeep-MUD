# Private profession receipt capacity gate

**Source-only commissioning helper.** This checks whether current characters
have enough receipt slots to start or continue profession training. It is
not a migration, player editing tool, or approval to enable native writes.
No real player inventory was audited or changed by the public tests.

## Why this gate matters

The HDTR4 receipt book has 256 entries; all three profession counters share
one entry. A full book with the valid profession receipt can still update
that same entry. A full book without it cannot enroll. A character without
a provision receipt needs **two** free entries (provision initialization and
profession enrollment), not one. A full legacy progression book is different
from a full HDTR4 book: never evict old receipts or increase a capacity
constant without checking both readers, snapshot limits and rollback.

## Private operator integration

On an authorized protected offline copy, enumerate the actual active native
save inventory (including offline characters, not merely online players).
Independently reconcile the expected count against the actual store manifest.
Process each unique canonical character exactly once. Do not count backup,
temporary, retired or unrelated records as active characters. Keep the
enumeration local; never export names, paths, receipt IDs, digests, or saves.
Ensure the copy is stable, and separately review unexpected/unreadable
files. An omitted decoder failure must never be treated as a missing
profession record.

The public `profession_capacity.h/.inc` accumulator uses the existing
HDTR4, provision and profession codecs exactly once. On the actual private
checkout, compile `native/profession_capacity_native.h/.inc` against the
reviewed existing `treasure_receipt.h` and linked real
`hd_receipt_decode` / `hd_receipt_lookup` implementations. Do not substitute
the public fixture legacy ABI header for the real native header.

Integrate as an offline tool, not a game command, website endpoint or
live save hook. The actual native decoder must first validate the complete
character body and determine its exact used-byte boundary. The capacity
adapter does not decompress or infer that boundary. For each canonical
save, call exactly one:

- `hd_profession_capacity_native(&audit, raw, raw_used, native_used)` after
  successful native body validation, including complete no-trailer and
  legacy-only saves. It decodes the actual trailer and checks both reserved
  IDs against the whole native receipt set, including legacy collisions.
- `hd_profession_capacity_observe(&audit, NULL)` after any failed body
  decode or unclassifiable save. Failed trailer decode inside the adapter
  already counts as invalid; do not count it twice.

Initialize with `hd_profession_capacity_init(&audit, expected_count)`.
After complete enumeration use
`hd_profession_capacity_report(&audit, output, sizeof output)`
with a `HD_PROFESSION_CAPACITY_REPORT_MAX` buffer. Share only that fixed
aggregate JSON (not per-character records). The expected count and caller
enumeration must be independently reconciled: the accumulator cannot detect
a duplicated file substituted for an omitted file.

## Interpret the aggregate report

- `expected`, `observed`, `valid`, `invalid`, `extra_input`: the inventory
  must be nonempty and fully classified with no excess or missing input.
  An intentionally empty private store requires separate operator review.
- `no_provision`, `legacy_provision`: distinguish initial provisioning
  from the separately revisioned legacy scale migration. Neither is an
  existing profession receipt, nor a reason to fabricate progress.
- `enrolled`, `unenrolled`, `full_enrolled`, `full_unenrolled`,
  `one_free`, `exact_fit`: total occupancy categories. Some counts overlap.
  Exact-fit new enrollment has no remaining headroom for other receipts;
  recheck the frozen snapshot immediately before enabling writes after
  the admission fence. Do not use a prior count as an assertion about live saves.
- `blocked_slots`: at least one needed reservation cannot be allocated.
  `blocked_revision`: no usable next revision (including legacy migration
  that would exhaust the revision before the next action). An invalid
  profession receipt, missing associated provision, legacy-scale
  association, future revision, bad CRC or reserved-ID collision is invalid.
- `capacity_pass` requires complete valid classifications, no extra inputs,
  no blocked slots or revisions. A false result prevents enabling profession
  writes until reviewed and resolved; do not disable old crafting or evict
  prior receipts to get a passing report. A true result is only the capacity
  gate, not proof of writer, gameplay, full-player serialization, pending
  intent, backup, empty-realm or rollback correctness.

Test real private native cases with one free slot and existing provisions,
one free slot with no provisions, a full unenrolled book and an already
enrolled full book, with actual inventory/cooldown/save results. Include
provision initialization, legacy migration, all three skill actions,
no double grants, and rollback with current receipts intact. Preserve
unrelated native receipt state in every outcome.

The public `sh deploy/provisions/test.sh` includes native C tests for
slot boundaries, corrupt/contradictory receipts, revision exhaustion,
incomplete and extra enumeration, unchanged input, bounded reports, and
the real public HDTR4 wrapper through a **synthetic** legacy ABI fixture.
The private decoder and whole-player capacity remain separate checks.
