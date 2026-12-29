# Website appearance settings

Players can personalize the website account interface, dashboard and linked
atlas. Choose a preset or set four hexadecimal colors, font, text size,
spacing, column count, private headline/note, and reorder or hide dashboard
panels. Adjust nearby map depth, labels, direction text and map scale.
Preferences are associated with the authenticated website account and stored
in a new additive SQLite table; resetting them does not delete saved markers,
routes, links or game records. Hidden panels never bypass native ownership or
retirement checks. User text is escaped; no custom script, arbitrary CSS,
external URL, native-stat editing or undiscovered world data is accepted.

The Admin-only editor uses the existing `require_admin()` gate and same-origin
CSRF-protected POST. It sets shared branding, palette, typography, density,
dashboard and atlas defaults. Its configuration is a bounded validated JSON
file in a dedicated operator-provisioned directory, atomically replaced under
a lock with revision checking. The public stylesheet emits only validated
finite styles and six-digit colors. Missing/invalid settings preserve safe
defaults. Native player store and website credentials are never opened.

## Guarded commissioning

Stage `appearance-lib.php` under the private application directory
`hollowdeep-appearance`, the Admin controller as `admin/site-appearance.php`,
and `site-theme.php` in the public website directory. Create the dedicated
`/var/lib/hollowdeep-appearance` settings directory with only the authenticated
PHP service able to write; the dedicated website account service reads only
the non-sensitive shared settings. Do not change existing account, Admin,
base bootstrap, game-login or map data ownership. Use `stage_appearance.py`
with independently reviewed input hashes to stage copies of common.php and
the Admin index; it fails on anchor drift. Test actual PHP role denial and
CSRF, shared public pages, desktop/mobile personalization, account isolation,
reset, stale revision and rollback with new preferences preserved. Never
restore an earlier SQLite database over current sessions, links, or markers.

No source-only merge implies live activation. Rehearse integrated backup and
rollback with the exact combined engine and website candidate before installing
on an empty fenced realm; verify both public hostnames and release notes.
