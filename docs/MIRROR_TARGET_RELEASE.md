# Targetable Mirror Images — private release handoff

The existing Mirror Images ward remains a five-hit, 30 MP, 60-second spell.
Use `cast mirror-images` on yourself or `cast mirror-images <player>` for a
living connected player in the same room. The recipient owns the ward and
uses their own `effect` command to view its remaining hits. A duplicate
active ward is refused before MP is spent. Other ward rules are unchanged.

## Candidate verification

The portable Workshop and installer build is not the private ward-bearing
native executable. Keep historical release manifests intact. From the
reviewed source checkout, use the actual retained private native candidate
as the predecessor; verify its full source inventory and executable.
Independently review the predecessor manifest and existing spell.63 hash.

The following commands use operator-supplied private paths and reviewed
SHA-256 pins, not production credentials. They do not change live files.

```sh
python3 -B deploy/stage-mirror-target.py "$PREDECESSOR" "$CANDIDATE" \
  --predecessor-sha256 "$PREDECESSOR_SHA" --spell-help-sha256 "$SPELL_HELP_SHA"
python3 -B deploy/replay-mirror-target.py "$CANDIDATE" "$PREDECESSOR" "$REPLAY" \
  --manifest-sha256 "$MANIFEST_SHA" --predecessor-sha256 "$PREDECESSOR_SHA"
```

The manifest pin must be independently reviewed after staging. Staging runs
the ward handler regression and five-hit mitigation tests on native source.
The isolated multiplayer replay proves the targeting, MP debit, duplicate
rejection, independent self ward, missing/remote target denial, and recipient
disconnect cleanup against one exact staged executable. It uses disposable
characters, not production saves.

Review the complete private replay receipt and record its approved SHA-256.
The following command verifies the proofs without installing anything.

```sh
python3 -B deploy/activate-mirror-target.py "$CANDIDATE" "$PREDECESSOR" \
  "$REPLAY" "$HELPERS" --manifest-sha256 "$MANIFEST_SHA" \
  --predecessor-sha256 "$PREDECESSOR_SHA" --receipt-sha256 "$RECEIPT_SHA"
```

Only after the operator authorizes that exact native candidate, repeat the
reviewed command with `--apply`. The existing installer checks the live
predecessor under its update lock, requires an empty realm, retains a private
rollback backup, and verifies installed targets. If live sources or help
differ, stop and reconcile the predecessor. Do not kick players or substitute
the older portable engine. Confirm the running executable and player access
before publishing matching GitHub, website, and Discord release notes.

Offline CI and the portable-world integration tests do not constitute a
private native replay receipt. Keep this release candidate unpublished until
the actual native installation succeeds.
