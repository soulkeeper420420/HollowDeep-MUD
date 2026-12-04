import { directions, edgeKey, linkedRooms, newDraft, parseStudioDraft, reachableRooms, worldBuilderDraft } from './area-studio.mjs';

const abbreviations = { n: 'north', e: 'east', s: 'south', w: 'west', u: 'up', d: 'down' };

/** @returns {ReturnType<typeof parseStudioDraft>} */
export function kistaDraft() {
  return {
    ...newDraft(),
    name: 'Kista Stables',
    rooms: {
      '0,0,0': {name: 'Kista Stable Lane', terrain: 'Settlement', description: 'Hoofprints cross the lane. The scent of fresh hay drifts from the stable yard to the north.', notes: 'Draft entrance. Staff will choose the live connection.'},
      '0,-1,0': {name: 'Kista Stables and Exercise Yard', terrain: 'Settlement', description: 'A trough stands in the middle of the yard. A low gate separates the yard from a row of stalls to the east.', notes: 'Live Kista is room 2002. First Horse purchase and rider-death recovery belong at Kista. This draft is a separate test layout.'},
      '1,-1,0': {name: 'Kista Horse Stalls', terrain: 'Settlement', description: 'Clean straw covers the floor. Leather tack hangs from pegs beside an empty stall.', notes: ''},
      '0,-2,0': {name: 'Kista Exercise Track', terrain: 'Forest', description: 'A packed-earth track curves beneath the trees, worn smooth by years of hoofbeats.', notes: 'Use this route to exercise mounted travel during the native playtest.'},
    },
    edges: ['0,-1,0/0,0,0', '0,-1,0/1,-1,0', '0,-1,0/0,-2,0'],
    doors: {'0,-1,0/1,-1,0': 'closed'},
  };
}

export function reviewIssues(draft) {
  const reachable = reachableRooms(draft);
  const issues = [];
  if (!draft.name.trim()) issues.push({message: 'Give the area a name.'});
  if (reachable.size < 2) issues.push({message: 'Connect at least two rooms for the playtest.'});
  for (const [key, room] of Object.entries(draft.rooms)) {
    const name = room.name.trim() || 'Unnamed room';
    if (!reachable.has(key)) issues.push({key, message: `${name} is unreachable from the start.`});
    if (!/^[ -~]{1,79}$/.test(room.name.trim())) issues.push({key, message: `${name} needs a name with 1–79 printable ASCII characters.`});
    if (!room.description.trim()) issues.push({key, message: `${name} needs a player description.`});
    if (new TextEncoder().encode(room.description).length > 4096) issues.push({key, message: `${name} exceeds the native description byte limit.`});
  }
  return issues;
}

export function startPlaytest(draft) {
  return { current: draft.start, visited: [draft.start], links: [], doors: {}, message: '' };
}

export function playtestDoor(draft, session, target) {
  // Mordor tracks door state independently on each exit record.
  return session.doors[session.current + '/' + target] ?? draft.doors?.[edgeKey(session.current, target)];
}

export function playtestCommand(draft, session, command) {
  const [action, argument, ...extra] = command.trim().toLowerCase().split(/\s+/);
  if ((action === 'look' || action === 'l') && !argument) return {...session, message: ''};
  const verb = argument ? action : 'go';
  const word = argument || action;
  const direction = Object.hasOwn(abbreviations, word) ? abbreviations[word] : word;
  if (!Object.hasOwn(directions, direction) || !['go', 'open', 'close'].includes(verb) || extra.length)
    return {...session, message: 'Try look, a direction, or open east.'};

  const route = linkedRooms(draft, session.current).find(exit => exit.direction === direction);
  if (!route) return {...session, message: 'There is no exit in that direction.'};
  const door = session.current + '/' + route.target;
  const state = playtestDoor(draft, session, route.target);
  if (verb === 'open' || verb === 'close') {
    if (!state) return {...session, message: 'There is no door in that direction.'};
    const next = verb === 'open' ? 'open' : 'closed';
    return {...session, doors: {...session.doors, [door]: next}, message: `The ${direction} door is now ${next}.`};
  }
  if (state === 'closed') return {...session, message: `The ${direction} door is closed. Try open ${direction}.`};
  const visited = session.visited.includes(route.target) ? session.visited : [...session.visited, route.target];
  const from = visited.indexOf(session.current);
  const to = visited.indexOf(route.target);
  const links = session.links.some(link => link.from === from && link.to === to && link.direction === direction)
    ? session.links : [...session.links, {from, to, direction}];
  return {...session, current: route.target, visited, links, message: ''};
}

export function playtestMap(draft, session) {
  return {
    character: 'area-playtest', current: session.visited.indexOf(session.current),
    rooms: session.visited.map(key => ({name: draft.rooms[key].name || 'Unnamed room', signature: key})),
    links: session.links, exits: linkedRooms(draft, session.current).map(({direction}) => direction),
  };
}

export function staffReviewPackage(draft, testedRooms, firstId) {
  const snapshot = parseStudioDraft(JSON.stringify(draft));
  const issues = reviewIssues(snapshot);
  if (issues.length) throw new Error(issues[0].message);
  if (Object.keys(snapshot.rooms).some(key => !testedRooms.includes(key)))
    throw new Error('Walk through every room in this draft before downloading it for staff review.');
  const needsNativeDoors = Object.keys(snapshot.doors ?? {}).length > 0;
  // Native World Builder accepts room links and placements, but has no fields for new doors.
  const {doors, ...nativeDraft} = snapshot;
  const plan = worldBuilderDraft(nativeDraft, firstId);
  const keys = [snapshot.start, ...Object.keys(snapshot.rooms).filter(key => key !== snapshot.start)];
  return {
    format: 'hollowdeep-area-staff-review', version: 1,
    draft: snapshot,
    browserPlaytest: {visitedRooms: testedRooms},
    native: {plan, ...(needsNativeDoors ? {doorWork: Object.entries(doors).map(([link, state]) => {
      return {rooms: link.split('/').map(key => firstId + keys.indexOf(key)), state};
    })} : {})},
  };
}

export function compareRoomDrafts(baseline, draft) {
  const changes = [];
  if (baseline.name !== draft.name) changes.push(`Area renamed from ${baseline.name} to ${draft.name}.`);
  if (baseline.start !== draft.start) changes.push(`Starting room changed to ${draft.rooms[draft.start].name}.`);
  for (const key of new Set([...Object.keys(baseline.rooms), ...Object.keys(draft.rooms)])) {
    const previous = baseline.rooms[key];
    const current = draft.rooms[key];
    if (!previous || !current) {
      changes.push(`${(current ?? previous).name} (${key}) was ${current ? 'added' : 'removed'}.`);
      continue;
    }
    const fields = [];
    for (const [field, label] of [['name', 'name'], ['terrain', 'terrain'], ['description', 'player description'], ['notes', 'builder notes']]) {
      if (previous[field] !== current[field]) fields.push(label);
    }
    if (JSON.stringify(previous.npcs ?? []) !== JSON.stringify(current.npcs ?? [])) fields.push('NPCs');
    const routes = (area) => linkedRooms(area, key).map(({direction, target}) =>
      [direction, target, area.doors?.[edgeKey(key, target)]]);
    if (JSON.stringify(routes(baseline)) !== JSON.stringify(routes(draft))) fields.push('exits or doors');
    if (fields.length) changes.push(`${current.name} (${key}) changed ${fields.join(', ')}.`);
  }
  return changes;
}
