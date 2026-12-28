# Linked character dashboard (staging candidate)

The first dashboard milestone displays the linked character's level, health, mana,
experience, carried gold, five attributes, 20 worn/readied equipment positions,
weapon proficiency points and magic realm points. It shows the last recorded
UTC time; it is not a live combat monitor. Empty and unavailable are distinct.
Void is displayed only when the verified native Void reader is enabled.

## Data contract

The game explicitly selects these fields from its own authenticated, non-aliased
player body. There is no raw player save parser or object/creature serialization.
No passwords, flags, staff permissions, account passwords, inventory containers,
other characters, world secrets, or live position are part of the profile.
Equipment names are bounded printable text and HTML-escaped by the website.
Record writes are rate-limited per native session (30 seconds) and use private
atomic generation-keyed files alongside the existing native map data. No identity
is created or rotated by a profile read or write. The broker checks the current
character generation before and after the read, including missing files.
Existing native discovery files and broker protocol v1 remain unchanged.

The website uses the already-confirmed link from its server-side session, never
a name or generation supplied by a browser. The profile view is no-store and
read-only. A missing profile is not displayed as zero progress. A stale
generation cannot access the old profile. Broker v2 uses the same distinct-UID,
read-only socket boundary as map v1, and the profile response has its own small
validated schema. The profile is not public, and no new profile data is stored
in the website database.

## Exact native / website staging checklist

1. Keep the native engine and portal unchanged in production until private replay
   succeeds. Compile the exact private engine's account adapter using
   `-DHD_CHARACTER_PROFILE` and add the new `account_profile.inc` dependency to
   the private native Makefile. The include uses existing account-map modules;
   the updated account identity header/source include a read-only match function.
   Verify the private `ready[]` slot order, stat/point types, and the authorized
   session hooks. Enable `-DHD_CHARACTER_PROFILE_VOID` only with the verified
   private `hd_voidrealm_xp` implementation.
2. A visible physical room render or successful native web-link proof records the
   authenticated player's snapshot. The native adapter also exposes
   `hd_map_native_profile(creature *)` for an optional reviewed successful native
   save/quit checkpoint. Never call it on a loaded offline record or alias.
   Confirm real movement, equipment changes, training, reconnect, character
   deletion and recreation, and no account mixing in a synthetic native replay.
   A snapshot may be stale, particularly after a quick logout or a storage error.
3. Install the exact updated broker, decoder, client, and portal modules in the
   existing confined app directories. Preserve map v1 and the current website
   password policy. In a distinct-UID isolated rehearsal, check socket v1/v2
   compatibility, unauthorized access, malformed records, snapshot permissions,
   and retired-generation denial, then exercise desktop and mobile HTTPS.
   The website remains disabled until its launch command explicitly includes
   `--profile-dashboard` in addition to the existing `--map-socket`.
4. Back up native sources/binary and website/broker modules/settings; rehearse
   exact rollback. Do not restore an earlier SQLite database over current
   website writes or remove player data. A rollback can disable the profile flag
   without deleting snapshots. Require exact green CI, fresh guarded empty realm
   and verified admission fence before an approved native restart and web
   activation. Check service identities and confinement, paired-character gate,
   map availability and public website before announcing the release.

Later staged source adds bounty, survival and profession projections. See
[combined dashboard commissioning](combined-dashboard.md). Chronicle and
bestiary progress still require generation-safe native ownership proof; do
not infer them from raw player saves, character names or public catalogs.
