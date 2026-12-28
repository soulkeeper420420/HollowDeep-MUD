# Character-linked exploration map — staged source

The current browser map records observations in local storage on a single
browser. This candidate adds the separate, authoritative account-map storage
foundation for persistent discoveries from both native and browser clients,
plus a read-only, searchable interactive map and known-direction route finder.

## Security and integration boundary

The native map store accepts a **server-assigned character-generation key**
(128-bit random identity, 32 lower-case hexadecimal digits). This is not a
character name, session transport token, username supplied by a browser, or
password. Native account creation and authenticated login now have an isolated
server-only generation index adapter; deletion/reset, recreation, rename
and remort still require complete private lifecycle audit before activation. A recreated name must receive a new generation. Existing
players must acquire a key through a durable native account operation, never
from an unauthenticated request. Do not turn this component on by substituting
a name or requesting credentials from the website.

A single native process owns the private map directory and its writes. Load
refuses symlinks, nonregular files, wrong owner, group/world permissions,
invalid or oversized input. Atomically replace a complete snapshot via a
same-directory temporary file, file fsync and directory fsync. A failed load
is never treated as an empty graph. A failed publication does not create
gameplay rewards or move a player. No browser or arbitrary web endpoint reads
the map files directly.

After native authentication, bind a session to the exact authenticated player
object and generation. Hook the actual visible local room renderer *after*
the darkness/blindness checks. Only record real physical room observations.
Room views while scrying or observing other players must not add records.
Record an edge only after successful player-controlled native traversal, then
confirm the destination rendered visibly: blocked commands, teleports, jumps,
remote scry and darkness must not guess an edge. Clear pending traversal at
native command boundaries and disconnect. Never enumerate the underlying world
or display undiscovered exit destinations. The graph holds at most 4,096
discovered rooms and 16,000 directed traveled links; the native adapter must
report capacity rather than silently erase history.

The HDEXP1 export is paged (24 records per response), revision-bound, and
restricted to the authenticated session. A browser requests each page with a
fresh unpredictable challenge. The challenge correlates replies; it is not
authentication. This protocol has no character-name argument. The web client
must check the current authenticated native connection, discard partial or
stale assemblies upon logout/account switch, and never cache them against a
typed username. Treat the stream as data, not HTML. Do not display transport
rows in the gameplay terminal; implement bounded framed-response handling
before activation. The browser candidate has a challenge-bound stream demultiplexer and a
capability-gated interactive component. The official bridge does not advertise
that capability by default; enable it only with the verified native release.

## Native/browser tests

    sh deploy/account-map/test_account_map.sh
    node deploy/account-map/test_account_map_client.mjs
    node deploy/account-map/test_account_map_stream.mjs

Coverage includes independent account generations, denied cross-account
access, persistent reconnect, duplicate observation, hidden/remote room denial,
blocked/teleport edge cancellation, bounded storage, corrupted record and
symlink refusal, stale page rejection, exact known graph decoding, and
directional route planning with no invented reverse exit.

## Live release gate

This is a guarded candidate, not a finished live installation. An isolated
32-bit native parser replay demonstrated authenticated character creation,
visible movement, directed route discovery, independent accounts, darkness,
teleportation without invented paths, and reconnect retention. The final
revision still requires exact native and browser replay, rename/remort/reset
lifecycle audit, blocked/scry paths, fault recovery, large graph and latency
checks, native and browser compatibility, and backup/rollback. Install only
on an empty realm; do not announce a live release before verification.
