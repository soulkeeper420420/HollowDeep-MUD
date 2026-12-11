# Native save compatibility — live

Released December 9, 2026 (America/New_York).

This maintenance release installs the save reader required before player homes can be enabled. It also fixes a signed-overflow defect in the legacy compression hash on optimized 32-bit builds. The hash now uses defined fixed-width arithmetic while retaining the existing compressed wire format.

**Player homes are not enabled by this release.** Purchase, guest access and storage transactions remain a separate candidate.

## What changed

- Added bounded home records and HDTR3 receipt framing. Characters without home data retain their exact HDTR1/HDTR2 encoding.
- Matched the player serializer, atomic snapshot and compressor capacity limits.
- Rebuilt the complete native ELF32 server. The reader adds no housing commands or purchase paths.
- Added a guarded reader-only deployment adapter and isolated synthetic compatibility replay.

## Verified native release

| Check | Result |
| --- | --- |
| Home record validation | 49,794 passed |
| Receipt and legacy format compatibility | 53,741 passed |
| Actual 32-bit compression and legacy wire checks | 2,271 passed |
| Candidate integrity and drift guards | 12 passed |
| Exact executable replay | 35 phases passed |
| Installed release targets | All 9 matched |
| Running executable | Matched the tested binary |
| Native and browser services | Active |
| Native login banner | Responding |

The native replay covered legacy, HDTR1, HDTR2 and populated HDTR3 records through login, save, disconnect, forced process termination/restart, receipt writes and remort. The compressor comparison used the preserved prior native build's object, after verifying its source and executable provenance; an older leftover object in the live source directory was not used.

Tested source commit: `16dbcf012beecf1b34507e7768e948d2ee0cc3d1`.

Tested manifest SHA256: `2f516da3c544b2fe44b7bcc391948d250492773ae5e51f8cd72a629876833f58`.

Running binary SHA256: `f4c00ed577205968aa29215e2969c03256bc5d795acf39e98af0638c1095d184`.

The existing idle check, private backup and rollback helpers were retained. Once a later release writes home records, rollback must retain this HDTR3-aware reader or a newer compatible build.

## Player-facing publication

- [Live website notice](https://www.hollowdeepmud.com/hollowdeep-site/news.php#character-save-reliability)
- [Discord announcement](https://discord.com/channels/1556872250198851604/1560679491469312070/1580436731688390657)

![Published character-save reliability notice](releases/character-save-reliability-2026-12-09.jpg)

## Ownership candidate follow-up

The separate housing implementation is prepared, but its final integration is paused because the development workspace is offline. Before enabling it, apply and test the remaining poison/disease entry and login checks, complete the reserved-room audit, run the full ELF32 ownership build and replay, and refresh the matching installers, source kit, Workshop bundle and player documentation. No home feature should be described as live until those gates and the writer activation are complete.
