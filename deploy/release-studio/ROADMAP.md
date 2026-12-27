# HollowDeep Control Center: product direction

The website is a unified staff and building workspace. Native gameplay remains the authoritative engine.

| Module | Staff-facing functions | Permission and publication boundary |
|---|---|---|
| Operations | Live players, events, gold/XP bonus timers, game health, maintenance | Read scopes separate from actions; Admin/Owner execute; native game validates every operation |
| Staff and moderation | Reports, sanctions, mutes, kicks, audit search, incident history, staff/IMP assignments | Mod: assigned lower-role moderation; IMP: audit/log review/builder ranges; Admin/Owner: full operational staff scopes |
| Character and inventory | Inspect stats/effects, equipment, items, progression, recovery requests, account linkage | Separate read and sensitive write permissions; no passwords or raw saves through file manager |
| Content Workbench | Items, monsters, spells, locations, drops, new content drafts, revision history | Website drafts and approval; no automatic native data edits |
| World Atlas / Area Studio | Room IDs, exits, doors, travel, encounter and loot placement, NPCs, room descriptions, geographic maps | Builder assigned ranges; native validations and reference checks before staged world publication |
| Quest and economy studio | Quests, objectives, merchants, economy values, faction/reputation, achievements, loot | Schema and balance checks; approval and staged multiplayer replay |
| Help and lore | Numbered command/spell help, guides, release notes | First controlled publication class: existing numbered help files only |
| Release Studio | Upload, private quarantine, format validation, hash, preview, approval request, release history | No arbitrary paths or shell commands. Root-controlled worker only handles explicitly allowlisted existing numbered help targets. Other files remain review-only |
| Build and test | GitHub branch and PR, native compile, isolated test world, CI status, test artifacts, runtime logs | Build in disposable checkout with no production credentials; publish only tested artifacts |
| Backups and recovery | Snapshot inventory, restore preview, version comparison, rollback | Protected backup storage; destructive restore requires explicit scoped approval and separately verified recovery |
| Player-facing communications | Website changelog, Discord release notification, MOTD, in-game announcement | Publish after release verification; never expose private location/loot/control files to players |

## Release workflow

1. Upload to private staging (random artifact ID, original filename only for display).
2. Format/size/integrity checks. Distinguish valid format from native game compatibility.
3. Preview, compare against live checksum, review references and approval.
4. Queue a narrowly scoped request, bound to the staged artifact SHA-256 and expected live SHA-256.
5. An independent privileged worker validates again and refuses unknown targets, traversal, symlinks, stale live content and mismatches.
6. Backup, atomic replacement, post-write verification and release receipt.
7. For game data and binaries, separately build and test in isolation, gate maintenance/empty-world as required, then use the native release installer and verified rollback. Do not reuse the help publisher for them.

## Permission model

Use the existing website administrator guard for the initial workbench and release studio. Later, extend the server-side role service with individual capabilities (read logs, moderate, build in assigned ranges, review content drafts, approve help, approve world releases, approve engine releases). Website role-selection controls never confer authority. Require native staff identity for live native operations. A read-only player/ordinary staff role must not be able to authorize publishing.

## Initial implementation files

- `validator.py`: accepts help text, JSON, CSV, XLSX, ZIP and source text. ZIP integrity is checked without extraction; uploaded source is not executed. Review-only formats are never marked production-ready.
- `release-studio.php` and `studio.css`: browser staging/upload and guarded download, validation receipts, help preview, typed target approval, and queued release status.
- `publish_help.py` and `worker.py`: standalone capability-limited publisher and queue worker; must be enabled separately by an authorized operator with a reviewed root-owned config.
- `install.py`: website-only staging and validator setup, with no worker or publishing activation.
- Unit and HTTP boundary tests: validate format, traversal/ZIP rejection, protected targets, stale baseline, exact backup, authentication and CSRF.

## Live publishing activation (separate reviewed milestone)

Do not install a generic root command proxy. Confirm the actual native help directory and existing command/spell IDs, create a root-owned backup directory, and configure the exact existing allowlist. Test the worker against a disposable copy first, confirm file-owner and output-directory safeguards, then commission a narrowly scoped service/timer with the system's existing release locks. Start with a single approved help target; verify the native help command and backup before extending the allowlist. Live engine/world content needs a separate publisher and maintenance policy.


## Release receipts and guarded rollback

- The Publishing tab lists queued requests and independent worker receipts, with approved target, approval note, completion time, result checksum and backup checksum. This is not a whole-server backup inventory.
- Each successful help replacement makes a private, exclusive, fsynced backup, verifies SHA-256 before writing, atomically installs the new bytes and checks the resulting checksum. Receipt files and backups are operator-controlled; the web service cannot modify them.
- Rollback requires a separate administrator CSRF-protected approval, exact typed target confirmation, a fresh worker catalog and an original successful publication receipt. The worker verifies the receipt-derived backup path, ownership, private mode, original checksum and exact current baseline. Rollback creates its own recovery backup before atomically restoring the previous bytes. Only one rollback request per original publication is accepted; stale or rejected requests require operator review or re-staging.
- Worker catalog expires after five minutes; requests expire after 15 minutes. Interrupted processing leaves a durable marker and is flagged for operator review rather than retried automatically. No automatic overwrite of an independently changed live file. Backups are private; no direct web filesystem access to them.
- Controller integration tests exercise a complete upload → approve → worker publish → receipt → approve rollback → worker restore cycle using disposable files. Production activation is separate: confirm protected native help directories and a single existing allowlisted target, verify runtime help visibility and set up a constrained service. No game reload or live mutation occurs during website-only install. Native content or executable releases need separate validators and deployment workflows.


## REPORT-only production pilot

The separate operator-approved pilot is deliberately limited to the existing REPORT command help file, `help.242`. It pins the actual game-owned help directory without modifying native ownership, rejects symbolic links at each path component, and requires live file ownership to match the native service account. Its root-controlled systemd service has a read-only filesystem outside the help directory, receipt directory and private recovery backups; network access is disabled and capabilities are limited. Web requests do not control paths, executable commands, services or target allowlists. The timer polls approved requests; it does not restart the native MUD. The installer refuses pre-existing queued requests or an unexpected host, service, directory or file mode. It must pass the disposable service sandbox test before installation, verify that the exact single-target catalog is generated, and prove the original help bytes and native PID remain unchanged during commissioning. Every actual help change and rollback still requires a separate administrator action. Do not extend this pilot to world files, source code, player saves, or other help targets without reviewing the corresponding new scope.


## Browser Help Editor

The Help Editor is a separate Release Studio tab. Admins can compose command and spell help text or open an existing validated draft to create a new revision, preserving its original staged bytes and tracking the parent artifact ID. Every save uses the same bounded private staging and independent format validator as an upload; validation does not imply authorization to publish. The protected live allowlist remains unchanged (REPORT only). No arbitrary file reads, writes or native paths are exposed. Live text publication continues through the independent approval and backup workflow.
