/** The native realm owns encounter details and all combat/reward state. */
export const ELITE_RELEASE_STATUS = /** @type {'live' | 'candidate'} */ ('candidate');

export const ELITE_GUIDE_COMMANDS = [
  { id: 'regional-elites', command: 'elites', label: 'Find regional elite lairs', description: 'Read the native guide to optional regional encounters and combat hints. Alias: elite.' },
  { id: 'regional-elites-help', command: 'help elites', label: 'Read elite encounter help', description: 'Review the native elite guide’s command syntax and encounter rules.' },
].map(entry => ({ ...entry, category: 'Information', releaseStatus: ELITE_RELEASE_STATUS, caution: false, template: false }));

/** These commands take no target, contract ID, or action argument. */
export function eliteGuideCommand(command) {
  if (['elites', 'elite', 'help elites', 'help elite'].includes(command))
    return { ok: true, command };
  return { ok: false, error: 'Choose the elite guide or its native help.' };
}
