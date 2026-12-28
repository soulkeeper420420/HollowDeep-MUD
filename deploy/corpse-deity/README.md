# Corpse release, loot expiry and deity sacrifice: private-native preflight

**Status: tested offline policy only, not wired into the portable engine or deployed.**
The official realm's corpse and deity systems are private-native features.
The original portable Mordor source drops monster items directly on the
ground and contains neither the official corpse registry nor deity store.
Do not replace either private system with a duplicate public implementation.

The approved [HollowDeep Pantheon](PANTHEON.md) names all sixteen previously
unnamed native ID slots without renumbering worshippers. `pantheon.h` is the
canonical public lore mapping; domains confer no new bonus or favor reward.

## Scope

- Room look should display multiple corpses in one bounded summary, grouping repeated monster names and retaining the total count. `loot corpses` is an explicit read-only list of every individual corpse ID. A single corpse retains its direct ID display. The list must not consume or touch corpses. Keep instruction text out of ordinary room output; document ID lookup in loot and sacrifice help instead.
- A confirmed **monster corpse** expires after 60 seconds of genuine inactivity.
- On expiry, call the existing native corpse-loot/release operation; move the
  **already generated** gold and items to the ground exactly once. No reroll,
  additional XP, bounty credit, clan score, or corpse duplication.
- Ordinary successful manual looting releases the same contents and starts
  the same loot timer. If a permitted action leaves the corpse intact,
  restart its 60-second idle deadline. Room look, failed commands,
  unrelated interactions and mere presence are not touches.
- Eligible unclaimed monster drops expire 300 seconds after actual ground
  placement, not the kill. Pickup, transfer or consumption cancels that
  timer; a later player-owned drop does not inherit it. Never sweep player
  belongings, houses, player property, permanent/scenery or protected items.
- Sacrifice must use the player's verified assigned deity and consume only an
  eligible native corpse through the existing sacrifice path. No deity,
  invalid assignment or wrong-room/already-claimed corpse must leave both the
  reward and corpse unchanged.

## Private integration gates

1. In an authorized isolated copy of the exact deployed native source,
   inspect hd_corpse_capture, hd_corpse_display, hd_corpse_loot,
   hd_corpse_raise, hd_corpse_sacrifice, hd_corpse_room_free,
   hd_deity_get, hd_deity_assigned, hd_dm_deity and set_deity handlers.
   Prior receipts establish these symbols, not signatures or current storage.
   Inspect ticking, room cache/unload, pickup and object-free call sites.
2. Bind each timer to a stable native corpse/drop identity and generation,
   not reused raw memory. Use a stable elapsed clock. Tick loaded empty
   rooms too (or perform equivalent verified reconciliation on room reload).
   Preserve existing restart semantics and serialized record layouts.
3. Share the one claim between expiry and manual loot. Both call the same
   native release path. Successful release retires the corpse timer and
   starts each eligible drop timer after actual placement. Native raise,
   sacrifice, free and unload must cancel or reconcile timers. A proven
   no-change failure may retry; uncertain or partial transfer blocks
   automatic retry pending reconciliation. Never discard a corpse to hide
   a failed transfer.
4. Derive the DM deity list from the authoritative native registry,
   including every assignable ID and name. Prior DM help advertised
   *deity <player> [0-16], *deity list and help *deity. Reverify the current
   range, ID-zero behavior, actual names and role gate. Preserve saved IDs
   and names. Do not append invented names or repurpose IDs. If additional
   deities are desired, allocate unused verified IDs only after checking
   capacity and each native lookup and store consumer. Existing worshippers
   retain their verified assignments. Every advertised assignable deity
   should support the intended sacrifice command; check registry gaps.
5. Run private-native tests with disposable characters, corpses, loot and
   deity records using an isolated clock if available. Verify original
   loot/raise/sacrifice, player death, rarity, bounty, XP, clan, room cleanup
   and ownership behavior. Native flags, predecessor checks and protected
   data invariants must pass. Do not run generic portable installers over
   the private realm.

## Acceptance cases

- Crowded room look occupies one summary line with two named groups and an optional count of remaining corpses; explicit listing exposes every ID. An ambiguous `loot corpse` request lists IDs and consumes nothing; viewing either list does not reset decay.
- At 59 seconds an untouched corpse remains; at 60 it releases the
  original items and gold once. Their actual identities, quantities and
  metadata survive at 299 seconds after release and disappear at 300 if
  unclaimed. A missed tick performs the due action once.
- Genuine interaction at second 30 preserves a surviving corpse through
  second 89, then releases it at 90. Manual loot starts a fresh drop timer.
  Look-only and rejected commands never prolong either timer.
- Pickup one item before expiry: it survives in inventory after the rest
  vanish. A player-owned dropped item and permanent/protected object in
  the room survive. Test gold, rare/unique gear, an empty corpse and room
  unload/reload without changing existing private persistence semantics.
- Sacrifice without a verified assignment is denied without mutation.
  Staff list and assignment agree for each assignable ID. Assign a deity
  to a disposable player, reconnect, sacrifice an eligible corpse once,
  confirm the intended existing benefit and no extra loot or reward.
  Reject another-room or already-claimed corpse and retain raise behavior.
- Serialize manual loot, expiry, raise and sacrifice on one corpse in the
  native event loop. At most one can claim it. Simulate a failed/uncertain
  release and prove no deletion or duplication.

## Portable policy checks

This C module is a timer state-machine and catalog-validation fragment for
the future adapter. Synthetic tests verify deadline boundaries, inactivity
reset, independent drop timing, pickup cancellation, generation mismatch,
duplicate and uncertain transition protection, a mock transfer of existing
gold/item identity, and authoritative-list sacrifice eligibility. The synthetic registry checks remain separate from a new test of all sixteen
approved named pantheon slots, contiguous IDs, assignment and sacrifice
eligibility.

Run on a development computer:

    cc -std=c99 -Wall -Wextra -Werror -pedantic deploy/corpse-deity/policy.c deploy/corpse-deity/test_policy.c -o /tmp/hollowdeep-corpse-deity-policy
    /tmp/hollowdeep-corpse-deity-policy

A pass does **not** establish that the actual private-native game uses these
timers or lists. That requires the real isolated integration and replay above.



## Abbreviated sacrifice targets and quieter room looks (source stage)

This adds a portable resolver for the reported inability to use one- or two-letter monster target names in sacrifice, plus a tested compact room display helper. The live native corpse/sacrifice implementation is still private; a portable-only result is not proof that the reported live bug is fixed.

For the native adapter, preserve all existing supported selection and exact `sacrifice corpse [id]` behavior. Only use the new one-token shortcut when the original selector would otherwise return no matching valid target, never after a failed/partial native loot or sacrifice mutation. If the legacy grammar rejects name keywords altogether, route a separately parsed single keyword through the resolver **before** any mutation. Do not reinterpret malformed IDs, empty input, invalid deity, already claimed corpse or wrong-room target. Complete current-room visibility and native authoritative corpse id, origin-name, optional original keywords, monster/player classification and eligibility must be derived from native records. No client fields or display-only name may authorize a sacrifice. Include visible player/protected corpses to prevent fallback guessing; exclude unseen corpses from matching. Reject duplicate IDs, incomplete/oversized snapshots, invalid strings and protected targets.

- `sacrifice ba` can select a uniquely matching Barnacle Bill corpse. Match ASCII case-insensitively against whole name words and declared keywords, with exact-word precedence over prefixes.
- Ambiguous results perform no action; the player may use a longer keyword or the existing explicit `sacrifice corpse <id>` form. Reserve `c` / `co` and other proper abbreviations of `corpse` for a unique visible corpse. Full `corpse` and numeric IDs remain legacy grammar.
- Re-resolve the selected id under the native room/corpse authority immediately before claiming the existing release transition; revalidate assignment, visibility, generation/identity, eligibility, ownership, room, expiry and claim status. Never add XP, favor, loot or a second claim.
- For multiple visible monster corpses, produce the bounded `Corpses (3): goblin x2, skeleton.` style summary with **no** repeated "Type loot corpses for IDs" instruction. If too large to fit, show the total-only summary. Remove the old appended prompt at its exact native display anchor even if a legacy fallback renders the summary. Single-corpse direct ID display, visible player corpses, native room output layout and actual timers are preserved. Viewing never touches the corpse.
- Integrate the prepared [loot help addendum](loot-help-addendum.txt) and [sacrifice help addendum](sacrifice-help-addendum.txt) into the actual registered native help files, preserving their existing syntax, aliases, assignments and safety details. Do not install a separate duplicate help registry. Do not publish the shorthand as live until the private native gameplay tests pass.

The isolated native replay should exercise `sacrifice ba` and `sacrifice b` with unique and ambiguous targets, case, named and numbered legacy selectors, no deity, hidden/player/protected corpse, same-name duplicates, moving rooms, elapsed corpse timer, and simultaneous loot versus sacrifice. Check exact once-only contents and unchanged original fallback timing. Re-run `look` for one corpse and multiple corpses: no prompt in the compact summary, direct single ID unchanged, `help loot` and `help sacrifice` contain the ID instructions, and `loot corpses` remains read-only.

Public source tests build the portable selector and compact summary in the corpse-deity CI step (including ELF32). Private actual command and help binding, native corpse-generation data, exact renderer edit and guarded empty-realm activation remain separate and mandatory.
