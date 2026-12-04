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

test('reveals a room on the exits line while the next stat prompt is missing or delayed', () => {
  const f = fixture();
  login(f.tracker, 'Explorer');
  f.tracker.sent('inventory'); // Several game commands may share one output flush.
  f.tracker.sent('e');
  for (const ch of 'You are carrying a lantern.\n' + road) f.tracker.receive(ch);
  assert.equal(f.latest().rooms[f.latest().current].name, 'Kings Road');
  assert.deepEqual(f.latest().links, [{from: 0, to: 1, direction: 'east'}]);
  f.tracker.sent('up');
  f.tracker.receive(prompt); // A delayed prompt for the room we already mapped.
  f.tracker.receive(loft);
  assert.equal(f.latest().rooms[f.latest().current].name, 'Watchtower');
  assert.deepEqual(f.latest().links.at(-1), {from: 1, to: 2, direction: 'up'});
});

test('maps multiple moves sharing one prompt, without mapping a clairvoyance view', () => {
  const f = fixture();
  f.tracker.receive('Please enter name: ');
  f.tracker.sent('Explorer');
  f.tracker.receive('Please enter password: ');
  f.tracker.sent('secret-pass', true);
  f.tracker.receive(square);
  assert.equal(f.latest().current, 0);
  f.tracker.sent('cast clairvoyance Friend');
  f.tracker.sent('e');
  f.tracker.sent('up');
  f.tracker.receive(loft + road + loft);
  assert.equal(f.latest().rooms[f.latest().current].name, 'Watchtower');
  assert.deepEqual(f.latest().links, [
    {from: 0, to: 1, direction: 'east'},
    {from: 1, to: 2, direction: 'up'},
  ]);
  f.tracker.receive(prompt);
  f.tracker.receive(square); // The server can move a following player without a command.
  assert.equal(f.latest().current, 0);
  assert.equal(f.latest().links.length, 2);
});

test('a dark arrival clears the marker before the prompt and reveals no unseen room', () => {
  const f = fixture();
  login(f.tracker, 'Explorer');
  f.tracker.sent('e');
  f.tracker.receive(road);
  f.tracker.sent('up');
  f.tracker.receive("It's too dark to see.\n");
  assert.equal(f.latest().current, null);
  assert.equal(f.latest().rooms.length, 2);
});

test('a blocked move and successful move sharing a packet use the successful direction', () => {
  const f = fixture();
  login(f.tracker, 'Explorer');
  f.tracker.sent('north');
  f.tracker.sent('east');
  f.tracker.receive("You can't go that way.\n" + road);
  assert.deepEqual(f.latest().links, [{from: 0, to: 1, direction: 'east'}]);
});

test('recognizes the live HUD and maps two Allakaren Circle rooms as soon as exits arrive', () => {
  const f = fixture();
  const hud = 'HP 14/14 | MP 5/5 | Breath 100/100: ';
  const styledHud = '\x1b[1;32mHP 14/14\x1b[0m | \x1b[1;34mMP 5/5\x1b[0m | \x1b[1;36mBreath --\x1b[0m: ';
  const room = (description, exits) =>
    '\n\rAllakaren Circle\n\r\n\r' + description + '\n\rObvious exits: ' + exits + '.\n\r';
  const eastern = room('You are on the eastern ridge of the Allakaren Circle in Oceancrest.', 'northwest, southwest, east');
  const northern = room('You are in the northern section of the strange Allakaren Circle.', 'north, southeast, southwest');
  const playerList = 'You see a laborer, a scribe.\n\r\n\r';
  const stream = chunk => { for (const ch of chunk) f.tracker.receive(ch); };

  f.tracker.receive('\x1b[36mPlease enter name: \x1b[0m');
  f.tracker.sent('Explorer');
  f.tracker.receive('\x1b[36mPlease enter password: \x1b[0m');
  f.tracker.sent('hidden-test-password', true);
  stream('\n\r' + hud); // Reconnect with no visible room in the signin response.
  assert.equal(f.latest().character, 'explorer');

  f.tracker.sent('look');
  stream(eastern);
  assert.equal(f.latest().current, 0);
  stream(playerList + hud);
  f.tracker.sent('nw');
  stream(northern); // The northwestern move updates before the next prompt.
  assert.deepEqual(f.latest().rooms.map(room => room.name), ['Allakaren Circle', 'Allakaren Circle']);
  assert.equal(f.latest().current, 1);
  assert.deepEqual(f.latest().links, [{from: 0, to: 1, direction: 'northwest'}]);

  stream(playerList + styledHud);
  f.tracker.sent('north');
  stream('Please wait 2 more seconds.\n\r' + styledHud);
  f.tracker.sent('se');
  stream(eastern);
  assert.equal(f.latest().current, 0);
  assert.deepEqual(f.latest().links.at(-1), {from: 1, to: 0, direction: 'southeast'});
  assert.equal(readExploration(f.storage, 'explorer').rooms.length, 2);
});
