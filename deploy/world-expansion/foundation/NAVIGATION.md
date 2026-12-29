# Disconnected native navigation materialization

This milestone creates real native room records for a reviewed private
region in an isolated fresh stage. It is **not a playable region release**:
no existing entrance is changed, no creature or item templates are created,
and no mobs, NPC services, quests, spells, loot or optional routes are active.

## Reproducible private stage

Use the separately reviewed protected world copy, installed native headers,
capacity-expanded candidate headers, private content manifest, exact review,
reference inventory, and exact reservation plan from [RESERVATION.md](RESERVATION.md).

```sh
python3 -B deploy/world-expansion/foundation/materialize_navigation.py \
  "$WORLD_COPY" "$INSTALLED_SOURCE_COPY" "$EXPANDED_SOURCE_COPY" \
  "$PRIVATE_MANIFEST" "$REVIEW_JSON" "$REFERENCES_JSON" "$PRIVATE_PLAN" \
  "$NEW_PRIVATE_STAGE" \
  --review-sha256 "$REVIEW_SHA" --reservation-sha256 "$PLAN_SHA"
```

The compiler uses the actual ELF32 native headers to emit zero-initialized
room and exit constants as separately named data sections in an object file.
The tool extracts the raw constant bytes without running an executable.
It rejects a changed ABI, non-ELF32 data, unexpected relocations, pointers,
population slots, nonzero unused fields or unexpected flags. Each room
contains its original bounded ASCII name, description, ordinary exits,
no legacy population or entities, no-PvP and no-teleport flags. The
native serializer writes exact description framing and independently parses
every staged record again, confirming the complete directed graph. Optional
capability links are deliberately absent until their actual checks exist;
ordinary routes must reach every room. A later native integration must
review login, teleport, summon, access and other flag behavior rather than
treat these disconnected preview flags as approved production settings.

The tool independently regenerates the reservation from all exact pinned
inputs and refuses any world warning or changed input. It creates a
new mode-0700 directory outside the protected world and mode-0600 files;
no overwrite, native files or connection writes occur on the source world.
Each stage includes a private `stage-manifest.json` with path hashes and
`population-plan.json` with the fully bound but **disabled** population,
NPC, item and optional exit data. Each rule has a stable namespaced logical
key, not an allocated runtime rule ID. Allocate/verify native rule IDs,
ownership, persistence and cross-region collisions in the later adapter.
Stats, loot rates, services and items are not instantiated by this stage.
Keep the stage private because the disabled plan contains undiscovered
habitats, optional capabilities and drops.

Repeat the exact command with `--verify-sha256 "$STAGE_SHA"` to independently
regenerate every byte and verify the exact stage without writing. Any
input or output drift fails.

The public synthetic fixture checks all 50 records, ordinary reciprocal
navigation, optional route omission, complete reachable graph, field
isolation, exact repeatability and no source writes. The dedicated CI
workflow installs the 32-bit libc development toolchain and runs the
actual original stock `read_rom` / `free_rom` functions against every
synthetic staged room, checking native fields, descriptions and exits.
The stock native loader is not the current private realm executable;
private integrated gameplay and change control remain required.

## Follow-on commissioning

- Materialize reviewed native creature and item records from explicit
  native tuning and ABI checks, not unreviewed abstract stat budgets.
  Bind population habitats, NPC services, loot and spell/quest data to
  actual reviewed IDs. Resolve the private legacy warnings and live ID
  inventory before choosing actual allocations.
- Integrate the native population adapter, per-rule and zone caps,
  independent fixed timers, canonical death/loot pipeline, NPC/merchant
  and trainer/bounty/quest checks, save/reconnect and optional routes.
- Replay real navigation, all permitted return paths, monster combat,
  multiplayer and safe NPC rooms in a disposable copy, including
  rate/respawn, hidden discovery privacy, rollback and existing features.
- Keep every synthetic stage explicitly labelled and disconnected. Never
  transfer its fixture IDs to a live realm. Admin-only production
  installation remains separately approved after all exact CI and private
  engine tests and a fresh fenced empty-realm check.
