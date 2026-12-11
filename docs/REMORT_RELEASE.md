# Remort and Bard Training

**Status: live on the official realm — December 9, 2026.**

This milestone adds HollowDeep's first player-facing remort transaction and
a Bard training hall at Kista's Amphitheater Stage. It follows the accepted
Atlas-inspired order: class progression, trainers and scroll learning, then
remort, followed by player ownership.

The previous release already used verified life counts when calculating
training costs. Its native audit found no registered player remort command
or reset transaction. Earlier references to an existing playable remort
system were incorrect; this release supplies that missing action.

## Begin another life

Reach **level 60**, then visit the training hall for your **current** class.
Choose a different core class: assassin, barbarian, cleric, fighter, mage,
paladin, ranger, thief, bard or monk.

| Command | Purpose |
| --- | --- |
| `hprogress` | Read current class, level, completed lives and progression readiness. |
| `remort` or `remort status` | Check the requirements without changing your character. |
| `remort preview bard` | Preview a Bard life with five base stats of 13. |
| `remort preview bard 12 16 12 14 11` | Preview explicitly chosen STR, DEX, CON, INT and PIE. |
| `remort cancel` | Discard the current preview. |
| `remort confirm <code>` | Confirm exactly the preview identified by the game's code. |
| `rebirth ...` | Alias for the same remort commands. |

Optional base stats must each be **3–18** and total **no more than 65**.
The existing adjustments for your retained race apply afterward. The preview
shows the result before any save occurs.

The confirmation code is valid for **two minutes**, is tied to the current
connection and preview, and can be used only once. Copy the exact confirmation
command the game displays. Changing relevant character state requires another
preview. A rejected or malformed confirmation also consumes the preview; make a
fresh preview before trying again. Status, preview and cancel do not write a new life.

## What changes and what stays

| Character state | Result after a confirmed remort |
| --- | --- |
| Level and experience | Level 1, zero XP. |
| Core class | The different class you previewed. |
| Base attributes | Your selected allocation, with existing racial adjustments. |
| Health, mana and unarmed damage | The selected class's native starting values. |
| Armor and accuracy | Recalculated for the new character state. |
| Learned spellbook | Cleared; eligible spells must be learned again. |
| Class abilities | Follow the new class's normal level and class requirements. |
| Location | The realm's starting location after reconnecting. |
| Name, login, race and preferences | Retained. |
| Ordinary carried items and containers | Retained; item class and level requirements still apply. |
| Gold | Retained, with no additional fee for remort itself. |
| Weapon and magic-realm proficiencies | Retained. |
| Alignment, quest progress and memberships | Retained. |
| Existing ownership and valid stabled mount records | Retained. |
| Daily abilities and cooldowns | Level-one daily maxima; remaining uses are capped, not refilled. Existing cooldowns remain. |

This release does not grant past-class mastery, a special remort class,
legacy points, a bonus remort item, or automatic per-life stat multipliers.

### Prepare before confirming

Remove all worn, held and readied equipment into your inventory. Leave combat
and following groups, dismiss active companions, stable every living mount you
own, and allow temporary effects to end. A pending recovery operation must
finish first. Wait for ordinary login/training approval if you just connected.

Temporary quest scrolls expire during ordinary reconnect handling, so remort
refuses to begin while you carry one, including inside a container. Finish the
associated quest first. Ordinary learning scrolls remain in inventory, subject
to the normal item rules.

The first release supports the ten core classes. Native staff classes,
Necromancers and Warlocks are excluded. Missing, unverified or malformed life
records require staff review rather than an automatic conversion. The game
explains the first requirement that still needs attention.

### Reconnect and continue

A saved remort disconnects you. Reconnect and inspect `score`, `inventory`,
`spells` and `hprogress`. If the game reports that the outcome could not be
confirmed, reconnect and inspect those commands before attempting another
remort. A definite rejected save leaves the character unchanged.

Reborn training uses the existing standard-cost curve. The first advance
requires **1,050 XP** and costs **525 gold**. Use `hclass progress` for every
later requirement; `train` still advances only one level at a time. Use
`spells scrolls` and `study <scroll>` to rebuild your spellbook.

## Bard training in Kista

The native audit found no room with the Bard class's training flags. The
Amphitheater Stage now supplies that missing hall. Its existing room identity,
exits, entry limits and contents remain; the update adds Bard training flags
and guidance to its description. The public route through the amphitheater
approach was checked, and `hclass trainer` lists the stage for Bards.

## Save and release design

The native transaction writes the level-one character and incremented life
receipt together through the existing locked atomic player snapshot. It
rechecks the saved class, level, identity and life count under that lock.
Inventory and other receipts stay in the same record; no independent life
counter is introduced.

After a confirmed, uncertain or conflicting save, the old in-memory creature
is used only for normal room unlinking and memory cleanup. Its ordinary logout
save and persistent companion callbacks are suppressed until reload. A
name-based snapshot fence also prevents nested cleanup writes from overwriting
the committed result. Temporary session caches still detach and free normally.

The release adapter checks the exact current native source and binary, applies
only reviewed source differences, and stages one reviewed room change. It
retains the existing activation helpers, empty-server check, backups and
rollback. The exact candidate must pass isolated native replay before activation.
Production player characters are not used as test fixtures.

### Portable kit boundary

Fresh portable worlds include the command help, a clear unavailable response
for remort, and the Bard hall. They do not contain the live realm's private
atomic player store. The public remort/store interfaces and tests are maintained
with the kit, but a portable install cannot fabricate verified life records or
perform a remort without that native integration.

Generic historical updaters preserve existing world rooms. The live Bard room
change is delivered only through the guarded release adapter. Never apply a
portable original-engine kit over a newer live world.

## Verification record

The exact candidate passed **33 of 33 isolated native replay checks** before
activation. The playthrough remorted a synthetic Mage into a Bard, trained at
the new hall, learned from a retained scroll, then remorted back into a Mage.
It checked preview/cancel without writes, eligibility denials, one-use tokens,
retained items and receipts, the 1,050 XP / 525 gold training cost, forced and
ordinary disconnects, and persistence across a killed process and restart.
The replay used a disposable world and synthetic characters.

| Release evidence | Verified result |
| --- | --- |
| Native source commit | `2ae151f345eee3bdf86c6cbb895662890f9e4dc8` |
| Reviewed publication | [PR 9](https://github.com/soulkeeper420420/HollowDeep-MUD/pull/9), merged as `c34ee104eaa2dc1fe7d072ba95694f5415e9cedb` |
| Candidate manifest SHA-256 | `e8f0b86ca616b172ecd09b744b8968053e5fbf06aabeb01ee259011e8d28467a` |
| Running native binary SHA-256 | `6c55f1cfc1f6a8692003b722396dbed2334a025f5710b5dac76b455e3ed8c68d` |
| Native 32-bit behavior checks | 4,923 handler checks, 640 portable checks and 2,409 store checks passed. |
| Exact native replay | 33 / 33 passed; the candidate executable stayed unchanged throughout. |
| CI | [Run 48462482337](https://github.com/soulkeeper420420/HollowDeep-MUD/actions/runs/48462482337): native build, behavior, multiplayer persistence, artifact parity, client tests, type checking and website build passed. |
| Guarded activation | Exit 0; release journal complete with the tested manifest. |
| Installed native files | All 21 target hashes matched the candidate, including the Bard room and help. |
| Live checks | Native and browser services active; running executable matched; native login greeting returned. |

Live verification checked files, services and the login boundary. Production
characters were not remorted or used as test fixtures. The activation retained
its private backup and rollback path.

### Publication completed

The browser client and admin tools were published from
`c5086994d46a003c63bbf3e537028ff04b2260ad`. Its
[CI run 48463324173](https://github.com/soulkeeper420420/HollowDeep-MUD/actions/runs/48463324173)
passed both native and website jobs. Publication verified HTTPS, the signed
WebSocket connection and the native character prompt on both official domains.
The native process stayed running throughout the website update.

The installed Server Workshop index contains the approved **67 files** and
matches the published source bundle. Its source kit SHA-256 is
`53353c18c14fd50f8cb9a2a1f52c57f3057403e56ae6c38bcd79d26dbe642f6b`.
Unauthenticated public workshop routes return 404; admin routes require login.

The [website announcement](https://www.hollowdeepmud.com/hollowdeep-site/news.php#remort-bard-training)
and homepage notice are live. The release was posted once in
[#change-log-hollowdeep](https://discord.com/channels/1556872250198851604/1560679491469312070/1580424013694369864).

![Published Remort and Bard Training announcement](verification/remort-live.jpg)

## Homes after remort

[Homes, Private Storage and Named Guests](HOME_OWNERSHIP_RELEASE.md) are now
live. Each character can buy one of 64 homes for 100,000 gold at saved
level 5. A home holds 20 total items including container contents and
admits up to eight named guests with visiting permission. Storage stays
private to the owner.

An existing home, its storage and invitations remain through remort. You can
return and use storage at level 1; the level-5 requirement applies to buying.
Shops, transfers, resale and further clan property remain later releases.
