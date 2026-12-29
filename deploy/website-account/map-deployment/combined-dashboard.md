# Combined linked character dashboard — commissioning candidate

## Scope and baseline

The combined source after PRs #133–136 builds on the already commissioned
separate website account and linked Character Atlas from #131–132. It adds
character stats/equipment/proficiency, Hunter's Guild, survival/gathering and
profession progress. Source merger is not a live release receipt. The combined
candidate retains broker versions 1–5 and existing website credentials/maps.
It adds no public player lookup, game login mechanism or website reward action.

Chronicle and bestiary are not in this scope. Their reviewed legacy storage
uses character names. A new generation must never inherit another
character's history. Leave these fields unavailable until the actual native
writer, reset/deletion/rename/remort and ownership migration are audited;
never bind old progress from a matching name alone.

## Automated source rehearsal

Run from the repository root:
```sh
python3 -B deploy/website-account/test_dashboard_bundle.py
```

This compiles all five real C snapshot writers into a disposable fixture,
records two different synthetic characters, checks the actual strict
decoders, tests the real authenticated HTTP dashboard, then retires and
recreates one character while keeping the old files and existing website
sessions. The new generation receives no previous data; the unaffected
character keeps its records. The local path deliberately does not claim to
test distinct UID confinement.

An **isolated Linux CI runner** with root can additionally execute:
```sh
sudo "$(command -v python3)" -B deploy/website-account/test_dashboard_bundle.py --distinct-uids
```

The latter stages only public modules and synthetic native records in a
temporary directory. It launches a confined broker and website test process
under separate non-root UIDs, exercises real framed requests v1–v5, checks
root peer rejection, direct native-file denial, independent authorized
accounts, stale-session retirement, escaped item names and no-store headers.
No installed services, host accounts, production paths or firewall rules are
modified. The socket is a disposable root-created listener, not a systemd
activation test. It does not establish private save correctness.

## One private integration, rather than four independent deploys

1. Pin the exact merged candidate tree, verify all CI jobs and inventory the
   real private source/build and current live website/broker configuration.
   Preserve currently valid login, native browser connection, linked map and
   existing snapshots. Separately check the staged command numbers and
   existing help files; do not reuse an assumed free command ID.
2. Build a single disposable private engine using the actual native
   authenticated generation and player-store lifecycle. Enable
   `HD_CHARACTER_PROFILE` (and `HD_CHARACTER_PROFILE_VOID` only with the real
   Void reader), then `HD_CHARACTER_BOUNTIES` and `HD_CHARACTER_SURVIVAL`.
   Verify the reader runs outside the native writer lock. Use actual ready
   slots, actual committed bounty catalog/receipt and actual provision state.
3. Implement and review the real private `hd_store_prepare_profession`, `hd_store_save_profession_checked` and
   `hd_store_read_profession` contracts before enabling `HD_PROFESSIONS`
   and `HD_CHARACTER_PROFESSIONS`. Run the [aggregate capacity audit](profession-capacity.md) against the protected private save snapshot. Confirm reserved receipt slot availability,
   preserve unrelated receipts, hold the real save lock and commit the
   exact inventory delta + provision + profession transition together.
   Extended intents must be reconciled durably; uncertainty fences replay.
   Never grant output or progress in a second write. Check the previous
   compatible reader preserves new receipts and safely handles pending intent.
4. In that disposable realm, link two synthetic website/native accounts.
   Change equipment/stats, train proficiencies, complete/claim/abandon a
   bounty and gather/cook. Check that five successful fish, five forage and
   five cook actions yield level 2 each, not higher; failed actions, cooldown,
   full bags, normal consumption and page refresh award nothing. Verify
   food and water migration, 60/45 minutes of online depletion, 15-minute
   grace, 180-second shared gathering cooldown, reconnect and crash/fault
   recovery. Include immediate logout after progress and the subsequent
   recorded timestamp; do not promise instant refresh. Exercise remort,
   alias denial, rename, retirement and same-name recreation.
5. Rehearse actual systemd socket activation and strict UID/file permissions.
   Exercise real browser desktop and mobile HTTPS with all four dashboard
   flags; confirm old v1–v5 clients, old and new website passwords, login
   separation, live map markers, missing/corrupt records, stale session and
   no-store headers. Check denied wrong peer, no raw save disclosure, no
   cross-account data, no browser writes to native records. Repeat using
   private candidate native files, not synthetic fixture output.
6. Verify website start/help descriptions against actual privately installed
   pages; native/browser game login remains independent of optional website
   login. Correct obsolete corpse-ID prompts only after the corresponding
   native target behavior is actually verified. Review player-facing
   `crafts` help: no character XP from crafting is distinct from successful
   committed profession training.
7. Prepare hashed backup of current native binary, sources and configuration,
   website/broker code/settings and consistent database backup for disaster
   recovery. Rehearse exact rollback with fresh saves and account mutations;
   disabling display flags never deletes snapshots. Do not restore old
   player or SQLite data over newer progress. Rollback across profession
   changes requires compatible native receipt recovery, not a blind binary
   downgrade. Retain the verified map and password policy.
8. After separate authorization, exact CI, integrated private verification
   and fresh empty-realm evidence, commission using an admission fence,
   controlled restart and guarded rollback. No existing player is a test
   account. Verify service health, source/build hashes, website login,
   native play, linked profile and all existing atlas routes before
   removing the fence. Record the exact final revision, actual checks and
   distinct website/GitHub/Discord publication results. Never publish a
   live feature claim on fixture CI alone.

If private access, native store contract, or any check is unavailable, stop
before activation. Keep the public source candidate and the previously
working realm unchanged.
