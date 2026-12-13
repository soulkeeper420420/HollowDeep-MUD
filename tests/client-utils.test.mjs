import test from 'node:test';
import assert from 'node:assert/strict';
import { HOME_RELEASE_STATUS, JOURNAL_RELEASE_STATUS, QUEST_JOURNAL_TARGETS, QUEST_JOURNAL_VIEWS, questJournalCommand, validateCommand, filterCommands, readFavorites, readJournal, journalText, connectionText, composeSocial, composeCombat, createPreferenceStore } from '../lib/client-utils.mjs';

test('command validation enforces actual UTF-8 bytes without silently truncating player input', () => {
  assert.deepEqual(validateCommand('look'), { ok: true });
  assert.deepEqual(validateCommand(''), { ok: true });
  assert.equal(validateCommand('é'.repeat(128)).ok, true);
  assert.equal(validateCommand('é'.repeat(129)).ok, false);
  assert.equal(validateCommand('🙂'.repeat(64)).ok, true);
  assert.equal(validateCommand('🙂'.repeat(65)).ok, false);
  for (const text of ['north\nsouth', 'say hi\rquit', '\x1b[31mlook', '\x00', '\u2028', '\u009b']) assert.equal(validateCommand(text).ok, false);
  assert.equal(validateCommand('\ud800').ok, false);
  assert.equal(validateCommand('\udc00').ok, false);
});

test('palette search and favorites work together across descriptions and categories', () => {
  assert.deepEqual(filterCommands('room description').map(c => c.id), ['look']);
  assert.deepEqual(filterCommands(' NORTH ', 'Navigation').map(c => c.id), ['north']);
  assert.deepEqual(filterCommands('', 'Favorites', ['look', 'who']).map(c => c.id), ['look', 'who']);
  assert.deepEqual(filterCommands('look', 'Combat'), []);
  assert.ok(filterCommands('', 'Combat').every(c => c.caution));
});

test('corrupt and outdated saved favorites cannot break the palette', () => {
  assert.deepEqual(readFavorites('not json'), []);
  assert.deepEqual(readFavorites('{"look":true}'), []);
  assert.deepEqual(readFavorites('["look","look","removed",null,"who"]'), ['look', 'who']);
});

test('journal loading rejects invalid entries, keeps order, deduplicates and enforces capacity', () => {
  const good = { id: 'one', text: '<script>not markup</script>\nA clue.', createdAt: '2026-10-29T18:00:00.000Z' };
  const parsed = readJournal(JSON.stringify([good, good, { ...good, id: 'two', createdAt: 'invalid' }, { ...good, id: 'three', text: ' ' }, { ...good, id: 'four', text: 'x'.repeat(4001) }]));
  assert.deepEqual(parsed, [good]);
  assert.deepEqual(readJournal('{bad'), []);
  const long = Array.from({ length: 120 }, (_, n) => ({ ...good, id: String(n) }));
  assert.equal(readJournal(JSON.stringify(long)).length, 100);
  const exported = journalText(parsed);
  assert.ok(exported.includes('A clue.'));
  assert.ok(exported.includes(good.createdAt));
  assert.deepEqual(readJournal(JSON.stringify([{...good,id:''},{...good,id:' '},null,5])), []);
});

test('quest journal shortcuts only prepare supported personal inspection commands', () => {
  for (const action of ['active', 'available', 'completed', 'bounty', 'help']) {
    assert.deepEqual(questJournalCommand(action), { ok: true, command: `journal ${action}` });
    assert.equal(questJournalCommand(action, 'Someoneelse').ok, false);
  }
  assert.equal(QUEST_JOURNAL_VIEWS.length, 5);
  for (const { id } of QUEST_JOURNAL_TARGETS) {
    for (const action of ['info', 'hint']) {
      const prepared = questJournalCommand(action, id);
      assert.deepEqual(prepared, { ok: true, command: `journal ${action} ${id}` });
      assert.equal(validateCommand(prepared.command).ok, true);
    }
  }
  for (const action of ['accept', 'claim', 'survey', 'recover', 'abandon', 'redeem', 'active\nquit', null, undefined])
    assert.equal(questJournalCommand(action, 'first-steps').ok, false);
  for (const id of ['', undefined, 'Someoneelse', 'first-steps extra', 'first-steps\nquit', 'first-steps\r', '\ud800'])
    assert.equal(questJournalCommand('info', id).ok, false);
  const commands = filterCommands('', 'Quest Journal');
  assert.ok(['candidate', 'live'].includes(JOURNAL_RELEASE_STATUS));
  assert.ok(commands.every(entry => entry.releaseStatus === JOURNAL_RELEASE_STATUS && !entry.caution));
  for (const entry of commands) assert.doesNotMatch(entry.command, /\b(?:accept|claim|survey|recover|abandon|redeem)\b/);
  assert.equal(commands.find(entry => entry.id === 'hjournal')?.command, 'hjournal');
});

test('quest detail choices cover the real Chronicle and bounty IDs without fabricating progress', async () => {
  const { readFile } = await import('node:fs/promises');
  const { CHRONICLE_QUESTS } = await import('../lib/realm-codex.mjs');
  const bountySource = await readFile(new URL('../engine/extensions/hollowdeep_bounty.c', import.meta.url), 'utf8');
  const contractTable = bountySource.match(/static const struct bounty_contract contracts\[HD_BOUNTY_CONTRACTS\] = \{([\s\S]*?)\n\};/)[1];
  const bountyIds = [...contractTable.matchAll(/\{"([a-z-]+)",/g)].map(match => match[1]);
  assert.deepEqual(QUEST_JOURNAL_TARGETS.filter(item => item.group === 'Chronicles').map(item => item.id), [...CHRONICLE_QUESTS.map(item => item.id), 'kista-pennant']);
  assert.deepEqual(QUEST_JOURNAL_TARGETS.filter(item => item.group === 'Bounties').map(item => item.id), bountyIds);
  assert.equal(new Set(QUEST_JOURNAL_TARGETS.map(item => item.id)).size, QUEST_JOURNAL_TARGETS.length);
  assert.ok(QUEST_JOURNAL_TARGETS.every(item => !('progress' in item) && !('completedAt' in item)));
});

test('native connection export requires configured host/port and never fabricates an address', () => {
  assert.match(connectionText('mud.example.test', 4040), /Hostname: mud\.example\.test\nPort: 4040\nProtocol: Telnet/);
  assert.match(connectionText('[::1]', 4040), /Hostname: \[::1\]/);
  for (const [host, port] of [['', 4040], ['https://mud.example.test', 4040], ['mud\nPort: 80', 4040], ['mud.example.test', 0], ['mud.example.test', 65536], ['mud.example.test', 4.5], ['a..test',4040],['a-.test',4040],['[::::]',4040],['a'.repeat(64)+'.test',4040]]) assert.throws(() => connectionText(host, port));
});

test('social composer prepares explicit room and direct messages without allowing injected commands', () => {
  assert.deepEqual(composeSocial('say', '', ' Hail, traveler! '), {ok:true,command:'say Hail, traveler!'});
  assert.deepEqual(composeSocial('tell', 'Thorin', 'Meet at the gate.'), {ok:true,command:'tell Thorin Meet at the gate.'});
  assert.equal(composeSocial('tell', 'Thorin north', 'hello').ok, false);
  assert.equal(composeSocial('tell', '', 'hello').ok, false);
  assert.equal(composeSocial('say', '', 'hello\nkill goblin').ok, false);
  assert.equal(composeSocial('say', '', ' ').ok, false);
  assert.equal(composeSocial('broadcast', '', 'hello').ok, false);
  assert.equal(composeSocial('say', '', 'é'.repeat(126)).ok, true);
  assert.equal(composeSocial('say', '', 'é'.repeat(127)).ok, false);
});

test('combat composer only prepares named actions and preserves spell syntax for review', () => {
  assert.deepEqual(composeCombat('kill', ' goblin '), {ok:true,command:'kill goblin'});
  assert.deepEqual(composeCombat('cast', '"magic missile" goblin'), {ok:true,command:'cast "magic missile" goblin'});
  assert.equal(composeCombat('kill','').ok, false);
  assert.equal(composeCombat('cast','spark\rquit').ok, false);
  assert.equal(composeCombat('delete','Thorin').ok, false);
  assert.equal(composeCombat('kill','x'.repeat(252)).ok, false);
});

test('preferences survive quota failure and remounts in this tab without corrupting saved data', () => {
  const store = createPreferenceStore('favorites');
  const existing = new Map([['favorites','["look"]']]);
  const storage = {getItem:key=>existing.get(key),setItem:()=>{throw new Error('Quota exceeded');}};
  assert.deepEqual(store.read(storage,readFavorites),['look']);
  assert.equal(store.write(storage,['who','look']),false);
  assert.deepEqual(store.read(storage,readFavorites),['who','look']);
  assert.deepEqual(store.read(undefined,readFavorites),['who','look']);
  assert.equal(existing.get('favorites'),'["look"]');
  const absent = createPreferenceStore('none');
  assert.deepEqual(absent.read(undefined,readJournal),[]);
  assert.equal(absent.write(undefined,[]),false);
});

test('preferences use persistent storage when available and tolerate invalid initial records', () => {
  const existing = new Map([['favorites','bad json']]);
  const storage = {getItem:key=>existing.get(key),setItem:(key,value)=>existing.set(key,value)};
  const store = createPreferenceStore('favorites');
  assert.deepEqual(store.read(storage,readFavorites),[]);
  assert.equal(store.write(storage,['who']),true);
  assert.equal(existing.get('favorites'),'["who"]');
  const remounted = createPreferenceStore('favorites');
  assert.deepEqual(remounted.read(storage,readFavorites),['who']);
});

test('expanded catalog exposes source-backed class actions and meaningful costs', () => {
  const progress = filterCommands('', 'Progression');
  assert.deepEqual(progress.map(c => c.id), ['hclass', 'hclass-progress', 'hprogress', 'remort-status', 'hclass-trainer', 'spells', 'spells-scrolls', 'skills', 'skills-all', 'train', 'study', 'pray', 'save']);
  assert.match(filterCommands('flee', 'Combat')[0].description, /drops your wielded weapon/);
  assert.match(filterCommands('backstab', 'Combat')[0].description, /Hidden thieves and assassins/);
  assert.match(filterCommands('group', 'Social').find(c => c.id === 'group').description, /following you/);
  assert.ok(filterCommands('', 'Combat').every(c => c.caution));
  const all = filterCommands('');
  assert.equal(new Set(all.map(c => c.id)).size, all.length);
  assert.ok(all.every(c => validateCommand(c.command).ok));
});

test('progression inspection is discoverable separately from actions that spend resources', () => {
  const progress = filterCommands('', 'Progression');
  for (const command of ['hclass progress', 'hclass trainer', 'spells', 'spells scrolls', 'skills', 'skills all']) {
    const entry = progress.find(item => item.command === command);
    assert.ok(entry, command);
    assert.ok(!entry.template && !entry.caution, command);
  }
  assert.equal(filterCommands('class training halls', 'Progression').find(item => item.id === 'hclass-trainer')?.command, 'hclass trainer');
  assert.equal(filterCommands('carried scrolls', 'Progression').find(item => item.id === 'spells-scrolls')?.command, 'spells scrolls');
  for (const id of ['train', 'study']) assert.equal(progress.find(item => item.id === id)?.caution, true);
  assert.equal(progress.find(item => item.id === 'study')?.template, true);
});

test('home shortcuts separate inspection from typed mutations and never prepare a purchase confirmation', () => {
  const homes = filterCommands('', 'Homes');
  assert.ok(['candidate', 'live'].includes(HOME_RELEASE_STATUS));
  assert.ok(homes.length > 0 && homes.every(entry => entry.releaseStatus === HOME_RELEASE_STATUS));
  for (const command of ['hhome status', 'hhome list', 'hhome enter', 'hhome leave', 'hhome storage', 'hhome guests']) {
    const entry = homes.find(item => item.command === command);
    assert.ok(entry, command);
    assert.ok(!entry.template && !entry.caution, command);
  }
  const preview = homes.find(item => item.command === 'hhome buy');
  assert.ok(preview?.caution);
  assert.match(preview.description, /preview spends nothing/);
  for (const action of ['store', 'take', 'allow', 'revoke']) {
    const entry = homes.find(item => item.command === `hhome ${action} `);
    assert.ok(entry?.template && entry?.caution, action);
  }
  assert.ok(homes.find(item => item.command === 'hhome enter ')?.template);
  for (const entry of filterCommands(''))
    assert.doesNotMatch(entry.command, /^(?:hhome|home) confirm\b/);
});

test('group chat and roleplay compose real Mordor commands and keep injection limits', () => {
  assert.deepEqual(composeSocial('gtalk', '', ' Hold the passage. '), { ok: true, command: 'gtalk Hold the passage.' });
  assert.deepEqual(composeSocial('emote', '', 'raises a lantern.'), { ok: true, command: 'emote raises a lantern.' });
  for (const channel of ['gtalk', 'emote']) {
    assert.equal(composeSocial(channel, '', 'hello\nquit').ok, false);
    assert.equal(composeSocial(channel, '', 'é'.repeat(125)).ok, true);
    assert.equal(composeSocial(channel, '', 'é'.repeat(126)).ok, false);
  }
});
