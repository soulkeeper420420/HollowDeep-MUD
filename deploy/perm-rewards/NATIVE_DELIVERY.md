# Native permanent monster reward delivery — experimental integration

The delivery runtime creates actual original HollowDeep catalog objects after a
verified, claimed permanent-monster terminal event. It does not alter existing
experience, ordinary loot or the separate Artifact Night system. The exclusive
probability table remains 25/10,000 artifacts (0.25%), 300/10,000 fireworks
(3%), 500/10,000 candy (5%), 9,175/10,000 no bonus. An occupied artifact
selection is not rerolled.

## Session artifact policy

The three temporary gear types are realm-unique individually (one live lease
per type, not one per player). They are owner-bound, may be worn or unworn,
have **no timed usage limit, cooldown, or death expiration**, and must remain
with their owner on an in-session death. They are session-only: logout or
server restart ends the lease, not an elapsed-time countdown. Existing
permanent Artifact Night items are distinct and unchanged.

Candy and fireworks are real owner-bound, single-use inventory objects.
Candy restores up to 40 HP to eligible living adventurers in the current
room (respects no-magic/no-potion room restrictions); fireworks are harmless
room-local text/color effects. `use candy` and `use firework` require an
exact carried item, no target. Common reward issuance and consumption must
commit with the native atomic player-save mechanism before publishing the
in-memory inventory change or effect. If the commit result is uncertain,
the adapter fences stale saves and requires reconnection to reconcile.

## Integration contract and tests

The new fixed-size reward marker occupies reserved bytes within a fresh
catalog object's existing fields, without changing the native object ABI.
An exact marker, boot epoch, serial, authoritative pointer lease and native
owner binding must agree for a temporary artifact to be accessible. No player
command can issue reward metadata or set a roll. The checksum detects malformed
metadata; it is not a cryptographic authorization token. Temporary objects are
omitted from detached normalized player-save projections and prohibited in
standalone object serializers. Existing ordinary records are preserved.
Native transfer, container, vault, shop, death and equipment paths must respect
the validated restrictions. A questionable removal blocks its lease rather
than allowing another copy.

The native host and store adapter are experimental source components; they
are **not** an installer, do not automatically activate, and must not be
compiled for production without full private integration review. The fixture
switch is explicitly test-only. The private release gate requires a clean
source-pinned ELF32 build without forced rolls or diagnostics, synthetic
parser replay of all drop/equip/death/logout/restart/common-consumption
paths, fault and capacity checks, old-save compatibility, no saved temporary
copies, plus backup/rollback and empty-realm checks.

The public tests replay the complete 10,000-roll distribution through the
actual detached catalog allocator; additional host tests exercise native marks,
projection, death retention, logout removal and recovery fences. Run:

```sh
CC=gcc sh deploy/perm-rewards/test_native_delivery.sh /path/to/prepared-native-source
CC=gcc sh deploy/perm-rewards/test_native_host.sh /path/to/prepared-native-source
```

No player-facing release announcement is justified by source-level tests alone.
