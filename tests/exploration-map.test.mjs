import assert from 'node:assert/strict';
import test from 'node:test';
import { createExplorationTracker, nearbyRooms, parseVisibleRoom, readExploration } from '../lib/exploration-map.mjs';

const prompt = '(12 H 7 M): ';
const square = '\r\nTown Square\r\n\r\nA fountain runs here.\r\nObvious exits: east, north.\r\n';
const road = '\n\x1b[36mKings Road\n\n\x1b[37mA narrow road under the sky.\n\x1b[32mObvious exits: west, up.\n\x1b[37m';
const loft = '\nWatchtower\n\nA ladder hangs below.\nObvious exits: down.\n';
const memory = () => {
  const entries = new Map();
  return { getItem: key => entries.get(key), setItem: (key, value) => entries.set(key, value) };
};
function fixture(storage = memory()) {
  const snapshots = [];
  const tracker = createExplorationTracker({ storage, onChange: map => snapshots.push(map) });
  return { snapshots, tracker, storage, latest: () => snapshots.at(-1) };
}
function login(tracker, character, report = square) {
  tracker.receive('Please enter na');
  tracker.receive('me: ');
  tracker.sent(character);
  tracker.receive('Please enter password: ');
  tracker.sent('secret-pass', true);
  const response = report + prompt;
  for (const ch of response) tracker.receive(ch);
}
function command(tracker, input, output) {
  tracker.sent(input);
  tracker.receive(output + prompt);
}
test('maps native plain and fragmented ANSI output without exposing destinations from exit names', () => {
  const f = fixture();
  login(f.tracker, 'Explorer');
  assert.equal(f.latest().character, 'explorer');
  assert.deepEqual(f.latest().rooms.map(room => room.name), ['Town Square']);
  assert.deepEqual(f.latest().exits, ['east', 'north']);
  assert.equal(f.latest().links.length, 0);

  command(f.tracker, 'n', 'There is no exit in that direction.\r\n');
  assert.equal(f.latest().rooms.length, 1);
  f.tracker.sent('e');
  for (const ch of road + prompt) f.tracker.receive(ch);
  assert.deepEqual(f.latest().links, [{from: 0, to: 1, direction: 'east'}]);
  assert.deepEqual(nearbyRooms(f.latest(), 1), [{room:1,x:0,y:0},{room:0,x:-1,y:0}]);

  command(f.tracker, 'up', loft);
  assert.equal(f.latest().rooms[f.latest().current].name, 'Watchtower');
  assert.deepEqual(f.latest().links.at(-1), {from:1,to:2,direction:'up'});
  assert.deepEqual(nearbyRooms(f.latest(), 2), [{room:2,x:0,y:0}]);
  command(f.tracker, 'down', road);
  command(f.tracker, 'west', square);
  assert.equal(f.latest().rooms.length, 3);
  assert.equal(f.latest().current, 0);
});

test('reloads a character map independently and ignores failed login, distant views and darkness', () => {
  const f = fixture();
  login(f.tracker, 'Explorer');
  command(f.tracker, 'east', road);
  command(f.tracker, 'cast scry someone', loft);
  assert.equal(f.latest().rooms.length, 2);
  command(f.tracker, 'up', "It's too dark to see.\n");
  assert.equal(f.latest().current, null);
  assert.equal(f.latest().rooms.length, 2);

  const other = fixture(f.storage);
  login(other.tracker, 'Newplayer');
  assert.equal(other.latest().rooms.length, 1);
  assert.equal(readExploration(f.storage, 'explorer').rooms.length, 2);

  const replay = fixture(f.storage);
  login(replay.tracker, 'EXPLORER', road);
  assert.equal(replay.latest().rooms.length, 2);
  assert.equal(replay.latest().current, 1);
  assert(!JSON.stringify(replay.latest()).includes('secret-pass'));
  const denied = fixture(f.storage);
  denied.tracker.receive('Please enter name: ');
  denied.tracker.sent('Explorer');
  denied.tracker.receive('Please enter password: ');
  denied.tracker.sent('incorrect', true);
  denied.tracker.receive('Incorrect.\n');
  assert.equal(denied.snapshots.length, 0);
});

test('identical adjacent encounters do not collapse into the room the player just left', () => {
  const f = fixture();
  login(f.tracker, 'Explorer', square);
  command(f.tracker, 'e', square);
  assert.equal(f.latest().rooms.length, 2);
  command(f.tracker, 'w', square);
  assert.equal(f.latest().rooms.length, 2);
  assert.equal(f.latest().current, 0);
  assert.equal(parseVisibleRoom("You're blind!\nIt's too dark to see.\n"), null);
  assert.equal(parseVisibleRoom('Someone says, "Obvious exits: north."\n'), null);
});

test('ordinary creation prompts do not impersonate an authenticated character', () => {
  const f = fixture();
  f.tracker.receive('Please enter name: ');
  f.tracker.sent('Newplayer');
  f.tracker.receive('Newplayer? Did I get that right? ');
  f.tracker.sent('y');
  f.tracker.receive('Choose one:\n: ');
  assert.equal(f.snapshots.length, 0);
  f.tracker.receive('Choose a password (up to 14 chars): ');
  f.tracker.sent('secret-pass', true);
  f.tracker.receive(square + prompt);
  assert.equal(f.latest().character, 'newplayer');
});
