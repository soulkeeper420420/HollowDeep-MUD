# Regional elite encounters

This release adds three named, permanent encounters to existing regional rooms.
They are optional fights: the new templates are not aggressive. Native kill XP,
gold, physical combat, spell damage, wards, corpse loot, inventory persistence,
and permanent-monster respawn remain in charge of their existing behavior.

The implementation consists of a separate native module and a world-data
planner. Native hook integration, the live collision scan, a 32-bit replay, and
the normal approved release process are required before these encounters exist
on a running server. The planner has no installation mode.

After installation, `elites` (alias `elite`) lists the three regions, lairs,
mechanic hints, and possible gear. `help elites` uses native help page 251.
The command presents fixed field notes without claiming a current sighting or
countdown. It reads no player ledger or live monster population and is allowed
inside homes. Registration refuses occupied aliases or command/help number 251.

## Encounters

| Encounter | Existing room | Template | Level / HP / base XP | Mechanic |
| --- | --- | --- | --- | --- |
| Guttermaw Broodmother | Cramped Sewer Alcove, 256 | 800 | 5 / 90 / 110 | At or below half health, ordinary melee gains one quarter of its damage, rounded down, with a minimum bonus of 1 and a maximum of 3. The room hears the frenzy begin. |
| Ironbanner Captain | Goblin Meeting Room, 3042 | 801 | 8 / 160 / 250 | Above half health, his shield absorbs one quarter of ordinary physical damage, rounded down, up to 5. Hits smaller than 4 are unchanged. Magic bypasses this defense. Each block is reported, and the room hears when his guard opens. |
| Old Moatback | Moat Around the Kista Towers, 2058 | 802 | 10 / 210 / 400 | After two ordinary combat turns, a third turn announces a lunge instead of attacking. At least 3 seconds later, his next turn can add half the ordinary melee damage, with a minimum bonus of 1 and a maximum of 5. A missed lunge is spent. |

Template IDs 800–802 are reserved by this candidate only after the planner
confirms they are unused in the current world. They were unused in the pinned
original Mordor archive. The planner rejects existing names, allocated records,
and any random or permanent room reference to these IDs. Existing weekly
bosses—crypt keeper, pirate captain, and paranoid wizard—retain their own
templates and behavior.

Each room receives one previously empty permanent-monster slot with a native
3,600-second respawn interval and an initial zero timer timestamp. Native
room entry and respawn processing determine when an eligible monster appears;
this does not create an independent wall-clock scheduler. All existing room
bytes outside that 12-byte slot are preserved, including exits, descriptions,
random populations, stored entities, other permanent slots, and timers.

## Regional drops

An eligible natural death has one 10% chance to create its regional item. A
successful decision and a valid no-drop decision are both consumed. A second
callback or another party member cannot reroll that death.

| Encounter | Item | Native equipment properties |
| --- | --- | --- |
| Guttermaw Broodmother | Gutterfang Knife | Thrust weapon; wield slot; 1d4+1; weight 2; value 75 |
| Ironbanner Captain | Ironbanner Buckler | Shield slot; armor contribution 2; weight 3; value 90 |
| Old Moatback | Moatscale Boots | Feet slot; armor contribution 1; weight 2; value 100 |

All three items start with 100 durability. They use normal native equipment
types, no magical adjustment or spell, no quest flag, and no container contents.
Their third key is a stable text identity (`hd-elite-fang-v1`,
`hd-elite-guard-v1`, or `hd-elite-scale-v1`). Native object saves contain the
whole object; no new `objmon/oNN` allocation or merchant identifier is required.
`hd_elite_item_kind` recognizes unchanged definitions while allowing spent
durability and the native worn-equipment flag. Ordinary objects and objects with altered equipment stats do not
match.

Eligibility requires a living, connected mortal player in the same room with
positive recorded damage that qualifies for positive native base XP. The death
adapter invokes the hook after a positive native XP award, including the
existing banked-XP branch. Staff, an invalid staff record, a character awaiting a required reload, a
possession session, charmed/following monsters, unkillable monsters, and ordinary
template loads cannot produce the regional item.

The item enters the dying monster's inventory before the normal carrying-list
text and corpse handling. It follows the existing native corpse or room-loot
rules. There is no per-player claim, first-victory bonus, Guild currency, atomic
reward ledger, or recovery promise beyond normal native item persistence.
Native kill XP remains repeatable.

## Native integration contract

Include `hollowdeep_elite.h` after `mstruct.h`, add the module to the native
build, and insert calls only at the verified boundaries below. The module does
not change serialized structures or consume creature `lasttime` slots.

| Native boundary | Hook | Required ordering |
| --- | --- | --- |
| `room.c:add_permcrt_rom` | `hd_elite_spawn(monster, template_id)` | After `MPERMT` is set and the monster is added to its actual room. Never call from generic `load_crt`, a builder command, a staff summon, or a pet path. |
| Successful `files1.c:read_rom` tail | `hd_elite_restore_room(room)` | After the complete room and population have decoded successfully. A failed read must not certify provenance. |
| `files1.c:free_crt` | `hd_elite_forget(monster)` | Before any creature storage is released, including temporary template copies. |
| Start of `room.c:del_ply_rom` | `hd_elite_depart(player)` | Before clearing the player's room pointer. Covers travel, flee, logout, and death, even a leave-and-return between combat ticks. |
| `combat.c:update_combat` | `hd_elite_before_attack(monster, target, now)` | After a valid target and control checks, before the spell/hit roll. A helper result of 1 consumes this living monster's turn; return **0** from `update_combat`, not the helper's 1. Preserve the normal outer attack timer. |
| Ordinary melee damage in `combat.c` | `hd_elite_outgoing(monster, target, damage, now)` | Use the **same `now` value** as the prepared turn. Apply before existing ward/artifact mitigation and before displayed damage or HP subtraction. Do not apply to spell/breath damage. |
| Player physical damage in `command5.c:attack_crt` | `hd_elite_physical(monster, player, damage)` | Before the displayed hit, the `MIN(hpcur, damage)` contribution clamp, HP subtraction, and `add_enm_dmg`. Do not apply to spells. |
| Native `die()` after its existing death gates | `hd_elite_prepare_death(monster)` | Normalizes positive HP for an already-validated named elite only. Existing monsters retain their original HP timing and death callbacks. |
| Native monster death, after a positive native XP award | `hd_elite_drop_ready` then `hd_elite_drop` | Check readiness before random-number generation. Add successful loot before carrying-list text, native corpse capture, inventory transfer, and provenance destruction. |

The read-only readiness guard keeps ordinary deaths and rejected contributors
from consuming additional random numbers. For an eligible contributor, a death
adapter can create a stack `object candidate`, call
`hd_elite_drop(monster, contributor, mrand(1, 100), &candidate)`, and on success
allocate a native object, copy the candidate, and pass it to `add_obj_crt`.
Use the established fatal-allocation handling if allocation fails. A later
readiness call returns false after either a success or a valid no-drop result.

The `elites`/`elite` guide is available independently of bounty acceptance and
Guild rank. It adds no HDB1 contract ID and does not change the nine-entry bounty
wire layout.

### Provenance and restart behavior

Only the fixed template, exact encounter identity, fixed room, unique permanent
slot, and an authoritative native template load can create a runtime origin.
The room restoration path checks its bounded population before restoring any
origins and rejects duplicate named encounter entries. Current health may be
wounded, but cannot exceed the fixed maximum. An ordinary monster, renamed
clone, uncontrolled template load, or incompatible template receives no elite
mechanic or regional drop.

Transient combat state lives in a bounded private registry. Retargeting,
departure, changed connection identity, backwards time during a windup,
creature destruction, and restored room populations cancel the pending lunge.
Reconnecting or restarting never resumes a stored windup. Neither a queued
lunge nor a past death's random decision is written to the legacy creature.
Natural monsters themselves and their ordinary inventory remain governed by
native room persistence.

The registry refuses additional origins if full; it never evicts a live
creature to reuse its slot. `free_crt` integration is mandatory to prevent
stale pointers. This defensive bound is much larger than the three intended
simultaneous encounters.

### Compatibility with roaming bounty elites

The `feature/hunter-progression` roaming `[Elite]` promotion adjusts only fresh,
non-permanent daily bounty templates. These named encounters are permanent and
use separate template IDs. Its promotion therefore does not alter their names,
HP, XP, phases, or restored state. Both modules may observe the same native
placement, restoration, and free boundaries. Existing bounty accounting,
Guild reputation, and weekly trophy histories remain unchanged.

## World planning and release checks

The planner accepts a read-only world directory containing `rooms/` and
`objmon/`. Its importable interface returns `(updates, baselines)`:

```python
from elite_world import plan_world_update

updates, baselines = plan_world_update(world)
# updates: relative path -> exact candidate bytes
# baselines: same relative path -> original SHA-256, or None for absent m08
```

It audits bounded regular files without following symbolic links, rejects hard
links, checks room aliases and builder assignments, and accepts only the two
previously audited short legacy room files at their exact known hashes. Native
monster files may end at a complete record before the 100-record file boundary;
unrelated records are preserved. A candidate `m08` is padded to the normal
100-record size. Allocated reserved records are never overwritten, even when
their name field is empty.

To produce a review directory:

```sh
python3 engine/elite_world.py --world /path/to/native-world --output /path/to/fresh-elite-stage
```

The output contains four candidate files and a manifest with before/after
hashes, exact sizes, profiles, and the native layout version. It cannot be
placed inside the inspected world or an existing destination. Staging does not
install files, change live rooms, start a server, or allocate external IDs.

The release adapter must repeat the **entire** collision scan under the normal
native update lock, compare reviewed before-hashes, and install the same
candidate bytes with the established backup/rollback handling. Candidate
world data and the new native module must be released together. If a reserved
ID, room, or template is already occupied, select and review new IDs in both
the C catalogue and generator; do not bypass the collision checks.

`deploy/stage-regional-elites.py` implements that guarded release boundary over
the completed Hunter Services release. Its baseline is pinned to reviewed
manifest `a35aaa45d5b70612249b07a9ed813927719720342e778d90b57be6ab08482d3c`,
whose native ELF32 build and all 24 inherited replay checks passed. It preserves the
complete private source, inserts exact native hooks, binds inherited help and
all candidate source hashes to the replay manifest, and repeats the whole-world
planner in the activation callback while the existing native update lock is
held. It changes only its declared source, help, binary, and four world targets.

Fresh portable checkouts prepared by `engine/manage.py` receive the same three
templates, lairs, discovery commands, and native hooks through
`engine/elite_native.py`. Extension sync requires those hooks to exist and never
edits an existing world's rooms or templates.

## Validation

The standalone C harness compiles the actual module with native `mstruct.h`
and `mtype.h`. It controls only synthetic monsters, sessions, contributions,
and objects. It does not start a MUD or read player saves.

```sh
python3 engine/tests/test_elite.py --archive /path/to/Mordor_3.00.tar.gz
python3 engine/tests/test_elite_world.py --archive /path/to/Mordor_3.00.tar.gz
python3 engine/tests/test_elite_native.py --archive /path/to/Mordor_3.00.tar.gz
python3 deploy/test_regional_elite_stage.py
python3 deploy/test_regional_elite_replay.py
```

The archive runner requires SHA-256
`05fa24e9d475636bb77020e00a3c2b77a21516af63eef7baf6779ffc1f75e0c0`.
On the native host, pass `--source /path/to/staged/native-source --m32` to the C
runner. Its 32-bit mode also verifies the actual creature, object, room, and
permanent-timer sizes and the serialized field offsets used by the generator.
`--sanitize` enables AddressSanitizer and UndefinedBehaviorSanitizer; a traced
runtime may require `ASAN_OPTIONS=detect_leaks=0` because LeakSanitizer cannot
operate under ptrace.

The tests cover phase thresholds and announcements, physical-only defense,
bounded damage and overflow, retarget/flee/reconnect cancellation, minimum
windup time, missed attacks, malformed restoration, duplicate populations,
exhausted origins, control exclusions, positive contribution, every drop roll,
both consumed decision outcomes, and full object properties. World tests cover
the original archive and synthetic collisions, unsafe files, rejected builder
overlaps, byte preservation, and isolated staging.

`deploy/replay-regional-elites.py` retains every Hunter Services replay gate and
then exercises the exact candidate binary with all three natural fixed-room
spawns, physical and magical damage, Mana Shield and Mirror Images, retreat,
direct retargeting, and native restoration of a wounded permanent monster.
The separate fixture only configures synthetic players and isolated routes,
shortens the three local respawn intervals, and provides a synthetic ordinary
coin template required by native corpse escrow. It never edits the candidate's
elite templates or injects an elite creature. A caretaker witness uses the
ordinary native room-save command before a process crash during a telegraph.

The native loot scenario uses two positive mortal XP contributors and an idle
third player who opens the shared corpse. It follows the real corpse ID, native
loot and get commands, rejects repeat corpse consumption and a second regional
item, and observes both drop and no-drop outcomes. Production randomness is
unchanged; each region has a declared 120-death diagnostic bound. All three
ordinary items are equipped, saved, reconnected and restarted through the real
player store. Ordinary-monster and prior-progression gates remain mandatory.
The coordinator's guard tests cover allowed fixture calls, stable object
prefixes, bounded command retries, fresh telegraphs and exact receipt checks.
An unexecuted coordinator or passing unit harness never substitutes for the
required native replay receipt.
