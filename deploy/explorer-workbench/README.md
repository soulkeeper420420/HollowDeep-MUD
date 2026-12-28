# Explorer's Workbench

An original player-facing companion page for HollowDeep. Players can record and
check off directions, copy steps, build and search personal maps with explicit
one-way or two-way connections, calculate a shortest recorded route, save notes,
plan expedition supplies and calculate maintenance and party gold estimates.

All notebook content is browser-local, with a bounded, validated versioned JSON
backup format. No game connection, character data, login, account sync, hidden
world map, automatic movement, or server-side notebook storage is introduced.
Export before clearing site data. Import replaces the current notebook only
after explicit confirmation. Never import an untrusted notebook without review.
If storage is unavailable, corrupt or modified by another tab, the UI preserves
the existing stored value and prompts the player to export their in-memory work.
Map routes are suggestions from user-entered connections, not proof of passable
live exits. Reverse directions are generated only for known cardinal steps.

## Website integration

Place explorer.php and the three assets in the existing PHP community site (same
directory as common.php). Use integrate.py on a disposable copy of the current
common.php, portal.php, hub.php and news.php; inspect the exact diff and validate
each PHP file before publishing. The integration refuses unknown/multiple
anchors and existing workbench links. Publish assets before page/navigation.
Use a backup, review exact hashes, test in isolation, and verify both public hosts.
No game-server restart or modification is necessary.

## Tests

    node --test tests/core.test.cjs
    node --check assets/explorer.js
    node --check assets/explorer-core.js
    php -l explorer.php

The Chromium browser journey uses Playwright and a small loopback preview
server with the same script/style CSP restrictions as the community site.

    npm install --no-save playwright@1.51.1
    npx playwright install chromium
    node --test tests/browser.test.cjs

Set CHROMIUM_PATH if using an installed Chromium executable.
