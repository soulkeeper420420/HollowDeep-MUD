import assert from 'node:assert/strict';
import { test } from 'node:test';
import { parseStudioDraft, removeRoom, toggleExit, worldBuilderDraft } from '../lib/area-studio.mjs';
import { compareRoomDrafts, kistaDraft, playtestCommand, playtestDoor, playtestMap, reviewIssues, staffReviewPackage, startPlaytest } from '../lib/studio-playtest.mjs';

const yard = '0,-1,0';
const stalls = '1,-1,0';
const gate = '0,-1,0/1,-1,0';

test('Kista playtest reveals rooms on movement and tracks the native door state on each side', () => {
  const draft = parseStudioDraft(JSON.stringify(kistaDraft()));
  const initial = startPlaytest(draft);
  assert.equal(playtestMap(draft, initial).rooms.length, 1);
  const arrival = playtestCommand(draft, initial, 'n');
  assert.equal(arrival.current, yard);
  const blocked = playtestCommand(draft, arrival, 'east');
  assert.match(blocked.message, /door is closed/);
  assert.equal(playtestMap(draft, blocked).rooms.length, 2);
  const opened = playtestCommand(draft, blocked, 'open e');
  const inside = playtestCommand(draft, opened, 'east');
  assert.equal(inside.current, stalls);
  assert.deepEqual(playtestMap(draft, inside).links.at(-1), {from: 1, to: 2, direction: 'east'});
  assert.equal(playtestDoor(draft, inside, yard), 'closed');
  assert.equal(playtestCommand(draft, inside, 'w').current, stalls);
  const westOpened = playtestCommand(draft, inside, 'open west');
  const returned = playtestCommand(draft, westOpened, 'w');
  assert.equal(returned.current, yard);
  const eastClosed = playtestCommand(draft, returned, 'close east');
  assert.equal(playtestCommand(draft, eastClosed, 'e').current, yard);
  assert.equal(playtestDoor(draft, {...eastClosed, current: stalls}, yard), 'open');
  assert.equal(playtestDoor(draft, {...startPlaytest(draft), current: yard}, stalls), 'closed');
  assert.equal(draft.doors[gate], 'closed');
});

test('staff packet preserves doors, visited rooms and native NPC placements', () => {
  const draft = kistaDraft();
  draft.rooms[yard].npcs = [{name: 'Test groom', id: 105, count: 2, respawn: 60}];
  assert.throws(() => staffReviewPackage(draft, [draft.start], 8910), /every room/);
  let session = startPlaytest(draft);
  for (const command of ['north', 'north', 'south', 'open east', 'east'])
    session = playtestCommand(draft, session, command);
  const review = staffReviewPackage(draft, session.visited, 8910);
  assert.deepEqual(review.draft, draft);
  assert.deepEqual(review.native.doorWork, [{rooms: [8911, 8912], state: 'closed'}]);
  assert.deepEqual(review.native.plan.plan.rooms[1].monsters, [{id: 105, count: 2, respawn: 60}]);
  assert.throws(() => worldBuilderDraft(draft, 8910), /cannot represent doors/);
  assert.throws(() => staffReviewPackage(draft, session.visited, 8998), /must fit/);
});

test('review finds invalid room text and reports topology, door and NPC changes', () => {
  const original = kistaDraft();
  const changed = structuredClone(original);
  changed.rooms[yard].description = '';
  changed.rooms[yard].npcs = [{name: 'Groom', id: 999, count: 2, respawn: 60}];
  changed.doors[gate] = 'open';
  assert.match(reviewIssues(changed)[0].message, /description/);
  assert.deepEqual(compareRoomDrafts(original, changed), [
    'Kista Stables and Exercise Yard (0,-1,0) changed player description, NPCs, exits or doors.',
    'Kista Horse Stalls (1,-1,0) changed exits or doors.',
  ]);
  const unlinked = toggleExit(changed, yard, stalls);
  assert.equal(unlinked.doors[gate], undefined);
  assert.equal(removeRoom(changed, stalls).doors[gate], undefined);
  assert.throws(() => parseStudioDraft(JSON.stringify({...unlinked, doors: changed.doors})), /door needs a valid room link/);
  changed.rooms[yard].npcs.push({name: 'Duplicate', id: 999, count: 1, respawn: 60});
  assert.throws(() => parseStudioDraft(JSON.stringify(changed)), /NPC placement is invalid or duplicated/);
});
