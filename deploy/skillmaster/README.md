# HollowDeep Skillmaster — native foundation acceptance plan

Status: draft implementation design; not a live balance change. PR #111 is the last confirmed live native release at planning time. Daily-usage PR #112 passed public native and website CI and merged; its private deployment remains separate.

## Atlas reference

The official classic Secret of Atlas help library (https://www.atlasmud.com/#legacy) includes a trainer system using points and money. Its "see-in-dark" entry describes a permanent skill with a level-five requirement, 30,000 gold and three wisdom points. This is a reference example, not the chosen live HollowDeep price. Atlas's documentation says wisdom accrues with time, but the precise accrual rules are not established by the examined pages. Preserve HollowDeep's own class, races, spell restrictions, levels, and XP/gold rules.

## Existing implementation audit

- `skills` already has a class/level eligibility catalog (18 entries in the portable source), `skills all` is the catalog, and `cooldowns` is native action-timer inspection. Do not introduce a competing catalog.
- Native `train` advances exactly one level, pays the active realm's fee, and saves with the current private atomic player store. Do not alter it for a read-only training preview.
- Character structure retains five primary stats, 5 weapon proficiencies and 4 native magic realms; the separate Void extension uses its tagged bounded storage. Do not repurpose a stat, arbitrary flag, unused carry slot, spell bit, native class ID, or daily counter to represent skill ownership or points.
- The portable `display_rom` recognizes always-dark rooms and night darkness. Light sources, some racial sight and native staff handling affect visibility; blindness still blocks vision. Verify the actual live visibility paths before attempting a darkvision pilot.
- Remorts retain class-neutral proficiencies and items but clear learned spells; no past-class skills are granted. Existing daily maxima are capped, remaining uses are not refilled, and cooldowns remain. Earned skill retention should be explicit instead of assumed.
- The live save contract must keep paid gold, points and earned skill receipt atomic. Source-only portable models cannot establish production save compatibility.

## Proposed first player-facing Skillmaster slice

1. A read-only `skills trainer` view and a single reviewed public trainer location; ordinary class halls remain unchanged.
2. `skills learn <skill>` displays a quote including price, required level, current points and missing prerequisites; nothing is spent. `skills confirm <token>` must revalidate current character, trainer presence, exact skill, price, balance, and learned/innate status. Confirmation is one-use, expires quickly and is connection-bound.
3. First candidate skill: permanent darkvision, not an attack multiplier. Existing racial natural sight must not be sold twice; staff native bypass does not establish purchasable skill ownership. It may help darkness only, never bypass blindness, invisibility, secret exits, hidden targets, access limits or private room protection.
4. Introduce earned points as a separate, versioned character record only after an accrual policy is chosen. Recommend deterministic progression milestones, not per-login grants, unbounded idle time, or a stat deduction. A historical migration must preserve verified past lives and avoid duplicate credits. The Atlas example is a useful trial price but confirm actual HollowDeep gold earnings first.
5. No public native activation until the exact private atomic save integration passes one-player and two-session race, failed purchase and recovery, compatible rollback, reconnect, remort, class restrictions, and the normal empty-realm release gates.

## Acceptance matrix

- Ineligible/innate/already-learned/unknown skill, unauthorized or incorrect trainer, invalid or expired quote, insufficient gold or points: no state change.
- Valid purchase: one point/gold debit and one learned receipt in the same durable commit, not two saves.
- Repeated or conflicting purchase: no second charge; disconnected or uncertain save requires reload and verification before retry.
- Legacy player save: explicit absent-record state, no invented skill/point balances or automatic gameplay changes.
- Dark room/daylight/night threshold and equipped light tested using ordinary characters; learned visibility never reveals hidden/invisible/secret content or defeats blind status; existing racial/staff handling unchanged.
- Preserve other player records, all existing permissions, remort retention policy, spell/skill cooldowns, item identity, currencies, XP and surviving native services.

## Next decision when the daily-use source stage is reviewed

Choose earned-point accrual policy and the first skill price before any irreversible player progression migration. No release date is promised. Prototype and balance in an isolated realm, then ask for approval of the exact release.

## Portable implementation (source-stage experiment)

The standalone C99 model in this directory implements **one test-only proposal**, not a live policy: one point for each first-ever trained level within a verified life (levels 2–60), preserved across a verified level-60 remort. Existing characters initialize once from the verified completed life count and current level; there is no login award and no guessed historical maximum. The high-water mark prevents death/retraining from earning again. The prototype assumes all imported completed lives met the current level-60 requirement; if the actual history cannot prove that, migration must stop. The test-only training price is level 5, three points and 30,000 gold for darkvision, drawn from the documented example. This is configurable only in a future reviewed wire/policy version; no pricing or accrual is approved for production by this source stage.

The canonical 16-byte v1 HDSM record stores the verified life count, per-life high-water level and learned flag. The balance is derived from those fields; there is no independently editable spent/unspent counter. The wire decoder rejects unknown versions, reserved bits, unknown skill flags and impossible states. The enclosing native store must supply authenticated identity, integrity, locking and versioned record preservation. Initialization is for a provably absent record only, within a CAS save; it must never overwrite an existing, missing-after-migration, corrupt, or unreadable record. Portable tests establish neither player-save migration nor native writer/reader compatibility.

The purchase quote and staging APIs are pure: neither writes or modifies the input. The quote must be server-owned, tied to an authenticated player/session and current trainer, and subject to confirmation expiry and one-use authorization. Recheck the actual native player and ledger in a single locked transaction with gold deduction, and commit before sending success. On a definite reject, neither changes; on uncertain commit, force a save-safe reconnect and inspect the durable record rather than trying another purchase. Current points, gold, trainer and life status are never accepted from clients. This module intentionally adds no live command, game visibility change, installer, training price, private record or runtime integration.

Run `sh deploy/skillmaster/test.sh` for the portable tests. The CI step builds with ELF32 as well. The first actual integration must verify the native training, remort, visibility and all save/rollback boundaries against the private running code before enabling a purchase.

## Stage 2: player interface and single-use confirmation (source only)

The public native source stage exposes `skillmaster` / `skills trainer` and `skillmaster darkvision` / `skills trainer darkvision`. The first view previews the proposal and the detail view compares the player's own current native level, gold and reviewed innate-sight rules. It labels the point balance as unavailable, does not name an unverified trainer, and never claims that a character can actually learn the ability. `skills learn`, `skills confirm` and `skills cancel` explicitly report that purchasing is not enabled. No player state, room visibility, prices or skill balance changes; existing skill/cooldown/daily commands remain intact.

The standalone confirmation-session helper is the next private adapter building block. Initialize/clear each memory-only session with `hdsm_cancel` on login, disconnect and cancellation. One server-owned pending quote is bound to a separately verified nonzero character identity, authenticated session generation and exact trainer identity; the caller provides a freshly generated unpredictable 128-bit token for each new quote and a monotonic seconds clock. A 90-second exclusive expiry or backward clock rejects the quote; a new quote or any confirmation attempt consumes the prior authorization. The helper rechecks the original exact eligible ledger and context before staging. No user-supplied actor, trainer, time or balance may be treated as verified. The private adapter must serialize confirmation and the actual versioned atomic player-store write under the existing lock, reconcile uncertain writes, and prove rollback compatibility. The helper does not commit anything or expose a live purchase command. A synthetic successful quote is not a production receipt.

Native preview tests link the actual staged skills handler, exercise the two aliases, malformed input, class and racial native sight guidance, lack of a verified point balance, refusal of purchase, and byte-for-byte unchanged character/command state. The public CI replay invokes the preview through a real disposable ELF32 MUD session. The portable session tests exercise expiry, monotonic rollback, token/actor/session/trainer mismatch, replay, balance/state drift, replacement and cancellation. Private native source compatibility, actual trainer room/NPC, storage, migration and confirmed purchase/visibility testing still must precede activation.
