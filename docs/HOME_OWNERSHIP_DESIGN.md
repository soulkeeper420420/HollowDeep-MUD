# Home ownership design

**Status: deployed on the official realm.** This document records the first
ownership release and its required release gates. The player-facing rules
and release status are in [Homes, private storage and named guests](HOME_OWNERSHIP_RELEASE.md).

## Purpose and Atlas reference

The first ownership milestone gives an adventurer a persistent personal place,
private item storage and explicit control over visitors. It follows the deployed
class progression, scroll learning, remort and Bard training work.

The [official Secret of Atlas classic overview and help library](https://www.atlasmud.com/#legacy)
documents home deeds used at designated plots, named friend permissions,
separate chest storage and several property deed types, including shops.
Those are the relevant reference points. Atlas's published help does not
establish HollowDeep's price, capacity, transaction behavior or remort retention.
Its documented clan rent must not be presented as home rent. No Atlas source,
room descriptions or help prose is copied into this implementation.

HollowDeep chooses direct Registry purchases and a small set of fixed limits.
The 100,000-gold purchase price and saved-level-5 requirement follow the realm's
existing Clan Deed context. They are HollowDeep decisions, not Atlas prices.

## Selected first-release scope

| Property | Selected rule |
| --- | --- |
| Purchase | 100,000 gold once, at saved level 5 or above. |
| Ownership | One home per character; 64 finite plots. |
| Storage | Owner-only; 20 total object nodes, including containers and every descendant. |
| Nesting | At most eight object levels, counting a stored root as the first. |
| Guests | Up to eight named existing characters; visiting permission only. |
| Persistence | Ownership, invitations and vault remain through logout, restart and remort. |
| Reborn owner | May enter and use an already owned home at level 1. |
| Ongoing fees | No rent or automatic repossession. |
| Deferred | Transfers, resale, shops, player vendors and shared clan vaults. |

These are per-character rules. Character logins do not establish one human
account, and the release does not promise an alternate-character ownership cap.

## District and entry

The public route is the existing Tower Lane/Ivory Way Intersection, room 2034.
Its named `residences` exit reaches the Kista Housing Registry, room 8500. The
Registry's `out` exit returns to 2034. The 64 private rooms, 8501–8564, each
have one `out` exit to the Registry.

Only an explicit `hhome enter [owner]` from the Registry or a permission-checked
native login may admit a character to a private room. Ordinary exits, following,
teleportation, summon, tracking, traps, staff transport and remote room views
must not bypass that boundary. Private templates have no monsters, loose
objects, traps, special handlers or alternative exits.

A home is a quiet visiting and storage room. Native item exchanges, equipment
changes, combat, magic and companion operations are blocked there. Entry
requires a living adventurer, no following group or combat, and no incompatible
active companion or pending recovery. Poison and disease also prevent entry.
A saved-home login with either affliction must checkpoint to the public
Registry before native equipment or damage handling. Leaving remains available.

Revoking a named invitation removes permission immediately. An online visitor
is checkpointed to the Registry. If that checkpoint cannot be confirmed, the
visitor's session closes without a stale save; a later login rechecks access.
A revoked offline visitor is redirected before native room insertion.

## Player commands

`home` aliases `hhome`.

| Command | Read or mutation boundary |
| --- | --- |
| `hhome [status]` | Read current ownership and capacity. |
| `hhome list` | Read plot ownership and availability. |
| `hhome buy` | Preview a specific plot and exact price at the Registry; no write or reservation. |
| `hhome confirm <code>` | Consume one valid purchase confirmation and attempt the transaction. |
| `hhome cancel` | Discard a pending preview. |
| `hhome enter [owner]` / `hhome leave` | Permission-checked, durable location change. |
| `hhome guests` | Read the owner's invitations. |
| `hhome allow <name>` / `hhome revoke <name>` | Update named permissions; allowed while the owner is away. |
| `hhome storage` | Read the owner's numbered slots from anywhere. |
| `hhome store <keyword> [occurrence]` | Deposit one unequipped carried subtree while inside the owner's home. |
| `hhome take <slot>` | Withdraw the selected stored subtree while inside the owner's home. |

A purchase code is 32 lowercase hexadecimal characters, valid for 120 seconds,
one use, on the issuing character and connection. Confirmation checks the
quoted class, level, gold, location and socket identity again. A preview does
not reserve its plot; a competing successful buyer makes that quote unusable.

The browser palette and Codex prepare commands for review. Templates leave
item keywords, slot numbers and guest names for the player to enter. Neither
surface generates or supplies a purchase confirmation token.

## Storage and atomicity

The HDTR3 trailer places home metadata and the bounded vault in the same
atomic native character snapshot as inventory, gold, existing receipts and
the companion roster. The home record uses a revision check. Purchase also
verifies plot uniqueness under the native player-directory lock.

Each vault slot contains a length-prefixed exact native object subtree.
The store validates bounded lengths, native strings, object policy, total
nodes and depth before committing. Money, quest, temporary, permanent world
and otherwise unsafe objects are rejected. Worn objects cannot be deposited.
Withdrawal allocates and reconstructs every object and parent link before
commit; it must not require a new allocation after a confirmed save.

A successful transaction keeps the player connected. A definite failed write
leaves live and saved belongings unchanged. An uncertain or conflicting write
disconnects behind a home-specific no-save fence so cleanup cannot overwrite
a possibly committed snapshot. Player guidance says to reconnect and inspect
inventory, ownership, storage and invitations before retrying.

Remort preserves the home section byte-for-byte. Its new life receipt changes
in the same existing atomic player transaction; the home is not an independent
counter or database that can drift from the character.

## Release sequence

1. Build and replay the HDTR3 reader compatibility release. Ordinary native
   login, save, quest-style receipt writes and remort must preserve a populated
   home and existing roster, while legacy native-only, HDTR1 and HDTR2 saves
   remain readable.
2. Activate the verified reader first. A rollback from the housing writer must
   still understand HDTR3 records.
3. Rebuild every native object against the enlarged receipt structures.
   Reusing objects compiled against the previous structure size is unsafe.
4. Build the writer candidate with the exact current private-source pins,
   reviewed home templates and guarded public approach update.
5. Run the exact writer executable in the isolated synthetic replay. Validate
   the complete receipt and its exact source, executable, room and help hashes.
6. Activate only through the guarded adapter, with its current-binary check,
   empty-server gate, private backup, update lock and rollback procedure.
7. Verify installed target hashes, running executable, services and login
   boundary. Update player release labels and publication artifacts only after
   the operator's live evidence is recorded.

## Required acceptance evidence

The independent writer replay uses ten fixed synthetic identities, a separate
ELF32 fixture and fresh network, mount and PID namespaces. It runs as an
unprivileged user inside a chroot. Only the exact 66 reviewed room files and
explicitly bounded help files are copied; production characters, objects,
journals and staff data are excluded.

Its independent inspector fingerprints object scalar bytes, subtree identity,
depth and reconstructed parent links. It compares the entire inventory/vault
union after every transfer. Required phases cover concurrent purchase previews,
one exact charge, occupied-plot rejection, one-use and connection-bound codes,
private entry, eight-guest capacity, owner-only storage, nested capacity,
online/offline revocation, native action guards, a real filesystem write
failure, reconnect, SIGKILL/restart and remort with a populated home.

Poison and disease each have separate entry and saved-login scenarios for both
an owner and a guest. The checks require a public saved location and unchanged
ownership and vault contents. Native affliction timers are controlled only in
the stopped synthetic fixture.

The receipt format is `hollowdeep-home-ownership-replay-v2`. Every named phase
must pass exactly once and every source fingerprint must match. Old receipts
or old passed counts cannot certify reconstructed fixture or runner bytes.

Browser workflow approval and publication regenerate the canonical staging
package from its checked draft. Altered room IDs, external home exits, trap
fields, door work, stale draft state and invalid walkthrough lists fail closed.
The same validation protects downloaded current and prior releases. Native
building and private host deployment paths also require their own reviewed
reservation checks for the district and protected public approach.

## Completion status

The exact native replay, guarded activation and live installation verification
have completed for the released build. Homes are available on the official
realm. The [release guide](HOME_OWNERSHIP_RELEASE.md) distinguishes the
synthetic gameplay replay from the checks performed on the installed realm.
Future changes must satisfy the same source, replay and activation gates.
