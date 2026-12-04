export const storageKey = 'hollowdeep-area-studio-v1';
export const radius = 3;
export const floorLimit = 2;
export const roomLimit = 50;
export const directions = {
  north: [0, -1, 0], east: [1, 0, 0], south: [0, 1, 0],
  west: [-1, 0, 0], up: [0, 0, 1], down: [0, 0, -1],
};
export const terrains = ['Stone', 'Forest', 'Water', 'Cavern', 'Ruin', 'Settlement'];

export const roomKey = (x, y, z) => [x, y, z].join(',');
export const position = key => key.split(',').map(Number);
export const withinMap = ([x, y, z]) => Math.abs(x) <= radius && Math.abs(y) <= radius && Math.abs(z) <= floorLimit;
export const neighbor = (key, direction) => roomKey(...position(key).map((value, i) => value + directions[direction][i]));
export const edgeKey = (a, b) => [a, b].sort().join('/');
const validKey = key => typeof key === 'string' && /^-?[0-3],-?[0-3],-?[0-2]$/.test(key) &&
  roomKey(...position(key)) === key;
export const npcSlotLimit = 10;
const newRoom = name => ({ name, terrain: 'Stone', description: '', notes: '' });

export function newDraft() {
  return {
    format: 'hollowdeep-area-studio', version: 1, name: 'Unnamed area', start: '0,0,0',
    rooms: {'0,0,0': newRoom('Entrance')}, edges: [],
  };
}

export function roomsConnected(draft, a, b) {
  return draft.edges.includes(edgeKey(a, b));
}

export function linkedRooms(draft, key) {
  return Object.keys(directions).flatMap(direction => {
    const target = neighbor(key, direction);
    return roomsConnected(draft, key, target) ? [{ direction, target }] : [];
  });
}

export function placeRoom(draft, key, from) {
  if (!validKey(key) || draft.rooms[key] || Object.keys(draft.rooms).length >= roomLimit) return draft;
  const next = { ...draft, rooms: { ...draft.rooms, [key]: newRoom('New room') } };
  return from ? toggleExit(next, from, key) : next;
}

export function toggleExit(draft, a, b) {
  if (!draft.rooms[a] || !draft.rooms[b] || !Object.keys(directions).some(dir => neighbor(a, dir) === b))
    return draft;
  const edge = edgeKey(a, b);
  return {
    ...draft,
    edges: draft.edges.includes(edge) ? draft.edges.filter(value => value !== edge) : [...draft.edges, edge],
    ...(draft.doors ? {doors: Object.fromEntries(Object.entries(draft.doors).filter(([key]) => key !== edge))} : {}),
  };
}

export function removeRoom(draft, key) {
  if (!draft.rooms[key] || key === draft.start) return draft;
  const rooms = { ...draft.rooms };
  delete rooms[key];
  const edges = draft.edges.filter(edge => !edge.split('/').includes(key));
  return {
    ...draft, rooms, edges,
    ...(draft.doors ? {doors: Object.fromEntries(edges.filter(edge => draft.doors[edge]).map(edge => [edge, draft.doors[edge]]))} : {}),
  };
}

export function reachableRooms(draft) {
  const reached = new Set([draft.start]);
  const queue = [draft.start];
  for (const room of queue) {
    for (const {target} of linkedRooms(draft, room)) {
      if (reached.has(target)) continue;
      reached.add(target);
      queue.push(target);
    }
  }
  return reached;
}

export function parseStudioDraft(text) {
  if (text.length > 500_000) throw new Error('The file is too large for an area draft.');
  const draft = JSON.parse(text);
  const required = (condition, message) => { if (!condition) throw new Error(message); };
  const validText = (value, max) => typeof value === 'string' && value.length <= max && value.isWellFormed() &&
    !/[\u0000-\u0009\u000b-\u001f\u007f-\u009f]/u.test(value);
  required(draft?.format === 'hollowdeep-area-studio' && draft.version === 1 &&
    validText(draft.name, 80) && draft.rooms && !Array.isArray(draft.rooms) && typeof draft.rooms === 'object' &&
    Array.isArray(draft.edges), 'Choose a HollowDeep Area Studio draft.');
  const keys = Object.keys(draft.rooms);
  required(keys.length > 0 && keys.length <= roomLimit && keys.includes(draft.start) && keys.every(validKey),
    'The room layout or starting room is invalid.');
  const rooms = Object.fromEntries(keys.map(key => {
    const room = draft.rooms[key];
    required(room && validText(room.name, 79) && !room.name.includes('\n') &&
      terrains.includes(room.terrain) && validText(room.description, 1800) &&
      validText(room.notes, 1200), 'A room contains invalid text or terrain.');
    let npcs;
    if (room.npcs !== undefined) {
      required(Array.isArray(room.npcs) && room.npcs.length <= npcSlotLimit, 'A room has too many NPC placements.');
      const ids = new Set();
      let count = 0;
      npcs = room.npcs.map(npc => {
        required(npc && validText(npc.name, 79) && npc.name.trim() && !npc.name.includes('\n') &&
          Number.isInteger(npc.id) && npc.id >= 1 && npc.id <= 999 && !ids.has(npc.id) &&
          Number.isInteger(npc.count) && npc.count >= 1 && npc.count <= npcSlotLimit &&
          Number.isInteger(npc.respawn) && npc.respawn >= 1 && npc.respawn <= 86400, 'An NPC placement is invalid or duplicated.');
        ids.add(npc.id);
        count += npc.count;
        return {name: npc.name, id: npc.id, count: npc.count, respawn: npc.respawn};
      });
      required(count <= npcSlotLimit, 'A room has too many NPC spawn slots.');
    }
    return [key, {name: room.name, terrain: room.terrain, description: room.description, notes: room.notes, ...(npcs?.length ? {npcs} : {})}];
  }));
  const edges = new Set();
  for (const edge of draft.edges) {
    required(typeof edge === 'string', 'An exit has an invalid format.');
    const [a, b, extra] = edge.split('/');
    required(!extra && rooms[a] && rooms[b] && edge === edgeKey(a, b) && !edges.has(edge) &&
      Object.keys(directions).some(dir => neighbor(a, dir) === b), 'An exit is invalid or duplicated.');
    edges.add(edge);
  }
  /** @type {Record<string, "open" | "closed">} */
  const doors = {};
  if (draft.doors !== undefined) {
    required(draft.doors && !Array.isArray(draft.doors) && typeof draft.doors === 'object', 'The door list is invalid.');
    for (const [edge, kind] of Object.entries(draft.doors)) {
      required(edges.has(edge) && (kind === 'open' || kind === 'closed'), 'A door needs a valid room link and starting state.');
      doors[edge] = kind === 'open' ? 'open' : 'closed';
    }
  }
  return {
    format: draft.format, version: 1, name: draft.name, start: draft.start, rooms, edges: [...edges],
    ...(Object.keys(doors).length ? {doors} : {}),
  };
}

export function worldBuilderDraft(draft, firstId) {
  draft = parseStudioDraft(JSON.stringify(draft));
  if (Object.keys(draft.doors ?? {}).length)
    throw new Error('The native World Builder export cannot represent doors. Download the staff review package to include them.');
  const keys = [draft.start, ...Object.keys(draft.rooms).filter(key => key !== draft.start)];
  if (keys.length < 2) throw new Error('Add at least two rooms before exporting to World Builder.');
  if (reachableRooms(draft).size !== keys.length) throw new Error('Connect all rooms to the starting room before exporting.');
  const last = firstId + keys.length - 1;
  if (!Number.isInteger(firstId) || !((firstId >= 8900 && last <= 8999) || (firstId >= 10000 && last <= 15999)))
    throw new Error('The rooms must fit within 8900–8999 or 10000–15999 in extended mode.');
  const ids = Object.fromEntries(keys.map((key, i) => [key, firstId + i]));
  const rooms = keys.map(key => {
    const room = draft.rooms[key];
    if (!/^[ -~]{1,79}$/.test(room.name.trim()))
      throw new Error('Room names need 1–79 printable ASCII characters for World Builder.');
    if (new TextEncoder().encode(room.description).length > 4096)
      throw new Error('A room description exceeds World Builder’s 4,096-byte limit.');
    return {
      room_id: ids[key], new_room: true, name: room.name.trim(), long_description: room.description,
      exits: linkedRooms(draft, key).map(({direction, target}) => ({ direction, destination: ids[target] })),
      ...(room.npcs?.length ? {monsters: room.npcs.map(({id, count, respawn}) => ({id, count, respawn}))} : {}),
    };
  });
  return {
    format: 'hollowdeep-world-builder', version: 1, name: draft.name.trim() || 'Unnamed area',
    plan: { rooms }, selected: firstId,
  };
}
