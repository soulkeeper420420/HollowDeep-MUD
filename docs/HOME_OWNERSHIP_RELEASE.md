# Homes, private storage and named guests

**Status: live on the official realm.** Homes, private storage and named guest
permissions are available in Kista. Read the in-game `help hhome` and the rules
below before planning a purchase.

## Your own place in Kista

A home gives your character a private place to visit, keep belongings and
welcome named guests. It remains yours between sessions and after remort.

| Rule | This release |
| --- | --- |
| Purchase price | 100,000 gold, paid once. |
| Purchase requirement | Saved level 5 or higher; no existing home. |
| Ownership | One home per character, from 64 available plots. |
| Storage | 20 total items, including containers and every item inside them. |
| Named guests | Up to eight existing characters. |
| Guest access | Visiting only; storage is private to the owner. |
| Ongoing costs | No rent. |
| Later property features | Transfers, resale, shops and shared clan vaults are outside this release. |

The level requirement applies to buying. After remort, an existing owner can
return to the same home and use its storage at level 1. Ownership, stored
belongings and named invitations are retained.

## Find the Housing Registry

At the **Tower Lane/Ivory Way Intersection**, enter `go residences` to reach
the **Kista Housing Registry**. Read `hhome status` for your own property and
`hhome list` for the current home directory.

Homes are quiet visiting spaces. Finish combat, leave following groups,
dismiss active companions and stable your mount before entering. Recover from
poison or disease first. The game
explains any other condition that still prevents an action. Ordinary combat,
magic and item exchanges are unavailable inside.

## Preview before buying

1. Bring 100,000 gold to the Housing Registry after reaching saved level 5.
2. Enter `hhome buy` and read the offered plot and price. This preview spends no gold and does not reserve the plot.
3. If you choose to buy, type the **exact confirmation command shown by the game**. Its code is valid once, for two minutes on that connection. A changed character state, expired code or changed plot availability requires a fresh preview.
4. Read the purchase result, then check `hhome status`. Use `hhome enter` from the Registry to enter your home.

Use `hhome cancel` to discard a pending preview. The browser command palette
and Codex only prepare commands for review; neither supplies or sends the
purchase confirmation code.

## Store and retrieve belongings

Inspect your own storage from anywhere with `hhome storage`. Deposits and
withdrawals require you to be inside your own home.

To deposit, enter `hhome store <keyword> [occurrence]`. Choose an unequipped
carried item. When multiple items share a keyword, add the intended occurrence
number. Storing a container moves it together with its contents.

The capacity is **20 total items**, rather than 20 containers. A bag holding
two objects uses three places. Nesting is limited to eight object levels,
counting the stored container as the first. Money objects, quest items,
temporary items and permanent world objects cannot be deposited. Read the
game's response if an item has an additional restriction.

To withdraw, first get a fresh `hhome storage` listing, then enter
`hhome take <slot>` using the displayed number. The whole stored container
and its contents return together. Your inventory must have enough capacity.

Successful transfers save your carried and stored belongings together. Guests
cannot inspect your storage, deposit items into it or retrieve anything from it.
Floor drops are not home storage; use the home commands.

## Invite and remove guests

Use `hhome guests` to review your invitations. Enter
`hhome allow <full-character-name>` to add an existing character, up to eight
named guests. Invitations apply to that character. You can manage the list
while away from home.

An invited guest visits from the Registry with
`hhome enter <owner-name>`. The owner does not need to be online.
Use `hhome leave` or `out` to return to the Registry.

Enter `hhome revoke <full-character-name>` to remove an invitation.
Permission ends immediately. A connected visitor returns to the Registry;
if that move cannot be saved, their session ends and access is checked on
reconnect. A revoked guest who logged out in the home returns to the Registry
on login.
Guests receive visiting permission only; they cannot change ownership,
invitations or stored belongings.

## If an action is interrupted

A successful purchase, invitation change or storage transfer leaves you
connected. A rejected save reports that your character and belongings are
unchanged.

If the game cannot confirm the saved result, it disconnects you and asks you
to check before retrying. Reconnect and inspect `inventory`, `hhome status`
and `hhome storage`. Check `hhome guests` if you were changing an invitation.
Use the saved result to decide your next action; do not repeat a purchase or
transfer based only on a missing response.

## Command reference

`home` is an alias for `hhome`.

| Command | Purpose |
| --- | --- |
| `hhome` or `hhome status` | Inspect your saved home. |
| `hhome list` | Inspect the home directory and availability. |
| `hhome buy` | Preview a purchase at the Registry. |
| `hhome confirm <code>` | Submit the exact one-use code shown by your purchase preview. |
| `hhome cancel` | Cancel your pending purchase preview. |
| `hhome enter [owner]` | Enter your own home or a named owner's home from the Registry. |
| `hhome leave` | Return from a home to the Registry. |
| `hhome storage` | Inspect your own numbered storage slots. |
| `hhome store <keyword> [occurrence]` | Deposit an unequipped carried item inside your own home. |
| `hhome take <slot>` | Retrieve a numbered stored item inside your own home. |
| `hhome guests` | Inspect your named guest list. |
| `hhome allow <name>` | Invite an existing character. |
| `hhome revoke <name>` | Revoke a named invitation. |

## Release status

The released native build passed the isolated character replay before guarded
activation. The installed files, running executable, services and login
boundary were then verified. Gameplay replay used disposable synthetic
characters; production characters were not used for those tests.

The December 10, 2026 release passed all 58 isolated replay phases and 32
deployment guard checks. All 96 installed targets matched the tested manifest.
A native connection and both official browser hostnames reached the native
character prompt after activation.

| Build evidence | Value |
| --- | --- |
| Source commit | `da06310624c9608ca1bfef2ea458a8212bc28ea1` |
| Manifest SHA-256 | `6c126f521a7a915df34dde4991abda1865fdab0b2b73544a5d6d31cc5d061dcf` |
| Running executable SHA-256 | `826767c5ea6531850cc6b508e002df92e74573857ef2ac4748dbdeac16329219` |

See the [player guide](PLAYER_GUIDE.md) for the currently deployed progression
systems, [Remort and Bard Training](REMORT_RELEASE.md) for next-life rules, and
the [Atlas comparison](ATLAS_COMPARISON.md) for the distinction between Atlas's
documented property features and HollowDeep's selected rules.
