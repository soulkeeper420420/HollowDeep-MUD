# Regional Bounty Boards — development candidate

**Not installed or released.** This first phase provides two permanent, one-time
scouting contracts. It does not grant gold, XP, equipment, drops or combat credit.

| Contract | Accept and claim at | Ordered checkpoints |
| --- | --- | --- |
| `kista-scout` — Ridge reconnaissance | Kista Stables (2002) | Trailhead (8940), Old Survey Lookout (8946) |
| `oceancrest-watch` — Circle patrol | Oceancrest Guild Registry (8600) | Southeast (758), south (760), southwest (759) rim |

Use `bounty` or `bounties` to see both boards, `bounty active` for accepted
contracts, `bounty history` for claimed contracts, and `bounty rank` for
regional reputation. Use `bounty accept <id>` at the board,
`bounty survey <id>` at each checkpoint, then return to the board and use
`bounty claim <id>`. Each completion earns one regional reputation point.
The completed record itself is the reputation receipt: there is no second
balance to update. These are personal contracts, not clan expeditions.

## Native candidate verification

Obtain the independently verified SHA-256 of the active Character Record
release manifest from the private deployment records. The build-only adapter
refuses a mismatched source/binary baseline, existing command ID or help page,
missing room input, or output directory inside the original world.

```sh
python3 deploy/stage-bounties.py /path/to/world /path/to/fresh-candidate \
  /path/to/sheet-manifest.json --sheet-sha256 REVIEWED_SHA256
CC=/path/to/gcc32 python3 deploy/test-bounties.py \
  --source /path/to/fresh-candidate/src_3.00
```

The adapter deliberately has no activation mode. Native socket replay must
exercise both routes, command parsing and help, two separate characters,
reconnect and full process restart, malformed/unwritable journal handling,
and the unchanged Character Record, effects, combat, clan, and home systems.
Confirm the active binary, source, rooms, and player saves remain untouched.
Test directory durability across abrupt power loss separately: the inherited
journal helper fsyncs the file before rename but does not fsync its parent.

## Verification so far

- Local C command-logic harness: 31 checks passed using mocked journal I/O
  (source blob `5a85dd493ff50a51e9a91cab97d120b61586a16d`).
- Real-journal regression suite added; native headers, ELF32 build, socket
  replay and CI results have not yet been verified.
- No installation, production changes, or release announcements.

## Future phases

Add server-authoritative monster kill credit, regional tiers, repeatable
contracts, and collection/delivery objectives. Use the existing native
atomic reward receipt pattern for any gold, XP or item awards; test crash
boundaries and preserve receipts through rollback. Do not add a reward or
rotating contract reset until its persistence and duplicate-credit rules are
verified. Update native help, website/Codex, and Discord after the tested
release is installed.
