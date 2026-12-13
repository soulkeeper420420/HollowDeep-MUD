import { hunterCommands } from './hunter-commands.mjs';
/** Client-only helpers. No game credentials or game state are persisted here. */
export { createAnsiParser } from './ansi-parser.mjs';
/** @type {'candidate' | 'live'} */
export const PROGRESSION_RELEASE_STATUS = 'live';
/** @type {'candidate' | 'live'} */
export const REMORT_RELEASE_STATUS = 'live';
/** @type {'candidate' | 'live'} */
export const HOME_RELEASE_STATUS = /** @type {'live' | 'candidate'} */ ('live');
export const JOURNAL_RELEASE_STATUS = /** @type {'live' | 'candidate'} */ ('candidate');

/** Read-only journal views. Saved progress is returned by the realm. */
export const QUEST_JOURNAL_VIEWS = [
  { action: 'active', command: 'journal active', label: 'Active objectives', description: 'See your accepted Chronicles, Kista expedition and current bounty.' },
  { action: 'available', command: 'journal available', label: 'Available quests', description: 'Read the next requirements before choosing a quest.' },
  { action: 'completed', command: 'journal completed', label: 'Completed quests', description: 'Review earned badges and recent bounty claims.' },
  { action: 'bounty', command: 'journal bounty', label: 'Regional bounty boards', description: 'Browse today’s regional contracts and the shared weekly hunt.' },
  { action: 'help', command: 'journal help', label: 'Journal help', description: 'Read the journal commands and supported quest IDs.' },
];

export const QUEST_JOURNAL_TARGETS = [
  { id: 'first-steps', label: 'First Steps', group: 'Chronicles' },
  { id: 'mapmaker', label: 'Mapmaker', group: 'Chronicles' },
  { id: 'apprentice', label: 'Apprentice', group: 'Chronicles' },
  { id: 'veteran', label: 'Veteran', group: 'Chronicles' },
  { id: 'kista-pennant', label: 'Kista Pennant', group: 'Chronicles' },
  { id: 'mansion-rats', label: 'Rats in the Ruins', group: 'Bounties' },
  { id: 'sewer-sweep', label: 'Sweep the Sewers', group: 'Bounties' },
  { id: 'goblin-patrol', label: 'Break the Goblin Patrol', group: 'Bounties' },
  { id: 'goblin-guards', label: 'Thin the Goblin Guard', group: 'Bounties' },
  { id: 'moat-alligators', label: 'Keep the Moat Clear', group: 'Bounties' },
  { id: 'moat-crocodiles', label: 'Crocodile Watch', group: 'Bounties' },
  { id: 'crypt-keeper', label: 'Silence the Crypt Keeper', group: 'Bounties' },
  { id: 'pirate-captain', label: "The Widow Maker's Captain", group: 'Bounties' },
  { id: 'paranoid-wizard', label: 'A Warrant for the Wizard', group: 'Bounties' },
];

/** Prepare one supported inspection command; never accept, claim or survey. */
export function questJournalCommand(action, id) {
  const view = QUEST_JOURNAL_VIEWS.find(item => item.action === action);
  if (view && id === undefined) return { ok: true, command: view.command };
  if (['info', 'hint'].includes(action) && QUEST_JOURNAL_TARGETS.some(item => item.id === id))
    return { ok: true, command: `journal ${action} ${id}` };
  return { ok: false, error: 'Choose a journal view or a listed quest for details and hints.' };
}

export const COMMAND_CATALOG = [
  { id: 'journal', command: 'journal', label: 'Open your quest journal', category: 'Quest Journal', description: 'Read your character’s saved objectives and progress in the realm output.', releaseStatus: JOURNAL_RELEASE_STATUS },
  ...QUEST_JOURNAL_VIEWS.map(view => ({ id: `journal-${view.action}`, command: view.command, label: view.label, category: 'Quest Journal', description: view.description, releaseStatus: JOURNAL_RELEASE_STATUS })),
  { id: 'journal-info', command: 'journal info ', label: 'Read quest requirements', category: 'Quest Journal', description: 'Add a Chronicle, Kista Pennant or bounty ID to inspect its requirements and your saved progress.', template: true, releaseStatus: JOURNAL_RELEASE_STATUS },
  { id: 'journal-hint', command: 'journal hint ', label: 'Ask for a quest hint', category: 'Quest Journal', description: 'Add a quest ID when you want guidance for the next objective. Hints do not advance the quest.', template: true, releaseStatus: JOURNAL_RELEASE_STATUS },
  { id: 'hjournal', command: 'hjournal', label: 'Quest journal alias', category: 'Quest Journal', description: 'Use hjournal as an alias for the personal Quest Journal.', releaseStatus: JOURNAL_RELEASE_STATUS },
  { id: 'kista-pennant', command: 'hquest kista-pennant', label: 'Kista Expedition', category: 'Chronicles', description: 'See your current objective in the Kista Expedition and how to earn the Kista Trailfinder badge.' },
  { id: 'hquest', command: 'hquest', label: 'Hollowdeep chronicles', category: 'Chronicles', description: 'List exploration quests and progress. Requires the Hollowdeep server kit to be installed.' },
  { id: 'hquest-survey', command: 'hquest survey', label: 'Record this place', category: 'Chronicles', description: 'Record your actual room for an accepted chronicle. Each room counts once; requires the server kit.' },
  { id: 'hquest-accept', command: 'hquest accept first-steps', label: 'Begin your first chronicle', category: 'Chronicles', description: 'Accept the first exploration quest: survey three unique places to earn a cosmetic Wayfarer badge. Requires the server kit.' },
  { id: 'hquest-claim', command: 'hquest claim ', label: 'Claim a chronicle badge', category: 'Chronicles', description: 'Add a completed quest ID. Badges reward exploration and level milestones; they do not grant gold or experience. Requires the server kit.', template: true },
  { id: 'hprofile', command: 'hprofile', label: 'Your chronicle profile', category: 'Chronicles', description: 'See recorded places and earned cosmetic badges. Requires the Hollowdeep server kit.' },
  { id: 'hclass', command: 'hclass', label: 'Your class guide', category: 'Progression', description: 'Read guidance for your current class and its native abilities. The game determines your character’s available paths.' },
  { id: 'hcommands', command: 'hcommands', label: 'Hollowdeep command help', category: 'Chronicles', description: 'See the added chronicle commands and common original commands. Requires the Hollowdeep server kit.' },
  { id: 'look', command: 'look', label: 'Look around', category: 'Information', description: 'Read the room description, visible creatures, objects, and exits.' },
  { id: 'north', command: 'north', label: 'Go north', category: 'Navigation', description: 'Take the northern exit, if the room has one.' },
  { id: 'south', command: 'south', label: 'Go south', category: 'Navigation', description: 'Take the southern exit, if the room has one.' },
  { id: 'east', command: 'east', label: 'Go east', category: 'Navigation', description: 'Take the eastern exit, if the room has one.' },
  { id: 'west', command: 'west', label: 'Go west', category: 'Navigation', description: 'Take the western exit, if the room has one.' },
  { id: 'up', command: 'up', label: 'Go up', category: 'Navigation', description: 'Use an upward exit, if one is available.' },
  { id: 'down', command: 'down', label: 'Go down', category: 'Navigation', description: 'Use a downward exit, if one is available.' },
  { id: 'score', command: 'score', label: 'Character score', category: 'Information', description: 'Review your character statistics and progress.' },
  { id: 'who', command: 'who', label: 'Who is playing', category: 'Social', description: 'See the adventurers currently in the world.' },
  { id: 'help', command: 'help', label: 'Original game help', category: 'Information', description: 'Read the original server’s authoritative command help.' },
  { id: 'say', command: 'say ', label: 'Speak to the room', category: 'Social', description: 'Add your message after “say” to speak to nearby adventurers.', template: true },
  { id: 'tell', command: 'tell ', label: 'Tell an adventurer', category: 'Social', description: 'Add a player name and message to speak directly to them.', template: true },
  { id: 'kill', command: 'kill ', label: 'Attack a creature', category: 'Combat', description: 'Add the creature’s name. This starts combat when you send it.', template: true, caution: true },
  { id: 'cast', command: 'cast ', label: 'Cast a spell', category: 'Combat', description: 'Add a spell and any target required by the original game.', template: true, caution: true },
  { id: 'inventory', command: 'inventory', label: 'Check inventory', category: 'Items', description: 'List the objects your character is carrying.' },
  { id: 'get', command: 'get ', label: 'Pick up an object', category: 'Items', description: 'Add the name of an object in your room.', template: true },
  { id: 'drop', command: 'drop ', label: 'Drop an object', category: 'Items', description: 'Add the name of an object you want to leave behind.', template: true, caution: true },
  { id: 'wear', command: 'wear ', label: 'Wear equipment', category: 'Items', description: 'Add the name of a wearable object from your inventory.', template: true },
  { id: 'wield', command: 'wield ', label: 'Wield a weapon', category: 'Items', description: 'Add the name of a weapon from your inventory.', template: true },
  // Verified against Mordor 3.00 src_3.00/global.c and the matching help files.
  { id: 'equipment', command: 'equipment', label: 'Equipped items', category: 'Items', description: 'Review the equipment your character is wearing and wielding.' },
  { id: 'remove', command: 'remove ', label: 'Remove equipment', category: 'Items', description: 'Add the name of an equipped object to remove it.', template: true },
  { id: 'give', command: 'give ', label: 'Give an object', category: 'Items', description: 'Add an object and recipient. Check the item and destination before sending.', template: true, caution: true },
  { id: 'list', command: 'list', label: 'Browse a shop', category: 'Items', description: 'List the merchandise available in your current shop.' },
  { id: 'buy', command: 'buy ', label: 'Buy an item', category: 'Items', description: 'Add an item sold by this shop. Buying spends your gold.', template: true, caution: true },
  { id: 'sell', command: 'sell ', label: 'Sell an item', category: 'Items', description: 'Add an inventory item to sell at a suitable shop.', template: true, caution: true },
  { id: 'value', command: 'value ', label: 'Value an item', category: 'Items', description: 'Add an item to ask its value before selling.', template: true },
  { id: 'repair', command: 'repair ', label: 'Repair equipment', category: 'Items', description: 'Add the item to repair at an appropriate repair shop.', template: true, caution: true },
  { id: 'follow', command: 'follow ', label: 'Follow an adventurer', category: 'Social', description: 'Add a player name to follow them into a group.', template: true },
  { id: 'lose', command: 'lose ', label: 'Remove a follower', category: 'Social', description: 'Add the name of someone following you to remove them from your group.', template: true, caution: true },
  { id: 'group', command: 'group', label: 'View your followers', category: 'Social', description: 'List the players who are currently following you.' },
  { id: 'gtalk', command: 'gtalk ', label: 'Talk to your group', category: 'Social', description: 'Add a message for your group. You must be in a group to use this.', template: true },
  { id: 'emote', command: 'emote ', label: 'Roleplay an action', category: 'Social', description: 'Add an action to display after your character’s name.', template: true },
  { id: 'search', command: 'search', label: 'Search your surroundings', category: 'Navigation', description: 'Search the current room for things that are not immediately visible.' },
  { id: 'track', command: 'track', label: 'Follow tracks', category: 'Navigation', description: 'Rangers can try to discover the direction last taken out of a room.' },
  { id: 'prepare', command: 'prepare', label: 'Prepare for a trap', category: 'Navigation', description: 'Prepare before entering the next room to improve your chance of avoiding its trap.' },
  { id: 'sneak', command: 'sneak ', label: 'Sneak through an exit', category: 'Navigation', description: 'Hidden thieves can add a direction and attempt to move unseen.', template: true },
  { id: 'hide', command: 'hide', label: 'Hide from sight', category: 'Combat', description: 'Attempt to hide. Success and restrictions are decided by the server.', caution: true },
  { id: 'backstab', command: 'backstab ', label: 'Backstab a target', category: 'Combat', description: 'Hidden thieves and assassins can initiate combat with a backstab. Add a target.', template: true, caution: true },
  { id: 'circle', command: 'circle ', label: 'Circle an opponent', category: 'Combat', description: 'Fighters and barbarians can attempt to confuse and delay an opponent.', template: true, caution: true },
  { id: 'bash', command: 'bash ', label: 'Bash an opponent', category: 'Combat', description: 'Fighters and barbarians can bash a target to cause damage and delay it.', template: true, caution: true },
  { id: 'flee', command: 'flee', label: 'Flee from danger', category: 'Combat', description: 'Escape the room when trapped in combat. Mordor drops your wielded weapon when you flee.', caution: true },
  { id: 'hclass-progress', command: 'hclass progress', label: 'Check your next level', category: 'Progression', description: 'Read the game’s current XP requirement, training fee, readiness, and any level-cap restriction.', releaseStatus: PROGRESSION_RELEASE_STATUS },
  { id: 'hprogress', command: 'hprogress', label: 'Your current life', category: 'Progression', description: 'Read your verified completed lives, current class and level, and next-life readiness.', releaseStatus: REMORT_RELEASE_STATUS },
  { id: 'remort-status', command: 'remort status', label: 'Review remort requirements', category: 'Progression', description: 'Check readiness for a new life at level 60. Status does not reset your character. Read help remort before making a preview.', releaseStatus: REMORT_RELEASE_STATUS },
  { id: 'hclass-trainer', command: 'hclass trainer', label: 'Find listed class training halls', category: 'Progression', description: 'Check listed public training halls for your class, their verified names and entry limits, and your readiness. A missing listing does not remove class training restrictions.', releaseStatus: PROGRESSION_RELEASE_STATUS },
  { id: 'spells', command: 'spells', label: 'Open your spellbook', category: 'Progression', description: 'List spells your character has actually learned and your current mana. Casting requirements still apply.', releaseStatus: PROGRESSION_RELEASE_STATUS },
  { id: 'spells-scrolls', command: 'spells scrolls', label: 'Inspect carried scrolls', category: 'Progression', description: 'Check carried scrolls as known, available, restricted, or invalid. Inspection does not learn a spell or consume a scroll.', releaseStatus: PROGRESSION_RELEASE_STATUS },
  { id: 'skills', command: 'skills', label: 'Review your class skills', category: 'Progression', description: 'See native abilities allowed by your class and level. Equipment, targets, cooldowns, and conditions can still affect readiness.', releaseStatus: PROGRESSION_RELEASE_STATUS },
  { id: 'skills-all', command: 'skills all', label: 'Browse native skills', category: 'Progression', description: 'Compare native abilities and their requirements. This reference does not spend skill points or grant abilities.', releaseStatus: PROGRESSION_RELEASE_STATUS },
  { id: 'train', command: 'train', label: 'Train for your next level', category: 'Progression', description: 'Use hclass progress and hclass trainer first. Training at the correct location spends the listed gold and retains accumulated experience.', caution: true, releaseStatus: PROGRESSION_RELEASE_STATUS },
  { id: 'study', command: 'study ', label: 'Learn from a scroll', category: 'Progression', description: 'Learn from one carried, unequipped scroll. Successful learning consumes it; invalid, already-known, or restricted scrolls stay with you.', template: true, caution: true, releaseStatus: PROGRESSION_RELEASE_STATUS },
  { id: 'pray', command: 'pray', label: 'Pray for divine favor', category: 'Progression', description: 'Clerics and paladins can pray for a temporary increase in piety.' },
  { id: 'save', command: 'save', label: 'Save your character', category: 'Progression', description: 'Ask the original game server to save your character.' },

  { id: 'bounty', command: 'bounty', label: 'Browse regional contracts', description: 'Find daily boards and the weekly hunt.', category: 'Bounties' },
  { id: 'bounty-active', command: 'bounty active', label: 'Track your bounty', description: 'Check your current target and progress.', category: 'Bounties' },
  { id: 'bounty-rank', command: 'bounty rank', label: 'Check hunter reputation', description: 'Compare global reputation and regional standing.', category: 'Bounties', releaseStatus: 'live' },
  { id: 'bounty-merchant', command: 'bounty merchant', label: 'Browse regional rewards', description: 'Check gear requirements and redemption keys.', category: 'Bounties', releaseStatus: 'live' },
  ...hunterCommands,
  { id: 'hhome-status', command: 'hhome status', label: 'Your home', description: 'Review your saved home, guest count and storage use. The same home remains yours after remort.', category: 'Homes', releaseStatus: HOME_RELEASE_STATUS },
  { id: 'hhome-list', command: 'hhome list', label: 'Browse home availability', description: 'Read the Housing Registry’s plot availability and home owners. Listing does not reserve a plot.', category: 'Homes', releaseStatus: HOME_RELEASE_STATUS },
  { id: 'hhome-enter', command: 'hhome enter', label: 'Enter your home', description: 'From the Kista Housing Registry, enter the home your character owns.', category: 'Homes', releaseStatus: HOME_RELEASE_STATUS },
  { id: 'hhome-visit', command: 'hhome enter ', label: 'Visit a named owner', description: 'Add the owner’s full character name. Enter from the Housing Registry while you are on that home’s guest list.', template: true, category: 'Homes', releaseStatus: HOME_RELEASE_STATUS },
  { id: 'hhome-leave', command: 'hhome leave', label: 'Leave a home', description: 'Return from a private home to the Kista Housing Registry.', category: 'Homes', releaseStatus: HOME_RELEASE_STATUS },
  { id: 'hhome-storage', command: 'hhome storage', label: 'Inspect your home storage', description: 'Review your own stored items and numbered slots from anywhere. Guests cannot inspect or use your storage.', category: 'Homes', releaseStatus: HOME_RELEASE_STATUS },
  { id: 'hhome-guests', command: 'hhome guests', label: 'Review your named guests', description: 'Read the up to eight existing characters invited to visit your home. Guest permission never grants storage access.', category: 'Homes', releaseStatus: HOME_RELEASE_STATUS },
  { id: 'hhome-buy', command: 'hhome buy', label: 'Preview a home purchase', description: 'At the Housing Registry, preview a home costing 100,000 gold. Buying requires saved level 5. This preview spends nothing; type the game’s exact one-use confirmation only if you choose to buy.', caution: true, category: 'Homes', releaseStatus: HOME_RELEASE_STATUS },
  { id: 'hhome-cancel', command: 'hhome cancel', label: 'Cancel a purchase preview', description: 'Discard your pending home purchase preview without spending gold.', category: 'Homes', releaseStatus: HOME_RELEASE_STATUS },
  { id: 'hhome-store', command: 'hhome store ', label: 'Store a carried item', description: 'Inside your own home, add an unequipped item’s keyword and optional occurrence number. Containers and all contents count toward the 20-item limit.', template: true, caution: true, category: 'Homes', releaseStatus: HOME_RELEASE_STATUS },
  { id: 'hhome-take', command: 'hhome take ', label: 'Retrieve a stored item', description: 'Inside your own home, add a numbered slot from a fresh hhome storage listing. The item and any contents return to your inventory.', template: true, caution: true, category: 'Homes', releaseStatus: HOME_RELEASE_STATUS },
  { id: 'hhome-allow', command: 'hhome allow ', label: 'Invite a named guest', description: 'Add an existing character’s full name to your home’s guest list. Up to eight named guests may visit; storage stays private.', template: true, caution: true, category: 'Homes', releaseStatus: HOME_RELEASE_STATUS },
  { id: 'hhome-revoke', command: 'hhome revoke ', label: 'Revoke a guest invitation', description: 'Add the guest’s full character name. Permission ends immediately. A visitor already inside returns to the Housing Registry, or reconnects there if the move cannot be saved.', template: true, caution: true, category: 'Homes', releaseStatus: HOME_RELEASE_STATUS },
  { id: 'hhome-help', command: 'help hhome', label: 'Read the home rules', description: 'Read purchase, entry, storage and named guest rules before using the home commands.', category: 'Homes', releaseStatus: HOME_RELEASE_STATUS },
];

export function validateCommand(value, maxBytes = 256) {
  if (typeof value !== 'string') return { ok: false, error: 'Enter a text command.' };
  if (!value.isWellFormed()) return { ok: false, error: 'Your command contains an incomplete character.' };
  if (/[\u0000-\u001f\u007f-\u009f\u2028\u2029]/u.test(value)) return { ok: false, error: 'Commands must be a single line without control characters.' };
  if (new TextEncoder().encode(value).length > maxBytes) return { ok: false, error: `Commands can contain at most ${maxBytes} UTF-8 bytes.` };
  return { ok: true };
}

export function filterCommands(query, category = 'All', favorites = []) {
  const terms = String(query ?? '').trim().toLocaleLowerCase().split(/\s+/).filter(Boolean);
  const starred = new Set(favorites);
  return COMMAND_CATALOG.filter(item => {
    if (category === 'Favorites' && !starred.has(item.id)) return false;
    if (category !== 'All' && category !== 'Favorites' && item.category !== category) return false;
    const haystack = `${item.command} ${item.label} ${item.category} ${item.description}`.toLocaleLowerCase();
    return terms.every(term => haystack.includes(term));
  });
}

export function readFavorites(raw) {
  try {
    const value = JSON.parse(raw ?? '[]');
    if (!Array.isArray(value)) return [];
    const known = new Set(COMMAND_CATALOG.map(item => item.id));
    return [...new Set(value.filter(id => typeof id === 'string' && known.has(id)))];
  } catch { return []; }
}

export function readJournal(raw) {
  try {
    const value = JSON.parse(raw ?? '[]');
    if (!Array.isArray(value)) return [];
    const ids = new Set();
    return value.filter(note => {
      if (!note || typeof note.id !== 'string' || !note.id.trim() || note.id.length > 80 || ids.has(note.id) ||
          typeof note.text !== 'string' || !note.text.trim() || note.text.length > 4000 ||
          typeof note.createdAt !== 'string' || !Number.isFinite(Date.parse(note.createdAt))) return false;
      ids.add(note.id); return true;
    }).slice(0, 100).map(({ id, text, createdAt }) => ({ id, text, createdAt }));
  } catch { return []; }
}

export function journalText(notes) {
  return ['HOLLOWDEEP — ADVENTURE JOURNAL', 'Personal notes saved in this browser.', '', ...notes.flatMap(note => [new Date(note.createdAt).toISOString(), note.text, ''])].join('\n');
}

export function connectionText(host, port) {
  let validHost = typeof host === 'string' && host.length <= 253;
  if (validHost && host.startsWith('[')) {
    try { validHost = new URL(`http://${host}/`).hostname === host; } catch { validHost = false; }
  } else if (validHost) {
    validHost = host.split('.').every(label => /^[a-zA-Z0-9](?:[a-zA-Z0-9-]{0,61}[a-zA-Z0-9])?$/.test(label));
  }
  if (!validHost || !Number.isInteger(port) || port < 1 || port > 65535) throw new Error('A valid published MUD hostname and port are required.');
  return `HOLLOWDEEP — MORDOR 3.00\n\nHostname: ${host}\nPort: ${port}\nProtocol: Telnet\nDisplay: ANSI colors\n\nCreate a new connection in Mudlet, MUSHclient, or another telnet MUD client.\nEnter the hostname and port above, then connect.\nFollow Mordor’s prompts to create or log into your character.\n\nNative clients use your Mordor character password, not ChatGPT sign-in.\nTelnet is unencrypted. Use a password unique to this game.\n`;
}

/** Cache non-sensitive preferences for this tab if persistent storage is denied or full. */
export function createPreferenceStore(key) {
  let latest;
  return {
    read(storage, decode) {
      if (latest !== undefined) return decode(latest);
      try { return decode(storage?.getItem(key) ?? null); } catch { return decode(null); }
    },
    write(storage, value) {
      latest = JSON.stringify(value);
      try { if (!storage) return false; storage.setItem(key, latest); return true; } catch { return false; }
    },
  };
}

export function composeSocial(channel, target, message) {
  if (!['say', 'tell', 'gtalk', 'emote'].includes(channel)) return { ok: false, error: 'Choose room speech, a direct message, group chat, or an emote.' };
  if (typeof message !== 'string' || !message.trim()) return { ok: false, error: 'Write a message first.' };
  if (channel === 'tell' && (typeof target !== 'string' || !/^[A-Za-z][A-Za-z'-]{0,29}$/.test(target))) return { ok: false, error: 'Enter a single character name using letters, apostrophes, or hyphens.' };
  const command = channel === 'tell' ? `tell ${target} ${message.trim()}` : `${channel} ${message.trim()}`;
  const validation = validateCommand(message);
  if (!validation.ok) return validation;
  const result = validateCommand(command);
  return result.ok ? { ok: true, command } : result;
}

export function composeCombat(action, target) {
  if (!['kill', 'cast'].includes(action)) return { ok: false, error: 'Choose attack or cast.' };
  if (typeof target !== 'string' || !target.trim()) return { ok: false, error: action === 'kill' ? 'Name a creature first.' : 'Enter the spell and its target.' };
  const validation = validateCommand(target);
  if (!validation.ok) return validation;
  const command = `${action} ${target.trim()}`;
  const result = validateCommand(command);
  return result.ok ? { ok: true, command } : result;
}
