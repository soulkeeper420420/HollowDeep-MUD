# Publishing Hollowdeep

The public repository is [soulkeeper420420/HollowDeep-MUD](https://github.com/soulkeeper420420/HollowDeep-MUD). Publish completed, tested changes with matching help and guides. A GitHub commit, a website deployment and a live native update are three separate outcomes; report each accurately.

## Before publishing source

1. Update relevant in-game help and the player, staff or server guide. Update the [Atlas comparison](ATLAS_COMPARISON.md) when feature coverage changes.
2. Run client/bridge tests and the TypeScript check. Build and test native changes, including the disposable multiplayer smoke test on a host with local TCP sockets.
3. Refresh the downloadable kit and source manifest when engine or bridge files change:

   ```sh
   node scripts/package-server-kit.mjs /path/to/Mordor_3.00.tar.gz
   ```

4. Review the resulting kit SHA-256 and update the expected kit digest in `deploy/install-ubuntu.sh`, `deploy/enable-public.py`, `deploy/console-bootstrap.py` and `deploy/make-console-setup.py` together. Their pins intentionally reject an unreviewed replacement. Do not change the separate legacy baseline pins to match a new kit.
5. Generate and test the console setup, native updater and browser installer. Copy the reviewed matching native updater variants and browser installer from `outputs/` into `deploy/artifacts/`, then refresh `deploy/artifacts/SHA256SUMS` from all reviewed files. These tracked artifacts let host operators download the approved package without building it. Exclude credentials, player files, private backups and host logs from publication.
6. Commit the complete source state and push it to `main`, or use a pull request for review. The GitHub verification workflow runs on pushes and pull requests and retains installer artifacts after successful checks. A queued workflow is not a passed check.

The workflow tests on Ubuntu 24.04 with multilib GCC, Python 3.12 and Node 22. It builds the original engine as ELF32 and starts disposable local test worlds. It has read-only repository permissions and does not restart the live Linode or publish the website.

## Generate installation artifacts

From the repository root:

```sh
python3 deploy/make-console-setup.py
python3 deploy/make-native-update.py --from-update deploy/baseline/spells-update.py --from-sha256 2e366aac5195273541d4d1ad033e3352eb14eab484b0bcf0564bca7932bcfe81
python3 deploy/make-bridge-installer.py
```

- `outputs/hollowdeep-native-update.py` updates installations matching the pinned historical spells predecessor after checking their baseline and preserving world and saves. See the server guide for repair and legacy alternatives. Pinned predecessor sources are bundled under `deploy/baseline/`; generation does not require private Git history.
- `outputs/hollowdeep-browser-setup.py` installs the separate bridge and TLS services, carrying only the public verification key.
- `outputs/hollowdeep-console-setup.html` and `.txt` are for a **fresh host**, not an update over the working world.

The approved copies in [`deploy/artifacts/`](../deploy/artifacts/) include the current maintained portable source, including class progression and scroll learning, with matching `SHA256SUMS`. Their native variants target the named historical predecessors. The newer live realm was updated through the guarded adapter recorded in the [class progression release report](CLASS_PROGRESSION_RELEASE.md); these generic installers were not run there. Published installers must match the generated source at their published commit.

The older `make-runtime-recovery.py` uses the pinned legacy kit and recovered test from `deploy/baseline/`. CI verifies it separately. It repairs the earlier installation failure; choose a native update using the server guide's predecessor compatibility table.

## Publish the website

Use the [official website publisher](../deploy/linode-browser/README.md) to release browser play on `hollowdeepmud.com`.

### Separate Sites deployment

Use the existing Sites project recorded in `.openai/hosting.json`. Build the source, push that exact commit to the project's configured source remote, save a version from that commit and its matching build artifact, then deploy the saved version. Preserve the existing public audience. Check the resulting deployment status and production URL.

The GitHub repository and Sites source remote are separate. A successful GitHub push does not prove the Sites remote was updated. If source push or deployment access is unavailable, keep the build and report the blocked step instead of marking the site as published.

Runtime signing keys belong in Sites settings. A new version must use configuration matching the bridge's public key; do not put private keys in the hosting manifest or a deployment archive.

## Update the running server

Follow the [server guide](SERVER_GUIDE.md), using a planned empty-server window for a native update. The website and bridge can be published independently of the native engine, but new native commands require the replacement engine to be active.

After installation, verify a real native login, progression/help commands, staff restrictions, save/logout and reconnect. After the bridge is installed, verify trusted HTTPS and a full browser sign-in and character session. Retain the updater's backup and final result privately.

A release note should identify the source commit, checks that actually passed, website version/deployment result, and whether the Linode update and browser session were verified. Pending deployment steps should remain explicit.

## One-file native update

After reviewing the variant artifacts and `deploy/artifacts/RELEASE.json`, run `python3 deploy/make-simple-update.py` and `python3 deploy/test_simple_update.py`. The generator verifies the existing artifacts before embedding them in `outputs/hollowdeep-update.py`. Publish that file in `deploy/artifacts/` with its checksum and release-metadata entry. It changes packaging and selection, not the native game payloads.

The selector bundles the three approved variants and keeps their historical
predecessor checks. It was not used for the newer live realm's guarded update.
