import assert from 'node:assert/strict';
import { readFile } from 'node:fs/promises';
import test from 'node:test';
import { HUNTER_DOSSIER_TARGETS, HUNTER_SERVICES_RELEASE_STATUS, HUNTER_SERVICE_VIEWS, hunterServiceCommand, hunterServiceCommands } from '../lib/hunter-services.mjs';
import { filterCommands, QUEST_JOURNAL_TARGETS, validateCommand } from '../lib/client-utils.mjs';
import { commandHref, searchCodex } from '../lib/realm-codex.mjs';

test('Guild controls prepare only known read actions and exact target IDs', () => {
  for (const { action, command } of HUNTER_SERVICE_VIEWS) {
    assert.deepEqual(hunterServiceCommand(action), { ok: true, command });
    assert.equal(hunterServiceCommand(action, 'Hunter').ok, false);
  }
  for (const { id } of HUNTER_DOSSIER_TARGETS) {
    const prepared = hunterServiceCommand('dossier', id);
    assert.deepEqual(prepared, { ok: true, command: `bounty dossier ${id}` });
    assert.equal(validateCommand(prepared.command).ok, true);
  }
  for (const action of ['accept', 'claim', 'redeem', 'abandon', 'join', 'leave', 'save'])
    assert.equal(hunterServiceCommand(action, 'mansion-rats').ok, false);
  for (const id of [undefined, null, '', 1, ['mansion-rats'], '1', 'not-a-contract', 'mansion-rats Hunter', 'mansion-rats\nclaim', 'mansion-rats;claim'])
    assert.equal(hunterServiceCommand('dossier', id).ok, false);
});

test('the nine dossier choices match native contracts and the personal Quest Journal', async () => {
  const source = await readFile(new URL('../engine/extensions/hollowdeep_bounty.c', import.meta.url), 'utf8');
  const catalog = source.match(/static const struct bounty_contract contracts\[HD_BOUNTY_CONTRACTS\] = \{([\s\S]*?)\n\};/);
  assert.ok(catalog);
  const ids = [...catalog[1].matchAll(/\{"([a-z-]+)"/g)].map(match => match[1]);
  assert.equal(ids.length, 9);
  assert.deepEqual(HUNTER_DOSSIER_TARGETS.map(item => item.id), ids);
  assert.deepEqual(QUEST_JOURNAL_TARGETS.filter(item => item.group === 'Bounties').map(item => item.id), ids);
  assert.equal(new Set(HUNTER_DOSSIER_TARGETS.map(item => item.id)).size, 9);
  assert.ok(HUNTER_DOSSIER_TARGETS.every(item => !('hp' in item) && !('level' in item) && !('progress' in item)));
});

test('candidate services are discoverable without changing existing live reward commands', () => {
  assert.ok(['candidate', 'live'].includes(HUNTER_SERVICES_RELEASE_STATUS));
  for (const entry of hunterServiceCommands) {
    const results = filterCommands(entry.command.trim(), 'Bounties').filter(item => item.id === entry.id);
    assert.equal(results.length, 1);
    assert.equal(results[0].releaseStatus, HUNTER_SERVICES_RELEASE_STATUS);
    assert.equal(results[0].caution, false);
    assert.match(results[0].command, /^bounty (services|dossier )$/);
  }
  assert.equal(filterCommands('bounty merchant', 'Bounties').find(item => item.command === 'bounty merchant').releaseStatus, 'live');
  assert.equal(filterCommands('bounty rank', 'Bounties').find(item => item.command === 'bounty rank').releaseStatus, 'live');
});

test('the Codex explains native gates and links every supported read without guessed facts', () => {
  const guide = searchCodex('dossiers', 'World').find(entry => entry.id === 'hunter-services');
  assert.ok(guide);
  assert.equal(guide.releaseStatus, HUNTER_SERVICES_RELEASE_STATUS);
  assert.equal(guide.source, 'engine/extensions/hollowdeep_bounty.c · help/help.249');
  const text = guide.paragraphs.join(' ');
  assert.match(text, /Tracker rank \(10 global reputation\)/);
  assert.match(text, /local-standing requirements/);
  assert.match(text, /realm output/);
  const prepared = new Set(['bounty services', ...HUNTER_DOSSIER_TARGETS.map(({ id }) => hunterServiceCommand('dossier', id).command)]);
  assert.deepEqual(new Set(guide.relatedCommands), prepared);
  for (const command of guide.relatedCommands)
    assert.equal(commandHref(command), '/?command=' + encodeURIComponent(command));
});
