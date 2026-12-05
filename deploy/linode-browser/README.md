# Browser play on the official HollowDeep website

The official website serves this browser client at `/browser-play/`. The existing nginx HTTPS site forwards requests to a loopback-only Node service. The service issues one-use bridge tickets and forwards game traffic to the running Mordor server. Only Mordor verifies character names and passwords.

To publish on the HollowDeep Linode, check out the reviewed GitHub commit and run `python3 deploy/linode-browser/publish.py <commit SHA>` as root. The publisher checks the current Play pages and nginx configuration, verifies the pinned Node download, builds the client, and generates a host-local signing key. It verifies the native login prompt over HTTPS and WSS on both hostnames before adding the public links. It records the original web files under `/root/hollowdeep-browser-backup-*` and restores them if activation fails.

For a manual rollback, restore the three web files from the private backup, run `nginx -t`, and reload nginx. Then disable and stop `hollowdeep-browser.service`. Keep the private key out of source, releases, and screenshots. The browser service and nginx can be restarted independently of `hollowdeep.service`.

For an existing official installation, run `python3 deploy/linode-browser/update.py <commit SHA>` from the reviewed checkout. The updater publishes the separate Admin Control Center workshop, verifies that signed-out requests cannot fetch its tools or downloads, and checks both live login routes, and keeps the prior website bundle and homepage under `/srv/hollowdeep-browser/.updates/`. It waits for an idle browser bridge before replacing runtime code. Updates to the static bundle alone leave the browser service running.
