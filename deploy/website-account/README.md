# Separate website accounts and MUD character sign-in

Source-stage candidate for the existing HollowDeep website, not a replacement
site and not a live installation.

## Player experience
- **Website Account** at `/hollowdeep-site/account.php`: choose website
  login or signup. `/website-account/` is the website-only account dashboard.
  Website username/password (3–16 characters for new passwords; existing
  longer passwords remain valid at sign-in) are independent of the
  original MUD credentials. No game connection is opened on website login.
- **Game Login / Signup** at `/hollowdeep-site/game-account.php`: choose
  existing character login or native character creation. Both lead to the
  existing browser game authentication prompts. Native clients continue
  using precisely the same MUD character credentials. No website account
  is required to play.
- In the website dashboard, generate a ten-minute one-time link code.
  In the authenticated MUD character session, enter `weblink <code>`
  and return to the dashboard. Review the character name and confirm the
  link. Only the exact website session that created the code can confirm.
  A code is never a MUD password, never put into a URL, and should not be shared.
- The first supported scope is one website account ↔ one character generation.
  The link is a record of verified ownership at pairing time, not authorization
  to read player saves, maps, equipment, website admin or game commands.
  Character recreation cannot inherit a previous generation's link. Native
  rename/delete/recreate/remort lifecycle reconciliation and authenticated
  read-only linked-player tools must be separately reviewed before enabling
  additional access. Lost website password recovery and unlink/re-link are not
  provided in this initial candidate; support must not ask for game passwords.

## Architecture / deployment boundary

The service uses Python stdlib HTTP/SQLite with salted scrypt hashes,
independent high-entropy, hashed session cookies, explicit CSRF and origin
checks, limited attempts, bounded sessions, one-time link hashes, and a unique
transactional character-generation ownership record. The cookie is Secure,
HttpOnly, SameSite=Strict and scoped to the website-account path. No website
or native character password is logged, forwarded to the other service or
stored in plaintext. The database must be on a private owner-only local
filesystem outside any web root, never served by the website, and backed up
using SQLite's online backup or a reviewed consistent offline copy.

The web service is **loopback-only**, behind the existing HTTPS reverse
proxy. Verify and replace (never trust forwarded client-supplied)
`X-Real-IP` with the actual source address at the trusted proxy, configure
request buffering and size/connection/rate limits, and retain an exact
`Origin` match. This candidate uses the www.hollowdeepmud.com origin; redirect
the non-www site to its canonical HTTPS host before accepting credentials.
No cross-origin access, admin impersonation, password recovery or session
transfer to game is implemented.

Native `hd_map_native_web_link` only accepts a code from the existing
authenticated map session's exact player and server-only generation. The
native writer sends a short, nonblocking Unix datagram; the receiving process
requires Linux kernel SCM_CREDENTIALS from the configured **distinct**
non-root native UID. Use a dedicated runtime directory and dedicated group
with only the actual MUD service and website-account service; no public,
PHP or general website worker write permissions. No native identity key,
password, private map, or player save is passed to any browser. A successful
socket send is not a successful link; the website confirms receipt and asks
the signed-in user to explicitly accept it. Keep the native code and link
endpoint disabled until tested against the real private command table.

## Private commissioning steps (staging only)

1. Check current service identities, canonical host, existing reverse proxy,
   PHP site navigation, native command registration and private player-store
   lifecycle, without reading passwords or live player records. The existing
   source account-map hook uses the private character generation; no username
   fallback or guessed command ID is permitted.
2. Stage copies of the existing PHP site using
   `python3 stage_pages.py --source /path/to/disposable/site --output /path/to/new/staged`.
   Exact predecessor checks fail closed; if live pages differ, review current
   files before adapting. Preserve Admin authentication and all navigation.
3. Prepare a separate non-root dedicated website-account service identity,
   mode-0700 data directory, and private runtime directory. Start
   `python3 service.py --data /private/website-accounts --socket /run/hollowdeep-web/pair.sock --native-uid <verified-mud-uid> --socket-gid <dedicated-group-gid>`
   behind the HTTPS reverse proxy for **only** /website-account/; preserve
   original URI, set trusted source address, buffer request bodies, max 4 KiB,
   and rate-limit register/login/pair requests at the edge. Restrict loopback
   port 8792 from external networks. Verify database and socket permissions
   before exposing the public route. Systemd runtime directory cleanup must
   own the socket; the service refuses to overwrite an existing socket.
4. On the exact private engine, add `native_pair.c` to the native build,
   copy its header, define HD_WEB_ACCOUNT_PAIRING for account_native.c, and
   register one previously unused `weblink` command using the reviewed native
   handler. The source-only `stage_native_pair.py --source <disposable native source> --output <new directory> --command-id <reviewed unused ID>`
   checks exact #125 account native files and the command table, creates only
   the overlay and numbered help file, and refuses mismatches. Check alias/staff/logging/spy restrictions: pairing codes must not
   be broadcast, persisted to audit or game/client history, or disclosed to
   another character. Validate login/reconnect/rename/delete/recreation.
5. Run the actual native and website/browser test with two synthetic users
   and two distinct character generations: separate signup/login/logout,
   successful link confirmation, denied wrong website session/forged UID,
   multiple device attempts, duplicate code, timeout, replay, blocked alias,
   account recreation, restart persistence, wrong password, CSRF, secure cookie.
   Do not create accounts on the live realm for testing. Preserve gameplay,
   account maps, artifact lifecycle, and the existing admin login.
6. After private candidate, backup/rollback, exact CI, and empty-realm
   approval, publish the combined website/native update. Website-only
   deployment without the verified native pairing hook must not advertise
   linking as available.

## Automated checks
`python3 -B test_accounts.py` drives the independent account store, real HTTP
registration/login/session, and the compiled native sender with a kernel UID
check. CI requires that datagram test; the local sandbox may set
HD_WEB_SKIP_SOCKET_TEST=1 only for a clearly reported local restriction.
`python3 -B test_pages.py` checks source-only PHP staging and navigation.
The normal account-map C suite compiles the optional native adapter as well.
CI additionally lints PHP and builds/tests the existing browser client.

For the combined profile, bounty, survival and profession commissioning gates,
see [combined dashboard commissioning](map-deployment/combined-dashboard.md).
