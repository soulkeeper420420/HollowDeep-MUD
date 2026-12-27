# Login screen authenticated player count

The dedicated `deploy/login_player_count.py` source transform adds a count-only line to the existing native HollowDeep welcome screen immediately before the character-name prompt:

    Players online: 0

The count is recomputed from the current native player slots for every greeting. Only slots with an I/O buffer, a character object, and a matching authenticated character descriptor are counted. The visitor's own descriptor is excluded. Login-screen sockets and partially authenticated characters are not counted; authenticated staff sessions are included. There is no network query, presence-file read, password data, or change to login prompts or gameplay rules.

The stage tool requires the SHA-256 of a reviewed native `io.c`, refuses unknown or duplicate greeting anchors, writes only a fresh staging file outside production directories, and does not build or activate a live server:

    python3 deploy/login_player_count.py --source /path/to/reviewed/io.c --expected-sha256 REVIEWED_SHA256 --output /private/staging/io.c

For production: obtain the exact current reviewed native source and executable baseline, stage and preserve all current private feature flags and build inputs, test the new ELF32 binary in a disposable isolated instance, verify the zero/one/two authenticated-session transitions, unauthenticated connections, logout and reconnect, then follow the existing checksum-bound empty-realm release procedure with private backup and rollback. Do not apply the earlier login-screen installer against a different live baseline. The stock Workshop archive and tracked legacy installers remain unchanged; this is an additive, separately reviewed stage patch rather than a replacement for the latest native engine.

CI builds the patch on a throwaway original 32-bit world and verifies actual Telnet greetings. Production-specific source compatibility and deployment remain separate gates.
