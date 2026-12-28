import assert from 'node:assert/strict';
import test from 'node:test';
import { startCharacterLogin, validCharacterLogin } from '../lib/character-login.mjs';

test('character login never sends a password into the name, creation, or unhidden prompts', () => {
  const sent = [];
  const login = startCharacterLogin({ username: 'Gamehero', password: 'Test only' }, value => sent.push(value));
  const output = data => login.receive({ type: 'output', data });
  output('Please enter site password: ');
  output('Please enter name: ');
  output('Please enter password: ');
  assert.deepEqual(sent, ['Gamehero']);

  output('Gamehero? Did I get that right? ');
  login.receive({ type: 'echo', enabled: false });
  output('Choose a password (up to 14 chars): ');
  output('Please enter password: ');
  assert.deepEqual(sent, ['Gamehero']);
});

test('game login validates native credential limits and cancellation forgets the password', () => {
  assert(!validCharacterLogin('name\nquit', 'password'));
  assert(!validCharacterLogin('Gamehero', 'pass\nquit'));
  assert(!validCharacterLogin('Gamehero', 'overlong password'));
  const sent = [];
  const login = startCharacterLogin({ username: 'Gamehero', password: 'Test only' }, value => sent.push(value));
  login.receive({ type: 'output', data: 'Please enter name: ' });
  login.cancel();
  login.receive({ type: 'echo', enabled: false });
  login.receive({ type: 'output', data: 'Please enter password: ' });
  assert.deepEqual(sent, ['Gamehero']);
});

test('website pairing command is excluded from visible client history', async () => {
  const { isWebsitePairCommand } = await import('../lib/character-login.mjs');
  for (const line of ['weblink 1234', ' WEBLINK secret', 'webl secret', 'webli secret', 'weblin secret', 'weblink']) assert.equal(isWebsitePairCommand(line), true);
  for (const line of ['look', 'say weblink secret', 'weblinker', '', null]) assert.equal(isWebsitePairCommand(line), false);
});
