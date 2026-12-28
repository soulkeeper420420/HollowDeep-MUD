# Native monster first-word target compatibility

Source-stage candidate, **not a production installation**.

Some monsters have a display name different in case from their stored
keywords. For example, the original HollowDeep street catalog includes
Barnacle Bill with the keyword `bill`; the engine's ordinary parser
lowercases `look barnacle` or `kill barnacle`, and legacy `EQUAL` uses
case-sensitive prefixes. This can fail even though the name appears in
the room.

The original matcher remains byte-for-byte: existing name and key matches
and their ordinals always take precedence. Only after no existing match,
an ordinary authenticated native player searching the current room's
monster list may resolve one **unique visible multiword display name** by
an ASCII case-insensitive prefix of its first word (at least two characters,
at most the original 20-character parser limit). Thus `look barnacle`
and `kill barnacle` can resolve a single Barnacle Bill if an old match
does not already exist. Existing verbs retain all combat, spell, room,
item and authorization checks. No creature names, keywords, world
records, player lookup, AI, DM/caretaker matching, or save data change.

Ambiguous new matches fail closed, even for default ordinal one; use an
existing distinct keyword (for example `bill`). Explicit ordinal two
or higher retains old behavior; a selector beyond the old matches is
not rerouted. Exact legacy player matches (including the original
first-character capitalization path) cannot be displaced by a new
monster fallback. Hidden monsters remain excluded from the new fallback;
invisible monsters require the native detect-invisibility flag. Blind
players, dark rooms without established light or racial vision,
non-current room actors and native aliases/malformed lists do not qualify.
A known legacy lookup remains unchanged even where that older verb had
different visibility behavior. No new remote query or global `EQUAL`
change is introduced.

## Verification

- `stage_native.py` writes only a new source directory and verifies exact
  public original or cumulative Party Finder predecessor checksums.
  Review any private-predecessor differences independently. The stage
  refuses unknown matching/visibility/combat source or a reused destination.
- `test_stage.py` checks source guards, no data/binary staging, and zero
  modifications to original inputs.
- `test_native.sh` links the real staged `find_crt`, real `has_light`
  and referenced native globals. Tests cover mixed case, old keys/name
  matches and ordinals, room/actor identity, exact player precedence,
  ambiguity, hidden/detect-invisible/darkness behavior, native DM/AI,
  malformed inputs and bytewise state immutability.
- The independent native CI workflow builds an actual ELF32 engine from
  the pinned original distribution and cumulative public stage; its
  archive-only disposable localhost replay exercises `look` and `kill`,
  legacy key and player selection, DM behavior, ambiguity and old ordinals.
  The fixture uses harmless, unkillable test monsters in a new synthetic
  template shard and does not load or edit existing production data.

A source-stage pass is not a live release. Native installation still
requires review of the exact private predecessor (including any new
class/staff, room-visibility or monster lookup hooks), isolated native
regressions, exact backups and compatible rollback, and an authorized
empty-realm installation. Never run this public transform against a live
world directory.
