/**
 * Curated, independently written guidance for original Mordor 3.00 and the
 * separately installed Hollowdeep extensions. Original topics are verified
 * against command/spell tables and supplied help; extension topics describe
 * engine/extensions/hollowdeep.c. Original engine:
 * copyright Brett J. Vickers and Brooke Paul; their notices remain in the source.
 * This reference describes capabilities, not the state of a running game host.
 */
import { HOME_RELEASE_STATUS, JOURNAL_RELEASE_STATUS, PROGRESSION_RELEASE_STATUS, REMORT_RELEASE_STATUS } from './client-utils.mjs';
import { HUNTER_DOSSIER_TARGETS, HUNTER_SERVICES_RELEASE_STATUS } from './hunter-services.mjs';
import { ELITE_RELEASE_STATUS } from './elite-commands.mjs';

export const CODEX_CATEGORIES = ['All', 'Classes', 'Spells', 'Combat', 'Social', 'Progression', 'World', 'Chronicles', 'Staff'];

// Core native class reference; the running realm determines available character paths.
const classes = [
  ['assassin', 'Assassin', 'A patient ambusher', 'Backstab · hide · peek', 'Assassins approach combat through concealment and an opening strike. Hide before attempting a backstab; it requires a suitable sharp or thrusting weapon and cannot open a fight that is already underway.', 'Use peek to investigate an inventory, then pick your moment. A failed backstab leaves a longer wait before your next attack.', ['hide', 'backstab ', 'peek ']],
  ['barbarian', 'Barbarian', 'The force at the front', 'Bash · circle · endurance', 'Barbarians have the highest base starting health among the playable classes. Their physical skills include bash and circle, which can interrupt an opponent and create time for the group.', 'Balance direct attacks with control skills. Track your health and keep an exit in mind before you commit.', ['bash ', 'circle ', 'score']],
  ['bard', 'Bard', 'A voice that changes a battle', 'Charm · song · magic', 'Bards can attempt to charm a creature through song. Charm has limited daily uses, can fail, and does not work on every creature.', 'Keep your voice: silence prevents the bard’s charm skill. Watch the response from the server before relying on a charmed creature.', ['charm ', 'information', 'score']],
  ['cleric', 'Cleric', 'Piety and restorative magic', 'Pray · turn · healing', 'Clerics combine a strong magic-point progression with prayer and the ability to turn undead. Piety influences important divine abilities.', 'Learn healing spells through the game and use prayer before danger. Turning is reserved for undead enemies; it is not a universal attack.', ['pray', 'turn ', 'cast mend-wounds']],
  ['fighter', 'Fighter', 'A dependable weapon specialist', 'Bash · circle · weapons', 'Fighters have a substantial health progression and access to bash and circle. They are a direct path into weapon combat and group adventuring.', 'Learn your weapon proficiency and use control skills to give allies room to act. Keep equipment in good repair.', ['bash ', 'circle ', 'equipment']],
  ['mage', 'Mage', 'A scholar of the four realms', 'Teach · enchant · spells', 'Mages have the strongest base magic-point progression. They can teach basic spells to other characters and enchant equipment, subject to the spell’s requirements.', 'Study scrolls to expand your spellbook. Carry healing and plan around remaining magic points; a mage’s base health progression is lower than a fighter’s.', ['information', 'teach ', 'cast enchant ']],
  ['monk', 'Monk', 'Discipline of body and mind', 'Meditate · touch · unarmed combat', 'Monks can meditate to recover health. At level 10, an unarmed monk may attempt the touch-of-death skill against a valid target.', 'Meditation can fail and has a cooldown. Touch requires empty hands and does not work on undead monsters.', ['meditate', 'touch ', 'score']],
  ['paladin', 'Paladin', 'A martial path guided by piety', 'Pray · turn · weapons', 'Paladins combine weapon combat with prayer and the ability to turn undead. They share divine skills with clerics while following their own class progression.', 'Know the enemy before choosing a skill. Turn targets undead; ordinary fights still call for weapons and learned spells.', ['pray', 'turn ', 'equipment']],
  ['ranger', 'Ranger', 'A guide through unfamiliar ground', 'Track · haste · hide', 'Rangers can read tracks left by the last creature to leave a room. Haste provides a temporary dexterity boost, and rangers are particularly capable at hiding.', 'Track is a direction clue, not an automatic route. Read each room and use haste when its brief advantage matters.', ['track', 'haste', 'hide']],
  ['thief', 'Thief', 'The quiet route through a locked door', 'Pick · sneak · backstab', 'Thieves specialize in picking locks, stealth, theft, and opening attacks. Sneak attempts to move a hidden character through an exit without being noticed.', 'Hide before sneaking or backstabbing. Failed theft and failed attacks can alert the target; outcomes depend on the character and situation.', ['hide', 'sneak ', 'pick ']],
].map(([id, title, subtitle, skills, overview, tip, commands]) => ({
  id: `class-${id}`, title, category: 'Classes', subtitle, tags: [...skills.split(' · '), 'Core native class reference'],
  paragraphs: [overview, tip], command: 'information', syntax: 'information',
  relatedCommands: commands, source: 'src_3.00/command1.c · global.c · class ability functions',
}));

const spellRows = [
  ['hurt', 'Hurt', 'Wind', 'A basic offensive spell from the wind realm.', 'Add an enemy as the target. This is an attack, so choose the creature deliberately.'],
  ['rumble', 'Rumble', 'Earth', 'A basic offensive spell from the earth realm.', 'Add an enemy as the target. You must know the spell and have enough magic points.'],
  ['burn', 'Burn', 'Fire', 'A basic offensive spell from the fire realm.', 'Use it against a chosen target; casting offensive magic begins or continues combat.'],
  ['blister', 'Blister', 'Water', 'A basic offensive spell from the water realm.', 'Spell damage and success are resolved by the game server.'],
  ['fireball', 'Fireball', 'Fire', 'An offensive fire spell beyond the introductory burn spell.', 'Learn it before casting and watch your magic-point reserve during a fight.'],
  ['waterbolt', 'Waterbolt', 'Water', 'An offensive spell from the water realm.', 'Target the intended creature, using its numeric selector if several share a name.'],
  ['crush', 'Crush', 'Earth', 'An offensive earth spell.', 'Its casting cost and result come from the running server.'],
  ['dustgust', 'Dustgust', 'Wind', 'An offensive wind spell.', 'Learning one realm’s spells does not mean every spell is already known. Check information.'],
  ['shockbolt', 'Shockbolt', 'Wind', 'A stronger offensive wind spell.', 'Reserve enough magic for healing or escape when planning a longer fight.'],
  ['lightning', 'Lightning', 'Wind', 'A high-tier offensive spell in the wind realm.', 'A spell still needs to be learned; its appearance in this library does not grant it to a character.'],
  ['iceblade', 'Iceblade', 'Water', 'The highest-tier offensive water spell in the original realm table.', 'Strong offensive spells consume more magic than introductory spells.'],
  ['immolate', 'Immolate', 'Fire', 'A high-tier offensive fire spell.', 'Choose a target and review the command before sending it.'],
  ['earthquake', 'Earthquake', 'Earth', 'The highest-tier offensive earth spell in the original realm table.', 'This original command uses a target; do not assume that its name means it attacks the entire room.'],
  ['flamefill', 'Flamefill', 'Fire', 'The highest-tier offensive fire spell in the original realm table.', 'Use information to check learned spells and score to check current magic points.'],
];
const utilitySpells = [
  ['light', 'Light', 'Exploration', 'Creates magical illumination around the caster.', 'Read the room after casting. Some exploration problems require equipment or other abilities as well.', false],
  ['curepoison', 'Cure poison', 'Restoration', 'Attempts to remove poison from the target.', 'Use score to review your condition. Leave the target off when casting on yourself.', false],
  ['bless', 'Bless', 'Support', 'Improves the target’s ability to hit in combat.', 'This is a temporary magical effect, not a permanent character-stat increase.', false],
  ['protection', 'Protection', 'Support', 'Improves the target’s armor class.', 'Use it before danger and follow the server’s messages about duration and restrictions.', false],
  ['mend-wounds', 'Mend wounds', 'Restoration', 'A healing spell that restores hit points.', 'Leave off the target to cast on yourself, or name another valid target.', false],
  ['invisibility', 'Invisibility', 'Exploration', 'Makes the target invisible when the spell succeeds.', 'Invisibility is distinct from hiding, and some creatures can see through it.', false],
  ['detect-invisible', 'Detect invisible', 'Exploration', 'Lets the target perceive invisible creatures and items.', 'This is the canonical spell name in the original command table.', false],
  ['detect-magic', 'Detect magic', 'Exploration', 'Helps the target recognize magical creatures and equipment.', 'Use look and the server’s descriptions to interpret what is revealed.', false],
  ['enchant', 'Enchant', 'Craft', 'Allows a mage to place an enchantment on suitable equipment.', 'The original engine restricts this spell to mages. Add the item you intend to enchant.', true],
  ['word-of-recall', 'Word of recall', 'Travel', 'A cleric spell that returns its target to the recall destination.', 'Travel can be restricted by the room or target. Review the server response rather than assuming success.', false],
  ['levitate', 'Levitate', 'Travel', 'Helps with climbing and some traps by lifting the target.', 'The original spell table calls it levitate, even where older help text says levitation.', false],
  ['resist-fire', 'Resist fire', 'Protection', 'Provides protection against fire-related danger.', 'Protection is situational; it does not make the character immune to all attacks.', false],
  ['resist-magic', 'Resist magic', 'Protection', 'Provides resistance to magical attacks.', 'Keep an eye on active effects and the server’s casting restrictions.', false],
  ['summon', 'Summon', 'Travel', 'Attempts to bring a named character to your location.', 'Add a character name and use it with your group’s agreement. Server restrictions still apply.', true],
  ['teleport', 'Teleport', 'Travel', 'Moves its target to an unpredictable destination.', 'Plan for uncertainty: this is not a route to a chosen room.', false],
];
const spells = [...spellRows.map(([id, title, realm, overview, tip]) => ({
  id: `spell-${id}`, title, category: 'Spells', subtitle: `${realm} realm · offensive magic`,
  tags: [realm, 'Offensive'], paragraphs: [overview, tip], command: `cast ${id} `,
  syntax: `cast ${id} <target>`, relatedCommands: ['spells', 'spells scrolls', 'score'], source: 'src_3.00/global.c · help/spellfile · help/spell.*', releaseStatus: PROGRESSION_RELEASE_STATUS,
})), ...utilitySpells.map(([id, title, realm, overview, tip, target]) => ({
  id: `spell-${id}`, title, category: 'Spells', subtitle: `${realm} magic`, tags: [realm, 'Utility'],
  paragraphs: [overview, tip], command: `cast ${id}${target ? ' ' : ''}`,
  syntax: `cast ${id}${target ? ' <target>' : ' [target]'}`, relatedCommands: ['spells', 'spells scrolls', 'score'], source: 'src_3.00/global.c · help/spell.*', releaseStatus: PROGRESSION_RELEASE_STATUS,
}))];

const rows = [
  ['look', 'Look around', 'World', 'Read before you move', 'look [target]', 'look', 'Room descriptions reveal visible exits, creatures, and objects. Look again when the situation changes, and inspect individual objects when clues call for it.', 'Start here on entering unfamiliar ground. The visible exits, not a compass assumption, determine where you can go.', 'help/help.2'],
  ['navigation', 'Find your way', 'World', 'Rooms and their exits', 'north | south | east | west | up | down', 'north', 'Use a direction to take a matching exit. The original engine also understands the first-letter shortcuts for the main directions.', 'Named exits may use go or enter followed by the exit name. Read look before choosing.', 'help/help.1 · help/help.30'],
  ['information', 'Character & spellbook', 'Progression', 'Know your capabilities', 'information', 'information', 'Information gives a detailed character report, including known spells. Score is a shorter report of health, magic, gold, experience, and conditions.', 'Your character’s own report is the authority on what you can currently do.', 'help/help.16 · help/help.38'],
  ['report', 'Quick status', 'Progression', 'Check your status at a glance', 'report', 'report', 'View your current and maximum HP and MP, armor class, and XP remaining until your next level in one line. Only you see the report.', 'Use hclass progress to check training costs and location.', 'help/help.242'],
  ['score', 'Health & progress', 'Progression', 'Your next decision starts here', 'score', 'score', 'Check hit points, magic points, gold, experience, and visible conditions. Score and health share the same original command handler.', 'Check before starting another fight, spending magic, or setting out on a difficult route.', 'help/help.15'],
  ['train', 'Train & advance', 'Progression', 'Experience is the beginning', 'train', 'train', 'Check hclass progress for the game’s current XP requirement, gold fee, readiness, and any level-cap restriction. Hclass trainer checks listed public class training halls and their current entry limits.', 'At the correct location, train advances one level when the requirements are met. It spends the listed gold and retains accumulated XP. A missing trainer listing does not permit training in an ordinary room; class and entry requirements still apply.', 'help/help.46 · engine/extensions/hollowdeep.c'],
  ['study', 'Learn from scrolls', 'Progression', 'Build your spellbook', 'study <scroll> [number] | learn <scroll> [number]', 'study ', 'Use spells scrolls to inspect your carried scrolls before learning. Study, also called learn, teaches one spell from one carried, unequipped scroll. Successful learning saves the spell and consumes that scroll.', 'Invalid, already-known, or restricted scrolls are retained. Remove an equipped scroll first. If a save problem disconnects you, reconnect and check spells and inventory before trying again.', 'help/help.39 · src_3.00/magic1.c'],
  ['inventory', 'Carry & equip', 'World', 'Prepare before danger', 'inventory', 'inventory', 'Inventory lists the objects you carry. Equipment lists worn and wielded items; use wear, wield, hold, and remove to change them.', 'Object names can be ambiguous. Use a distinctive keyword and the numeric selector when needed.', 'help/help.5 · help/help.10 · src_3.00/global.c'],
  ['search', 'Search for secrets', 'World', 'Look beyond the obvious', 'search', 'search', 'Search investigates the room for hidden things. Descriptions can hint at concealed objects or routes worth a closer look.', 'Discovery is resolved by the server. An unsuccessful search is not proof that a room has no secrets.', 'help/help.24'],
  ['prepare', 'Prepare for traps', 'World', 'One careful step', 'prepare', 'prepare', 'Prepare before entering a room where you expect a trap. The preparation applies to the next room you enter.', 'This is a timed skill and is not guaranteed protection. Dexterity and the trap still matter.', 'help/help.66'],
  ['shops', 'Browse a shop', 'World', 'A place to spend your gold', 'list', 'list', 'In a shop, list displays the goods and their prices. Buy purchases an item from that list.', 'Prefer a distinctive item keyword. When items share a keyword, add a numeric selector to buy the intended one.', 'help/help.41 · help/help.42'],
  ['sell', 'Trade your findings', 'World', 'Turn an item into gold', 'value <item> | sell <item>', 'value ', 'Pawn shops let you value and sell eligible equipment. Selling is a transaction, and the offered price can be lower than an item’s apparent worth.', 'Check value first. You must be in the correct kind of shop; ordinary rooms do not support selling.', 'help/help.43 · help/help.44'],
  ['talk', 'Talk to the world', 'World', 'Ask, listen, investigate', 'talk <creature> [keyword]', 'talk ', 'Some creatures answer questions or respond to specific keywords. Begin a conversation, then follow clues in the reply.', 'Quest clues are part of the world. This guide does not reveal hidden item locations or puzzle answers.', 'help/help.56'],
  ['save', 'Save your character', 'World', 'Keep your progress', 'save', 'save', 'The save command writes character progress through the original game server. Quitting normally also saves your character.', 'The browser’s notes and command profiles are separate from server character saves.', 'help/help.52 · help/help.3'],
  ['attack', 'Fight deliberately', 'Combat', 'Combat needs your attention', 'kill <creature> [number]', 'kill ', 'Choose an enemy in your room to attack. In the original Mordor combat model, you issue further attacks yourself instead of assuming a single command will finish the fight.', 'Watch health, action timing, and enemy responses. A creature can remember you after you attack it.', 'help/help.23'],
  ['flee', 'Leave a dangerous fight', 'Combat', 'Escape has a cost', 'flee', 'flee', 'Flee attempts to escape a room when ordinary movement is blocked by combat. In the original rules, any wielded weapon is dropped in the room you leave.', 'Plan an escape before you need it. Review the server’s result and check your equipment afterward.', 'help/help.37'],
  ['cast', 'Cast learned magic', 'Combat', 'Use your learned spellbook', 'cast <spell> [target]', 'cast ', 'Cast a spell your character has learned, using available magic points. Many beneficial spells target you when no other target is named.', 'Use spells to check your spellbook. A known spell can still require a particular class, level, target, or condition; read help <spell-name> for its rules.', 'help/help.38'],
  ['backstab', 'Strike from hiding', 'Combat', 'Thief & assassin', 'backstab <creature> [number]', 'backstab ', 'A hidden thief or assassin can open combat with a sharp or thrusting weapon for a stronger strike.', 'Backstab does not work as a repeated attack once the target is already fighting you. Failure leaves a longer recovery.', 'help/help.45'],
  ['bash', 'Bash an opponent', 'Combat', 'Fighter & barbarian', 'bash <creature> [number]', 'bash ', 'Bash trades some direct damage for a chance to knock an opponent down and delay its response.', 'Use the resulting opening alongside your group’s actions. The skill is class-restricted.', 'help/help.51'],
  ['circle', 'Create an opening', 'Combat', 'Fighter & barbarian', 'circle <creature> [number]', 'circle ', 'Circle attempts to confuse an opponent and delay its attacks, giving you and your group a brief advantage.', 'Read the result before assuming the enemy is controlled; this is a situational combat skill.', 'help/help.50'],
  ['turn', 'Turn the undead', 'Combat', 'Cleric & paladin', 'turn <undead> [number]', 'turn ', 'Turn attempts to greatly harm or destroy an undead monster. Piety and relative levels affect success.', 'Use it on an undead target. Ordinary living enemies require a different approach.', 'help/help.62'],
  ['haste', 'Ranger’s haste', 'Combat', 'A short burst of speed', 'haste', 'haste', 'Haste temporarily raises a ranger’s dexterity, helping speed and defense.', 'The ability has a cooldown and lasts for a limited time; the game’s messages show when it is available.', 'help/help.64'],
  ['pray', 'Pray for strength', 'Combat', 'Cleric & paladin', 'pray', 'pray', 'Prayer can grant a temporary piety increase to clerics and paladins.', 'It is a timed ability, so use it when the benefit will matter rather than repeating the command continuously.', 'help/help.65'],
  ['meditate', 'Recover through meditation', 'Combat', 'Monk', 'meditate', 'meditate', 'A monk can attempt to recover health through meditation. Success is not guaranteed and the skill cannot be used continuously.', 'Check score afterward. A successful meditation is followed by a longer cooldown than a failed attempt.', 'src_3.00/command12.c'],
  ['touch', 'Touch of death', 'Combat', 'Monk · level 10+', 'touch <creature> [number]', 'touch ', 'An unarmed monk of at least level 10 can attempt a powerful touch against a valid living target.', 'Empty hands are required. It does not work on undead monsters and has a substantial cooldown.', 'src_3.00/command12.c'],
  ['say', 'Speak nearby', 'Social', 'A conversation in the room', 'say <message>', 'say ', 'Say sends your words to other characters in the room. It is useful for introductions and roleplay.', 'For a message to someone elsewhere, use tell with their character name.', 'help/help.4'],
  ['tell', 'Speak to a character', 'Social', 'Direct communication', 'tell <character> <message>', 'tell ', 'Tell addresses a named player directly, without requiring both characters to be in the same room.', 'Use the character name known to the game. The server reports whether delivery is possible.', 'help/help.17'],
  ['follow', 'Travel together', 'Social', 'Start a group adventure', 'follow <character>', 'follow ', 'Follow a character in your room to move with them through the world. The group is built around a shared leader.', 'Agree on a route before following. Movement and access restrictions are still resolved by the server.', 'help/help.18'],
  ['party', 'Review your group', 'Social', 'Know who follows you', 'party', 'party', 'Party and group show the characters following you. The lose command removes a follower from your group.', 'Use follow to join a leader and gtalk to coordinate with the group.', 'help/help.20'],
  ['gtalk', 'Coordinate the party', 'Social', 'Messages for your group', 'gtalk <message>', 'gtalk ', 'Gtalk sends a message to members of the same group. It requires a group formed around a shared leader.', 'Call out your next move, a dangerous enemy, or the need to recover.', 'help/help.57'],
  ['who', 'Find fellow adventurers', 'Social', 'The people in the realm', 'who', 'who', 'Who requests the server’s current player list. Character visibility and other server rules determine what is shown.', 'This codex never invents a player count. Connect to the realm to get current information.', 'src_3.00/global.c'],
  ['emote', 'Bring a scene to life', 'Social', 'Express your character', 'emote <action>', 'emote ', 'Emote describes an action by your character to others nearby. Social commands such as wave and smile are also available.', 'Describe your own character’s actions and leave other players room to respond.', 'src_3.00/global.c'],
  ['pledge', 'Choose an allegiance', 'Social', 'The original organization system', 'pledge <creature>', 'pledge ', 'Pledge joins the organization represented by an eligible creature. The original system changes the consequences of conflict between opposing groups.', 'Read the server’s rules before committing. Leaving with rescind can carry serious penalties.', 'help/help.72 · help/help.73'],
];

const commands = rows.map(([id, title, category, subtitle, syntax, command, overview, tip, source]) => ({
  id: `command-${id}`, title, category, subtitle, syntax, command,
  tags: [category, 'Original engine'], paragraphs: [overview, tip], relatedCommands: [], source,
  ...(['train', 'study'].includes(id) ? { releaseStatus: PROGRESSION_RELEASE_STATUS } : {}),
}));

const progression = [
  {
    id: 'extension-training-progress', title: 'Your next level', subtitle: 'Check the requirements before training',
    syntax: 'hclass progress', command: 'hclass progress', tags: ['Hollowdeep extension', 'Training', 'XP', 'Gold'],
    paragraphs: ['Hclass progress reads your current training requirements from the game: XP, the gold fee, readiness, and any level-cap restriction. It uses the same running-game rules as advancement.', 'This view does not spend gold or advance your character. Use hclass trainer to check listed class training halls, then train in a matching room when the displayed requirements are met.'],
    relatedCommands: ['hclass trainer', 'train', 'report'], source: 'engine/extensions/hollowdeep.c',
  },
  {
    id: 'extension-trainers', title: 'Find listed class training halls', subtitle: 'Check the public trainer directory',
    syntax: 'hclass trainer | hclass trainers', command: 'hclass trainer', tags: ['Hollowdeep extension', 'Training', 'Locations'],
    paragraphs: ['Hclass trainer checks a curated directory of public legacy training halls for your current class, reading each listed room’s actual name and level entry limits. It also shows training readiness. Hclass trainers is an alias.', 'Some classes may have no verified hall in this directory. A missing listing does not allow training anywhere: you still need a room matching your class and must meet its entry and advancement requirements. Use hclass progress before train.'],
    relatedCommands: ['hclass progress', 'train', 'help train'], source: 'engine/extensions/hollowdeep.c',
  },
  {
    id: 'extension-spellbook', title: 'Your learned spellbook', subtitle: 'See the magic your character knows',
    syntax: 'spells | spell', command: 'spells', tags: ['Hollowdeep extension', 'Spells', 'Mana'],
    paragraphs: ['Spells lists the magic your character has actually learned, alphabetically, with current and maximum mana. Spell is an alias. A spell guide in the codex does not add that spell to your character.', 'Knowing a spell does not make every cast possible: mana, class, level, target, cooldown, and condition requirements still apply. Use help <spell-name> for the rules and spells scrolls to inspect carried learning scrolls.'],
    relatedCommands: ['spells scrolls', 'study ', 'information'], source: 'engine/extensions/hollowdeep.c',
  },
  {
    id: 'extension-scrolls', title: 'Inspect your scrolls', subtitle: 'Choose what to learn next',
    syntax: 'spells scrolls', command: 'spells scrolls', tags: ['Hollowdeep extension', 'Spells', 'Scrolls', 'Learning'],
    paragraphs: ['Spells scrolls checks the scrolls you carry and marks them as known, available, restricted, or invalid. It is a read-only inspection: no spell is learned and no scroll is consumed.', 'To learn, use study <scroll> [number], or its learn alias, on one carried, unequipped scroll. Remove equipped scrolls first. Successful learning consumes one scroll; invalid, already-known, or restricted scrolls are retained. If the game disconnects during a save problem, reconnect and check spells and inventory before retrying.'],
    relatedCommands: ['spells', 'inventory', 'study ', 'help study'], source: 'engine/extensions/hollowdeep.c · src_3.00/magic1.c',
  },
  {
    id: 'extension-skills', title: 'Review your class skills', subtitle: 'Native abilities and their requirements',
    syntax: 'skills | skills all', command: 'skills', tags: ['Hollowdeep extension', 'Skills', 'Classes'],
    paragraphs: ['Skills shows native abilities allowed by your class and level. Skills all shows the native skill reference and its requirements so you can compare abilities.', 'These views do not spend skill points, change your class, or grant abilities. Equipment, targets, cooldowns, and conditions can still affect whether an eligible skill is ready. Read help <skill> for its rules.'],
    relatedCommands: ['skills all', 'hclass', 'spells'], source: 'engine/extensions/hollowdeep_help.c',
  },
].map(entry => ({ ...entry, category: 'Progression', extension: true, releaseStatus: PROGRESSION_RELEASE_STATUS }));

const newLives = [
  {
    id: 'extension-current-life', title: 'Your current life', subtitle: 'Follow your class progression',
    syntax: 'hprogress', command: 'hprogress', tags: ['Hollowdeep extension', 'Training', 'Remort'],
    paragraphs: ['Hprogress shows your current class and level, verified completed lives, and readiness for a new life. It reads your character without changing it.', 'Continue ordinary training with hclass progress and hclass trainer. At level 60, use remort status and help remort before choosing a different core class.'],
    relatedCommands: ['hclass progress', 'hclass trainer', 'remort status', 'help remort'], source: 'engine/extensions/hollowdeep_remort.c',
  },
  {
    id: 'extension-remort', title: 'Begin another life', subtitle: 'Review your next class before confirming',
    syntax: 'remort status | remort preview <class> [STR DEX CON INT PIE]', command: 'remort status', tags: ['Hollowdeep extension', 'Remort', 'Rebirth'],
    paragraphs: ['At level 60 in your current class’s training hall, preview a different core class. Optional base stats each range from 3 to 18 and total at most 65; omitted stats default to 13 each before racial adjustments. The preview gives you a one-use confirmation code valid for two minutes on that connection.', 'A confirmed remort starts at level 1 with zero XP, starting health and mana, and an empty learned spellbook. Your ordinary carried items, gold, race, weapon and realm proficiencies, quest progress, membership and ownership remain. Class abilities follow the new class. Remove equipped gear, leave combat and following groups, dismiss companions, stable living mounts and let temporary effects end first.', 'Reconnect after the remort saves, then inspect score, inventory, spells and hprogress. Relearn magic through scrolls. The first reborn training requires 1,050 XP and costs 525 gold. Bards can train at Kista’s Amphitheater Stage. Necromancers and Warlocks are not eligible in this release; unverified life records need staff review.'],
    relatedCommands: ['help remort', 'remort cancel', 'hprogress', 'spells scrolls'], source: 'engine/extensions/hollowdeep_remort.c · help/help.243',
  },
].map(entry => ({ ...entry, category: 'Progression', extension: true, releaseStatus: REMORT_RELEASE_STATUS }));

const bounties = [
  {
    id: 'hunter-guild', title: 'Hunter’s Guild', subtitle: 'Earn a charter and three regional seals',
    category: 'World', extension: true, tags: ['Hunter', 'Bounties', 'Hunting', 'Honors'],
    command: 'bounty guild', syntax: 'bounty guild | bounty history',
    paragraphs: [
      'Claim any contract for your charter. Earlier claims count. Membership is independent of player clans. With no active contract, your dispatch favors jobs you have never claimed, then higher reputation.',
      'Claim both daily contracts in each region for its seal. Collect the Brownhaven, Oceancrest and Kista seals for Three Roads. Collect all three weekly trophies for Crown of the Hunt. Both honors earn Master of the Nine.',
      'Check bounty history for your last five claims. Older claims still count toward seals and trophies.',
    ],
    relatedCommands: ['bounty guild', 'bounty history', 'bounty rank', 'bounty elite'], source: 'Hunter’s Guild',
  },
  {
    id: 'hunter-elite', title: 'Elite monsters', subtitle: 'Wandering elites and weekly trophies',
    category: 'World', extension: true, tags: ['Elite', 'Bounties', 'Bosses', 'Trophies'],
    command: 'bounty elite', syntax: 'bounty elite | bounty active',
    paragraphs: [
      'Every eighth eligible wandering spawn of each regional daily target has an [Elite] suffix. It gains 25% more HP and 50% more base XP, rounded down. Use its usual targeting keywords. It counts once toward its daily job.',
      'Weekly trophy hunts rotate on Monday at midnight UTC between the Crypt Keeper, Pirate Captain and Paranoid Wizard. Accept and claim at any board. An accepted hunt survives rotation. Only a weekly claim earns its trophy.',
    ],
    relatedCommands: ['bounty elite', 'bounty active', 'bounty guild'], source: 'Hunter’s Guild',
  },
  {
    id: 'extension-bounty', title: 'Regional bounty boards', subtitle: 'Choose one contract at a time',
    category: 'World', extension: true, tags: ['Bounties', 'Contracts', 'Hunts'],
    command: 'bounty', syntax: 'bounty info <id> | bounty accept <id> | bounty active | bounty claim',
    paragraphs: [
      'Find a board at Town Square in Brownhaven, Oceancrest Memorial Fountain or Kista Stables and Exercise Yard. Read bounty info <id> before accepting. Accept and claim a daily contract at its own board. Any board works for the weekly hunt.',
      'Deal damage yourself and earn kill XP while alive in the same room and region as the target. Each party member needs an eligible contract. Check bounty active before returning to claim.',
    ],
    relatedCommands: ['bounty', 'bounty active', 'bounty brownhaven', 'bounty oceancrest', 'bounty kista'], source: 'Bounty Boards',
  },
  {
    id: 'extension-bounty-rewards', title: 'Regional outfitters', subtitle: 'Standing and merchant rewards',
    category: 'World', extension: true, releaseStatus: 'live', tags: ['Bounties', 'Reputation', 'Gear'],
    command: 'bounty merchant', syntax: 'bounty rank | bounty merchant | bounty redeem <key>',
    paragraphs: [
      'Daily claims earn local standing. Weekly hunts count toward global reputation only. Check bounty rank, then use bounty merchant to see what you can collect. Redeem each reward once at its own board without spending standing.',
      'Brownhaven Town Square • 10 standing for Brownhaven Lantern Cloak (lantern), 20 for Brownhaven Watch Ring (havenring).',
      'Oceancrest Memorial Fountain • 10 standing for Oceancrest Saltwatch Mantle (saltwatch), 20 for Oceancrest Tide Ring (tidering).',
      'Kista Stables and Exercise Yard • 10 standing for Kista Trailguard Cloak (trailguard), 20 for Kista Ridge Ring (ridgering).',
      'For example, type bounty redeem saltwatch at the fountain when you have 10 Oceancrest standing. If a save is uncertain, reconnect and check bounty merchant before trying again.',
    ],
    relatedCommands: ['bounty rank', 'bounty merchant'], source: 'Regional standings and merchant rewards',
  },
];

const guildServices = [{
  id: 'hunter-services', title: 'Guild desk services', subtitle: 'Verified dossiers for chartered Trackers',
  category: 'World', extension: true, releaseStatus: HUNTER_SERVICES_RELEASE_STATUS,
  tags: ['Hunter', 'Guild', 'Dossiers', 'Bounties', 'Tracker', 'Outfitters'],
  command: 'bounty services', syntax: 'bounty services | bounty dossier <id>',
  paragraphs: [
    'Read bounty services anywhere for dossier eligibility, branch locations and the six existing outfitter rewards. Your first successful bounty claim earns your charter. Earlier claims count.',
    'At Tracker rank (10 global reputation), visit any Guild desk at Brownhaven Town Square, Oceancrest Memorial Fountain or Kista Stables and Exercise Yard. Use bounty dossier followed by one of the nine contract IDs, including contracts outside the current rotation.',
    'Dossiers report the verified base creature’s level, maximum HP and present combat traits. Conditions during an encounter, including wandering Elite bonuses, may differ. Dossiers do not accept contracts, change progress or claim rewards.',
    'Regional outfitters keep their own local-standing requirements: 10 standing for body armor, 20 for a ring, once per item. Global hunter rank does not replace local standing, and redemption does not spend standing.',
    'The browser’s Hunter’s Guild tool prepares a services or dossier command for you to review and send. Saved eligibility and target facts appear in the realm output.',
  ],
  relatedCommands: ['bounty services', ...HUNTER_DOSSIER_TARGETS.map(({ id }) => `bounty dossier ${id}`)],
  source: 'engine/extensions/hollowdeep_bounty.c · help/help.249',
}];

const regionalElites = [{
  id: 'regional-elites', title: 'Named regional elites', subtitle: 'Find optional lairs and read native encounter hints',
  category: 'World', extension: true, releaseStatus: ELITE_RELEASE_STATUS,
  tags: ['Elite', 'Monsters', 'Encounters', 'Brownhaven', 'Oceancrest', 'Kista'],
  command: 'elites', syntax: 'elites | elite | help elites | help elite',
  paragraphs: [
    'Use elites, or its alias elite, to read the realm’s guide to named regional elites. The native guide lists lairs and combat hints for optional encounters in the Brownhaven sewers, Goblin Underground and Kista moat.',
    'These encounters have no Guild-rank requirement. Read help elites for the guide’s rules, then use ordinary exploration and combat commands when you choose an encounter.',
    'The browser prepares an inspection command for you to review and send. Encounter details appear in the realm output.',
  ],
  relatedCommands: ['elites', 'elite', 'help elites', 'help elite'],
  source: 'engine/extensions/hollowdeep_elite.c · help/help.251',
}];

const homes = [
  {
    id: 'extension-home', title: 'A home in Kista', subtitle: 'A permanent place for your character',
    syntax: 'hhome [status|list|buy|cancel|enter [owner]|leave]', command: 'hhome status', tags: ['Hollowdeep extension', 'Homes', 'Ownership'],
    paragraphs: ['At the Tower Lane/Ivory Way Intersection, go residences to reach the Kista Housing Registry. A saved level 5 character can buy one of 64 homes for 100,000 gold. Each character may own one home, with no recurring rent, transfer or resale in this release.', 'Read hhome list, then use hhome buy at the Registry to preview the offered plot and price. A preview spends nothing and does not reserve the plot. If you choose to buy, type the exact one-use confirmation command the game gives you within two minutes on that connection. Hhome cancel discards the preview.', 'Use hhome enter at the Registry to visit your own home. Invited guests enter with hhome enter followed by the owner’s full name. Hhome leave or out returns to the Registry. Ownership, stored belongings and named invitations remain through logout, restart and remort; an existing owner can return at level 1.'],
    relatedCommands: ['hhome list', 'hhome buy', 'hhome cancel', 'hhome enter', 'hhome leave', 'help hhome'], source: 'In-game help hhome',
  },
  {
    id: 'extension-home-storage', title: 'Private home storage', subtitle: 'Keep belongings between adventures',
    syntax: 'hhome storage | hhome store <keyword> [occurrence] | hhome take <slot>', command: 'hhome storage', tags: ['Hollowdeep extension', 'Homes', 'Storage', 'Containers'],
    paragraphs: ['Your home holds up to 20 items, counting each container and every item inside it. Use hhome storage to inspect your numbered slots from anywhere. Only the owner can inspect, deposit or retrieve stored items; visiting permission never grants access to storage.', 'Inside your own home, use hhome store with an unequipped carried item’s keyword and, when needed, its occurrence number. The whole selected container moves with its contents. Use a fresh storage listing before hhome take and supply its slot number. Money objects, quest items, temporary items and permanent world objects cannot be stored.', 'A successful transfer saves your carried and stored belongings together. If a save cannot be confirmed and the game disconnects you, reconnect and inspect inventory, hhome status and hhome storage before trying again. Storage remains available to an existing owner after remort.'],
    relatedCommands: ['inventory', 'hhome storage', 'hhome store ', 'hhome take ', 'help hhome'], source: 'In-game help hhome',
  },
  {
    id: 'extension-home-guests', title: 'Invite named guests', subtitle: 'Choose who can visit your home',
    syntax: 'hhome guests | hhome allow <name> | hhome revoke <name> | hhome enter <owner>', command: 'hhome guests', tags: ['Hollowdeep extension', 'Homes', 'Guests', 'Permissions'],
    paragraphs: ['A home can invite up to eight existing characters by full character name. Read hhome guests, then use hhome allow followed by the intended name. You can manage invitations while away from your home. Each guest enters from the Kista Housing Registry with hhome enter and your full name; you do not need to be online.', 'Guests may visit and socialize, while your storage remains private. Hhome revoke removes the named permission immediately. A connected visitor returns to the Registry; if that move cannot be saved, their session ends and access is checked on reconnect. A revoked visitor who logged out inside returns to the Registry when they reconnect. Recover from poison or disease before entering. Homes are quiet spaces: ordinary combat, magic and item exchanges are unavailable inside.'],
    relatedCommands: ['hhome guests', 'hhome allow ', 'hhome revoke ', 'hhome enter ', 'help hhome'], source: 'In-game help hhome',
  },
].map(entry => ({ ...entry, category: 'World', extension: true, releaseStatus: HOME_RELEASE_STATUS }));

export const CHRONICLE_QUESTS = [
  { id: 'first-steps', title: 'Beyond the threshold', rooms: 3, level: 1, badge: 'Wayfarer' },
  { id: 'mapmaker', title: 'Ten roads remembered', rooms: 10, level: 1, badge: 'Pathfinder' },
  { id: 'apprentice', title: 'An adventurer’s calling', rooms: 3, level: 3, badge: 'Adept' },
  { id: 'veteran', title: 'A name in the chronicles', rooms: 10, level: 5, badge: 'Veteran' },
];
const chronicles = [
  {
    id: 'extension-hcommands', title: 'Your command companion', subtitle: 'Hollowdeep’s in-game command guide',
    syntax: 'hcommands [mobile|social]', command: 'hcommands', tags: ['Hollowdeep extension', 'Guide'],
    paragraphs: ['Hcommands brings a compact guide into the game terminal: exploration, combat, character progression, group communication, and the new Chronicle commands.', 'Use the original help command for the full rules behind each action. This guide does not grant abilities or change the class requirements of the commands it lists.'],
    relatedCommands: ['hcommands mobile', 'hcommands social', 'hclass', 'hquest', 'help'],
  },
  {
    id: 'extension-hclass', title: 'A calling of your own', subtitle: 'Class guidance inside the realm',
    syntax: 'hclass [class-name|progress|trainer|trainers]', command: 'hclass', tags: ['Hollowdeep extension', 'Classes'],
    paragraphs: ['Hclass displays guidance for your current character’s class. Name a core native class to read its reference, such as hclass mage or hclass ranger. The core class entries in this codex are a reference; the running game determines your character’s available paths.', 'Use hclass progress for current training requirements and hclass trainer to check listed public class training halls. Some classes may have no directory entry. These views do not change your class, grant skills, or spend resources. Use train in a matching training room when ready.'],
    relatedCommands: ['hclass progress', 'hclass trainer', 'skills', 'spells', 'train'],
    releaseStatus: PROGRESSION_RELEASE_STATUS,
  },
  {
    id: 'extension-hquest', title: 'The Hollowdeep Chronicles', subtitle: 'Four journeys. Four earned honors.',
    syntax: 'hquest [list|status|next|survey|accept <id>|claim <id>]', command: 'hquest', tags: ['Hollowdeep extension', 'Exploration', 'Cosmetic badges'],
    paragraphs: ['Accept a Chronicle with hquest accept <id>, then explore the actual game world. Use hquest survey in each new room to record it. A real room counts only once, and repeating a survey in the same place gives no extra progress.', 'Each Chronicle requires a number of unique surveyed rooms and a real character level. Earlier surveys count toward later accepted Chronicles. When both requirements are met, use hquest claim <id> to earn its badge once.', 'Accepted Chronicles, surveyed places, and claimed badges persist in the game host’s separate Chronicle journal. It holds up to 128 unique rooms. These honors are cosmetic: they do not award gold, experience, or class abilities.'],
    relatedCommands: ['hquest next', 'hquest accept first-steps', 'hquest survey', 'hquest claim first-steps', 'hprofile'],
  },
  {
    id: 'quest-journal-filters', title: 'Quest Journal', subtitle: 'Find your next objective or a badge ready to claim',
    syntax: 'hquest journal [active|ready|available|completed]', command: 'hquest journal', tags: ['Hollowdeep extension', 'Kista', 'Chronicles', 'Badges'],
    paragraphs: ['Review four Chronicles and the Kista Expedition. Active includes accepted quests ready to claim. Ready shows only finished objectives awaiting a claim. Available lists new quests. Completed shows your earned badges.', 'Use bounty active separately for your hunting contract. The journal reads your character’s saved progress.'],
    relatedCommands: ['hquest journal active', 'hquest journal ready', 'hquest journal available', 'hquest journal completed', 'bounty active'],
  },
  {
    id: 'extension-kista', title: 'Kista Expedition', subtitle: 'Find the survey pennant',
    syntax: 'hquest kista-pennant', command: 'hquest kista-pennant', tags: ['Hollowdeep extension', 'Exploration', 'Cosmetic badge'],
    paragraphs: ['At Kista Stables, use hquest accept kista-pennant and go down to the trailhead. Follow either path to the Old Survey Lookout.', 'Use hquest recover kista-pennant at the lookout. Return to the stables and use hquest claim kista-pennant to earn the Kista Trailfinder badge. Your progress is saved on your character.'],
    relatedCommands: ['hquest accept kista-pennant', 'hquest recover kista-pennant', 'hquest claim kista-pennant', 'hprofile'],
  },
  {
    id: 'extension-hprofile', title: 'Your place in the chronicles', subtitle: 'Recorded places and earned badges',
    syntax: 'hprofile [status]', command: 'hprofile', tags: ['Hollowdeep extension', 'Character honors'],
    paragraphs: ['Hprofile shows the number of unique places recorded in your Chronicle, your current character level, and the badges you have claimed. The information comes from the game server’s persistent journal.', 'Use hquest to review your active Chronicles and claim a completed goal. A badge can be earned only once. Badges do not replace your original character statistics, title, class, gold, or experience.'],
    relatedCommands: ['hprofile status', 'hclass progress', 'hquest status', 'score'],
  },
].map(entry => ({ ...entry, category: 'Chronicles', extension: true, source: 'engine/extensions/hollowdeep.c' }));

const journals = [
  {
    id: 'extension-journal', title: 'Your Quest Journal', subtitle: 'Saved objectives, requirements and earned honors',
    category: 'Chronicles', extension: true, releaseStatus: JOURNAL_RELEASE_STATUS,
    tags: ['Hollowdeep extension', 'Quest Journal', 'Objectives', 'Hints', 'Bounties'],
    syntax: 'journal [active|available|info <id>|hint <id>|completed|bounty|help]', command: 'journal',
    paragraphs: [
      'Journal, also called hjournal, reads your character’s existing progress in the four exploration Chronicles, the Kista Pennant expedition and regional bounties. Use journal active to review accepted objectives and journal available to inspect requirements for other quests. Saved quest progress appears in the realm output.',
      'Use journal info followed by a quest ID for details and journal hint followed by that ID when you want optional guidance. Journal completed lists earned badges and your five most recent successful bounty claims with the lifetime claim total. Chronicle completion dates are not recorded. Journal bounty opens the regional boards.',
      'These commands only inspect progress. Use the usual hquest and bounty commands to accept, survey, recover or claim an objective. The browser’s Quest journal prepares an inspection command for you to review and send; the Adventure journal continues to hold personal notes in this browser.',
    ],
    relatedCommands: ['journal active', 'journal available', 'journal info first-steps', 'journal hint kista-pennant', 'journal completed', 'journal bounty', 'journal help', 'hjournal'],
    source: 'engine/extensions/hollowdeep_journal.inc · help/help.250',
  },
];

const advanced = [
  {
    id: 'extension-hstance', title: 'Choose your fighting stance', category: 'Combat', subtitle: 'Accuracy, defense, and a growing advantage',
    syntax: 'hstance [balanced|guarded|aggressive]', command: 'hstance', tags: ['Hollowdeep extension', 'Physical combat'],
    paragraphs: ['Aggressive improves physical accuracy and makes you easier to hit. Guarded improves defense and reduces accuracy. Balanced applies neither modifier. The equal tradeoff grows from 1 point at levels 1–4 to 2 at levels 5–9 and 3 from level 10.', 'A stance persists between sessions. Wait 20 seconds after an attack, spell, or stance change before switching. Stances do not change spell damage, base stats, experience, or the original character-file format. Install the native update before using this command.'],
    relatedCommands: ['hstance balanced', 'hstance guarded', 'hstance aggressive', 'hclass progress'], source: 'engine/extensions/hollowdeep_stance.c',
  },
  {
    id: 'extension-hstaff', title: 'Appoint the realm’s staff', category: 'Staff', subtitle: 'Owner, admin, moderator, and player roles',
    syntax: 'hstaff whoami|list|audit|grant <name> <role>|revoke <name>', command: 'hstaff whoami', tags: ['Hollowdeep extension', 'Roles'],
    paragraphs: ['The configured founder starts as owner. Owners may appoint owners, admins, or mods; admins may appoint mods. Players can check their own role. Targets must have a saved character, and nobody can change their own role or demote the protected founder.', 'Roles control these Hollowdeep tools; original Mordor DM/caretaker powers remain separate. Admins and owners can inspect the recent action audit. Install the native update before using this command.'],
    relatedCommands: ['hstaff list', 'hstaff audit', 'help hstaff'], source: 'engine/extensions/hollowdeep_staff.c',
  },
  {
    id: 'extension-hmoderate', title: 'Care for the community', category: 'Staff', subtitle: 'Announcements and measured moderation',
    syntax: 'hmoderate announce <text>|mute <name> [minutes]|unmute <name>|kick <name>', command: 'help hmoderate', tags: ['Hollowdeep extension', 'Moderation'],
    paragraphs: ['Mods, admins, and owners can announce, mute, unmute, or kick lower-role characters. Mutes default to 10 minutes, accept 1–1440 minutes, and survive reconnects. Muted characters can still explore, fight, save, and quit.', 'Kick uses the original disconnect and save path. It does not delete a character or ban reconnecting. Peers, higher roles, and the founder are protected. Install the native update before using these tools.'],
    relatedCommands: ['hstaff whoami', 'hstaff list', 'help hmoderate'], source: 'engine/extensions/hollowdeep_staff.c',
  },
].map(entry => ({ ...entry, extension: true }));

export const CODEX_ENTRIES = [...classes, ...spells, ...commands, ...progression, ...newLives, ...homes, ...bounties, ...guildServices, ...regionalElites, ...chronicles, ...journals, ...advanced];
export const CODEX_CLASS_COUNT = classes.length;
export const CODEX_SPELL_COUNT = spells.length;

/** Search every word across useful content; normalize Unicode and cap work. */
export function searchCodex(query = '', category = 'All') {
  if (!CODEX_CATEGORIES.includes(category)) return [];
  const words = String(query).slice(0, 300).normalize('NFKC').toLocaleLowerCase().trim().split(/\s+/).filter(Boolean);
  return CODEX_ENTRIES.filter(entry => {
    if (category !== 'All' && entry.category !== category) return false;
    const haystack = [entry.title, entry.subtitle, entry.syntax, ...entry.tags, ...entry.paragraphs].join(' ').normalize('NFKC').toLocaleLowerCase();
    return words.every(word => haystack.includes(word));
  });
}

export function commandHref(command) {
  if (typeof command !== 'string' || !command.trim() || !command.isWellFormed() || new TextEncoder().encode(command).length > 256 || /[\u0000-\u001f\u007f-\u009f\u2028\u2029]/u.test(command)) return '/';
  return `/?command=${encodeURIComponent(command)}`;
}
