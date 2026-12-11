# Oceancrest Guild Halls

The staged Oceancrest district gives each player clan one shared hall. From the north rim of Oceancrest Circle, use `go guildhall` to reach the public Guild Registry. Each of the 24 plots has an entry, commons, and a meeting room.

| Command | Purpose |
| --- | --- |
| `hclan hall` | See your clan's plot and available commands. |
| `hclan hall claim` | The leader claims one available plot at the Registry. Claiming costs no gold. |
| `hclan hall enter` | Enter your current clan's hall from the Registry. |
| `hclan hall entry`, `hclan hall commons`, `hclan hall meeting` | Move between rooms within your hall. |
| `hclan hall notice` | Read your clan's noticeboard inside the hall. |
| `hclan hall post <text>`, `hclan hall clear` | The leader updates or clears the notice. |
| `out`, `hclan hall leave` | Return to the Guild Registry. |

Access follows the current clan roster. A hall and its notice stay with the clan when leadership transfers. Leaving or being removed revokes access, including on reconnect. Disbanding releases the plot and clears its notice. The Admin World Atlas shows the district, current clan tags and membership-restricted room links. The halls contain meeting space and a noticeboard.

## Release verification

`deploy/stage-oceancrest-halls.py` builds a separate ELF32 candidate from the exact player-homes baseline. It checks the reserved room numbers against existing rooms, traps, exits and builder allocations. The native release should be replayed in an isolated world with a leader, member and outsider before activation. Include a restart after claiming and posting, leadership transfer, and a reconnect from a room after membership is revoked.

Older clan ledgers remain readable. A claimed plot introduces version 3 of the clan ledger. Any rollback after the first claim must retain a reader for version 3.
