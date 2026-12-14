# Hunter Services and Item Marks release handoff

**Candidate only.** CI, package verification and offline safety tests are not a
receipt for live native replay or installation. Do not publish a live-release
announcement until the native server and website have been verified.

## Release order

1. Review the original Hunter Services candidate (PR #38), including its
   independently pinned Journal, Bonus Banners and Flag Atlas manifests.
2. Activate Hunter Services through its existing guarded installer only when
   the realm is empty. Retain its exact private staged directory and rollback
   backup. Verify the installed sources and executable against that candidate.
3. From the combined source revision in PR #42, stage Item Marks over the
   verified Hunter Services predecessor. Never use the historical generic
   installer against this live realm.
4. Run both native replay suites on the same staged executable. Review the
   independent item and Hunter receipts and their combined receipt.
5. Verify the exact manifest and receipt checksums before explicit activation.
   The existing native installer owns the update lock, host validation,
   empty-realm check and rollback process.
6. Verify the native executable, inherited features, player access and website.
   Publish the matching GitHub release and Discord announcement afterward.

## Private host handoff

Use the reviewed repository checkout on the native build host. In the examples,
`WORLD` means the verified live world directory, `HUNTER` the original pinned
Hunter Services candidate, `CANDIDATE` a fresh private staging directory,
`REPLAY` a fresh isolated replay directory, and `HELPERS` the independently
reviewed native activation helpers. These are operator-supplied paths, not
example production credentials.

```sh
python3 -B deploy/stage-hunter-item-marks.py "$WORLD" "$CANDIDATE" "$HUNTER"
python3 -B deploy/replay-hunter-item-marks.py "$CANDIDATE" "$HUNTER" "$REPLAY"
```

Review the 3 Item Marks checks and the 24 inherited Hunter Services checks in
the respective receipts. Verify that both refer to the same exact candidate
manifest and executable. The combined receipt must contain their complete
27-check union. Only after independent review record the approved SHA-256
values of the candidate's `manifest.json` and the replay directory's
`combined-replay.json` as `MANIFEST_SHA` and `RECEIPT_SHA`.

The default command performs proof verification only:

```sh
python3 -B deploy/activate-hunter-item-marks.py \
  "$CANDIDATE" "$HUNTER" "$REPLAY" "$HELPERS" \
  --manifest-sha256 "$MANIFEST_SHA" --receipt-sha256 "$RECEIPT_SHA"
```

Explicit activation requires the same reviewed command with `--apply`, after
the release operator authorizes that exact native candidate. Do not bypass a
failed check or terminate player sessions to make the realm empty.

## Verification boundaries

- The successor stages only the reviewed Item Marks source transformations,
  its two help files and native executable. Hunter Services source and
  inherited help remain bound to the reviewed predecessor.
- The combined driver uses disposable synthetic characters and isolated
  mount, network and PID namespaces. Production player records are not copied
  into its replay environment.
- Offline tests exercise staging, exact source/help checks, replay receipt
  inventory, checksum review and delegation to the locked installer. They do
  not establish that the private host build or activation has succeeded.
- A changed private predecessor, candidate, receipt, or source inventory
  requires review and replay, not a changed expected checksum alone.

Keep the actual private proofs and backups on the host. Record only reviewed
non-sensitive release identifiers and verification results in public release
notes.
