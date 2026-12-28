# HollowDeep Pantheon

The sixteen original deity names are assigned to the existing stable numeric slots. Existing worshippers retain the same IDs. Slot 0 clears worship; deity names and domains add lore only, not mechanical bonuses. Valid assigned deities allow the existing native sacrifice action, which releases the corpse contents once without additional favor or experience.

| ID | Deity | Domain |
| --- | --- | --- |
| 1 | Aurelith | Dawn and mercy |
| 2 | Vaelthorn | Courage and valor |
| 3 | Nymbraya | Tides and waterways |
| 4 | Kharvoss | Forge and craftsmanship |
| 5 | Ellunara | Moon and dreams |
| 6 | Sylvarren | Wilds and beasts |
| 7 | Duskmar | Rest and remembrance |
| 8 | Arquanthe | Lore and discovery |
| 9 | Thalvyr | Storms and thunder |
| 10 | Mornessa | Hearth and kinship |
| 11 | Qorveth | Shadows and secrets |
| 12 | Rhyssale | Fortune and crossroads |
| 13 | Otheryn | Truth and justice |
| 14 | Brynmal | Stone and the deep earth |
| 15 | Virellis | Renewal and healing |
| 16 | Zephirath | Travel and winds |

## Commands

- `*deity list` — display all 16 names and domains (authorized DM/Admin).
- `*deity <player>` — inspect verified existing allegiance.
- `*deity <player> <1-16>` — assign a deity; `0` clears allegiance.
- `sacrifice corpse [id]` — requires a valid assigned deity and an eligible local monster corpse. No extra reward is generated.
- `loot corpses` — read-only detailed list of corpse IDs. Multiple corpses are grouped by name in the ordinary room view; listing IDs does not consume them or restart their timers. Proposed source-stage change: the ordinary grouped room display omits the repeated ID lookup instruction; the registered help pages explain it. The proposed name-prefix shorthand for sacrifice requires native integration and is not yet a live command.
- `loot corpse [id]` — release existing loot; untouched monster corpses release their contents after 60 seconds. Eligible unclaimed ground loot expires after 300 seconds from release. Picked up items, player property, quest items, permanent/scenery and protected objects are excluded.

Native player data and the private server-specific adapter are not included in the public package. Public policy tests do not establish a production installation. Consult the release receipt before reporting the features as live.
