# Quest Journal release verification

The unified Quest Journal is live on the native HollowDeep realm. Activation
and installed/running executable verification completed on **13 December 2026**
(America/New_York). Browser publication and the public release announcement
are recorded separately below.

## Player behavior

`journal` and `hjournal` bring the four Chronicles, Kista Pennant expedition,
and current bounty into one personal view. `journal available`,
`journal completed`, `journal info <id>`, `journal hint <id>` and
`journal bounty` use the existing authoritative records. Hints are optional;
journal commands do not accept, advance, claim or redeem anything. Completed
Chronicle badges remain completed after remort, and unreadable sections report
their error while the other valid sections remain visible.

The browser prepares those same commands for the player's normal submission.
Existing Adventure Journal notes and the published hunter field guides remain
available. No second quest ledger or invented completion dates were added.

## Exact native release

| Evidence | Value |
| --- | --- |
| Reviewed source commit | `6a35ba657ea84522c64678a24ddb558bf349be55` |
| Required hunter predecessor manifest | `67f565cacb3fe98e4cf19b4c73be8c136daf09d940e7cfa2119579437017df6d` |
| Journal candidate manifest | `74402875707ae0b121d2178581201a31c9845ae5d4896602bab1c7d978530e95` |
| Installed and running ELF32 executable | `d2a615ac94a95bd6070e53a8753174009864b8a0648ca49c516f0310a3dcef53` |
| Verified installed targets | 22 |
| Isolated native replay | 21 required scenarios passed |
| Native and browser services | Both active after activation |
| GitHub verification | [Successful run 49178736126](https://github.com/soulkeeper420420/HollowDeep-MUD/actions/runs/49178736126) |

The replay used the exact candidate binary in a separate synthetic world with
isolated networking. It exercised real Chronicle acceptance, surveys and
claims, personal-only journal reads, hints, corruption handling, reconnect and
restart, plus the inherited bounty, merchant, rollback, spell and ward gates.
The production updater retained its empty-server check, exact predecessor
comparison, guarded activation and private rollback backup. Full private
progression sources were preserved.

The journal harness passed 3,038 portable and 3,535 native bounty-delegation
checks on the 32-bit host. Deployment guard tests additionally check command
collisions, source drift, receipt binding and exact-word expectations across
normal native terminal line wrapping.

## Matching downloads

The reproducible kit contains all 145 maintained source/test files and the
unchanged original distribution. Its Workshop index includes all 98 editable
runtime, help and bridge files. The three historical updater variants and the
automatic selector were rebuilt from that same source; CI now checks tracked
artifact payloads against the maintained engine tree.

- Source kit SHA-256: `b32cf350275662691abaeed4097a276daf9603bd64f5b5e2a2189fe6ec3ba699`.
- Workshop index SHA-256: `57fc365d7563e1dbd9fc11f082f2cfb96d3d05eb324d378fb7117b163a80b582`.
- Full artifact hashes: [SHA256SUMS](../deploy/artifacts/SHA256SUMS).
- Historical and current native provenance: [RELEASE.json](../deploy/artifacts/RELEASE.json).

The generic installers target their named historical predecessors. The live
realm uses the reviewed native adapter and its existing atomic character store.

## Publication

- Native realm: activated and verified.
- Browser controls and official website note: publication in progress.
- GitHub release and Discord announcement: pending website verification.
