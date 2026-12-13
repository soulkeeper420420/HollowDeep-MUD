import assert from 'node:assert/strict';
import test from 'node:test';
import { CHRONICLE_QUESTS, CODEX_CATEGORIES, CODEX_CLASS_COUNT, CODEX_ENTRIES, CODEX_SPELL_COUNT, commandHref, searchCodex } from '../lib/realm-codex.mjs';
import { HOME_RELEASE_STATUS, JOURNAL_RELEASE_STATUS, PROGRESSION_RELEASE_STATUS, REMORT_RELEASE_STATUS, filterCommands, validateCommand } from '../lib/client-utils.mjs';

test('library retains the ten core native class references', () => {
  assert.equal(CODEX_CLASS_COUNT, 10);
  assert.deepEqual(searchCodex('', 'Classes').map(entry => entry.title).sort(), ['Assassin', 'Barbarian', 'Bard', 'Cleric', 'Fighter', 'Mage', 'Monk', 'Paladin', 'Ranger', 'Thief']);
  assert.equal(CODEX_SPELL_COUNT, searchCodex('', 'Spells').length);
  assert.ok(CODEX_SPELL_COUNT >= 20);
});

test('progression guides and command palette prepare the same native inspection commands', () => {
  const palette = filterCommands('', 'Progression');
  const guides = searchCodex('', 'Progression');
  for (const command of ['hclass progress', 'hclass trainer', 'spells', 'spells scrolls', 'skills']) {
    const entry = guides.find(item => item.command === command);
    assert.ok(entry, command);
    assert.equal(entry.releaseStatus, PROGRESSION_RELEASE_STATUS);
    assert.ok(palette.some(item => item.command === entry.command), command);
    assert.equal(new URL(commandHref(entry.command), 'https://hollowdeep.example').searchParams.get('command'), command);
  }
  assert.ok(searchCodex('class training halls', 'Progression').some(entry => entry.command === 'hclass trainer'));
  assert.ok(searchCodex('carried scrolls', 'Progression').some(entry => entry.command === 'spells scrolls'));
  assert.ok(searchCodex('', 'Spells').every(entry => entry.relatedCommands.includes('spells')));
});

test('updated guides share the release status while unrelated entries keep their existing labels', () => {
  assert.ok(['candidate', 'live'].includes(PROGRESSION_RELEASE_STATUS));
  for (const id of ['command-train', 'command-study', 'extension-hclass']) {
    assert.equal(CODEX_ENTRIES.find(entry => entry.id === id)?.releaseStatus, PROGRESSION_RELEASE_STATUS, id);
  }
  assert.ok(searchCodex('', 'Spells').every(entry => entry.releaseStatus === PROGRESSION_RELEASE_STATUS));
  for (const id of ['command-look', 'extension-hquest']) assert.equal(CODEX_ENTRIES.find(entry => entry.id === id)?.releaseStatus, undefined, id);
});

test('remort shortcuts inspect the character and never prepare a reset confirmation', () => {
  const palette = filterCommands('', 'Progression');
  for (const command of ['hprogress', 'remort status']) {
    const entry = searchCodex('', 'Progression').find(item => item.command === command);
    assert.equal(entry?.releaseStatus, REMORT_RELEASE_STATUS);
    assert.ok(palette.some(item => item.command === command));
  }
  for (const entry of palette) assert.doesNotMatch(entry.command, /^(?:remort|rebirth) confirm\b/);
  for (const entry of CODEX_ENTRIES)
    for (const command of [entry.command, ...entry.relatedCommands])
      assert.doesNotMatch(command, /^(?:remort|rebirth) confirm\b/);
});

test('home guides share the release status and keep purchases under player confirmation', () => {
  const guides = ['extension-home', 'extension-home-storage', 'extension-home-guests'].map(id => CODEX_ENTRIES.find(entry => entry.id === id));
  const palette = filterCommands('', 'Homes');
  for (const guide of guides) {
    assert.ok(guide);
    assert.equal(guide.category, 'World');
    assert.equal(guide.releaseStatus, HOME_RELEASE_STATUS);
    assert.ok(palette.some(entry => entry.command === guide.command));
    for (const command of [guide.command, ...guide.relatedCommands])
      assert.doesNotMatch(command, /^(?:hhome|home) confirm\b/);
  }
  assert.ok(searchCodex('home storage', 'World').some(entry => entry.id === 'extension-home-storage'));
  assert.ok(searchCodex('named guests', 'World').some(entry => entry.id === 'extension-home-guests'));
  assert.ok(guides.every(guide => !/install|coding|builder|server kit/i.test(guide.paragraphs.join(' '))));
});

test('every topic has a unique ID, recognized category, source and valid prepared commands', () => {
  assert.equal(new Set(CODEX_ENTRIES.map(entry => entry.id)).size, CODEX_ENTRIES.length);
  for (const entry of CODEX_ENTRIES) {
    assert.ok(CODEX_CATEGORIES.includes(entry.category));
    assert.ok(entry.source && entry.title && entry.paragraphs.length >= 2);
    for (const command of [entry.command, ...entry.relatedCommands]) {
      assert.equal(validateCommand(command).ok, true, command);
      assert.equal(new URL(commandHref(command), 'https://hollowdeep.example').searchParams.get('command'), command);
    }
  }
});

test('search combines terms across topic text and keeps category boundaries', () => {
  assert.ok(searchCodex('hidden backstab', 'Combat').some(entry => entry.id === 'command-backstab'));
  assert.equal(searchCodex('mage', 'Classes').length, 1);
  assert.deepEqual(searchCodex('impossible-topic'), []);
  assert.deepEqual(searchCodex('', 'Not a category'), []);
  assert.ok(searchCodex('ＴＲＡＩＮ', 'Progression').some(entry => entry.id === 'command-train'));
  assert.ok(searchCodex('', 'Progression').every(entry => entry.category === 'Progression'));
});

test('prepared command links cannot encode control characters, malformed Unicode or oversized UTF-8 input', () => {
  for (const command of ['', null, 'say hello\nquit', 'look\r', 'say\u0085hello', 'say\u2028hello', '\ud800', 'é'.repeat(129)]) assert.equal(commandHref(command), '/');
  assert.equal(new URL(commandHref('say <hello> & welcome?'), 'https://hollowdeep.example').searchParams.get('command'), 'say <hello> & welcome?');
});

test('Chronicles are explicitly separate extensions with bounded cosmetic goals', () => {
  const chronicles = searchCodex('', 'Chronicles').filter(entry => entry.id !== 'extension-journal');
  assert.deepEqual(chronicles.map(entry => entry.command), ['hcommands', 'hclass', 'hquest', 'hquest journal', 'hquest kista-pennant', 'hprofile']);
  for (const entry of chronicles) {
    assert.equal(entry.extension, true);
    assert.ok(entry.tags.includes('Hollowdeep extension'));
    assert.equal(entry.tags.includes('Original engine'), false);
    assert.equal(entry.source, 'engine/extensions/hollowdeep.c');
  }
  assert.deepEqual(CHRONICLE_QUESTS.map(({ id, rooms, level, badge }) => [id, rooms, level, badge]), [
    ['first-steps', 3, 1, 'Wayfarer'], ['mapmaker', 10, 1, 'Pathfinder'],
    ['apprentice', 3, 3, 'Adept'], ['veteran', 10, 5, 'Veteran'],
  ]);
  const quest = chronicles.find(entry => entry.command === 'hquest');
  assert.match(quest.paragraphs.join(' '), /real room counts only once/);
  assert.match(quest.paragraphs.join(' '), /do not award gold, experience, or class abilities/);
});

test('Quest Journal guide distinguishes saved quest state from browser notes and only offers inspection', () => {
  const guide = searchCodex('quest journal', 'Chronicles').find(entry => entry.id === 'extension-journal');
  assert.ok(guide);
  assert.equal(guide.releaseStatus, JOURNAL_RELEASE_STATUS);
  assert.equal(guide.source, 'engine/extensions/hollowdeep_journal.inc · help/help.250');
  assert.match(guide.paragraphs.join(' '), /Saved quest progress appears in the realm output/);
  assert.match(guide.paragraphs.join(' '), /Chronicle completion dates are not recorded/);
  assert.match(guide.paragraphs.join(' '), /Adventure journal continues to hold personal notes/);
  const palette = filterCommands('', 'Quest Journal');
  for (const command of [guide.command, ...guide.relatedCommands]) {
    assert.match(command, /^(?:hjournal|journal(?: (?:active|available|completed|bounty|help|(?:info|hint) [a-z-]+))?)$/);
    assert.ok(palette.some(item => command === item.command || (item.template && command.startsWith(item.command))), command);
    assert.equal(new URL(commandHref(command), 'https://hollowdeep.example').searchParams.get('command'), command);
  }
});

test('regional rewards match all six native keys and shortcuts only inspect', async () => {
  const { readFile } = await import('node:fs/promises');
  const native = await readFile(new URL('../engine/extensions/hollowdeep_bounty.h', import.meta.url), 'utf8');
  const rewards = [...native.matchAll(/\{"([a-z]+)", "([^"]+)", (\d+), (\d+)\}/g)];
  assert.equal(rewards.length, 6);
  for (const [, key, name, room, cost] of rewards) {
    const entry = searchCodex(key, 'World').find(item => item.id === 'extension-bounty-rewards');
    const line = entry.paragraphs.find(text => text.includes(name + ' (' + key + ')'));
    assert.ok(line.includes(({2:'Town Square',1000:'Memorial Fountain',2002:'Stables'})[room]));
    assert.ok(line.includes(cost + (cost === '10' ? ' standing' : '') + ' for ' + name));
  }
  assert.deepEqual(filterCommands('', 'Bounties').filter(item => !['bounty-services', 'bounty-dossier'].includes(item.id)).map(item => item.command),
    ['bounty', 'bounty active', 'bounty rank', 'bounty merchant', 'bounty brownhaven', 'bounty oceancrest', 'bounty kista', 'bounty guild', 'bounty elite', 'bounty history']);
});

test('each new hunting and journal shortcut is searchable and prepares only a read', async () => {
  const { hunterCommands } = await import('../lib/hunter-commands.mjs');
  const linked = new Set(CODEX_ENTRIES.flatMap(item => [item.command, ...item.relatedCommands]));
  for (const {command, category} of hunterCommands) {
    assert.match(command, /^(hquest journal( (ready|completed|active|available))?|bounty (guild|elite|history|kista|brownhaven|oceancrest))$/);
    assert.equal(filterCommands(command, category).filter(item => item.command === command).length, 1);
    assert.ok(linked.has(command), command);
    assert.equal(commandHref(command), '/?command=' + encodeURIComponent(command));
  }
  assert.equal(searchCodex('Master of the Nine')[0].command, 'bounty guild');
  assert.equal(searchCodex('pirate captain')[0].command, 'bounty elite');
  assert.equal(searchCodex('journal ready', 'Chronicles')[0].command, 'hquest journal');
});
