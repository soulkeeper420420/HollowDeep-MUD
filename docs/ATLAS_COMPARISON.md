# Hollowdeep and The Secret of Atlas

The comparison target is the **classic Secret of Atlas**, as requested by the host. Hollowdeep uses original Mordor 3.00 with its own additions. Atlas remains an inspiration and comparison point; its world text, source, assets and help pages are not copied into Hollowdeep.

The Atlas comparison was revisited against its [official classic overview and help library](https://www.atlasmud.com/#legacy) on 2026-12-09. Hollowdeep's column describes this source revision. Class progression, trainer guidance and scroll learning are deployed on the native realm. The [progression release notes](CLASS_PROGRESSION_RELEASE.md) record the live binary and file checks separately from the exact build's 40 passing isolated replay checks, including reconnect and restart. [Remort and Bard training](REMORT_RELEASE.md) are also deployed. [Homes, private storage and named guests](HOME_OWNERSHIP_RELEASE.md) are deployed.

| Area | Classic Atlas | Hollowdeep |
| --- | --- | --- |
| Character paths | Starting classes and separate remort paths. | Deployed level-60 remort into a different core class, with explicit preview/confirmation and written retention rules. Bard training is available at Kista’s Amphitheater Stage. |
| Progression | Class trainers, XP/gold requirements, and learning spells from scrolls. | Deployed guidance reads the running game's actual XP and fee, lists curated public training halls, and previews carried scrolls. Learning saves the spell and one-scroll consumption together through the live character store. |
| Exploration | World quests. | Four survey Chronicles and the Kista Pennant expedition award cosmetic badges. Regional Bounty Boards add rotating daily and weekly hunts, gold, XP, hunter reputation and regional outfitter rewards. The live Quest Journal brings existing objectives, requirements, optional hints and completion records into one personal view. |
| Social play | Clans. | Follow/group/party communication, staff channels, and player clan/party source and deployment adapters. Additional ownership work is outside this progression release. |
| Property and trade | Documented home and shop deeds, named friend permissions and separate chest storage. | Deployed: one home per character, owner-only storage and eight named visiting guests. Shops, transfers and shared clan vaults remain planned. |
| Access | Browser play and native MUD clients. | Native endpoint `172.233.176.81:4040` and the installed official [browser client](https://www.hollowdeepmud.com/browser-play/). |
| Help | A searchable web help library. | Source-based Codex, searchable registered-command help, a skill catalog, role-aware DM help and player/staff/server guides. |
| Sound | MUD Sound Protocol support. | No added MSP sound implementation. |

Hollowdeep also has its own owner/admin/mod/implementor hierarchy (Mod and Implementor are peers), saved moderation state and audited staff actions. Builder tools include owner-assigned room ranges (50 rooms by default), scoped DM actions and the draft/preview/approve/publish workflow. Building and coding remain behind the admin panel. The 50-room default follows the host's request; Atlas's overview does not establish its builder allocation rules.

## Keep classic and beta comparisons separate

Atlas's separate [beta changelog](https://www.atlasmud.com/changelog.html) describes seasonal resets and permanent 25× XP/gold bonuses. Hollowdeep retains saves and offers bounded, temporary monster-reward events; it does not implement the beta's resets or permanent multiplier. See [remort and class options](PROGRESSION_OPTIONS.md) for the researched comparison and proposed next steps.

## Development priorities

Class progression, trainer guidance, protected scroll learning, remort,
Bard training and homes with private storage are deployed. The next priorities are:

1. Add quests and group content that make progression and ownership useful.
2. Develop shops and further clan property as separate economy releases.
3. Extend class-specific learning and advancement content from measured play.

### Quest Journal and regional contracts

The [Quest Journal](PLAYER_GUIDE.md#quest-journal) reads existing
Chronicle, Kista expedition and bounty records. It provides active objectives,
requirements, optional hints and completed honors without accepting, advancing
or claiming a quest. The browser prepares journal inspection commands and
shows the saved progress in the realm output; personal Adventure journal
notes remain separate. The exact native candidate passed 21 isolated replay
scenarios and was activated with matching installed and running executable
hashes. See the [release verification](QUEST_JOURNAL_RELEASE.md).

The [Bounty Boards release](PLAYER_GUIDE.md#bounty-boards-and-regional-contracts)
provides three regional boards and nine rotating contracts. Accepted work
retains its original goal across refreshes and reconnects. Hunter ranks and
regional standing are earned through successful claims, and local outfitters
provide the published one-time equipment rewards. HollowDeep's contract and
reward rules are original to this project. See the
[official release announcement](https://www.hollowdeepmud.com/hollowdeep-site/news.php#bounty-boards)
for realm publication.

### The first ownership milestone

Atlas's official classic help describes home deeds used at designated plots,
named friend permissions, and a separate chest deed for storage in an owned
room. It also documents shop, clan and vendor deeds. Those documented features
guide the comparison; they do not establish HollowDeep's prices, capacity or
save behavior.

HollowDeep's first ownership release uses a direct Registry purchase: 100,000 gold at
saved level 5, one home per character from 64 plots, 20 total stored items
including container contents, and eight named visiting guests. Storage is
owner-only. There is no recurring rent, transfer or resale in this release.
These are HollowDeep design choices. The price follows the realm's existing
Clan Deed price; it is not an Atlas home price. Atlas clan rent is not evidence
for home rent.

Read the [home guide](HOME_OWNERSHIP_RELEASE.md) for command rules and release
verification. HollowDeep's released build retained ownership, storage and
invitations through reconnect, restart and remort in its isolated native
replay. Those results come from HollowDeep's tests, not Atlas's public help.

For each future release, update this comparison with **implemented**, **deployed** or **planned** status. Similarity is assessed feature by feature; the list is not a claim of Atlas compatibility or parity.

## Detailed research update — November 6, 2026

The [class, skill, spell and quest investigation](ATLAS_RESEARCH_AND_QUEST_DESIGN.md) examines Atlas's public embedded help library and separates its documented rules from original HollowDeep proposals. The [level study](LEVELS_AND_EXPERIENCE.md) analyzes HollowDeep's actual engine, with three proposed XP curves. See [future releases](FUTURE_RELEASES.md) for implementation dependencies.
