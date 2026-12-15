# Oceancrest outskirts — distributed level 1–15 candidate

This is a proposed world-only extension to the existing Oceancrest trail and
Bestiary release. It is not a new live release notice.

| District | Existing city entrance | Command | Levels | Rooms |
|---|---|---|---|---|
| Dunes | Main Street/Overland Drive Intersection (1009) | go dunes | 1–5 | 5 |
| Piers | Eidenhoft/Hillcrest/Marina Intersection (1021) | go piers | 2–6 | 5 |
| Marsh | Main Street/Waterfront Way Intersection (1028) | go marsh | 5–9 | 5 |
| Ruins | Oceanview Drive/Regalia Drive Intersection (1042) | go ruins | 10–15 | 6 |

Every hunting room offers an out exit to its own city entrance. Use deeper
and back within each district. Existing town streets, services, and the
Memorial Fountain are not assigned new monsters; the four entrance records
retain their original header, existing exit records, and entity trailer.
The native graph must verify each forward and return walk before staging.

The new roster has 21 ordinary wandering species, eight fixed-room
permanent guardians and 12 rooms with packs of up to two or three mobs.
Traffic is 55% in pack rooms and 65% in single-spawn rooms, per eligible
native random-population update. The guardians' base timers run from
340 to 600 seconds depending on tier. Ordinary base rewards range from
12–345 XP and 3–49 gold; guardians receive increased base rewards, within
the existing bounded serializer limits. Monsters are nonaggressive until
attacked. These are initial proposed balance values, not a completed solo
class balance benchmark. Existing Bestiary tracking, drops and rare-monster
rules are unchanged; the new monsters are not added to those systems yet.

## Release procedure

The stock-world test verifies the original city graph, all 29 native
monster records, group sizes, traffic, guardian timers and 26 exact world
targets, including rejection of occupied IDs, spawn references and wrong
entrance pins. The initial full website and native CI passed on the
distributed candidate (run 49428111781).

The separate multiplayer CI job starts a fresh portable ELF32 realm,
traverses the four original city walks and all 21 hunting rooms, confirms
the actual saved room number at every step, sees the eight guardians and
waits for a naturally arriving pack. Six offline release-gate tests reject
wrong or incomplete private receipts and changed candidate inputs. Neither
portable socket replay nor offline tests certify the private native realm
or authorize installation.


Use the authorized private native build host with the exact reviewed
Bestiary executable (the pin in outskirts.py). Independently inspect the
four actual entrance files and record their full SHA-256 hashes in a private
JSON object with string keys 1009, 1021, 1028 and 1042. Do not derive approval
from an unreviewed current file. Stage to a fresh private directory:

```sh
python3 -B deploy/outskirts.py "$CANDIDATE" --entrances "$REVIEWED_ENTRANCE_PINS"
```

Independently review its manifest hash and the original street hashes.
Run the isolated, loopback-only native replay in fresh mount, network
and PID namespaces, on the actual reviewed unchanged executable:

```sh
unshare --mount --net --pid --fork --kill-child=KILL --mount-proc \
  python3 -B deploy/replay_outskirts.py "$CANDIDATE" "$REPLAY" "$MANIFEST_SHA"
```

The replay must traverse all 21 rooms and all eight guardians, observe
a naturally arriving pack, verify representative level-one melee rewards
and a guardian death timer, and check exactly one eligible respawn after
restart. Only the stopped disposable room's death timestamp is aged.
The receipt cannot authorize an update without a separate reviewed hash.

```sh
python3 -B deploy/activate_outskirts.py "$CANDIDATE" "$REPLAY/result.json" "$HELPERS" \
  --manifest-sha256 "$MANIFEST_SHA" --receipt-sha256 "$RECEIPT_SHA"
```

The command above is read-only. After exact private replay and release
approval, the same reviewed command with --apply delegates to the existing
locked empty-realm installer with rollback. It preserves the executable.
Do not publish live notices until installed world hashes and running
server are verified.
