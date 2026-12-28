# Native temporary artifact lifecycle preview

This source-stage adapter connects the runtime lease policy and detached
NOSAVE projection to native object identity. It does not introduce a
persistent object flag or template ID, actual world items or gameplay hook.
The fixture's discriminator is deliberately synthetic; never reserve or
interpret those native field values as the real artifact marker.

Each of the three proposed artifact identities may have exactly one active
lease per realm. An authoritative boot initializes once after proving no
temporary objects were restored. Reserve identity before creating an
object, then bind the exact freshly allocated corpse instance using trusted
native metadata and verified placement. A failed/ambiguous creation or
move must not release a slot that might already hold an object. Explicitly
verify absence before aborting an uncreated lease. A blocked lease remains
unavailable until a reviewed recovery proves no durable copy exists.

A corpse-to-ground move and direct corpse-to-holder loot are both supported.
Direct loot consumes the logical intermediate lease transition without
creating a second physical item. Native placement must actually be verified
after the physical move confirms successful transfer. The private adapter
validates real corpse eligibility, room, load limits, possession and
authenticated actor/session before calling. The first successful pickup
binds the owner and session to the exact object and lease. A copied item
with the same marker but no matching runtime identity is unknown and
must fail closed. An ordinary object with the same display name is not
an artifact. Never use pointer alone, display name or player-editable flags
as artifact identity.

The gate permits the bound authenticated holder's equip/unequip/use only;
drop, give, selling, trade, storage, saving, sacrifice, salvage, enchanting,
repair and theft are refused. Ordinary objects pass through to existing
native restrictions. The same classifier feeds the detached NOSAVE
projection and strict nested storage check. Unknown metadata cannot be
serialized. This still requires the actual private command and storage
entry points to use the gate; a helper alone is not enforcement.

Retire only after exact physical removal is confirmed (logout, disconnect,
holder death, native floor/corpse expiry). A rejected removal preserves the
lease; an uncertain result blocks it. The native removal callback must
perform actual worn item removal/recomputation and preserve all ordinary
equipment and player records. It must never dereference an already freed
object or change unrelated state, and must be non-reentrant under the
engine lock. Stale lease tokens cannot release a reissued identity.
No durable state or restore path can retain this item; do not unlock a
slot merely because a process is restarted. Existing persistent Artifact
Night is entirely separate.

Run `sh deploy/perm-rewards/test_native_artifact.sh /path/to/prepared/native/src_3.00`.
The fixture exercises three-slot availability, placement, direct loot,
floor release, different session/holder, all action gates, native snapshot
classification, uncertain removal, failure before creation, cloned marker,
normal same-name object, and serial reuse. It combines the portable lease
model and native save preview; native command routing, trusted metadata,
actual private physical move/remove and all live durable writers still
need isolated native integration and real multiplayer replays. No live
install or restart is authorized by this source preview.
