# Next HollowDeep release candidate: party coordination and progression visibility

This is a combined source candidate, not a live deployment receipt.

## Included runtime changes

- REPORT and REPO broadcast the caller's named HP, MP, AC and XP-to-level to
  players physically in the same room, preserving the caller's existing line.
- SAY and both shorthand aliases always echo the actual spoken text to the
  sender and every player in that room, regardless of party or echo setting.
  Existing mute, silence and visibility checks remain intact.
- GROUP, PARTY and HPARTY show the leader, visible members, current-room
  presence and solo/member/leader status. Normal HP/MP prompts mark grouping.
- A party pools its damage-earned monster XP, splits it evenly across eligible
  living same-room playable members (including non-damaging members), then
  awards double shares, subject to the existing event and 20x limits.
  Members see their own and each other's actual credits. Clan and bounty
  contribution requirements remain separate.
- WHO includes level and verified completed remort count; unverified counts
  show a question mark, not a fabricated numeric value. Existing staff badges,
  visibility, and title/race columns are retained.
- Updated in-game help, player guide, Codex, synchronized 116-entry Workshop,
  native installer candidates and checksums.

## Private-native work in the same update plan

The corpse/deity directory contains tested **offline policy fragments** and
the exact commissioning checklist. These are deliberately not wired to the
portable engine: its original corpse/deity behavior differs from live.
Before eventual private activation, wire and replay these requirements
against the exact existing native implementations:

- Uninteracted monster corpses release their already-generated loot after
  60 seconds; unclaimed eligible ground loot expires 300 seconds after release.
- Pickup cancels expiry; player-owned, permanent and protected objects survive.
- Native deity assignment list derives all assignable IDs/names from the
  verified registry. Valid assigned deities allow eligible sacrifice through
  the existing handler without duplicate consumption or reward.

Do not report these private-native changes as live or execute generic
installers over the private realm. The initial Room 1005 commissioning
and REPORT help baseline collision checks also require independent live
preflight and proof. The next live activation remains deferred until access
resumes and the appropriate guarded checks pass.
