# Permanent monster bonus loot and temporary artifact foundation

**Source-stage proposal only.** This package does not change any native monster or object records, register game commands, alter current drop rates, or activate a loot table. The official private corpse and player-save integration must be reviewed and tested independently.

## Classic Atlas reference and existing HollowDeep behavior

The player's screenshot shows a fixed Gate Guard being defeated, a 550-XP award, a visible valour announcement, and ordinary loot (a long bow and 11 gold coins). It does **not** establish the special-drop odds. Mike reports direct experience with occasional perm-only candy canes (room heal), fireworks and powerful artifacts with NOSAVE/NODROP. The [classic Atlas public Help Library](https://www.atlasmud.com/#legacy), topics `artifact`, `nodrop`, `room-heal` and `set`, supports the observed design: artifacts are unique across the realm and lost on logout; room-heal restores player HP instead of healing monsters; valour notices have an opt-out. The particular consumables and their probabilities were not verifiable from the public help. The rates and names below are original proposed HollowDeep design choices, not measured Atlas odds.

HollowDeep currently has ordinary random wanderers and fixed native `MPERMT` creatures at reviewed permanent spawn slots. Oceancrest's trail has ordinary trail/rare rolls and certain permanent signature pieces; the outskirts guardians have a separate 2% signature roll. Existing treasure hunts, rare wanderers, Bestiary credit and Artifact Night have their own rules. Artifact Night is a persistent historical one-copy boss event; do **not** convert existing earned items or change that system's retention. This proposal adds a distinct, continuously available **temporary artifact** pool, not a change to the old event.

## Proposed distinction

- Wandering mobs: ordinary XP, gold, standard equipment, gathering/treasure opportunities already defined by each region. Do not add the new permanent bonus roll.
- Verified permanent inhabitants: existing fixed-identity, home-room respawn, gold/XP and ordinary loot; one additional exclusive special roll for an eligible actual death generation. Candidate valour notice once per actual death, respecting player preference, staff/private-room visibility and established broadcast rules. No new announcement yet.
- A real perm must match its current reviewed template and permanent slot, native instance identity and room, and survive existing staff/summon/charm/merchant exclusions. A settable MPERMT flag alone is insufficient. A legitimate living same-room character credited with damage qualifies under the existing native reward path; group membership does not multiply the extra roll. Eligibility and once-only death claim must be established by the private adapter before passing a snapshot into the portable policy.
- Preserve existing money/XP multipliers and ordinary gear/loot; do not multiply special chances by bonuses, per-player rolls, corpse looting, sacrifice, resurrection, room reload, or event multipliers.

## Trial roll table (basis points, not live or confirmed Atlas rates)

| Extra reward | Chance per eligible permanent kill | Proposed behavior |
|---|---:|---|
| Candy cane | 5.00% | Single-use native room healing effect on eligible living players, no monster healing, no mana/XP or bonus grants. Inherit actual healing/casting restrictions; test consumable vs existing tower/fountain service. |
| Festival firework | 3.00% | Single-use harmless in-game ANSI/color room celebration; no damage, gold, XP or unsolicited global spam. |
| Temporary artifact | 0.25% | Select one of three independently registered artifact types; if that type is occupied, award no extra item instead of drawing another result. |
| No extra item | 91.75% | Ordinary loot is unaffected; occupied artifact selections also award nothing. |

Exact 1–10,000 intervals are artifact 1–25, firework 26–325, candy 326–825, otherwise no bonus. The artifact type comes from a separately bounded selection; use a uniform server RNG from the eligible catalog after the bonus roll. This keeps unique gear below 1%; do not infer rates from a screenshot or steadily increase them without measured play. At 0.25% per eligible perm death, one artifact-selection attempt occurs on average per 400 eligible kills if all three slots are available; actual issuance is lower when a selected slot is occupied. Never guarantee an artifact or use this average as a timer.

## Temporary artifact lifetime

Proposed original identities to balance in a disposable world: **Aetherwake Blade** (powerful melee), **Wyrmglass Bulwark** (defensive gear), and **Stormglass Oracle** (magic gear). Exact templates, stats, wear slots and restrictions are not set here. Make the items unusually strong for their brief lifetime and test normal native numeric bounds, equipment effects, class restrictions, PvP limits and party synergy before enabling. Do not let an artifact create permanent gold, gear, stat gains or unrestricted rewards.

One fixed, realm-wide lease registry, one slot per artifact identity. Per eligible rolled death, reserve the free identity with its exact boot epoch, monotonically advanced serial and type; only then create the item in the actual corpse. Corpse release moves the same item to the ground under the existing 60-second idle/300-second ground rules. First authorized successful pickup binds it to the holder's exact verified session. No other pickup, repeated death, or room reload can create a second copy. After pickup the item can be equipped, used and unequipped only into that character's inventory.

The native item inspection should show **TEMPORARY ARTIFACT • NOSAVE • NODROP**, with stronger non-transfer gates: no give, steal, sell, trade, mail, storage, container, clan vault, sacrifice, salvage, repair or enchant. Item flags must be system-controlled and cannot be toggled by ordinary players. There is no new native bit assignment or save layout in this package; determine the current private item metadata and serialization contract before choosing a flag/identity representation. Do not repurpose any existing carry, quest, object, or player flag. Never use a mutable display name as the trusted unique identity.

On logout, disconnect, or proposed in-game holder death the item expires rather than going into a persistent player corpse. No character save, autosave, container save, house/vault transfer, cross-character transfer, restart, restore or remort can serialize or recover it. **Filtering all actual durable object writers is mandatory**, not just normal logout cleanup. Validate that worn artifact removal recalculates effective stats and leaves normal equipment/contents in place. On a process restart, open fresh slots only after proving all session artifacts were excluded from every restored state. Historical persistent Artifact Night gear is not affected.

The portable lease state tracks CORPSE → GROUND → HELD → IDLE with exact epoch/serial and kind, and blocks uncertainty instead of freeing a slot while an item might still exist. A confirmed native removal releases the slot; a rejected removal keeps it reserved, an uncertain removal blocks it. Ordinary native corpse/ground/holder retention events must call retirement only after their exact physical result is established. The realm registry must be unique, not per player or per room. A newly initialized registry is legal only at verified startup with no saved copies; it must not be reinitialized in mid-session. Never accept the owner, session, kill identity, RNG outcome or registry from client input.

## Acceptance before release

- Confirm actual native perm spawn vs wandering template, and exact once-only death generation. Real perm kill triggers one valour notice and one special roll; wandering, charmed, staff, fake persistent flag or duplicate callback never gets the roll.
- All 10,000 roll values and per-kind occupied/free states; existing loot/XPs/gold/timers unchanged. Test actual candy and firework behavior, inventory/loot capacity, use in each authorized room, no extra grant or repeated use.
- Artifact unique across two players/two rooms, including while on corpse/floor; genuine pickup only; all trade/drop/save paths and nested objects denied. One of two simultaneous claims can succeed; stale generation cannot release a new instance.
- Test normal manual save, autosave, disconnect, clean logout, death, remort, server crash/restart, move, equipment recalculation, and older save/rollback compatibility. No temporary marker in any persistent player/world/house record. Confirm existing permanent gear and historical Artifact Night receipts remain unchanged.
- Private exact ELF32 engine replay, verified backups, no player data in public fixtures, authorized empty-realm activation and verified website/Discord publication.

Run `sh deploy/perm-rewards/test.sh` for the portable model. It adds no actual native drop/event/effects handler. All effects and lifetime behavior still require the private adapter and exact native tests.
