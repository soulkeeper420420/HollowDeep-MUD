/** Read-only commands shared by the field guide and command palette. */
export const hunterCommands = [
  ['hquest journal', 'Open your quest journal', 'Review all four Chronicles and the Kista Expedition.'],
  ['hquest journal active', 'Track accepted quests', 'See unfinished objectives, including quests ready to claim.'],
  ['hquest journal ready', 'Find claimable badges', 'Check which quests are ready and how to claim each badge.'],
  ['hquest journal available', 'Find new quests', 'See which adventures you can still accept.'],
  ['hquest journal completed', 'Review earned badges', 'Look back at completed quests and their honors.'],
  ['bounty brownhaven', 'Brownhaven board', 'Check the Town Square posting and local gear progress.'],
  ['bounty oceancrest', 'Oceancrest board', 'Check the Memorial Fountain posting and local gear progress.'],
  ['bounty kista', 'Kista board', 'Check the Stables and Exercise Yard posting and local gear progress.'],
  ['bounty guild', 'Hunter’s Guild', 'Review your charter, regional seals, trophies and next assignment.'],
  ['bounty elite', 'Elite hunts', 'Find this week’s boss and check your weekly trophies.'],
  ['bounty history', 'Review bounty history', 'Read your last five claims and lifetime total.'],
].map(([command, label, description]) => ({
  id: command.replaceAll(' ', '-'), command, label, description,
  releaseStatus: 'live', template: false, caution: false,
  category: command.startsWith('hquest ') ? 'Chronicles' : 'Bounties',
}));
