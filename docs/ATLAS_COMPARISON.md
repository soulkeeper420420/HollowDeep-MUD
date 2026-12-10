# Hollowdeep and The Secret of Atlas

The comparison target is the **classic Secret of Atlas**, as requested by the host. Hollowdeep uses original Mordor 3.00 with its own additions. Atlas remains an inspiration and comparison point; its world text, source, assets and help pages are not copied into Hollowdeep.

The Atlas comparison was revisited against its [official classic overview and help library](https://www.atlasmud.com/#legacy) on 2026-12-09. Hollowdeep's column describes this source revision. Class progression, trainer guidance and scroll learning are deployed on the native realm. The [release notes](CLASS_PROGRESSION_RELEASE.md) record the live binary and file checks separately from the exact build's 40 passing isolated replay checks, including reconnect and restart.

| Area | Classic Atlas | Hollowdeep |
| --- | --- | --- |
| Character paths | Starting classes and separate remort paths. | Ten core native class IDs, with additional live archetype systems. The live training API already accounts for verified remorts; its existing rules are preserved. |
| Progression | Class trainers, XP/gold requirements, and learning spells from scrolls. | Deployed guidance reads the running game's actual XP and fee, lists curated public training halls, and previews carried scrolls. Learning saves the spell and one-scroll consumption together through the live character store. |
| Exploration | World quests. | Four survey Chronicles plus the published Kista Pennant expedition. These rewards are cosmetic badges. |
| Social play | Clans. | Follow/group/party communication, staff channels, and player clan/party source and deployment adapters. Additional ownership work is outside this progression release. |
| Property and trade | Player shops and homes. | Original game commerce; player-owned shops and homes remain roadmap items. |
| Access | Browser play and native MUD clients. | Native endpoint `172.233.176.81:4040` and the installed official [browser client](https://www.hollowdeepmud.com/browser-play/). |
| Help | A searchable web help library. | Source-based Codex, searchable registered-command help, a skill catalog, role-aware DM help and player/staff/server guides. |
| Sound | MUD Sound Protocol support. | No added MSP sound implementation. |

Hollowdeep also has its own owner/admin/mod/implementor hierarchy (Mod and Implementor are peers), saved moderation state and audited staff actions. Builder tools include owner-assigned room ranges (50 rooms by default), scoped DM actions and the draft/preview/approve/publish workflow. Building and coding remain behind the admin panel. The 50-room default follows the host's request; Atlas's overview does not establish its builder allocation rules.

## Keep classic and beta comparisons separate

Atlas's separate [beta changelog](https://www.atlasmud.com/changelog.html) describes seasonal resets and permanent 25× XP/gold bonuses. Hollowdeep retains saves and offers bounded, temporary monster-reward events; it does not implement the beta's resets or permanent multiplier. See [remort and class options](PROGRESSION_OPTIONS.md) for the researched comparison and proposed next steps.

## Development priorities

Class progression, trainer guidance and protected scroll learning are deployed,
with the existing native save format preserved. The next priorities are:

1. Fill trainer coverage gaps and develop class-specific learning and advancement content. The inspected realm has no verified Bard training hall in the curated directory.
2. Expand the existing remort system after documenting its current requirements and retention rules.
3. Add player homes, storage, shops and further clan ownership through separately tested deed and economy rules.
4. Continue original quests and group content that make those progression and ownership systems useful.

For each future release, update this comparison with **implemented**, **deployed** or **planned** status. Similarity is assessed feature by feature; the list is not a claim of Atlas compatibility or parity.

## Detailed research update — November 6, 2026

The [class, skill, spell and quest investigation](ATLAS_RESEARCH_AND_QUEST_DESIGN.md) examines Atlas's public embedded help library and separates its documented rules from original HollowDeep proposals. The [level study](LEVELS_AND_EXPERIENCE.md) analyzes HollowDeep's actual engine, with three proposed XP curves. See [future releases](FUTURE_RELEASES.md) for implementation dependencies.
