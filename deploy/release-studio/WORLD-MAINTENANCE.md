# World publication maintenance coordinator (not commissioned)

This milestone adds a durable, single-file operator transaction coordinator and
an Admin-only **Maintenance Monitor** view. No root service, network rule,
native publisher, operator credential or production adapter is installed by
these files. The existing REPORT help pilot is untouched.

## Operator-side contract

`world_publish_transaction.py` accepts the independently recollected, validated
single-record evidence from `world_publish_proof.collect`. The adapter must
validate the exact reviewed native ABI and current runtime on the authorized
host and supply the actual protected common native-update lock, exact world
directory identity and native UID/GID/mode, exact singleton operator
allowlist, real clock, and the approved private operator directory. The
coordinator takes both the common native lock and its own journal lock.
The production adapter must pin these paths and the operator UID to root;
they are deliberately not web parameters or command-line options.

The independent operator permit is a private, exclusive 0600 JSON file in a
0700 directory inaccessible to PHP, named by a fresh 32-character job ID.
It binds the exact current review digest, artifact and plan hashes, verified
backup ID, exact target and record ID, before/after SHA-256 values, action,
original publication ID for rollback, issue/expiry times (maximum five
minutes), and typed PUBLISH/ROLLBACK target confirmation. A web review is
never an operator permit. The publish permit cannot outlive the protected
evidence. No duplicates, replays of a completed reviewed backup, or second
successful rollback of one original release. Permit creation and the operator
authorization policy are separate commissioning work.

## Maintenance sequence

1. Verify permission, approved exact single existing target and bytes; acquire
   the existing common native update lock and private journal lock.
2. Record durable intent in a private job directory and copy/verify the current
   bytes (0600, fsynced); refuse changed native file owner, mode or baseline.
3. Fence **all** native ingress without disconnecting established sessions.
   If any native socket remains established, defer and restore ingress without
   stopping the realm. Count includes unauthenticated connections.
4. Require confirmed zero connections, stop/quiesce the native engine and
   independently prove no other native writers; recollect authorization, test
   and backup evidence and cancellation from fixed protected sources.
5. Stage, fsync and atomically replace exactly one file via its pinned directory
   descriptor; preserve native owner/group/mode and verify the installed hash.
6. Start privately with ingress still fenced; verify actual native runtime
   behavior, target checksum and zero external connections. Record a durable
   ready-to-reopen state, then reopen ingress and record the final result.
7. If a failure occurs before any attempt to reopen, compensate only while
   fenced and quiescent and only if the expected before/after checksum remains.
   Restore from the protected, verified copy; verify baseline runtime before
   reopening. Any foreign edit, ambiguous lifecycle state, unknown count, or
   failed original verification retains fencing for operator reconciliation.
   If reopening may have been attempted, re-fence without kicking clients and
   never automatically undo bytes potentially observed by players.
8. A crash or incomplete journal blocks further jobs. Do not automatically
   retry, clear the journal, or reopen ingress. Inspect the private durable
   journal, retained backup, exact native file hash, and actual lifecycle/fence
   state. Explicit rollback of a successful publication is a separate new
   permit and transaction that makes its own verified backup of the current
   candidate first.

The test adapter binds actual loopback sockets and checks refusal of new
connections during fencing, preserves accepted connections and models engine
stop/start and private runtime checks. It is **not** a production firewall
or systemd controller. It exercises late connections, changed/expired evidence,
unknown counts, interruption, tamper, separate rollback, lock contention and
compensation. A production adapter must independently prove those same
properties using the actual native service, bridge, ports, service dependencies
and authorized maintenance mechanism. Do not open a public test port.

## Maintenance Monitor

The website reads only a minimal six-field protected status projection:
`schema`, `id`, `action`, `target`, `status`, `updated_at`. The future adapter
can generate this via `maintenance_projection(journal)` and atomically publish
it into a separate root-owned, non-web-writable status directory with group read
access. Do not copy the private journal, permit, hashes, player data or backup
bytes into the status file. The view rejects writable, linked, malformed or
unexpected status records, labels old receipts historical, and rejects all
POST requests. A receipt is not a current ingress/occupancy or service health
assertion. No status file is created by the website installer.

Run `python3 -B deploy/release-studio/test_world_publish_transaction.py` and
the existing Release Studio CI. Before any real installation or live
publication, review the protected host adapter and systemd isolation proof,
select one exact existing native record, obtain a specific Admin authorization,
test using a disposable service and synthetic data, and never disrupt an
occupied realm.

## Operator permit and isolated Linux lifecycle proof

`world_publish_operator.py` adds two operator-only library functions, with no
command-line or web entrypoint. An independently authorized operator confirms
all of: action, exact target, full current SHA-256, and full replacement
SHA-256. The function re-collects the protected evidence and checks the exact
bytes again before writing an exclusive short-lived permit (maximum five
minutes). It cannot mint an authorization from a website request. The separate
monitor writer reads only a protected journal and atomically writes the
six-field redacted receipt as mode 0640 in a mode 0750 operator-owned directory.
No journal, backup, permit or raw hash is copied to the web-readable directory.
The site's Maintenance Monitor now includes the release prerequisites and
rejects hard-linked status files as well.

`test_world_publish_linux.py` exercises the real nftables SYN fence, IPv4 and
IPv6 external peer connections, non-root loopback browser-style connections,
root runtime probes, actual owned subprocess stop/start, correct native-shaped
synthetic fixture bytes, active-client deferral, failed verification compensation,
separate rollback, protected status and unrelated port access. It refuses
execution outside a fresh root mount/network namespace with both production
trees masked by empty tmpfs mounts, only the loopback interface, no default
routes, and no firewall tables. Run only with separate host operator
authorization and the reviewed test files, for example:

```sh
unshare --mount --net --fork --propagation private /bin/sh -eu -c '
    mount -t tmpfs -o mode=000 tmpfs /srv/hollowdeep
    mount -t tmpfs -o mode=000 tmpfs /var/www/hollowdeep
    python3 -B ./test_world_publish_linux.py
'
```

This is a synthetic process and real Linux ingress proof, **not** a production
systemd service controller or native runtime loader test. The existing isolated
native engine loader test is a separate prerequisite. No production firewall
rule, root daemon, live filesystem writer or operator permit is commissioned.
Before real-world publication, the host adapter must bind the approved exact
target, native service and browser bridge, reviewed current executable, shared
release lock and actual world loader verification. Run the authorized
disposable systemd/bridge proof before a separately approved live pilot.


## Isolated systemd and actual WebSocket bridge proof

`test_world_publish_systemd_bridge.py` exercises the existing transaction
coordinator with two uniquely named, disposable systemd transient units. One
runs a non-root native-shaped synthetic record loader, and the other runs the
actual repository `server/index.mjs` bridge with its locked `ws` dependency.
Both run in a new loopback-only network namespace; neither can access a public
network port, production world path, credential, or writable production tree.
The proof refuses a non-GitHub-hosted environment or a host with HollowDeep
production trees. It checks the actual unit PID, service account, namespace
identity, listener ownership, and bridge PID continuity.

This test exercises an already-established WebSocket/native session during
the SYN fence, refusal of a new bridge-to-native connection during fencing,
active-session deferral without stopping the engine, native private restart,
candidate-runtime failure compensation, successful publication, separate
rollback, the redacted operator receipt, and real WebSocket reconnection to
the exact expected fixture digest. Disposable units and the namespace are
removed on completion or failure. The workflow uses read-only repository
permissions and no production secrets. The existing isolated Linux peer
network and actual native loader tests are independent complementary proofs.

The systemd proof is intentionally CI-only. Passing it does **not** commission
a production native publisher, authorize a real world record replacement,
or prove the real native engine's service and writable-directory policy.
The next separately reviewed host adapter must bind the exact approved
native target, real systemd units and actual loader; retain the common release
lock, independent operator permit and recovery guarantees. Never run this test
on the live realm.

## Room 1005 exact request intake (not commissioned)

The Room Publishing Pilot tab is a narrowly scoped Admin request intake for
Main Street (rooms/r01005). It does not expose world bytes or a native permit,
execute a command, commission a service, or accept uploaded replacement bytes.
Without a current protected operator offer and a separate private web-owned
request inbox, the tab is read-only/offline. Existing broad World Publishing
review and the Maintenance Monitor remain review-only and read-only respectively.

The root-side `world_room_pilot.py` library requires a separate 0700 root review
directory with 0600 `review.json`, `before.bin`, `candidate.bin`, `loader.json`
and `replay.log`. The manifest pins the target, exact both hashes, reviewed
native executable hash, ABI, public engine source revision, proof hashes,
review identity and bounded expiry. Record ID/name, two exit records, header,
empty stored-entity counts, short/alternate descriptions and every other byte
must remain identical: only the exact reviewed long-description append is
accepted. The fresh live ID catalog must resolve both exits without warnings.
The isolated loader and full display replay receipts must match the original
and candidate exact hashes; neither receipt is publication authorization.

An operator can project a single expiring offer into a 0750 root-owned directory
as a mode 0640 `offer.json`; separate web account group read access is sufficient.
The PHP controller validates that offer and permits a single exclusive request
with an exact typed action, review digest, current and replacement hashes and
note (Admin + CSRF). The request is stored in a separate 0700 web-owned inbox as
a 0600 file. No raw records, native-path permission or privileged instruction
channel is introduced. A modified or stale offer/request is refused. The
operator library reads the untrusted request, checks its exact binding, requires
independent full typed before/after hash confirmation, and re-reads the request
and protected evidence while issuing the short-lived native permit. The
revalidator refuses a request modified after independent review.

The library has no CLI or production maintenance adapter. Commissioning still
requires explicit Admin permission for the exact candidate, independently
verified host executable/service/writer/lock and ingress boundaries, and real
empty-realm maintenance and rollback procedures. The web request does not grant
any of those permissions. The operator must review the prior successful journal
before offering a separately approved rollback with reversed hashes; the
transaction independently checks that journal and its original recovery bytes.
Retire an old offer explicitly before projecting another; do not automatically
retry or re-open an unresolved transaction.

Run `python3 -B -m unittest test_world_room_pilot test_world_publish_transaction
test_world_publish_operator test_world_publish_proof test_world_publish_host_readiness`
from `deploy/release-studio`. The tests use only synthetic room bytes and
simulated service state. The HTTP controller tests also cover role, CSRF,
offline, expiry, checksum mismatch, target tamper, linked/writable offers,
exclusive requests, and separate rollback request.

## Read-only Room 1005 commissioning preflight

`world_room_preflight.inspect` joins the protected exact-room review, fixed
root-owned offer, matching unexpired Admin request, observed original room
bytes and the reviewed host-readiness checks into a single **read-only**
operator-side observation. Unlike the website request, the result also
requires before/candidate loader and display proof, the reviewed running
engine, current ID catalog, native ownership and unchanged exact baseline.
The offer and request are reread after the host observation, and the original
room identity and bytes must still match. An occupied or nonterminal native
connection is reported without stopping the realm. A missing, expired,
modified or unverified prerequisite fails before any native action.

The library supplies no CLI, daemon, installer, web endpoint, permit creation,
fence, restart, rollback or filesystem write. Production defaults fix the
existing world, offer and request paths and separate operator, web and native
identities; isolated tests explicitly inject synthetic observations. The
trusted operator must supply the reviewed private directory, UID/GID/mode and
fresh ID-only catalog/layout from independently verified host configuration.
The report is not an approval or a guarantee of future emptiness, and is not
a replacement for writer quiescence or the independently authorized permit
and repeated checks under the native update lock and ingress fence.

Run `python3 -B -m unittest test_world_room_preflight` locally with synthetic
fixtures. It covers occupied/half-open connections, exact baseline mismatch,
replacement of an identical file, changed request, stale proof/offer,
unprotected offer, inconsistent host evidence and no permit or write.

## Read-only native lifecycle observations

`world_publish_lifecycle_observer.LifecycleObserver` supplies a separate
observation layer for a future independently commissioned systemd adapter.
It pins the fixed native and browser services using their executable,
service identity, cgroup, account and Linux process birth time, not merely
a reusable PID. Native listener bindings and reviewed executable hashes must
remain consistent across the stop/start transition. It treats half-open,
closing and established sockets as occupied; terminal socket records alone
do not prevent a stopped-state observation.

A stopped-state observation requires a loaded but inactive/dead native unit,
zero MainPID, empty native cgroup (including descendants through
`cgroup.events`), drained native port and unchanged browser process. The next
running observation requires a new native process incarnation with the
same account, cgroup, reviewed binary and listener bindings. The previous
stop must have been observed; repeated stop/start sequences can cover a
future compensation replay without treating an old observation as a new one.

These checks are deliberately **read-only**, with no systemd control,
firewall rule, native runtime probe, operator permit or write. Native unit
quiescence does not prove that every other possible world writer is excluded;
a restarted process does not prove that it loaded the expected world
description. The final production adapter still must independently verify
those conditions while the real ingress fence is held and under the
protected common release lock. Recheck the actual host's units and explicit
service accounts before commissioning. No private process command lines,
environment, player data or live world content are read.

Run `python3 -B -m unittest test_world_publish_lifecycle_observer` against
the synthetic unit, socket and cgroup fixtures. It includes PID reuse,
bridge changes, populated cgroups, nonterminal sockets, unexpected native
listener bindings, multiple stop/start cycles and the non-authority flags.

## Composed Room 1005 transaction gate (offline proof only)

`world_room_gate.RoomGate` connects the existing authorized transaction
coordinator to the lifecycle observer and four independently commissioned
operator callbacks: all-ingress fence, fixed native service control, independent
writer-boundary proof, and private real-engine Room 1005 content verification.
The observer's new `observe_current` method rechecks the pinned native
process, bridge and listener bindings whenever the gate needs current serving
or connection evidence. The gate restricts runtime verification to Room 1005
and the exact before/after reviewed hashes.

The gate never assumes a stopped unit excludes other writers. It repeats
fence and empty-realm checks around lifecycle operations, refuses stop while
occupied or unverified, and requires a successful private content probe
before reopening after any stop attempt. Initial occupied-realm deferral may
reopen without a probe only if the native service was never stopped. After
ingress reopening is attempted, the same gate will not stop, verify, start
or reopen again; re-fencing is allowed for operator reconciliation only.
Unknown connection counts are errors, not zero. The coordinator retains its
independent permit, common lock, journal, backup and exact byte checks.

This library has **no production defaults or host commands**. The callbacks
must remain protected from PHP and must be independently commissioned on the
actual host. In particular, the runtime callback must observe the expected
in-game description and drain its private connection, not just check a file
hash. An isolated fixture joins the actual coordinator, proof/permit functions
and lifecycle observer with synthetic control/fence/marker probes. It covers
publish, separately authorized rollback, active and half-open deferral,
candidate verification failure, lost service responses, false writer/fence
proof, bridge drift, ambiguous reopening and scope checks. It does not
commission a native writer, install a firewall or prove production gameplay.

Run `python3 -B -m unittest test_world_room_gate` and the Room 1005 CI before
integration. The next production gate still requires the exact host adapter,
protected private native evidence, live operator approval and an empty fenced
realm. No command in this module connects to Linode or changes a service.

## Private operator request session (first publication, offline proof)

`world_room_operator_session.OperatorSession` joins the exact-room review,
read-only preflight and composed gate to the existing independent permit
and transaction coordinator. The operator first calls `review()` through
a future protected root-side entrypoint. It returns a private immutable
snapshot binding the exact protected review, root-owned on-disk offer,
recorded request, approved original and replacement hashes, and expiry, plus
a non-authorizing host observation. It neither mints a permit nor invokes
maintenance. Keep this private snapshot away from PHP and the public status
projection.

A separately authorized operator must review that snapshot and enter the
exact full confirmation, including the target and both hashes, before
calling `execute_reviewed`. The session repeats the protected preflight and
requires the same exact request and offer. A nonempty preliminary observation
defers before building the gate or issuing a permit. A later arrival is
handled by the existing coordinator's empty-realm fence check. The session
also binds re-collection to the **actual on-disk offer**: retiring the offer
or editing the recorded request after independent review invalidates the
request, including while the gate is fenced and before the coordinator
replaces the room. The permit and guarded journal still provide all the
prior locks, exact target checks, backup, compensation and no-retry rules.

No CLI, live host callback implementation, web worker, credential, firewall
or automatic release is installed. Production configuration uses the fixed
live paths and real UTC clock, and must be independently commissioned with the
trusted gate factory and actual native gameplay probe. The operator factory
cannot be constructed from a web request, and must return a fresh exact Room
1005 gate without performing maintenance during construction. The session
is first-publication only; a successful publication's rollback is still a
separate explicitly approved operator transaction through the existing
rollback proof, never an automatic undo after an ambiguous reopen.

Run `python3 -B -m unittest test_world_room_operator_session`. The synthetic
fixture tests exact review fingerprints, missing/stale/edited requests,
independent full confirmation, early occupied deferral, late arrival,
offer retirement under fence, amended request after stop, invalid gate and
actual coordinator completion on disposable bytes. No live server was used.

## Separate private rollback session (offline proof)

`world_room_rollback_session.RollbackSession` is the explicit restoration
counterpart to first publication. It must receive a new protected rollback
offer and recorded Admin request, referencing the original successful
publication journal. The private snapshot additionally pins the exact
original receipt bytes and verified retained recovery copy. Its before
hash is the currently published candidate and its after hash is the
original room. The independent operator must confirm the reverse hashes
with the typed ROLLBACK action; a publish review or request is not valid.

The read-only preflight now accepts a separately selected rollback action and
protected history directory. It checks that the original journal is a
successful exact match, that the saved recovery bytes match, that there is
no unresolved history or already completed rollback, and that the current
room is still the published candidate. It may use the original successful
publication's older review window only with a fresh rollback offer/request,
fresh catalog and unchanged reviewed engine/ABI. The operator session
rechecks the on-disk offer, exact request, original receipt hash and recovery
copy before the permit and through the coordinator's revalidation while
fenced. The coordinator repeats history under its own lock, makes a new
backup of the candidate before restoration, and prevents a second successful
rollback of that publication. A changed receipt/request or foreign current
room is not a valid restoration source.

The first-publication session remains separate. Neither library exposes a
web job consumer, CLI, automatic rollback, root service or actual host
control. Both still require independently approved operator configuration
and the real private game probe on the current host. The already-shipped
Admin intake is not native write permission.

Run `python3 -B -m unittest test_world_room_rollback_session`. The isolated
fixture performs a successful synthetic publication followed by a separately
authorized restore, verifies both backups, and covers wrong typed action,
old versus fresh offer windows, missing/incomplete receipt, corrupted backup,
changed current room, repeated rollback, receipt/request changes while stopped
and occupied preflight. No production files or services are touched.

## Private Room 1005 visible runtime probe

`world_room_display_probe.RoomDisplayProbe` implements the content check
required by the composed gate using a separately authorized, private,
already-positioned inspection session. It derives the exact original and
candidate long descriptions, room identity, original/candidate hashes, and
named exit destinations from the already validated description-only pair.
It checks a fresh `*rcheck here` response before and after a fresh `look`
response. The numbered room must be 1005, the exit destinations must match,
and the entire normalized long description between the room heading and
visible exits must be correct. The approved sentence must be visible once
for the candidate and absent for the original. Brief descriptions, duplicate
headings, stale/combined frames, unrelated room identities, wrong exit
mapping, unsupported controls or ambiguous display cannot prove success.

The session factory and transport are not implemented or configured for the
live host. They must be independently commissioned, use a genuinely private
read-only inspection session already at the exact room, and provide one
fresh, complete command-response frame at a time. The verifier only issues
`*rcheck here` and `look`; it does not create a character, move a player,
log in, save a player record, or accept commands or credentials from the
web. The operator-created session must be closed and the separate socket
drain check must pass even on a failed command or content check. A correct
file hash is never a substitute for the visible response. No production
runtime probe, service, firewall, or account change is commissioned by this
library.

Run `python3 -B -m unittest test_world_room_display_probe`. The tests use
synthetic bounded native frames based on the documented renderer and exact
room binary fixture. The composed coordinator test proves that a correct
candidate file hash with a stale visible description compensates back to
the verified original before reopening. This is not actual host or bridge
gameplay evidence; the first live use still requires the approved exact
binary, actual isolated native display replay, trusted transport, independent
operator authorization and the empty fenced realm.
