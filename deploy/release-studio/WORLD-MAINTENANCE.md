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
