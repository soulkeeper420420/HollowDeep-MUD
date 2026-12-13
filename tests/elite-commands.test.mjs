import assert from 'node:assert/strict';
import test from 'node:test';
import { ELITE_GUIDE_COMMANDS, ELITE_RELEASE_STATUS, eliteGuideCommand } from '../lib/elite-commands.mjs';
import { filterCommands, JOURNAL_RELEASE_STATUS, validateCommand } from '../lib/client-utils.mjs';
import { commandHref, searchCodex } from '../lib/realm-codex.mjs';

test('elite guide preparation accepts only the argument-free native reads and aliases', () => {
  for (const command of ['elites', 'elite', 'help elites', 'help elite']) {
    assert.deepEqual(eliteGuideCommand(command), { ok: true, command });
    assert.equal(validateCommand(command).ok, true);
    const destination = new URL(commandHref(command), 'https://hollowdeep.example');
    assert.equal(destination.pathname, '/');
    assert.equal(destination.searchParams.get('command'), command);
  }
  for (const command of [undefined, null, {}, [], '', 'elites help', 'elite Old Moatback', 'elites claim',
    'bounty elite', 'kill moatback', 'elites\nkill moatback', 'help elite\rquit', 'elite;claim'])
    assert.equal(eliteGuideCommand(command).ok, false);
});

test('elite palette entries share the release flag and keep native help discoverable', () => {
  assert.ok(['candidate', 'live'].includes(ELITE_RELEASE_STATUS));
  assert.deepEqual(ELITE_GUIDE_COMMANDS.map(view => view.command), ['elites', 'help elites']);
  for (const entry of ELITE_GUIDE_COMMANDS) {
    const found = filterCommands(entry.command, 'Information').filter(item => item.id === entry.id);
    assert.equal(found.length, 1);
    assert.equal(found[0].releaseStatus, ELITE_RELEASE_STATUS);
    assert.equal(found[0].template, false);
    assert.equal(found[0].caution, false);
    assert.equal(eliteGuideCommand(found[0].command).ok, true);
  }
  assert.ok(filterCommands('elite', 'Information').some(item => item.command === 'elites'));
  assert.equal(JOURNAL_RELEASE_STATUS, 'live');
  assert.ok(filterCommands('bounty services', 'Bounties').some(item => item.command === 'bounty services'));
  assert.ok(filterCommands('bounty elite', 'Bounties').some(item => item.command === 'bounty elite'));
});

test('the named elite Codex routes to native information without duplicating encounter state', () => {
  const guide = searchCodex('regional elites', 'World').find(entry => entry.id === 'regional-elites');
  assert.ok(guide);
  assert.equal(guide.releaseStatus, ELITE_RELEASE_STATUS);
  assert.equal(guide.source, 'engine/extensions/hollowdeep_elite.c · help/help.251');
  assert.equal(guide.command, 'elites');
  assert.deepEqual(guide.relatedCommands, ['elites', 'elite', 'help elites', 'help elite']);
  assert.match(guide.paragraphs.join(' '), /no Guild-rank requirement/);
  assert.match(guide.paragraphs.join(' '), /realm output/);
  assert.doesNotMatch(guide.paragraphs.join(' '), /\b(HP|XP|gold|cooldown|percent|damage|token)\b|%/);
  for (const command of guide.relatedCommands)
    assert.equal(eliteGuideCommand(command).ok, true);
});
