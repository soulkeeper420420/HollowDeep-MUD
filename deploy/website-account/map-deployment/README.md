# Private linked character atlas

This release adds an opt-in website atlas at `/website-account/map`. It uses records already written by the native game, not unrestricted world or character-save access. Confirmed linked characters see discovered room names and traversed directed exits. Routes never infer a reverse exit. Bookmarks live in the website account database, keyed to both account and opaque character generation; a deleted/recreated character cannot inherit the previous character's discoveries or bookmarks.

The website must not run as the native game user or receive direct access to the native maps directory. The socket-activated reader runs as the native UID in a minimal root with only system runtime, root-owned application files and a read-only mount of the private native map directory. Requests from any UID other than the distinct website UID are rejected. The website authenticates the socket's ownership, mode, directory and peer. All graph payloads are bounded and validated on both sides.

## Staging checklist (not an installer)

1. Verify exact native writer format and ownership in isolated staging. Use synthetic characters, unique staging service/socket names and an isolated map directory. Never replay player data in tests.
2. Create a root-owned minimal root with `usr`, `app`, `maps`, `dev`, `proc`, `sys`, `tmp`, `var/tmp` directories and distro-appropriate runtime symlinks (e.g. `lib -> usr/lib`, `lib64 -> usr/lib64`, `bin -> usr/bin`). No native world or player saves may be visible from that root. App files must be root-owned and nonwritable by both service UIDs. Native map directory must be native-owned mode 0700; native map and identity files mode 0600.
3. Substitute the actual native user/group, existing pairing group, numeric website UID and absolute root/app/map paths into the two unit templates. Reject unresolved substitutions. Verify systemd confinement, socket permissions, distinct UID authorization, inaccessible unrelated files, read-only map mounts, unauthorized and stale-generation denial. Test the real browser over isolated HTTPS as well.
4. Back up the exact website source, service units, and SQLite database using a consistent SQLite backup; rehearse the rollback in an isolated staging instance. Run the exact candidate CI. Enable only after an approved fresh empty-realm check and a known-good rollback. The atlas does not need a native engine restart or native data migration; it is disabled by default until the website service receives `--map-socket /run/hollowdeep-map-reader/map.sock` and the broker socket has been activated.
5. Verify the public account link and private atlas gate without registering or inspecting real users. If activation fails, restore the previous website source and service settings, stop the new broker/socket, and preserve website account writes; do not replace a live database with an older backup except as a separately approved disaster recovery.

The atlas itself does not export undiscovered room data, staff maps, current character location, stats or other character-save details. The separate, opt-in character dashboard is documented in [Character profile](character-profile.md). The chart displays genuine observed topology and may be incomplete; it is not a complete world map. Saved routes store named endpoints, and directions are recalculated from confirmed exits.

## Website password policy

New website registrations accept 3–16 characters at the owner's request. Sign-in accepts 3–128 characters to preserve accounts created under the prior policy, with the existing byte bound; passwords are never truncated. Scrypt hashing, secure cookies, CSRF/origin checking and the existing rate limits remain unchanged. Three-character passwords are weak; recommend using a unique 16-character password. A feature rollback must keep login compatible with new short passwords and old long passwords, and must never restore an older account database over current writes.

See [Linked Hunter’s Guild progress](bounty-dashboard.md) for the independent optional protocol-v3 dashboard candidate.

See [Linked survival and gathering dashboard](survival-dashboard.md) for the optional committed reserves snapshot, protocol v4.

See [Native profession progression and dashboard](profession-dashboard.md) for the optional transactional ledger and generation-bound v5 export.
