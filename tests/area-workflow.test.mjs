import assert from 'node:assert/strict';
import test from 'node:test';
import { initialWorkflow, transitionWorkflow, workflowView } from '../lib/area-workflow.mjs';
import { worldBuilderDraft } from '../lib/area-studio.mjs';

const builder = {id: 1, role: 'admin'};
const reviewer = {id: 2, role: 'admin'};
const walk = ['west', 'north', 'east', 'north', 'south', 'east', 'south', 'west'];
const time = '2026-12-09T00:00:00Z';

const step = (state, action, fields = {}, actor = builder) =>
  transitionWorkflow(state, {sequence: state.sequence, action, ...fields}, actor, time);

test('Kista walks both routes, reviews a saved revision, and publishes the same package to staging', () => {
  const initial = initialWorkflow();
  const draft = structuredClone(initial.draft);
  draft.rooms['0,-2,0'].description += ' A brass compass mark points to the trailhead.';
  const saved = step(initial, 'save', {draft});
  assert.equal(saved.revision, 2);
  assert.deepEqual(workflowView(saved).changes, ['Old Survey Lookout (0,-2,0) changed player description.']);
  const previewed = step(saved, 'preview', {commands: walk});
  assert.equal(previewed.checked.browserPlaytest.visitedRooms.length, 7);
  const reviewed = step(previewed, 'submit');
  const approved = step(reviewed, 'approve', {}, reviewer);
  assert.equal(workflowView(approved).release, undefined);
  const published = step(approved, 'publish', {}, reviewer);
  const result = workflowView(published);
  assert.equal(result.step, 'published');
  assert.deepEqual(result.release.package.draft, saved.draft);
  assert.deepEqual(result.release.package.native.plan.plan.rooms.map(room => room.room_id),
    [8940, 8941, 8942, 8943, 8944, 8945, 8946]);
  assert.deepEqual(published.history.map(event => [event.action, event.actor]), [
    ['save', 1], ['preview', 1], ['submit', 1], ['approve', 2], ['publish', 2],
  ]);
  assert.throws(() => step(published, 'save', {draft}), /Return this area/);
  const next = step(published, 'start', {}, reviewer);
  assert.equal(next.revision, 3);
  assert.equal(next.checked, null);
  assert.deepEqual(workflowView(next).release, result.release);
  const newDraft = step(next, 'save', {draft: {...next.draft, name: 'New Kista Expedition'}});
  assert.deepEqual(workflowView(newDraft).release, result.release);
});

test('permissions, stale writes, and unsafe or incomplete previews fail closed', () => {
  const state = initialWorkflow();
  assert.throws(() => step(state, 'approve'), /submitted/);
  assert.throws(() => step(state, 'publish'), /Approve the revision/);
  assert.throws(() => step(state, 'save', {draft: state.draft}, {id: 3, role: 'player'}), {status: 403});
  assert.throws(() => step(state, 'preview', {commands: walk, sequence: -1}), {status: 409});
  assert.throws(() => step(state, 'preview', {commands: ['look']}), /Walk through every room/);
  assert.throws(() => step(state, 'preview', {commands: ['north\rquit']}), /fresh preview/);
  const invalidDraft = structuredClone(state.draft);
  invalidDraft.edges.push('0,0,0/0,0,2');
  assert.throws(() => step(state, 'save', {draft: invalidDraft}), /exit is invalid/);
  const unreachable = structuredClone(state.draft);
  unreachable.edges = unreachable.edges.filter(edge => !edge.includes('0,-2,0'));
  const saved = step(state, 'save', {draft: unreachable});
  assert.throws(() => step(saved, 'preview', {commands: walk}), /unreachable/);
});

test('editing or reopening clears the previous preview and requires a fresh review', () => {
  const previewed = step(initialWorkflow(), 'preview', {commands: walk});
  assert.equal(step(previewed, 'save', {draft: previewed.draft}), previewed);
  const reviewed = step(previewed, 'submit');
  const reopened = step(reviewed, 'reopen', {}, reviewer);
  assert.equal(reopened.revision, reviewed.revision + 1);
  assert.deepEqual(workflowView(reopened).checked, []);
  assert.throws(() => step(reopened, 'submit'), /complete walkthrough/);
  const changed = {...previewed.draft, name: 'Kista Survey Expedition'};
  assert.equal(step(previewed, 'save', {draft: changed}).checked, null);
});

test('home district and public approach cannot be selected as draft export rooms', () => {
  for (const room of [2034, 8499, 8500, 8501, 8564])
    assert.throws(() => worldBuilderDraft(initialWorkflow().draft, room), /must fit/);
});

test('preview canonicalization excludes injected native room IDs, exits and traps', () => {
  const state = initialWorkflow();
  state.draft.rooms[state.draft.start].room_id = 8501;
  state.draft.rooms[state.draft.start].trap = {destination: 8502};
  state.draft.rooms[state.draft.start].exits = [{direction: 'residences', destination: 2034}];
  state.draft.selected = 8500;
  state.draft.native = {plan: {rooms: [{room_id: 8500}]}};
  const preview = step(state, 'preview', {commands: walk});
  assert.equal(preview.checked.native.plan.selected, 8940);
  assert.ok(preview.checked.native.plan.plan.rooms.every(room => room.room_id >= 8940 && room.room_id <= 8946));
  assert.ok(preview.checked.native.plan.plan.rooms.every(room => !('trap' in room)));
  assert.ok(preview.checked.native.plan.plan.rooms.flatMap(room => room.exits)
    .every(exit => exit.destination >= 8940 && exit.destination <= 8946));
  assert.equal('room_id' in preview.draft.rooms[preview.draft.start], false);
});

test('submit, approve and publish reject stale or poisoned cached review packages', () => {
  const preview = step(initialWorkflow(), 'preview', {commands: walk});
  const review = step(preview, 'submit');
  const approved = step(review, 'approve');
  const mutations = [
    ...[2034, 8499, 8500, 8501, 8564].map(id => state => {state.checked.native.plan.plan.rooms[0].room_id = id;}),
    state => {state.checked.native.plan.plan.rooms[0].exits.push({direction: 'home', destination: 8501});},
    state => {state.checked.native.plan.plan.rooms[0].trap = {destination: 8501};},
    state => {state.checked.native.plan.selected = 8500;},
    state => {state.checked.native.doorWork = [{rooms: [2034, 8500], state: 'closed'}];},
    state => {state.draft.name = 'Changed after walkthrough';},
    state => {state.checked.browserPlaytest.visitedRooms.push(state.draft.start);},
    state => {state.checked.browserPlaytest.visitedRooms[0] = 'foreign-room';},
    state => {state.checked = null;},
  ];
  for (const [base, action] of [[preview, 'submit'], [review, 'approve'], [approved, 'publish']])
    for (const mutate of mutations) {
      const changed = structuredClone(base);
      mutate(changed);
      assert.throws(() => step(changed, action), {status: 409}, action);
    }
});

test('download views validate cached previews and both latest and comparison releases', () => {
  const preview = step(initialWorkflow(), 'preview', {commands: walk});
  const invalid = structuredClone(preview);
  invalid.checked.native.plan.plan.rooms[0].room_id = 8500;
  assert.throws(() => workflowView(invalid), {status: 409});
  const published = step(step(step(preview, 'submit'), 'approve'), 'publish');
  const badLatest = structuredClone(published);
  badLatest.releases[0].package.native.plan.plan.rooms[0].exits.push({direction: 'residences', destination: 8500});
  assert.throws(() => workflowView(badLatest), {status: 409});
  const next = step(published, 'start');
  const again = step(step(step(step(next, 'preview', {commands: walk}), 'submit'), 'approve'), 'publish');
  const badPrior = structuredClone(again);
  badPrior.releases[0].package.native.plan.plan.rooms[0].trap = {destination: 8501};
  assert.throws(() => workflowView(badPrior), {status: 409});
});
