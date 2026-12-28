# Linked survival and gathering dashboard

Optional read-only card for the existing character dashboard. It displays the
actual committed native food/water reserves in the live 0–10 scale, normal/low/
empty/critical conditions, grace remaining at last recording, and the shared
online gathering cooldown (not profession XP or a profession level).
A website refresh does not tick, migrate, initialize, change or save anything.

The authenticated native provisions projection uses its existing checked native
session, eligibility, pending-operation and committed receipt reader. On legacy
receipt v1/v2 it uses the same non-mutating current-scale projection already used
by native info/score; migration on a subsequent native action remains unchanged.
Missing, unavailable and staff-exempt states have no reserve values. The real
native adapter records a separate owner-only HDSURVIVAL1 generation snapshot via
the existing rate-limited profile hook; check identity before/after publication.
The confined broker v4 validates only this snapshot and the authenticated linked
generation before and after the read. Existing map v1/profile v2/bounty v3 are
unchanged and do not need access to this file. No raw saves or credentials are
read by the website.

## Private activation gates

* Inspect the exact private native provision adapter and its current receipt
  version, caps (3600 food / 2700 water seconds), 900-second grace and 180-second
  gathering cooldown. Review and apply only the guarded
  HD_CHARACTER_SURVIVAL projection and account-map include/header in the actual
  native build; keep older receipt compatibility and current private Void
  reader. Account adapter, the native provision compilation and dependency lists
  must include the new sources. Never call the read hook under the player writer
  lock or from an alias or unauthenticated/offline player.
* With two distinct disposable native generations, verify legacy and current
  receipts, full/low/tiny/empty/grace/critical and absent/paused/exempt handling,
  successful eat/drink/gather, cooldown recovery online, no offline countdown,
  immediate logout and reconnect. Website refresh must not mutate the legacy
  receipt, perform a tick or consume a supply, and must never show another
  generation's data. Record the timestamp to seconds. Repeat the bounty card
  gate: record ready-to-claim, claim in game and immediately disconnect inside
  the recording interval, then reload. The prior snapshot is labelled at last
  sync; the actual in-game board is authoritative. Reconnect and verify the
  next native observation refreshes the committed state without another award.
* Replay distinct service UIDs, broker v1/v2/v3/v4, denied peer, retired
  generation, failed file publication and desktop/mobile HTTPS. The optional
  website launch selector --survival-dashboard requires --profile-dashboard;
  preserve old settings and exact backup rollback. Empty realm and separate
  authorization remain required before activation; no user saves or website
  account database restored over current player data. Previous code ignores
  the new separate file.

Provision skills/XP are not stored in the reviewed native ledger. This card
reports the actual shared cooldown only; future profession progression requires
a separately reviewed transactional native achievement/experience system.
