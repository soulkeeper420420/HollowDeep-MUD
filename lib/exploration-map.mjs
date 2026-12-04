import { createAnsiParser } from './ansi-parser.mjs';

const storagePrefix = 'hollowdeep-exploration-v1:';
const directions = {
  n: 'north', ne: 'northeast', e: 'east', se: 'southeast', s: 'south',
  sw: 'southwest', w: 'west', nw: 'northwest', u: 'up', d: 'down',
};
export const offsets = {
  north: [0, -1], northeast: [1, -1], east: [1, 0], southeast: [1, 1],
  south: [0, 1], southwest: [-1, 1], west: [-1, 0], northwest: [-1, -1],
};
const vertical = new Set(['up', 'down']);
const standard = new Set(Object.values(directions));
const maxRooms = 4096;
const maxLinks = 16000;

function empty() { return { rooms: [], links: [] }; }
const cleanText = value => typeof value === 'string' && value.length <= 110 && !/[\x00-\x1f\x7f-\x9f]/.test(value);

export function readExploration(storage, character) {
  try {
    const raw = storage?.getItem(storagePrefix + character);
    if (!raw || raw.length > 3_000_000) return empty();
    const { rooms, links } = JSON.parse(raw);
    if (!Array.isArray(rooms) || rooms.length > maxRooms || !Array.isArray(links) || links.length > maxLinks ||
        !rooms.every(room => room && cleanText(room.name) && /^[a-f0-9]{16}$/.test(room.signature)) ||
        !links.every(link => link && Number.isInteger(link.from) && link.from >= 0 &&
          Number.isInteger(link.to) && link.to >= 0 && link.to < rooms.length && link.from < rooms.length &&
          link.from !== link.to && cleanText(link.direction)))
      return empty();
    return { rooms, links };
  } catch { return empty(); }
}

// Keep only a compact fingerprint of the visible room text in saved maps.
function signature(text) {
  let a = 2166136261, b = 2246822519;
  for (let i = 0; i < text.length; i++) {
    a = Math.imul(a ^ text.charCodeAt(i), 16777619);
    b = Math.imul(b ^ text.charCodeAt(i), 3266489917);
  }
  return (a >>> 0).toString(16).padStart(8, '0') + (b >>> 0).toString(16).padStart(8, '0');
}

function plain(frame) {
  return createAnsiParser().push(frame).map(token => token.text).join('');
}

export function parseVisibleRoom(frame) {
  const text = plain(frame);
  // The native renderer prints the room title, a blank line, description, then visible exits.
  const marker = /^Obvious exits: ([^\n]{1,512})\.[ \t]*$/m.exec(text);
  if (!marker) return null;
  const before = text.slice(0, marker.index);
  const colored = [...frame.matchAll(/\x1b\[36m([^\r\n\x1b]{1,110})\r?\n\r?\n/g)].at(-1);
  const heading = colored
    ? { name: colored[1], end: plain(frame.slice(0, colored.index + colored[0].length)).length }
    : (() => {
      const native = /(?:^|\n\n|^\n)([\p{L}\d][^\n]{0,109})\n\n/u.exec(before);
      return native ? { name: native[1], end: native.index + native[0].length } : null;
    })();
  if (!heading || heading.end > marker.index || !cleanText(heading.name.trim())) return null;
  const name = heading.name.trim();
  if (!name) return null;
  const description = before.slice(heading.end).trim().replace(/\s+/g, ' ');
  const exits = marker[1] === 'none' ? [] : marker[1].split(', ').map(exit => exit.trim().toLowerCase()).filter(cleanText);
  const nativeId = /^(\d+) - /.exec(name)?.[1];
  return {
    name: nativeId ? name.replace(/^\d+ - /, '') : name,
    signature: signature(nativeId ? 'room:' + nativeId : name + '\n' + description + (!description ? '\n' + exits.join(',') : '')),
    exits,
  };
}

function commandType(text, exits) {
  const command = text.trim().toLowerCase().replace(/\s+/g, ' ');
  if (command === 'look' || command === 'l') return { type: 'look' };
  if (/^(?:cast|cas|ca) (?:clairvoyance|scry)(?: |$)/.test(command)) return { type: 'remote' };
  if (command === 'flee' || /^(?:cast (?:teleport|word-of-recall)|(?:hdm goto|\*teleport|\*t))(?: |$)/.test(command))
    return { type: 'relocate' };
  const requested = command.replace(/^(?:go|sneak) /, '');
  const direction = Object.hasOwn(directions, requested) ? directions[requested] : requested;
  if (standard.has(direction) || exits.includes(direction)) return { type: 'move', direction };
  if (command.startsWith('go ') && requested.length <= 80) return {type: 'move', direction: requested};
  return { type: 'other' };
}

export function createExplorationTracker({ storage, onChange }) {
  let character = null;
  let requestedName = null;
  let askingName = false;
  let sawPassword = false;
  let current = null;
  let exits = [];
  let data = empty();
  let buffer = '';
  let roomSincePrompt = false;
  const queue = [];
  // The exits line completes a native room report. A prompt can arrive later,
  // be omitted, or serve several room reports sent in the same packet.
  const style = String.raw`(?:\x1b\[[\d;]*m)*`;
  const lineStart = String.raw`(?:^|[\r\n])${style}`;
  const stat = String.raw`-?\d+/\d+`;
  const hud = String.raw`${lineStart}HP ${stat}${style} \| ${style}MP ${stat}${style} \| ${style}Breath (?:${stat}|--)${style}: `;
  const boundary = new RegExp([
    String.raw`(?<report>${lineStart}Obvious exits: [^\r\n\x1b]{1,513}\.${style}[ \t]*\r?\n)`,
    String.raw`(?<dark>${lineStart}It's too dark to see\.\r?\n)`,
    String.raw`(?<denied>${lineStart}(?:You can't go that way|I don't see that exit|It's locked|You have to open it first|You must fly to get there|Off map in that direction|That room is full)\.\r?\n)`,
    hud,
    String.raw`\(-?\d+ H -?\d+ M\): |(?:^|[\r\n]): `,
  ].join('|'), 'g');

  function notify() { onChange({ character, rooms: data.rooms, links: data.links, current, exits }); }
  function forgetLocation() { current = null; exits = []; notify(); }
  function attachCharacter(frame) {
    if (!requestedName || !sawPassword || askingName || /Incorrect|Authentication failed/i.test(plain(frame))) return false;
    character = requestedName;
    data = readExploration(storage, character);
    return true;
  }
  function acceptRoom(room, action) {
    const before = current;
    const known = action.type === 'move' && before !== null
      ? data.links.find(link => link.from === before && link.direction === action.direction &&
          data.rooms[link.to].signature === room.signature) : null;
    let id = known?.to ?? -1;
    if (id < 0) {
      const same = data.rooms.findIndex((entry, index) => entry.signature === room.signature &&
        !(action.type === 'move' && index === before));
      if (same >= 0) id = same;
      else if (data.rooms.length < maxRooms) {
        id = data.rooms.length;
        data = { ...data, rooms: [...data.rooms, {name: room.name, signature: room.signature}] };
      } else { forgetLocation(); return; }
    }
    if (action.type === 'move' && before !== null && before !== id && !known && data.links.length < maxLinks) {
      // One observed destination per heading and source keeps old draft links from lying after a room edit.
      data = { ...data, links: [
        ...data.links.filter(link => link.from !== before || link.direction !== action.direction),
        { from: before, to: id, direction: action.direction },
      ] };
    }
    current = id;
    exits = room.exits;
    try { storage?.setItem(storagePrefix + character, JSON.stringify(data)); } catch {}
    notify();
  }

  return {
    sent(text, hidden = false) {
      if (!character && askingName && !hidden) {
        requestedName = /^[A-Za-z]{3,19}$/.test(text.trim()) ? text.trim().toLowerCase() : null;
        askingName = false;
        buffer = '';
        return;
      }
      if (character && !hidden) {
        if (queue.length >= 20) { queue.length = 0; buffer = ''; forgetLocation(); }
        queue.push(commandType(text, exits));
      }
    },
    receive(chunk) {
      if (typeof chunk !== 'string') return;
      buffer += chunk;
      const loginFrame = character ? '' : plain(buffer);
      if (/Please enter name: $/.test(loginFrame)) {
        askingName = true;
        requestedName = null;
        sawPassword = false;
        buffer = '';
        return;
      }
      if (/Please enter password: $|Choose a password[^\n]*: $/.test(loginFrame)) {
        sawPassword = true;
        buffer = '';
        return;
      }
      boundary.lastIndex = 0;
      let match;
      let start = 0;
      while ((match = boundary.exec(buffer))) {
        const frame = buffer.slice(start, match.index);
        start = boundary.lastIndex;
        if (match.groups.denied) {
          while (queue.length > 1 && queue[0].type === 'other') queue.shift();
          if (queue[0]?.type === 'move') { queue.shift(); roomSincePrompt = true; }
          continue;
        }
        if (match.groups.report || match.groups.dark) {
          const room = match.groups.report ? parseVisibleRoom(frame + match.groups.report) : null;
          if (!room && !match.groups.dark) continue;
          if (!character) {
            if (attachCharacter(frame)) {
              if (room) acceptRoom(room, {type: 'look'}); else notify();
            }
          } else {
            // Only commands capable of producing a room report can precede it
            // when the game flushes multiple responses with one prompt.
            while (queue.length > 1 && queue[0].type === 'other') queue.shift();
            const action = queue.shift();
            if (action?.type !== 'other' && action?.type !== 'remote' && !/Your mind begins to focus on /i.test(plain(frame))) {
              if (room) acceptRoom(room, action ?? {type: 'look'}); else forgetLocation();
            }
          }
          roomSincePrompt = true;
          continue;
        }
        if (!character) {
          if (attachCharacter(frame)) notify();
        } else if (!roomSincePrompt) {
          const action = queue.shift();
          if (action?.type === 'relocate' || /too dark to see|You're blind/i.test(plain(frame))) forgetLocation();
        }
        roomSincePrompt = false;
      }
      if (start) buffer = buffer.slice(start);
      if (buffer.length > 22000) { buffer = ''; queue.length = 0; roomSincePrompt = false; if (character) forgetLocation(); }
    },
  };
}

export function nearbyRooms(data, focus, radius = 3) {
  const neighbors = new Map();
  function connect(from, to, x, y) {
    const list = neighbors.get(from) ?? [];
    list.push({ to, x, y });
    neighbors.set(from, list);
  }
  for (const { from, to, direction } of data.links) {
    if (!Object.hasOwn(offsets, direction)) continue;
    const [x, y] = offsets[direction];
    connect(from, to, x, y);
    connect(to, from, -x, -y);
  }
  const rooms = [{ room: focus, x: 0, y: 0 }];
  const placed = new Set([focus]);
  const occupied = new Set(['0,0']);
  for (const tile of rooms) {
    for (const offset of neighbors.get(tile.room) ?? []) {
      const { to } = offset;
      if (placed.has(to)) continue;
      const x = tile.x + offset.x, y = tile.y + offset.y;
      const key = x + ',' + y;
      if (Math.abs(x) > radius || Math.abs(y) > radius || occupied.has(key)) continue;
      rooms.push({ room: to, x, y });
      placed.add(to);
      occupied.add(key);
    }
  }
  return rooms;
}

export const isVertical = direction => vertical.has(direction);
