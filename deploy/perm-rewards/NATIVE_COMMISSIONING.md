# Permanent-monster reward commissioning (non-issuing)

This stage connects the previously tested permanent-monster reward policy to
native lifecycle observations in an **isolated playtest build**. It does not
enable player rewards, create or transfer items, spend the gameplay random
number stream, change existing monster loot, alter player saves, or authorize
installation. The production build remains unchanged unless an operator
explicitly stages this experimental build; never deploy a trace build live.

## Provenance contract

- Only a scheduled native permanent-monster slot with a unique template in its
  room can register. Multiple configured slots using the same template are
  ambiguous in the native batch spawner, and are excluded. Embedded monsters,
  wandering mobs, summons, and otherwise untracked creatures remain excluded.
- A generation ticket binds the actual creature pointer, room, slot and
  template. Destruction retires it; pointer address reuse is not identity.
- The scoped direct-player lethal combat wrapper calls the original death
  function once. Only a true terminal callback executed within its scope,
  after the native death sets HP to zero and verifies the attacking player is
  in the credited party, can be observed. Staff, aliases, dead attackers,
  mismatched rooms, missing credit, nested/deferred callbacks, unreviewed kill
  routes and duplicates fail closed. No deferred permission is retained.
- Commissioning uses a fixed no-award policy input independent of gameplay RNG.
  The optional trace contains aggregate lifecycle counters only and is for
  synthetic isolated tests. There is no reward factory or custody hook yet.

## Tests and staging

Run the tests with a reviewed native source directory:

```sh
CC=gcc sh deploy/perm-rewards/test_native_commission.sh /path/to/native-source
python3 -B deploy/perm-rewards/test_commission_stage.py
```

The staging helper requires a disposable /tmp candidate, reviewed exact file
hashes and unique source anchors. It validates all changes before writing,
adds namespaced modules and gates the hooks behind
`PERM_COMMISSION_PLAYTEST=1`. It is designed for the reviewed native
integration variant, not a universal source patcher. Do not bypass missing
anchors or use this helper against production. A private source/build
fingerprint check, compatible ELF32 compiler, isolated native parser gameplay
and non-issuing regression tests remain separate release gates.

## Before activation

Real rewards require an authoritative item factory, validated content and
recipient/capacity handling, custody and persistent recovery across failures
and reconnects, native gameplay verification, and guarded deployment review.
The previously reviewed exclusive odds remain unchanged: artifact 0.25%,
candy 5%, fireworks 3%; no real item is issued by this milestone.
