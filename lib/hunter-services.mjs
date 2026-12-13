/** Guild commands prepare native reads; eligibility and facts come from the realm. */
export const HUNTER_SERVICES_RELEASE_STATUS = /** @type {'live' | 'candidate'} */ ('candidate');

export const HUNTER_DOSSIER_TARGETS = [
  { id: 'mansion-rats', label: 'Rats in the Ruins', region: 'Brownhaven' },
  { id: 'sewer-sweep', label: 'Sweep the Sewers', region: 'Brownhaven' },
  { id: 'goblin-patrol', label: 'Break the Goblin Patrol', region: 'Oceancrest' },
  { id: 'goblin-guards', label: 'Thin the Goblin Guard', region: 'Oceancrest' },
  { id: 'moat-alligators', label: 'Keep the Moat Clear', region: 'Kista' },
  { id: 'moat-crocodiles', label: 'Crocodile Watch', region: 'Kista' },
  { id: 'crypt-keeper', label: 'Silence the Crypt Keeper', region: 'Weekly hunts' },
  { id: 'pirate-captain', label: "The Widow Maker's Captain", region: 'Weekly hunts' },
  { id: 'paranoid-wizard', label: 'A Warrant for the Wizard', region: 'Weekly hunts' },
];

export const HUNTER_SERVICE_VIEWS = [
  { action: 'guild', command: 'bounty guild', label: 'Your Guild record', description: 'Read your charter, regional seals, weekly trophies and suggested assignment.' },
  { action: 'services', command: 'bounty services', label: 'Guild desk services', description: 'Check dossier eligibility, branch locations and regional outfitter rewards.' },
];

/** Only known read actions and exact catalog IDs can be prepared here. */
export function hunterServiceCommand(action, id) {
  const view = HUNTER_SERVICE_VIEWS.find(item => item.action === action);
  if (view && id === undefined) return { ok: true, command: view.command };
  if (action === 'dossier' && HUNTER_DOSSIER_TARGETS.some(item => item.id === id))
    return { ok: true, command: `bounty dossier ${id}` };
  return { ok: false, error: 'Choose a Guild view or a listed contract for its dossier.' };
}

/** Existing charter/elite commands remain in the shared live hunting guide. */
export const hunterServiceCommands = [
  { id: 'bounty-services', command: 'bounty services', label: 'Browse Guild desk services', description: 'Read dossier eligibility, branch locations and the six existing regional rewards.', template: false },
  { id: 'bounty-dossier', command: 'bounty dossier ', label: 'Read a verified target dossier', description: 'Add a contract ID. An earned charter, Tracker rank (10 reputation) and a regional desk unlock base level, maximum HP and recorded combat traits.', template: true },
].map(entry => ({ ...entry, category: 'Bounties', releaseStatus: HUNTER_SERVICES_RELEASE_STATUS, caution: false }));
