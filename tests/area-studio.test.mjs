import assert from 'node:assert/strict';
import test from 'node:test';
import { linkedRooms, neighbor, newDraft, parseStudioDraft, placeRoom, reachableRooms, removeRoom, toggleExit, worldBuilderDraft } from '../lib/area-studio.mjs';

test('rooms and stairs create return exits, support walking, and can be removed cleanly', () => {
  const initial = newDraft();
  const hall = neighbor(initial.start, 'east');
  const loft = neighbor(hall, 'up');
  let draft = placeRoom(initial, hall, initial.start);
  draft = placeRoom(draft, loft, hall);
  assert.deepEqual(linkedRooms(draft, loft), [{ direction: 'down', target: hall }]);
  assert.deepEqual([...reachableRooms(draft)], [initial.start, hall, loft]);
  assert.deepEqual(Object.keys(initial.rooms), [initial.start]);
  assert.equal(toggleExit(draft, initial.start, loft), draft);
  assert.equal(removeRoom(draft, draft.start), draft);
  const removed = removeRoom(draft, hall);
  assert.deepEqual(removed.edges, []);
  assert.equal(reachableRooms(removed).size, 1);
});

test('invalid draft imports and unreachable areas cannot enter the export workflow', () => {
  const initial = newDraft();
  assert.throws(() => worldBuilderDraft(initial, 8900), /at least two/);
  const disconnected = placeRoom(initial, '2,0,0');
  assert.throws(() => worldBuilderDraft(disconnected, 8900), /Connect all rooms/);
  assert.throws(() => parseStudioDraft(JSON.stringify({...disconnected, edges:['0,0,0/2,0,0']})), /exit/);
  assert.throws(() => parseStudioDraft(JSON.stringify({...initial,start:'0,0,1'})), /starting room/);
  assert.throws(() => parseStudioDraft(JSON.stringify({...initial, rooms: {'0,0,0': {...initial.rooms['0,0,0'],name:'Bad\u0000name'}}})), /text/);
});

test('export numbers rooms from the start and transfers description and reciprocal exits', () => {
  let draft = placeRoom(newDraft(), '0,0,1', '0,0,0');
  draft = {...draft, start:'0,0,1'};
  draft.rooms[draft.start] = {...draft.rooms[draft.start],name:'Tower', description:'Stars glow overhead.', notes:'Private encounter notes'};
  assert.deepEqual(parseStudioDraft(JSON.stringify(draft)), draft);
  assert.throws(() => worldBuilderDraft(draft, 8999), /must fit/);
  const exported = worldBuilderDraft(draft, 10000);
  assert.equal(exported.format, 'hollowdeep-world-builder');
  assert.equal(exported.selected, 10000);
  assert.deepEqual(exported.plan.rooms, [
    { room_id: 10000, new_room: true, name: 'Tower', long_description: 'Stars glow overhead.', exits: [{direction:'down',destination:10001}] },
    { room_id: 10001, new_room: true, name: 'Entrance', long_description: '', exits: [{direction:'up',destination:10000}] },
  ]);
  assert(!JSON.stringify(exported).includes('Private encounter notes'));
});
