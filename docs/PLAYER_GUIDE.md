# Hollowdeep player guide

Hollowdeep runs the original Mordor 3.00 world with additional commands for exploration, character guidance, combat stances and staff moderation.

The native connection below has been confirmed by the host. Class progression, trainer lookup, scroll learning, remort, Bard training and player homes are live. See the [progression release notes](CLASS_PROGRESSION_RELEASE.md), [remort guide](REMORT_RELEASE.md), and [home guide](HOME_OWNERSHIP_RELEASE.md) for the deployment checks. Browser play connects through its separate bridge.

## Your first steps

The staged `firststeps` command (not live yet) is a personal beginner
checklist. It reads your current level, health, mana and wielded slot,
then points you to the existing game commands rather than performing
actions for you.

| Command | Lesson |
| --- | --- |
| `firststeps gear` | Check equipment, wielding, armor and identification. |
| `firststeps combat` | Health, hunting routes, fleeing and collecting loot. |
| `firststeps magic` | Spells, skills, cooldowns and scroll learning. |
| `firststeps progress` | XP, training, quests and saving. |
| `firststeps party` | Room chat, player roster, recruitment and ready checks. |

Type `firststeps` again at any time, including after reconnect or remort.
These are reminders, not requirements or rewards. Low health, a spent
weapon or an empty mana pool deserve attention; matching your hunting
level is not a guarantee that a fight is safe.

## Oceancrest starter kits

New characters on the official realm receive one piece of practice gear. Check `inv` when you sign in. Wield your weapon again after reconnecting. Monks can check `equipment` for their boots and keep their hands free.

| Class | Starting gear | Command | Spell |
|---|---|---|---|
| Assassin | Quayside knife | `wield knife` | — |
| Barbarian | Breakwater hatchet | `wield hatchet` | — |
| Bard | Minstrel foil | `wield foil` | Vigor |
| Cleric | Chapel mace | `wield mace` | Vigor |
| Fighter | Watch sword | `wield sword` | — |
| Mage | Tidewood staff | `wield staff` | Burn |
| Monk | Pilgrim boots | `equipment` | — |
| Necromancer | Gravewood rod | `wield rod` | Burn |
| Paladin | Oathkeeper blade | `wield blade` | Vigor |
| Ranger | Shorewarden spear | `wield spear` | — |
| Thief | Dockside dirk | `wield dirk` | — |
| Warlock | Cinder wand | `wield wand` | Burn |

Use `spells` to check your spellbook and mana. Try `cast vigor` to heal yourself. **Always name an enemy when casting Burn**, for example `cast burn rat`. Omitting the target can damage your character.

New Rangers can attempt `haste` immediately. New Clerics and Paladins can attempt `pray` immediately. Normal success chances and cooldowns apply. Existing characters keep their current equipment, spells and timers.

## Hunting around Oceancrest

The staged `huntguide` command (not live yet) recommends routes using your current level. `huntguide all`, `huntguide here`, `huntguide streets` and individual district names provide more detail. These are documented routes, not live spawn reports.

For your first fight, walk north four times from the Memorial Fountain to Main Street (#1007). Wait for a grain sparrow and try `kill sparrow`. Use `look`, then `loot corpse <number>` and `get gold`. More street encounters are listed below. These creatures wait for you to attack.

| Room | Street | Level | Wanderer | Maximum per arrival | Permanent |
|---|---|---:|---|---:|---|
| #1007 | Main Street | 1 | Grain sparrow | 2 | — |
| #1012 | Main Street | 4 | Market sneak | 1 | Copperthumb |
| #1117 | Marina Way/Overland Drive Intersection | 2 | Wharf skink | 2 | — |
| #1123 | Marina Way | 6 | Bilge scavenger | 1 | Barnacle Bill |
| #1094 | Nagaritha Drive/Hafnia Way Intersection | 5 | Canal skater | 2 | — |
| #1095 | Nagaritha Drive | 3 | Brick lizard | 1 | — |
| #1084 | Golden Dolphin Way | 7 | Gilt pickpocket | 1 | Coinwhistle |
| #1029 | Main Street | 4 | Cart prowler | 1 | — |
| #1055 | Eidenhoft Boulevard | 2 | Hedge stoat | 2 | — |
| #1076 | Rosecrest Street | 8 | Thorn creeper | 2 | — |
| #1040 | Oceanview Drive/Hillcrest Drive Intersection | 3 | Salt gull | 2 | — |
| #1068 | Rosecrest Street/Regalia Drive Intersection | 6 | Stone drake | 1 | — |
| #1148 | Regalia Drive | 2 | Gutter ferret | 2 | — |
| #1135 | Overland Drive | 4 | Roadside cur | 2 | — |
| #1161 | Rosecrest Street | 9 | Briar lurker | 1 | Rosefang |

### Four hunting districts

Start each walk at the Memorial Fountain (#1000).

| Levels | Directions | Entrance | Rooms |
|---|---|---|---|
| 1–5 | North six times | #1009, `go dunes` | #8950–8954 |
| 2–6 | North, northeast, northeast | #1021, `go piers` | #8955–8959 |
| 5–9 | South seven times | #1028, `go marsh` | #8960–8964 |
| 10–15 | West three times | #1042, `go ruins` | #8965–8970 |

Use `go deeper` to advance, `go back` to retrace a step and `out` to return to the district's city intersection. The 12 named guardians across town and districts respawn in 5 minutes 40 seconds to 10 minutes. Street encounters roll at 42–48% per occupied-room check. District rooms roll at 55–65%. Packs can arrive together, but some rolls bring only one monster.

Use `bestiary outskirts` to track the 29 district monsters. Try `bestiary outskirts dunes`, `bestiary outskirts drops` and `bestiary outskirts rewards`. District wanderers have a 20% Trail gear chance and a 5% Rare gear chance. Eligible district guardian kills have a 2% chance of signature gear. The 19 street creatures give XP and gold separately and do not count toward the district book or its equipment rolls.

## Oceancrest hunting loot

From the Memorial Fountain (#1000), use `go hunttrail`. Oceancrest Wharfside Walk (#8920) starts the trail, which ends at #8929. Travel east toward tougher encounters, west toward easier ones or `out` to return. The trail covers levels 1–10.

1. After a kill, use `look` and find the number beside the corpse.
2. Use `loot corpse <number>` with that number. The contents fall to the ground.
3. Use `get gold` and pick up any gear by name. For example, after defeating Rustclaw, try `get shellguard` and `wear shellguard`.
4. Check `equipment` and `inv`. Use `wear` for armor and `wield` for weapons.

Each eligible wandering kill rolls once for equipment. There is a 20% chance of regular gear, a 5% chance of a rare piece and a 75% chance of neither. Each of the five permanent monsters has its own guaranteed signature piece on an eligible kill. These are shared drops, one regular roll per eligible kill, and can be earned again after respawn.

The finishing player must be alive, present and credited with damage. Staff, charmed creatures, merchants and DM followers do not trigger these rewards. Monsters must match their home encounter. The gear is separate from normal XP and gold. It has no base sale value.

### Oceancrest Bestiary

Type `bestiary` to open your field notes. From the Memorial Fountain, use `go hunttrail` to enter room #8920. Defeat a Wharf rat, then try `bestiary rat`. The first eligible kill reveals the entry. Later kills raise its count and can uncover more equipment.

| Command | What it shows |
|---|---|
| `bestiary` | Discovered monsters, room numbers, levels, kill counts and keywords |
| `bestiary rare` | Progress on the three rare wanderers |
| `bestiary drops` | Equipment generated for your eligible kills, even if someone else picked it up |
| `bestiary rustclaw` | One monster's entry and known drops. Substitute any listed keyword. |
| `bestiary rewards` | Title milestones and unlocked scouting notes |

Discover 5 different monsters for **Trail Scout**, 10 for **Reef Tracker**, 15 for **Coastkeeper** and all 18 for **Oceancrest Naturalist**. These titles appear in your Bestiary. Each milestone also unlocks a field note automatically.

Progress starts at launch and follows your character name. Only the eligible finishing player gets a record. The Bestiary tracks base equipment names, so two different magical rolls on the same piece count as one discovery. It does not change loot odds, XP or gold.

### Rare Oceancrest wanderers

Each time one of these three wanderers spawns in its home room, it has a 5% chance to appear as its named variant if that variant is absent. Moving in and out does not itself roll an encounter. Only one of each name can appear in its room at a time.

| Room | Usual encounter | Rare encounter | Move | Signature reward |
|---|---|---|---|---|
| #8922 | Shoreline crawler | Shalehide | Hardens its armor by 3 points | Shalehide greaves (legs) |
| #8925 | Reef serpent | Foamcoil | Recovers one eighth of maximum HP, rounded down | Foamcoil loop (finger) |
| #8928 | Stormfang wolf | Galehowl | Adds 1 damage to its strikes | Galehowl cloak (body) |

The move can trigger once on a combat turn at half health or below. Use the name to target the rare creature, for example `kill shalehide`. An eligible kill adds one enchanted signature piece to the corpse alongside the usual equipment roll. Use `look`, then `loot corpse <number>`, `get greaves` and `id greaves` for Shalehide. These pieces are separate from the four armor sets.

### Oceancrest equipment sets

Wear two different pieces from one row for **+1 AC** or all three for **+2 AC total**. Only the strongest set bonus applies, including staff-assigned sets. An item assigned to a staff set counts toward that set alone. Items in your pack, broken pieces and duplicate copies do not increase the count.

| Set | Pieces | Where to hunt |
|---|---|---|
| Wharfguard | Sailcloth cap, sand crab mitts, Rustclaw shellguard | Wharf rats, sand crabs and Rustclaw |
| Reefwalker | Saltproof boots, reefscale sleeves, Brinebelly charm | Saltwater slimes, reef serpents and Brinebelly |
| Stormwatch | Stormfang hood, coral mantle, squall pendant | Stormfang wolves, level 5–6 wanderers for the mantle and level 9–10 wanderers for the pendant |
| Tidewarden | Drowned mail, moonpool band, Saltwater Warden crown | Drowned marauders, level 1–2 wanderers for the band and the Saltwater Warden |

The staged `compare shellguard` command (not live yet) will show raw differences from your actual body armor without equipping or removing anything. Try `id shellguard` before and after wearing it. The set line lists the keywords and how many pieces you have equipped. The best bonus line shows the strongest set bonus across your outfit. Earlier Oceancrest drops and pieces with magical prefixes both count.

### Equipment rarity

Use `identify shellguard` or `id shellguard` on carried or equipped gear. If you have several, use `id shellguard 2` for the second match. The displayed stats already include the bonus.

| Oceancrest gear | ANSI color | Chance of one bonus on a new drop |
|---|---|---:|
| Trail | Green | 25% |
| Rare | Cyan | 100% |
| Signature | Bright yellow | 100% |

These chances apply after the item drops. The original drop rates stay the same. Inventory and equipment show colored names when ANSI is enabled. Identify spells out the rarity and bonus in either mode.

- **Keen** adds 1 damage and **Fierce** adds 2.
- **Guarded** adds 1 armor point and **Fortified** adds 2. Light armor stays within its original class restrictions.
- **Enduring** adds 40 durability and **Tempered** adds 60.

The game rolls once when the item drops. Equipping, identifying or reconnecting preserves that roll. Earlier Oceancrest pieces show their rarity and keep their original stats.

## Connect from a phone or MUD client

| Setting | Value |
| --- | --- |
| Host | `172.233.176.81` |
| Port | `4040` |
| Protocol | Telnet |
| SSL/TLS | Off |

Enter your game character name and password at the Mordor prompt. A new character follows the original creation questions. Use a password unique to this game because native Telnet is unencrypted. Enter passwords only in the client password prompt.

`127.0.0.1` is for commands executed **inside the Linode's Lish console**. A Telnet app on your phone needs the public address above.

In the browser client, choose **Sign in to play** and enter your usual MUD character name and password. For a new account, choose **Create a character** and follow the terminal prompts. The same character and save work in the browser and in a native MUD client. [Browser client](https://hollowdeepmud.com/browser-play/)

In the browser’s Adventure log, choose **ANSI** to display game colors or **ASCII** for plain terminal text. You can switch during play. The browser remembers your choice and uses it for log downloads. If ANSI looks plain, type `set ansi` after signing in to enable game colors.

## Reveal your Explorer map

In the browser client, open **Explorer map** below the game terminal. The map reveals rooms as you visit them and records the routes you take. Click a discovered room or a recorded route to browse your trail. Stairs appear with the routes for that room. Use **Center on me** to return to your location.

Discoveries save separately for each character in this browser. The map uses visible room reports from the game. If your location is unclear, type `look` in a visible room to update the map.

## Your first session

Enter each command separately and read its response:

```text
look
score
inventory
equipment
hcommands
hclass
```

Read a room's description and exits before moving. `north`, `south`, `east`, `west`, `up` and `down` are movement commands. Original short forms include `n s e w ne nw se sw u d`, `l` for look, `i` for inventory and `sc` for score.

Ask for an action's rules with `help <command>`, for example `help train` or `help flee`. The original `flee` command can drop a wielded weapon, so keep its consequences in mind before combat.

End a session with:

```text
save
quit
```

If the game asks you to wait before quitting, wait for the displayed interval and send `quit` again. A refused quit is not queued automatically.

## Your character record and active effects

Use `info` to open your character record. Its sections show your identity and
role title, attributes, health and mana bars, XP and remaining XP to level,
gold, armor, inventory weight, weapon proficiencies, and all five magical
realms. XP and gold use comma separators. At the level cap, the record says
that the cap has been reached.

Press Return at the prompt to open your spellbook, or Q to finish. This is the
same list as `spells`, including temporary spells granted by your current staff
role. Listing those spells does not permanently teach them.

| Command | What it shows |
| --- | --- |
| `info` | Your character record, followed by the spellbook when you press Return. |
| `effect` or `effects` | Your active spell effects and remaining ward timers. |
| `help effect` | A short guide to the effects display. |
| `cooldowns` / `skills cooldowns` | Staged candidate: view verified native skill and combat reuse timers for your character. Not live yet. |
| `daily` / `skills daily` | Source-stage candidate: view personal native daily quotas and pending local-day refreshes, not readiness. Private integration and activation required. |
| `skillmaster` / `skills trainer` | Source-stage candidate: preview original proposed learnable skills. Add `darkvision` for details; purchases are disabled. |

Mirror Images includes both time remaining and the number of hits remaining
out of five. Reflect Magic includes its remaining spell block. Spent or expired
wards disappear from the list; legacy spells refresh through the game's normal
expiry rules, including permanent staff effects. The list is personal and does
not accept another character as a target.

The character record and effects list support ANSI color and plain text. Use
`set ansi` to change the game's color setting.

## Character progression

**Progression release live:** trainer lookup, scroll inspection, and protected learning are installed on the native realm. The earlier class-progression release passed 40 isolated replay checks, including character reconnect and a full game restart. The current remort release passed 33 further checks described in the [remort guide](REMORT_RELEASE.md). Live verification checked the installed files, running binary, services and login greeting; it did not replay those tests with production characters.

The core native class reference covers assassin, barbarian, bard, cleric, fighter, mage, monk, paladin, ranger and thief. The running game determines your character's available class paths and current requirements. Use `hclass` to review your character and `skills` to see native abilities allowed by its class and level.

Earn experience and gold through the world, check your next advancement, and travel to your class's training location. The browser and native MUD client use the same character and progression rules.

| Command | What it does |
| --- | --- |
| `hprofile status` | Current health/mana, class, level, XP, gold and Chronicle totals. |
| `hclass progress` | Read the actual current XP requirement, gold fee, readiness, and any level-cap restriction. |
| `hclass trainer` | Check listed public class training halls, their actual names and level entry limits, and your training readiness. `hclass trainers` is an alias. |
| `train` | Advance one level at the correct location when the game's requirements are met. |
| `skills` / `skills all` | View eligible native skills or compare the native skill reference and requirements. |

`hclass progress` and `hclass trainer` only provide guidance. They do not advance your character or spend resources. Read the current game response for your XP requirement and fee, including any restriction that prevents training. Travel to a matching training room, then use `train` when ready. Successful training spends the listed gold and retains your accumulated XP.

The trainer directory covers a curated set of public legacy training halls and verifies each listed room's current name and level entry limits. It may have no verified hall for your class. A missing entry means the directory cannot point you to one; you still need a training room that matches your class. It does not allow training in ordinary rooms or bypass entry limits.

`skills` and `skills all` do not introduce skill points or grant abilities. An eligible skill can still depend on equipment, a valid target, cooldowns, and your character's condition. Use `help <skill>` for its rules.

## Your next life

**Remort is live on the official realm.** The [Remort and Bard Training guide](REMORT_RELEASE.md)
records the deployment checks and full rules. Use
`hprogress` to check your life count and `remort status` to check readiness.
At level 60, visit your current class's trainer and preview a different core
class with `remort preview <class>`. Nothing resets until you enter the exact,
one-use confirmation command displayed by that preview.

A confirmed new life starts at level 1 with zero XP and an empty spellbook.
Ordinary carried items, gold, race, weapon and realm proficiencies, quests,
memberships and existing ownership remain. Remove equipped gear, leave combat
and following groups, dismiss companions, stable living mounts and allow
temporary effects to end first. Read `help remort` for the remaining eligibility
rules and optional stat allocation. Reconnect after the save, then inspect
`score`, `inventory`, `spells` and `hprogress` before continuing.

Bards can train at Kista's Amphitheater Stage; use `hclass trainer` to find it.
The first reborn training requires 1,050 XP and costs 525 gold. Check
`hclass progress` for later levels and relearn magic through scrolls.

## Your available spells

Enter `spells` (or `spell`) to see your learned spells alphabetically, one per
line, together with your current and maximum mana. The list uses your character's
actual learned spells, including spells learned from scrolls. A spell's presence
in the website codex does not mean your character knows it.

Use `cast <spell> [target]` to cast and `help <spell-name>` for that spell's rules.
Knowing a spell does not guarantee you can cast it immediately: mana, class,
level, cooldowns and other conditions still apply. If the list is empty, use
`help study` to read about learning from scrolls. Listing spells does not cast
them, spend mana or change your character.

`help spell` explains the new command. `help spells` retains the original catalog
of all game spells, including spells your character has not learned.

### Learn from a scroll

1. Obtain a magical scroll and check `inventory`. If it is equipped, use `remove <scroll>` first.
2. Enter `spells scrolls` to inspect your carried scrolls. This does not teach a spell or consume an item.
3. Choose the intended item and enter `study <scroll> [number]`. `learn <scroll> [number]` is an alias; use the numeric selector when similar scrolls share a name.
4. After successful learning, check `spells`. The learned spell is saved and exactly one carried, unequipped scroll is consumed.

The scroll inspection uses these statuses:

| Status | Meaning |
| --- | --- |
| Known | Your character has already learned the spell. Studying it again retains the scroll. |
| Available | A valid scroll for a spell you have not learned. Studying still checks current conditions. |
| Restricted | Your character cannot study this scroll under the game's current rules. It is retained. |
| Invalid | The scroll cannot provide a valid spell. It is retained. |

Invalid, already-known, and restricted scrolls are not consumed. Equipped scrolls must be removed before studying. Learning spends one scroll only when the spell and inventory change save successfully.

If the game reports that learning could not be saved, follow its retry instructions. If it disconnects you while checking a save, reconnect and inspect both `spells` and `inventory` before trying again.

## Exploration Chronicles

Start with:

```text
hquest accept first-steps
hquest survey
```

Move to another real room and survey again. A room counts once, even if revisited. After surveying three unique rooms:

```text
hquest claim first-steps
hprofile
```

| Chronicle | Unique rooms | Required level | Badge |
| --- | ---: | ---: | --- |
| `first-steps` | 3 | 1 | Wayfarer |
| `mapmaker` | 10 | 1 | Pathfinder |
| `apprentice` | 3 | 3 | Adept |
| `veteran` | 10 | 5 | Veteran |

Earlier surveys count toward later accepted Chronicles. Badges are cosmetic; they do not award XP, gold or class abilities. Chronicle progress is saved on the server and follows the same character between clients.

The update command `hquest next` suggests a claimable badge first, otherwise an unfinished active goal or the next Chronicle to accept. It does not accept or claim automatically.

## Quest Journal

**Live:** the Quest Journal was activated and verified on the native realm
on 13 December 2026. The commands below read your character's existing progress; they do
not accept quests, advance objectives or claim rewards.

Use `journal` or its alias `hjournal` to review active objectives from the
four exploration Chronicles, the Kista Pennant expedition and your current
bounty. Progress comes from the same saved records used by `hquest` and
`bounty`, so it follows your character between the browser and native clients.

| Command | What it shows |
| --- | --- |
| `journal` or `journal active` | Accepted quests, current objectives and saved progress. |
| `journal available` | Other quests and the requirements you still need to meet. |
| `journal info <id>` | Requirements, reward and progress for a named quest or bounty. |
| `journal hint <id>` | Optional guidance for the named objective. |
| `journal completed` | Earned Chronicle and Kista badges, recent bounty claims and lifetime bounty total. |
| `journal bounty` | Regional board offers and the shared weekly hunt. |
| `journal help` | Supported views and quest IDs. |

Chronicle IDs are `first-steps`, `mapmaker`, `apprentice` and `veteran`. Use
`kista-pennant` for the Kista expedition, or a contract ID from `bounty` for
a hunt. For example, `journal info first-steps` reads its requirements;
`journal hint kista-pennant` asks for guidance. Hints appear only when requested.

Continue using the usual `hquest accept`, `hquest survey`, `hquest recover`,
`hquest claim` and `bounty` commands to act on an objective. The journal
does not create another progress record. Chronicle completion dates are not
recorded; the bounty history retains its existing UTC claim dates and shows
the five most recent successful claims.

In the browser, open **Quest journal** from the sidebar or terminal toolbar.
Choose a view or a quest to prepare an inspection command, review it in the
command line and press Enter after signing in. **Saved quest progress appears
in the realm output.** The existing **Adventure journal** remains available
for personal notes saved in that browser.

## Bounty Boards and regional contracts

Bounty boards offer regional hunts with a stated target, minimum level and reward. Visit a board to accept a contract, defeat its targets, then return to collect your reward. Rewards use HollowDeep's existing **gold** currency, alongside XP and cosmetic hunter reputation.

| Board | Location | Daily contract area |
| --- | --- | --- |
| Brownhaven | Town Square | Avatar mansion ruins or Brownhaven sewers |
| Oceancrest | Oceancrest Memorial Fountain | Goblin Underground |
| Kista | Kista Stables and Exercise Yard | Moat around the Kista Towers |

Each board posts **one of its two daily contracts**, rotating at **00:00 UTC**. All three boards also advertise the same **weekly elite hunt**, rotating every **Monday at 00:00 UTC**. You can read the offers anywhere with `bounty`; accepting a daily contract requires its issuing board. A weekly contract can be accepted and claimed at any of the three boards.

### Read, accept and complete a contract

| Command | What it does |
| --- | --- |
| `bounty`, `bounty board` or `bounty list` | Show today's regional offers, the weekly hunt and board locations. `bounties` is an alias. |
| `bounty info <id>` | Read a contract's target, area, minimum level and exact reward. |
| `bounty accept <id>` | Accept a currently posted contract at the appropriate board. |
| `bounty active` | Check your own saved target and progress from anywhere. |
| `bounty claim` | Claim a completed contract at its issuing board, or any board for a weekly hunt. |
| `bounty abandon` | Discard your active contract and its progress. Earned rewards and history remain. |
| `bounty history` | Show your five most recent successful claims and lifetime completion total. |
| `bounty rank` | Show your hunter reputation, current rank and next rank threshold. |
| `help bounty` | Read the command reference and contribution rules. |

Use the text ID shown on the board. For example, when `mansion-rats` is posted at Brownhaven's Town Square:

```text
bounty info mansion-rats
bounty accept mansion-rats
```

Defeat six giant rats in the Avatar mansion ruins, use `bounty active` to check progress, and return to the Town Square for `bounty claim` when the contract shows **READY TO CLAIM**. A giant rat in another part of the world does not count toward that contract.

You can hold **one active contract total**, including daily and weekly work. An accepted contract **does not expire** when a board refreshes: it keeps its original target, reward and daily or weekly period until you claim or abandon it. Reconnects and remort retain that work. Each posted contract can pay once per character for its original period. Repeating `bounty claim`, reconnecting or abandoning work does not reset a previous successful claim.

### Current contract catalog

Only the current rotation is available to accept. The table lists all six daily options and all three weekly options.

| Contract ID | Board or schedule | Target and required region | Minimum level | Reward |
| --- | --- | --- | ---: | --- |
| `mansion-rats` | Brownhaven daily | 6 giant rats in the Avatar mansion ruins | 2 | 30 gold, 25 XP, 1 reputation |
| `sewer-sweep` | Brownhaven daily | 6 sewer rats in the Brownhaven sewers | 3 | 50 gold, 60 XP, 1 reputation |
| `goblin-patrol` | Oceancrest daily | 6 goblins in the Goblin Underground | 3 | 50 gold, 60 XP, 1 reputation |
| `goblin-guards` | Oceancrest daily | 4 goblin guards in the Goblin Underground | 5 | 75 gold, 100 XP, 2 reputation |
| `moat-alligators` | Kista daily | 4 alligators in the Kista moat | 5 | 100 gold, 150 XP, 2 reputation |
| `moat-crocodiles` | Kista daily | 4 crocodiles in the Kista moat | 6 | 150 gold, 200 XP, 3 reputation |
| `crypt-keeper` | Weekly, any board | The crypt keeper in The Crypt | 9 | 150 gold, 200 XP, 5 reputation |
| `pirate-captain` | Weekly, any board | Pirate captain on The Widow Maker Aft Deck | 10 | 200 gold, 250 XP, 6 reputation |
| `paranoid-wizard` | Weekly, any board | Paranoid wizard in Wizard's Lair | 8 | 150 gold, 150 XP, 5 reputation |

The minimum level controls acceptance; it is not a promise that a fight will be easy. Inspect your equipment and abilities before travelling to a target. Weekly hunts require the established permanent boss at the named location.

### Contribution and rewards

You must personally deal enough damage to earn kill XP, remain alive and be in the same room as the defeated target. Each eligible party member advances their **own accepted contract**; following someone without contributing does not earn progress. Natural targets in the contract's region qualify, including validated permanent monsters restored from saved world rooms. Pets, charmed or possessed creatures and ordinary staff summons do not count. Contracts are for adventuring characters without staff privileges.

The listed contract gold and XP are fixed. Monster XP/gold events and party bonuses apply under their existing combat rules and do not multiply the additional contract reward. A successful claim saves the reward and completion record together. If a save cannot be confirmed, follow the game's reconnect instruction and check `bounty active`, `bounty history` and your character record before trying again. A reward that would exceed a supported character limit leaves the completed contract unclaimed.

### Hunter reputation

Reputation is personal, persists through remort and grants cosmetic hunter ranks. It does not grant combat bonuses, equipment or staff authority. These ranks are separate from your character class and staff title.

| Hunter rank | Total reputation required |
| --- | ---: |
| Novice | 0 |
| Tracker | 10 |
| Hunter | 30 |
| Veteran | 75 |
| Warden | 150 |

The game announces a new hunter rank when a successful claim reaches its threshold. `bounty rank` shows how much reputation remains until the next rank.

The catalog and rules above match the [command implementation](../engine/extensions/hollowdeep_bounty.c) and [native save adapter](../engine/extensions/hd_bounty_store.inc).

## Combat stances — update commands

Use `hstance` to inspect your current stance, then choose one deliberately:

| Command | Physical combat tradeoff |
| --- | --- |
| `hstance balanced` | Original hit thresholds. |
| `hstance aggressive` | Easier to land a hit; easier for opponents to hit you. |
| `hstance guarded` | Harder for opponents to hit you; harder to land your own hit. |

The threshold adjustment is 1 point at levels 1–4, 2 at levels 5–9, and 3 at level 10 or above. Attacker and defender effects combine. Stances affect ordinary physical hit rolls, including attacks by monsters, without changing spell success or damage rolls.

A change requires 20 seconds since your previous change and 20 seconds beyond your last attack/spell cooldown. Choose before engaging instead of trying to switch between every attack and retaliation. The stance persists across logins. It applies to the ten playable classes, not administrative characters.

## Play together

| Command | Purpose |
| --- | --- |
| `who` | See visible players, level (`Lv`), completed remort count (`R`), title and race. A question mark means the remort count cannot be verified. |
| `say <message>` | Talk to everyone in your current room, including players outside your party. You always see your own message, even when communication echo is disabled. |
| `report` or `repo` | Show your HP, MP, AC and XP to level to yourself and every player in the current room. Roommates see your name; players elsewhere see nothing. |
| `tell <name> <message>` | Send a direct message. |
| `follow <name>` | Follow a character in your room. |
| `group` or `party` | Show whether you are grouped, your leader, all visible party members and who is in your room. `hparty` adds reward rules. |
| `gtalk <message>` | Talk with your leader and group. |
| `lose` | Stop following your leader. |
| `lose <name>` | Remove one of your followers. |

The normal HP/MP prompt shows `[Party]` while you are grouped. `hprofile status` also shows your party role and leader. On a monster kill, the party’s damage-earned XP is split evenly between living eligible members in the same room, including non-damaging members. Two or more eligible members receive double their share, up to the existing combined 20× cap. Party members see their own and each other’s actual XP awards. Clan and bounty contribution requirements remain separate.

The update adds `hcommands mobile` and `hcommands social` for these instructions inside the terminal. Role and mute rules are described in the [staff guide](STAFF_GUIDE.md).

## When something does not work

- **Unknown command:** start with `help`, `hcommands`, `hclass`, `hquest` and `hprofile`. Check the command's spelling and your character's requirements.
- **Connection refused or timed out:** verify the public IP, port 4040 and Telnet mode. Tell the host the exact error and client name.
- **Browser says the host is disconnected:** native play and browser bridging are separate. The host must install and verify the bridge.
- **Training denied:** check `hclass progress`, then read `help train`. Have staff investigate approval problems.
- **Muted:** movement, combat, help, saving and logout remain available. Ask staff to review the restriction; reconnecting does not reset a timed mute.

Use the [Realm Codex](https://hollowdeepmud.com/browser-play/codex) for searchable command and class guidance.

## Timed rewards

After the builder/event update, `hbonus` shows the current monster XP/gold multiplier and time remaining. Events are temporary, survive restarts and end automatically. They affect newly earned monster-kill XP and newly dropped monster gold; shops, trades, existing coins and quest/PvP rewards are unchanged. Normal training and saving still apply. The event-tier update supports whole-number multipliers up to 20× and durations up to 24 hours, depending on the initiating staff role. 1× means normal rewards.


## Party bonuses and player clans

Use `follow <player>` to join a party and `hparty` to see your party leader. When at least two living eligible party members are in the monster’s room, split the damage-earned party pool evenly, then award each member **double their share**. The combined XP reward stays within the existing 20× limit. For a 100-XP kill shared by two party members, each receives 100 XP before other bonuses.

A saved level 5 character with no clan can buy a **Clan Deed for 100,000 gold** with `hclan deed buy`. The deed is bound to that character. Redeem it once with `hclan found <tag>`. Existing clans keep their status. Joining a clan by invitation still has no fee.

Use `hclan rankings` for the current UTC month. Two clanmates who personally contribute enough damage to earn base XP together in the same party can score one point per monster, up to 20 per clan per UTC day. For those qualifying kills, first place adds 15% of base XP, second increases newly dropped monster gold by 10% of its base value, and third restores 3 HP to eligible clanmates. The rank before the kill determines the bonus.

### Hunt together

The staged `hparty huntplan` command (not live yet) shows the level range of
your same-room party, the Oceancrest districts whose recommended bands cover
every member's level, and reference encounters near your lowest member's
level. Both the leader and party members can ask. For levels 9 and 10 the
Hunting Trail is the common band; levels 10 and 11 share the Ruins. If no
band fits the whole group, decide together whether to support the lower
level. These are suggestions, not access rules, XP or safety guarantees.

Gather your eligible living party of two to eight, then use
`hparty huntplan`, `huntguide <district>` and `hparty readycheck`. A Finder
listing or Event Board RSVP is not a party. Solo players can use
`huntguide`. No party roster, readiness or reward changes when you view a plan.

See `help hclan` and `help hparty` for details, or the [clan roadmap](CLANS_AND_FEATURES.md) for later features.

## Homes and private storage

**Homes are live on the official realm.** The [Homes, Private Storage and Named
Guests guide](HOME_OWNERSHIP_RELEASE.md) explains purchases, storage, guest
permissions and the release verification.

You can own one home per character for **100,000 gold** at saved
**level 5**, with 64 plots in Kista. Each home holds **20 total items**, counting
containers and their contents, and may invite **eight named guests**.
Storage is private to the owner. There is no rent, transfer or resale in this
release. Ownership, storage and invitations remain after remort, so an
existing owner can return at level 1.

At the Tower Lane/Ivory Way Intersection, `go residences` leads to the Kista
Housing Registry. Use `hhome status`, `hhome list` and `help hhome` to inspect
the rules. `hhome buy` previews the plot and price without spending gold;
only the exact one-use confirmation displayed by the game completes a purchase.

From the Registry, `hhome enter` enters your own home; an invited visitor uses
`hhome enter <owner-name>`. `hhome leave` or `out` returns to the Registry.
Use `hhome storage` to inspect your items and `hhome guests` to review
invitations. Deposits and withdrawals require you to be inside your own home.
Read the full guide before storing items or changing guest permissions.

## Find commands and existing skills (new update)

- `help` shows the first command-index page and usage.
- `help commands 2` or `help all 2` moves through the alphabetical index. The game displays its registered commands and aliases; native staff-class entries are filtered for your character.
- `help search spell` finds matching command names. Search is a substring match, not typo correction.
- `help social` lists social actions; `help wave` explains their usage.
- `help search` alone explains the original room-search command.
- `skills` lists native skills allowed by your class and level. `skills all` shows the full 18-skill catalog and requirements.
- `dmcommands` (or `dmhelp`) shows your assigned staff/building tools. Ordinary players see that they have no staff powers.

The command index is a reference; seeing a command name does not grant its class, equipment, cooldown or staff requirements. The skill list does not promise immediate readiness and never spends resources. Use `spells` for learned magic.

Staff labels are `[OWNER]`, `[ADMIN]`, `[MOD]` and `[IMPLEMENTOR]` in `who`, `whois` and staff announcements. Existing invisibility rules still apply. Implementor and Moderator have equal starting authority, even though their labels differ. Builder allocation is separate. The HollowDeep Staff clan accepts staff roles automatically and excludes ordinary players and builder-only characters.

Plans for higher levels, new spells/classes and gear-based quests are in the [future release guide](FUTURE_RELEASES.md). They are not unlocked by installing the command/help update.
