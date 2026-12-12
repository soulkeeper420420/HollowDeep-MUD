# Elemental Mastery

Four offensive spells extend HollowDeep's elemental progression. Each costs 32 MP and deals 4d6 + 36 base damage before intelligence, elemental proficiency, room alignment, and resistance. The existing 25 MP spells average 42 base damage and the new tier averages 50.

| Spell | Element | Scroll source |
| --- | --- | --- |
| `ashen-surge` | Fire | Red dragon, Red Dragon's Habitat |
| `rimefall` | Water | Brumfundl the Frost Giant, The Great Frost Giant Throne Room |
| `basalt-crash` | Earth | The Adamantine Dragon, Adamantine Dragon's Cave |
| `tempest-lance` | Wind | Annetol the Blue Dragon, Annetol's Cave |

Each matching boss has a 5% chance to drop its scroll when defeated in its home room by a player who contributed damage. Scrolls can be picked up and traded like ordinary loot. Use `spells scrolls` to inspect them and `study <spell>` to learn one. Example: `cast ashen-surge <target>`.

The native update preserves all original spell IDs and adds IDs 56–59 in order. The adapter checks the live Artifact Night manifest and boss placement before building and activating. The isolated native replay checks drop eligibility and all 100 roll values for each boss, matches scrolls to their spells, checks the 32 MP debit, and verifies that spells remain learned and scrolls consumed after a restart.
