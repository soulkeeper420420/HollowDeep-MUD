# Fishing, foraging and cooking profession progression (staged)

The first proposed progression policy is deliberately modest: each successful
committed fish, forage or cook action gives **one point** in that profession.
All start at level 1. Level 2 requires 5 successful actions, then 15, 30, 50,
75, 105, 140, 180 and 225 actions through level 10. Counts remain visible at
mastery; there are no stat, item, yield, cooldown or gold bonuses in this
release. Existing hunting, food, water, merchant, crafting and reward balance
remain unchanged. Earlier untracked actions are not backdated.

## Atomic native store boundary

The existing provision receipt is unchanged (versions 1–4). A separate
64-hex-character HDTR4 receipt with the reserved profession claim holds three
saturating action totals, the last committed provision revision and action.
The coupled CAS helper computes exactly one permitted progress transition from
the native old/new provision receipts and profession state; it stages both
changes on a copy of the native book. A full book with no allocated profession
receipt, a collision, inconsistent revision, mismatched prior state or partial
commit rejects without a two-step award. Exact joint readback is idempotent.
The actual native inventory delta must independently prove the reviewed output
and ingredient/grant transaction; the helper alone cannot distinguish ordinary
pack/purchase from a real cooking action, or fish from forage.

The optional HD_PROFESSIONS native hook calls the private store's new
hd_store_save_profession_checked contract **only** for real accepted gather/cook paths
after all existing checks. The store first prepares an opaque immutable preimage
with the same old provision and profession receipts; the hook releases it on
every outcome. The checked writer receives the authenticated pre-action
creature and staged native delta. Its persistent intent includes both profession
receipts and the action classification, with the exact pre/post provision and
inventory context already stored. The existing outcome policy adopts known
committed native inventory, verifies both receipts and only reports success
when both agree. An uncertain or partial readback retains the durable fence and
prevents a repeat. Normal timer, eat/drink, migration, purchase and other
non-profession paths call only the existing store and do not award experience.
The new read-only fields appear in the existing crafts command.

The public repository does not supply the actual private
hd_store_save_provision implementation. The new private store contract must
therefore be commissioned in the actual authorized native source. It must hold
the same player writer lock, compare the exact old player snapshot, validate
the craft inventory transition and classify the action from native audited
recipe/source, run hd_profession_cas, then serialize the complete unchanged
player data plus both receipts and the inventory change in one atomic
save. Never add the receipt after an item grant in a second save. The exact
idempotent helper return is a reconciliation/readback, not permission to
replay an inventory grant or report a second successful action. Existing
provision-only/save/remort code must preserve unrelated receipt entries.

## Linked character dashboard

HD_CHARACTER_PROFESSIONS (on the authenticated native profile adapter) and
--profession-dashboard (on the website, requiring --profile-dashboard) expose
only a bounded native snapshot of the three committed counts, timestamp and
recorded/untrained/unavailable state. Native generation checks bracket the
private record publication and broker v5 read; the website uses the already
confirmed server-side character link and never loads a raw save, receipt,
native account credential or inventory. Existing map v1/profile v2/bounty v3/
survival v4 remain compatible; the additional private generation file is
ignored by previous versions. The website does not award or tick experience.

## Private activation and recovery gates

* Audit current native writer/serializer, reserved receipt-ID availability and
  book capacity before enabling. A completely full book with no profession
  slot must fail closed, so plan capacity rather than breaking crafting for
  existing players. Confirm old-reader rollback preserves the new ledger and
  recognizes the extended persistent intent (or explicitly disables the
  feature and reconciles any pending intent before starting).
* Integrate the real store function and native compilation dependencies
  (profession_ledger.inc and existing provision/HDTR4 codecs exactly once,
  profession_native.h and profession_profile.h). Private source still needs
  actual ownership/lifecycle proof, version pin review and full native tests.
* Replay actual fish, forage, cook, missing ingredients, invalid area,
  exhausted gathering cooldown, full inventory, failure before save,
  uncertain rename/recovery, partial readback, reconnect, remort and same-name
  recreation; prove the 1-point receipt and output are atomic and no award
  comes from purchase, consumption, tick or website refresh. Include old
  v1/v2 migration, full ledger, attempts to duplicate a grant, second player
  isolation and exact backup/rollback. Never restore stale character data.
* Test distinct-UID broker v1–v5, missing/corrupt/retired files, authenticated
  desktop/mobile browser, refresh before and after native recording, and
  rollback without data loss. Only enable production after all checks and
  separate approval with an empty fenced realm.

The public fixture links the actual native craft path against a synthetic
atomic-store harness, independent of private player files. The HDTR4 tests
exercise real two-receipt CAS/codec, wrong action, malformed progress,
idempotence, capacity, partial previous provision write and old save migration.
These are source and isolated fixture verification, not production approval.
