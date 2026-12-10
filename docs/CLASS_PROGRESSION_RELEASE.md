# Class progression and scroll learning

Status: live on the native realm. The official website, GitHub source and
installer packages, and the HollowDeep Discord changelog are published.

This is the first implementation slice toward the requested classic Atlas
direction: class progression and trainers, scroll-based learning, then further
remort and player ownership development. It builds on the current native game
instead of replacing its existing progression, archetype, mount, clan, or quest systems.

**Correction after the next milestone's native audit:** this release had
remort-aware training costs and life-count save groundwork, but no callable
player remort transaction. The first playable remort is documented separately
in [Remort and Bard Training](REMORT_RELEASE.md).

## Player behavior

| Command | Behavior |
| --- | --- |
| `hclass progress` | Shows the running game's next-level XP requirement, gold fee, shortfalls and current-room readiness. Reports when further training is unavailable. |
| `hclass trainer` / `hclass trainers` | Adds a directory of known public halls for the character's core native class, checking each hall's current class flags, name and entry-level limits. |
| `spells` / `spell` | Lists the character's learned spells. |
| `spells scrolls` / `spell scrolls` | Inspects visible carried scrolls as available, already learned, restricted or invalid. Does not alter the character. |
| `study <scroll> [number]` / `learn <scroll> [number]` | Teaches a valid, allowed, unknown spell and consumes exactly the selected scroll after a confirmed save. The selector counts all visible inventory objects matching the keyword. |

Equipped scrolls must first be removed. Scrolls must be taken out of containers;
a scroll holding other objects must be emptied. Existing blindness, alignment,
kingdom and class restrictions remain. Learning does not waive the class, level,
mana, equipment or condition rules of casting a spell.

The directory is deliberately limited to reviewed public legacy training halls.
It does not scan or disclose hidden or staff rooms, load rooms into the game
cache, alter world data, guarantee safe routes, or promise complete class
coverage. No Bard hall was found in the inspected directory. Completing that
class's trainer content is a subsequent world-building task.

## Persistence and compatibility

The live engine builds with `HD74_PRIVATE_NATIVE`. Learning uses its existing
`hd_store_save_live_player` API, the same API used by live training, to persist
the learned spell and changed inventory in one character transaction.

- A confirmed save frees the detached scroll and announces the lesson.
- A definite rejection restores the exact character state and inventory link.
- An uncertain result retains the staged state and returns the native disconnect
  result. The player must reconnect and inspect spellbook and inventory before
  retrying. No success is announced for an uncertain result.

The native player/object layout, saved spell IDs, class IDs and command aliases
are unchanged. No new skill-point economy or progression curve is introduced.
The portable original-engine kit uses its existing `save_ply` return contract;
it does not claim the live host's stronger atomic-store guarantees.

## Release procedure

The adapter in `deploy/stage-class-progression.py` pins the reviewed live binary
and parent source commit, takes a fresh private copy of current native source,
applies a narrow class-guidance diff, and replaces only the checksum-reviewed
study handler. It checks the ELF32 result, exact symbol delta, atomic-store
linkage, all-source drift and candidate manifest before activation.

Build and exercise the exact candidate in a disposable isolated world before
activation. The existing updater retains its empty-server, backup, rollback,
host, helper-hash and browser coordination checks. Never apply the portable kit
wholesale over the newer live native source.

### Standalone installer publication

The prepared installer package and matching deployment-source updates are
published on GitHub. The three native variants in `deploy/artifacts/` contain
the current maintained portable source, including class progression and scroll
learning, and retain their named historical predecessor checks. The one-file
selector bundles those exact variants; the browser installer packages the
current bridge source. CI generates and tests the installers before retaining
them as downloadable workflow artifacts. The current source kit includes the
matching progression source and tests.

## Verified native release

The guarded adapter `deploy/stage-class-progression.py` activated the reviewed
`candidate-v4` build. Activation exited successfully with code 0, and the
`class-progression` deployment journal is complete. All 10 installed target
hashes match the tested manifest. The generic standalone installers listed in
`deploy/artifacts/RELEASE.json` were not run on this newer live realm; its
activation used the guarded adapter.

| Record | Verified value |
| --- | --- |
| Native source commit | `2afb48eb1bbfa308550d14c7b9d800459511406f` |
| Tested candidate manifest SHA-256 | `67a45eebdf01572212be7b8f5ac33e7aba852ab9950ab027e17f76590df6069d` |
| Running native executable SHA-256 | `b78681e8d2335749e31965db53996d3189f31e7c2e8848eceafbf48316dc1a8f` |
| Installed target readback | 10 of 10 hashes match the manifest |
| Service and connection readback | Both services active; 501-byte HollowDeep login greeting received |

The exact candidate passed **40 of 40 checks** in private `replay-v6`, using a
synthetic character and world inside isolated namespaces and a chroot. Those
checks covered training requirements and success, carried-scroll inspection,
successful `study` and `learn`, exactly one scroll consumed per successful
lesson, retained duplicate/restricted/invalid scrolls, character reconnects and
a full native restart. The isolated replay used no production player files.

Live verification checked the installed target hashes, the running executable
through `/proc`, service state and the login greeting. Reconnect and restart
behavior was exercised in the isolated replay, not with production characters.

## Website, source and changelog publication

| Surface | Verified outcome |
| --- | --- |
| Official website | The browser update passed HTTPS, signed WebSocket and native-character-prompt checks on both `hollowdeepmud.com` and `www.hollowdeepmud.com`. |
| Player guidance | The homepage links to the [live progression announcement](https://www.hollowdeepmud.com/hollowdeep-site/news.php#class-progression-scroll-learning), with the training and scroll-learning command guide. Both public page responses and the rendered notice were checked. |
| Staff tools | The updated source kit remains available through the admin panel. Unauthenticated access checks passed for the private tools, assets and kit routes. |
| GitHub | The progression source, tests, guides and checksum-matched portable installer packages are published in the project repository. |
| Discord | The update was posted and read back in [#change-log-hollowdeep](https://discord.com/channels/1556872250198851604/1560679491469312070/1580395315452846187). |

The portable multiplayer replay explicitly follows the native help pager and
checks the complete spell, study, train and class guidance before accepting a
final game prompt. Its timeout and output limits remain enforced.

![Published progression announcement](verification/class-progression-live.png)

## Following milestones

Complete trainer coverage and implement the first player-facing remort with
explicit requirements and retention rules. Player homes,
storage, shops and further clan property can follow with reviewed deed prices,
ownership transfers, permissions and economy tests.
