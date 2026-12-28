# Registered command reference

This groups command names and aliases in the maintained help/staff source registry. The game indexes its actual table dynamically; duplicate registrations are displayed once. Verified native class-progression deployment is recorded in the [progression release notes](CLASS_PROGRESSION_RELEASE.md). The next-life commands and their deployment status are documented in [Remort and Bard Training](REMORT_RELEASE.md). The `hhome` / `home` commands are deployed; see [Homes, Private Storage and Named Guests](HOME_OWNERSHIP_RELEASE.md) for their rules and release verification.

Use `help commands [page]`, `help search <text> [page]`, `help social [page]`, and `help <command>`. `help spells` retains the full magic catalog; `help spell` describes learned-spell listing. `help search` alone describes room searching.

The ordinary index includes class-specific and staff-role commands for reference. Each action still enforces its own requirements. Original `*` commands appear only for eligible native caretaker/DM classes. Role-only Owners do not receive those native classes. `dmcommands` shows assigned role/builder powers; `dmcommands native [page]` lists eligible original class powers. Target restrictions still apply.

`skills` lists class/level-eligible native abilities; `skills all` lists all 18 catalogued abilities. Readiness also depends on equipment, targets, cooldowns and conditions. This does not add trainable skill points.

Source-stage candidate: `cooldowns` / `skills cooldowns` will display personal native reuse timers; `help cooldowns` explains their limited scope. Timer clear does not guarantee skill usability. See [stage 7](../deploy/party-finder/README.md#stage-7-native-skill-cooldowns-release-candidate) for verification and deployment boundaries.

Source-stage candidate: `daily` / `skills daily` displays your native daily-use counters, class and spellbook restrictions, and the next actual lazy local-day refresh without consuming or resetting uses. Magical track is distinct from the ranger's tracking skill; `cooldowns` remains a separate timer display. See [stage 12](../deploy/party-finder/README.md#stage-12-native-daily-uses-source-candidate) for audited public source behavior and private deployment boundaries.

Source-stage candidate: `skillmaster` / `skills trainer` previews proposed permanent lessons; append `darkvision` for details. No live purchase or point balance is available until private integration. See [Skillmaster](../deploy/skillmaster/README.md).

Source-stage candidate: `compare <item keyword> [number]` compares the raw stats of your visible carried/worn gear with the actual equipped slot(s), with empty jewelry slots and cursed equipment noted. No automatic swap or final stat prediction. See [stage 8](../deploy/party-finder/README.md#stage-8-equipment-comparison-release-candidate).

Source-stage candidate: `huntguide [all|here|streets|trail|dunes|piers|marsh|ruins]` displays Oceancrest hunting recommendations and public route information, with guarded current-room matching. See [stage 9](../deploy/party-finder/README.md#stage-9-oceancrest-hunting-guide-release-candidate).

The live class-progression release extends existing commands without registering new
top-level names. `hclass progress` reads the active training XP and fee;
`hclass trainer` / `hclass trainers` list curated public halls and their entry
limits. `spells scrolls` / `spell scrolls` inspect carried scrolls. `study` and
`learn` retain help ID 39 and now preserve duplicate, invalid, and restricted
scrolls; confirmed learning saves the learned spell and one-scroll consumption.
See [the progression release notes](CLASS_PROGRESSION_RELEASE.md) for deployment
status and the distinction between the portable kit and the live atomic store.

| Names and aliases | Native help page |
| --- | --- |
| `press`, `push` | `help.-2` |
| `d`, `down`, `e`, `east`, `leave`, `n`, `ne`, `north`, `northeast`, `northwest`, `nw`, `out`, `s`, `se`, `south`, `southeast`, `southwest`, `sw`, `u`, `up`, `w`, `west` | `help.1` |
| `consider`, `examine`, `l`, `look` | `help.2` |
| `goodbye`, `quit` | `help.3` |
| `'`, `say` | `help.4` |
| `get`, `take` | `help.5` |
| `i`, `inventory` | `help.6` |
| `drop`, `put` | `help.7` |
| `who` | `help.8` |
| `wear` | `help.9` |
| `remove`, `rm` | `help.10` |
| `equipment` | `help.11` |
| `hold` | `help.12` |
| `ready`, `wield` | `help.13` |
| `?`, `help` | `help.14` |
| `health`, `sc`, `score` | `help.15` |
| `information` | `help.16` |
| `sen`, `send`, `tell` | `help.17` |
| `follow` | `help.18` |
| `lose` | `help.19` |
| `group`, `party` | `help.20` |
| `track` | `help.21` |
| `peek` | `help.22` |
| `attack`, `k`, `kill` | `help.23` |
| `search` | `help.24` |
| `:`, `emote` | `help.25` |
| `hide` | `help.26` |
| `set` | `help.27` |
| `clear` | `help.28` |
| `yell` | `help.29` |
| `enter`, `go` | `help.30` |
| `open` | `help.31` |
| `close`, `shut` | `help.32` |
| `unlock` | `help.33` |
| `lock` | `help.34` |
| `pick` | `help.35` |
| `steal` | `help.36` |
| `fl`, `flee`, `run` | `help.37` |
| `c`, `cast` | `help.38` |
| `learn`, `study` | `help.39` |
| `read`, `recite` | `help.40` |
| `list` | `help.41` |
| `buy` | `help.42` |
| `sell` | `help.43` |
| `cost`, `value` | `help.44` |
| `backstab`, `bs` | `help.45` |
| `train` | `help.46` |
| `give` | `help.47` |
| `fix`, `repair` | `help.48` |
| `time` | `help.49` |
| `circle` | `help.50` |
| `bash` | `help.51` |
| `save` | `help.52` |
| `sendmail` | `help.53` |
| `readmail` | `help.54` |
| `deletemail` | `help.55` |
| `ask`, `parley`, `talk` | `help.56` |
| `gtalk` | `help.57` |
| `drink`, `quaff` | `help.58` |
| `broadcast` | `help.59` |
| `zap` | `help.60` |
| `welcome` | `help.61` |
| `turn` | `help.62` |
| `bribe` | `help.63` |
| `haste` | `help.64` |
| `pray` | `help.65` |
| `prepare` | `help.66` |
| `use` | `help.67` |
| `ignore` | `help.68` |
| `whois` | `help.69` |
| `sneak` | `help.70` |
| `teach` | `help.71` |
| `pledge` | `help.72` |
| `rescind` | `help.73` |
| `purchase` | `help.74` |
| `selection` | `help.75` |
| `trade` | `help.76` |
| `suicide` | `help.77` |
| `passwd`, `password` | `help.78` |
| `vote` | `help.79` |
| `finger` | `help.80` |
| `charm` | `help.81` |
| `meditate` | `help.82` |
| `touch` | `help.83` |
| `hcommands` | `help.84` |
| `hclass` | `help.85` |
| `hquest` | `help.86` |
| `hprofile` | `help.87` |
| `hstaff` | `help.88` |
| `hmoderate` | `help.89` |
| `hstance` | `help.90` |
| `spell`, `spells` | `help.91` |
| `hbuild` | `help.92` |
| `hdm` | `help.93` |
| `hbonus` | `help.94` |
| `dmcommands`, `dmhelp` | `help.95` |
| `hstaffclan`, `staffclan` | `help.96` |
| `skills` | `help.97` |
| `ack`, `beam`, `bird`, `bleed`, `blush`, `bounce`, `bow`, `burp`, `cackle`, `cheer`, `chuckle`, `clap`, `comfort`, `confused`, `copulate`, `cough`, `cringe`, `cry`, `curtsy`, `dance`, `defecate`, `drool`, `expose`, `eye`, `faint`, `fart`, `flex`, `flip`, `frown`, `frustrate`, `fume`, `gasp`, `giggle`, `glare`, `goose`, `grab`, `grin`, `groan`, `growl`, `grumble`, `grunt`, `hiccup`, `high5`, `hug`, `hum`, `jump`, `kick`, `kiss`, `knee`, `laugh`, `masturbate`, `moon`, `mutter`, `nervous`, `nod`, `ogle`, `pat`, `poke`, `ponder`, `pounce`, `pout`, `puke`, `purr`, `rage`, `raise`, `relax`, `roll`, `satisfied`, `scratch`, `shake`, `shove`, `shrug`, `sigh`, `sing`, `sit`, `skip`, `slap`, `sleep`, `smile`, `smirk`, `smoke`, `snap`, `snicker`, `sniff`, `spit`, `stand`, `stomp`, `strut`, `suck`, `sulk`, `tackle`, `tap`, `taunt`, `think`, `tickle`, `twiddle`, `warm`, `wave`, `whimper`, `whine`, `whistle`, `wince`, `wink`, `worship`, `yawn` | `help.100` |
| `*t`, `*teleport` | `help.101` |
| `*rm` | `help.102` |
| `*reload` | `help.103` |
| `*save` | `help.104` |
| `*c`, `*create` | `help.105` |
| `*perm` | `help.106` |
| `*i`, `*invis` | `help.107` |
| `*s`, `*send` | `help.108` |
| `*purge` | `help.109` |
| `*ac` | `help.110` |
| `*users` | `help.111` |
| `*echo` | `help.112` |
| `*flushrooms` | `help.113` |
| `*shutdown` | `help.114` |
| `*f`, `*force` | `help.115` |
| `*flushcrtobj` | `help.116` |
| `*monster` | `help.117` |
| `*status` | `help.118` |
| `*add` | `help.119` |
| `*set` | `help.120` |
| `*log` | `help.121` |
| `*spy` | `help.122` |
| `*lock` | `help.123` |
| `*finger` | `help.124` |
| `*list` | `help.125` |
| `*info` | `help.126` |
| `*parameter` | `help.127` |
| `*silence` | `help.128` |
| `*broad` | `help.129` |
| `*replace` | `help.130` |
| `*name` | `help.131` |
| `*append` | `help.132` |
| `*prepend` | `help.133` |
| `*gcast` | `help.134` |
| `*group` | `help.135` |
| `*notepad` | `help.136` |
| `*delete` | `help.137` |
| `*oname` | `help.138` |
| `*cname` | `help.139` |
| `*active` | `help.140` |
| `*dust` | `help.141` |
| `*dmhelp` | `help.142` |
| `*attack` | `help.143` |
| `*enemy` | `help.144` |
| `*charm` | `help.145` |
| `*auth` | `help.146` |
| `*possess` | `help.147` |
| `*tell` | `help.148` |
| `*memory` | `help.149` |
| `hprogress` | `help.201` |
| `hclan` | `help.240` |
| `hparty` | `help.241` |
| `report` | `help.242` |
| `rebirth`, `remort` | `help.243` |
| `hhome`, `home` | `help.244` |

Original shared social actions use help.100. Every registered handler has a bundled help file. Named operator-only `*flushrooms` remains unavailable when its configured operator name is empty. Command discovery does not execute the listed actions.
