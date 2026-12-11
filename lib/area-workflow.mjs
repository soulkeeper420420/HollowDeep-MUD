import { newDraft, parseStudioDraft } from './area-studio.mjs';
import { compareRoomDrafts, playtestCommand, staffReviewPackage, startPlaytest } from './studio-playtest.mjs';

const stagingRoom = 8940;
export const maxWalkCommands = 200;

export class WorkflowError extends Error {
  constructor(message, status = 422) {
    super(message);
    this.status = status;
  }
}

function requireStep(condition, message, status = 422) {
  if (!condition) throw new WorkflowError(message, status);
}

// Regenerate the only publishable native package from the canonical draft.
// Cached review state must not supply room IDs, external exits or trap fields.
function checkedPackage(draft, checked) {
  const message = 'This checked area package has changed. Record a fresh walkthrough before continuing.';
  try {
    requireStep(checked && typeof checked === 'object' && !Array.isArray(checked), message, 409);
    const snapshot = parseStudioDraft(JSON.stringify(draft));
    const keys = Object.keys(snapshot.rooms);
    const visited = checked.browserPlaytest?.visitedRooms;
    requireStep(Array.isArray(visited) && visited.length <= keys.length &&
      new Set(visited).size === visited.length && visited.every(key => typeof key === 'string' && keys.includes(key)),
    message, 409);
    const expected = staffReviewPackage(snapshot, visited, stagingRoom);
    requireStep(JSON.stringify(checked) === JSON.stringify(expected), message, 409);
    return expected;
  } catch (error) {
    if (error instanceof WorkflowError) throw error;
    throw new WorkflowError(message, 409);
  }
}

function checkedRelease(release) {
  requireStep(release && typeof release === 'object' && Number.isSafeInteger(release.revision) &&
    release.revision > 0, 'The stored release is invalid. Return it for staff review.', 409);
  return {...release, package: checkedPackage(release.package?.draft, release.package)};
}

export function kistaExpeditionDraft() {
  return parseStudioDraft(JSON.stringify({
    ...newDraft(),
    name: 'Kista Expedition',
    rooms: {
      '0,0,0': {name: 'Kista Expedition Trailhead', terrain: 'Settlement',
        description: 'A board beside the stable road asks travelers to find a missing survey pennant at the old lookout. Follow the ridge west or the stream east.', notes: 'Private expedition starting point. A connection to live Kista needs a separate world release.'},
      '0,-1,0': {name: 'Split Cairn', terrain: 'Forest',
        description: 'Two rough-cut stones mark the junction. Either path circles back here, and a worn track runs north to the lookout.', notes: ''},
      '-1,0,0': {name: 'Heather Ridge Path', terrain: 'Forest',
        description: 'The dry ridge gives a clear view of the lookout. Follow the heather north to the cairn path.', notes: ''},
      '-1,-1,0': {name: 'Ridge Waymarker', terrain: 'Ruin',
        description: 'The faded survey mark on a cairn points east toward the lookout path.', notes: ''},
      '1,0,0': {name: 'Kista Stream Bank', terrain: 'Water',
        description: 'Water slips over flat stones. A firm path follows the bank north.', notes: ''},
      '1,-1,0': {name: 'Willow Bank', terrain: 'Forest',
        description: 'A tangle of willow roots gives way to a dry path west toward the split cairn.', notes: ''},
      '0,-2,0': {name: 'Old Survey Lookout', terrain: 'Ruin',
        description: 'A green survey pennant has snagged on the old lookout rail. The ridge and stream paths are both visible below.', notes: 'Walkthrough objective for this pilot. Item recovery and rewards require a separate quest implementation.'},
    },
    edges: [
      '-1,0,0/0,0,0', '-1,-1,0/-1,0,0', '-1,-1,0/0,-1,0',
      '0,0,0/1,0,0', '1,-1,0/1,0,0', '0,-1,0/1,-1,0', '0,-1,0/0,-2,0',
    ],
  }));
}

export function initialWorkflow() {
  return {sequence: 0, revision: 1, step: 'draft', draft: kistaExpeditionDraft(), checked: null, history: [], releases: []};
}

export function workflowView(state) {
  const checked = state.checked == null ? null : checkedPackage(state.draft, state.checked);
  const latest = state.releases.length ? checkedRelease(state.releases.at(-1)) : undefined;
  const priorRecord = latest?.revision === state.revision ? state.releases.at(-2) : latest;
  const prior = priorRecord ? checkedRelease(priorRecord) : undefined;
  return {
    sequence: state.sequence, revision: state.revision, step: state.step, draft: state.draft,
    checked: checked?.browserPlaytest.visitedRooms ?? [],
    changes: compareRoomDrafts(prior?.package.draft ?? kistaExpeditionDraft(), state.draft),
    history: state.history,
    ...(latest ? {release: latest} : {}),
  };
}

export function transitionWorkflow(state, request, actor, time) {
  requireStep(Number.isSafeInteger(actor?.id) && actor.id > 0 && actor.role === 'admin',
    'Administrator access is required.', 403);
  requireStep(request && typeof request === 'object' && !Array.isArray(request), 'Choose a workflow action.');
  requireStep(request.sequence === state.sequence, 'This area changed in another session. Refresh it before continuing.', 409);
  const action = request.action;
  let next;

  switch (action) {
    case 'save': {
      requireStep(state.step === 'draft' || state.step === 'previewed',
        'Return this area to draft before saving edits.', 409);
      const draft = parseStudioDraft(JSON.stringify(request.draft ?? null));
      if (JSON.stringify(draft) === JSON.stringify(state.draft)) return state;
      next = { ...state, draft, revision: state.revision + 1, step: 'draft', checked: null };
      break;
    }
    case 'preview': {
      requireStep(state.step === 'draft' || state.step === 'previewed', 'Return this area to draft before previewing it.', 409);
      const commands = request.commands;
      requireStep(Array.isArray(commands) && commands.length > 0 && commands.length <= maxWalkCommands &&
        commands.every(command => typeof command === 'string' && /^[ -~]{1,80}$/.test(command)),
      'Open a fresh preview and walk through the area before recording it.');
      const draft = parseStudioDraft(JSON.stringify(state.draft));
      const walk = commands.reduce((session, command) => playtestCommand(draft, session, command),
        startPlaytest(draft));
      next = { ...state, draft, step: 'previewed', checked: staffReviewPackage(draft, walk.visited, stagingRoom) };
      break;
    }
    case 'submit':
      requireStep(state.step === 'previewed', 'Record a complete walkthrough before submitting.', 409);
      next = { ...state, step: 'review', checked: checkedPackage(state.draft, state.checked) };
      break;
    case 'approve':
      requireStep(state.step === 'review', 'Only a submitted revision can be approved.', 409);
      next = { ...state, step: 'approved', checked: checkedPackage(state.draft, state.checked) };
      break;
    case 'publish':
      requireStep(state.step === 'approved', 'Approve the revision before publishing it to staging.', 409);
      next = { ...state, step: 'published', checked: checkedPackage(state.draft, state.checked),
        releases: [...state.releases, {revision: state.revision, package: checkedPackage(state.draft, state.checked)}] };
      break;
    case 'start':
      requireStep(state.step === 'published', 'Publish this revision before starting the next one.', 409);
      next = { ...state, revision: state.revision + 1, step: 'draft', checked: null };
      break;
    case 'reopen':
      requireStep(['previewed', 'review', 'approved'].includes(state.step), 'This revision cannot be returned to draft.', 409);
      next = { ...state, revision: state.revision + 1, step: 'draft', checked: null };
      break;
    default:
      throw new WorkflowError('Choose a workflow action.', 400);
  }
  return {
    ...next, sequence: state.sequence + 1,
    history: [...state.history, {action, revision: next.revision, actor: actor.id, time}],
  };
}
