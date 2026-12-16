# Backup & Recovery Studio — backup-only pilot

Admin Control Center → Release Studio → Backup & Recovery. Requires a valid staged native binary or bundle and a passed native loader test bound to the current test probe and native layout. This is not a live publisher or restore service.

1. Generate an exact-file plan. Existing paths are classified as replace or unchanged; absent paths are classified as new. The plan lists SHA-256 values and byte counts. It expires in 30 minutes.
2. Review the plan and type its specific BACKUP confirmation. The independent worker reloads the validated test payload and checks the plan and current file contents. Any drift rejects the request.
3. Changed existing native files are copied into a service-owned private vault with a checksum manifest. New paths record absence; unchanged paths need no copy. The worker verifies the actual backup bytes by rehearsing restoration in a disposable candidate tree. It never modifies the running game or native files.
4. Review the backup and rehearsal receipt. This is only a disk-file recovery proof, not an atomic snapshot of mutable game memory, a gameplay test, or a guarantee of a successful future live restore. A fresh check is needed at future publication time.

Limits: 64 files, at most 32 MiB candidate and live bytes each, 64 recovery queue entries, four pending requests in the controller, 32 vault entries and 200 MiB vault budget. Operator-managed archival is required at the limits; automatic deletion is disabled. No raw backup download or restore endpoint. Player files, credentials and other live directories are excluded. Protected results include path and hash metadata only.

## Installation (authorized HollowDeep host, after review)

Run the synthetic unit suite and CI. Use a clean reviewed checkout. The website install is the existing `install.py COMMIT` command; the Recovery tab remains offline until explicitly commissioned. Run `install_world_recovery.py COMMIT` separately as root on the approved server. It first runs a disposable systemd mount/socket/backup proof, then verifies the current native test ABI, installs root-owned code, creates the isolated account, private vault and read-only mounts, verifies permissions and checks the MUD PID. No MUD restart or native file write is performed. Never use production data to run the test suite. Do not announce live availability until commissioning succeeds.

No automated restore has been authorized. A separate future milestone must implement an allowlisted, Admin-approved and checksum-bound publish/restore gate, with empty-realm coordination.
