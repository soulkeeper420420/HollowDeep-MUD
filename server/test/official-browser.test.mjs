import test from 'node:test';
import assert from 'node:assert/strict';
import net from 'node:net';
import http from 'node:http';
import { once } from 'node:events';
import { generateKeyPairSync } from 'node:crypto';
import { mkdtemp, rm, writeFile } from 'node:fs/promises';
import os from 'node:os';
import path from 'node:path';
import { WebSocket } from 'ws';
import { createOfficialBrowser } from '../../deploy/linode-browser/server.mjs';

test('official site routes reach the native login using a signed, same-origin ticket', async t => {
  const staticRoot = await mkdtemp(path.join(os.tmpdir(), 'hollowdeep-official-'));
  const mud = net.createServer(socket => socket.end('Please enter name: '));
  const keys = generateKeyPairSync('ed25519');
  await writeFile(path.join(staticRoot, 'index.html'), '<title>HollowDeep</title>');
  mud.listen(0, '127.0.0.1');
  await once(mud, 'listening');
  const bridge = await createOfficialBrowser({
    staticRoot, port: 0, mordorPort: mud.address().port,
    publicKey: keys.publicKey.export({ type: 'spki', format: 'der' }).toString('base64'),
    privateKey: keys.privateKey.export({ type: 'pkcs8', format: 'der' }).toString('base64'),
  });
  const { port } = await bridge.listen();
  t.after(async () => {
    await bridge.close();
    await new Promise(resolve => mud.close(resolve));
    await rm(staticRoot, { force: true, recursive: true });
  });
  const host = 'hollowdeepmud.com';
  const origin = 'https://' + host;
  function request(path, { method = 'GET', headers = {} } = {}) {
    return new Promise((resolve, reject) => {
      const req = http.request({ host: '127.0.0.1', port, path, method, headers: { Host: host, ...headers } }, res => {
        res.setEncoding('utf8');
        let body = '';
        res.on('data', data => { body += data; });
        res.on('end', () => resolve({ status: res.statusCode, body }));
      });
      req.on('error', reject);
      req.end();
    });
  }
  assert.equal((await request('/codex')).body, '<title>HollowDeep</title>');
  assert.equal((await request('/api/session', { method: 'POST', headers: { Origin: 'https://other.example' } })).status, 403);
  const api = await request('/api/session', { method: 'POST', headers: { Origin: origin, 'X-HollowDeep-IP': '192.0.2.4' } });
  assert.equal(api.status, 200);
  const session = JSON.parse(api.body);
  assert.equal(session.bridgeUrl, origin.replace('https:', 'wss:') + '/browser-play/socket');
  const ws = new WebSocket(`ws://127.0.0.1:${port}/socket?ticket=${session.ticket}`, { origin });
  const messages = [];
  ws.on('message', data => messages.push(JSON.parse(data)));
  await once(ws, 'close');
  assert(messages.some(message => message.data === 'Please enter name: '));
});
