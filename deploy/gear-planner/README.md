# HollowDeep Equipment Planner
The existing `compare item [number]` command remains intact. A new explicit
`compare item [number] with reference [number]` compares two directly owned
visible items for the same native slot, e.g. two blades in the pack or two
owned rings. No equip/remove is simulated; names and data remain private.
Additional raw fields: condition percentage, reference/candidate base value,
exact arithmetic average of the weapon dice distribution, and their deltas.
This is not combat DPS or final armor, nor equip eligibility.
Use `help compare` and `help guide equipment`. The website's manual planner
accepts bounded numbers only. It uses the existing visual theme and sends or
stores no item values. Calculations use the native base-roll range and integer
condition percentage. Examples are illustrative, not generated game items.
Run Node, Python stage tests and the real PHP/Chromium replay. The existing
Party Finder native fixture tests the actual comparison adapter. Deployment
requires exact native source/body replay, source CI, isolated backups/rollback,
and the established empty-realm admission fence.
