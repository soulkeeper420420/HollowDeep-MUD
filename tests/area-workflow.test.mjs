import assert from 'node:assert/strict';
import test from 'node:test';
import { initialWorkflow, transitionWorkflow, workflowView } from '../lib/area-workflow.mjs';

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
