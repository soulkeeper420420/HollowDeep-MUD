# World Publishing Studio — review and maintenance planning

Phase 1 is deliberately **review-only**. The admin tab accepts no arbitrary paths, live operation, shell command, or native restore request.

- An eligible package has a current passed native loader receipt, matching staged artifact, fresh recovery worker pin, unexpired exact-file recovery plan, checksum-verified private backup and disposable restoration rehearsal. The UI rechecks the protected plan's canonical SHA-256 and exact receipt bindings. The staged payload hash is checked on submit. A recorded review does not confer native authority.
- Reviewers choose a proposed UTC start within seven days and a duration of 15, 30, 60 or 120 minutes, type the backup-specific REVIEW confirmation, and record a note. A private separate review packet records artifact and plan digests, test pins, evidence expiration and the proposed maintenance window. It does not schedule any command or grant permission to publish.
- Cancellation records a separate private receipt; the original review remains for history. An expired review is historical only. Repeat recovery checks with fresh evidence before any future publishing. The files can change after review even before the displayed expiry.
- The website has no raw vault access and cannot determine the native connection fence from this tab. A separately commissioned service must check the authenticated player count **and** all established native connections at the actual maintenance window, block new connections, independently revalidate current file hashes and backup bytes, and prove the world is quiescent before any native writes.
- Do not permit native world changes until the Recovery Studio systemd isolation proof and an isolated publisher/rollback transaction replay have passed, the exact native targets and runtime interaction are reviewed, and an Admin with native authorization explicitly confirms the live release. Never use a web-owned review packet as a privileged authorization token. No native directories, game runtime permissions, or player saves are modified by this feature.

Install the reviewed website using the existing Release Studio website installer; it creates a private world-approvals directory and verifies unauthenticated access to the new tab redirects. Existing help publishing remains unchanged.

## Phase 2 — isolated single-record transaction proof

This source milestone deliberately installs **no native publishing service**. The new
`world_publish_proof.py` is a library exercised only with synthetic fixtures. The
website describes the initial pilot's file shape; it does not approve it, expose
backup bytes, or offer a publish/restore button.

The proof re-reads protected test and backup receipts, verifies owner/mode, exact
artifact and compiler/probe pins, canonical plan digest, review window and expiration,
cancellation, current baseline, private vault manifest and backup bytes. A simulated
independent permit binds the complete review digest, artifact, plan, target, existing
record ID, before/after hashes, and short expiry. It has a separate synthetic schema
and is **not** a production authorization token. Its allowlist is exactly one target.

Initial scope is one existing file containing a single changed existing room or
one already occupied monster/item slot. Additions, deletions, unchanged files,
multi-file bundles and multiple changed table slots fail closed. The website checks
only the file shape; independent review must check contents.

The proof creates its own temporary directory from the verified backup, writes a
durable intent journal, checks the expected checksum/identity, stages an exclusive
file with fsync, replaces atomically in the same directory and verifies bytes. It
then rehearses compensating restoration from the verified original and verifies the
original checksum. Fault tests cover interruption before/after swap and refusal to
overwrite an unexpected foreign edit. All changes and work logs are disposable;
the caller's input world and vault are never modified.

Before commissioning any real write capability, separately establish:
- root-controlled immutable service configuration and one explicitly Admin-approved
  existing target; protected native authorization (not the website review or a
  simulated permit);
- actual source/ABI/probe pin verification, fresh review of references and native
  runtime load behavior, and an independently checked live world baseline;
- an exclusive update lock and tested connection fence, zero established native
  connections, confirmed stopped/quiescent native service, no other world writers;
- durable private journal and backup/receipt retention outside the world; run recovery
  from that journal without automatic retry or overwrite of an unrelated edit;
- verify restored or published bytes and actual native runtime behavior before
  reopening connections; retain the fence on any unresolved failure;
- separately authorized rollback, and separately test the constrained systemd
  worker on synthetic records. Do not grant website/PHP direct native directory
  access. Do not deploy this proof as a live worker.

Run `python3 -B deploy/release-studio/test_world_publish_proof.py` from the repository
root. No production world, player data, login, or elevated permissions are needed.
