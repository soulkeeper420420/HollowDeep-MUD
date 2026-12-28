# HollowDeep equipment upkeep

Original quality-of-life milestone for HollowDeep inspired by general RPG
equipment and repair systems. No third-party game content is reproduced.

* `equipment condition` (or `eq condition`) inspects visible worn weapons/armor.
* `repair quote <item> [number]` previews safe service on a carried item.
* `repair maintain <item> [number]` pays for full condition at existing repair
  shops, outside combat and hazards. Cost = ceil(base value × missing condition
  / (2 × maximum condition)), minimum 1 gold while damaged. Full-condition
  gear incurs no charge. Nonrepairable gear is excluded.
* Legacy `repair <item>` is unchanged. Safe maintenance preserves item flags,
  enchantments, max durability, stats, inventory identity, other items,
  treasure odds and XP. Native storage atomically saves the combined gold and
  condition change; definite failure rolls it back; uncertain save disconnects.
  Only the production native transactional backend is intended for live use.

Use `sh test.sh` for portable policy and native-adapter tests. The integration
script is for reviewed staging trees only; not a standalone live installer.
Native gameplay, recovery, regressions and guarded backup/rollback are required.
