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
