import assert from 'node:assert/strict';
import https from 'node:https';
import { WebSocket } from '../../server/node_modules/ws/wrapper.mjs';

const host = process.argv[2] || 'hollowdeepmud.com';
const origin = `https://${host}`;
const lookup = (_host, options, cb) => {
  if (options.all) cb(null, [{address: '127.0.0.1', family: 4}]);
  else cb(null, '127.0.0.1', 4);
};
function request(path, method = 'GET') {
  return new Promise((resolve, reject) => {
    const req = https.request(origin + path, { method, headers: { Origin: origin }, lookup, timeout: 5000 }, res => {
      let text = '';
      res.setEncoding('utf8');
      res.on('error', reject);
      res.on('data', chunk => { text += chunk; });
      res.on('end', () => {
        if (res.statusCode !== 200) return reject(new Error(path + ' returned HTTP ' + res.statusCode));
        resolve(text);
      });
    });
    req.on('timeout', () => req.destroy(new Error('HTTP smoke check timed out')));
    req.on('error', reject);
    req.end();
  });
}

const shell = await request('/browser-play/');
const asset = shell.match(/src="(\/browser-play\/assets\/[^"]+\.js)"/)?.[1];
assert(asset, 'The page must load its nested client bundle.');
assert((await request(asset)).includes('Sign in to play'));
assert.equal(JSON.parse(await request('/browser-play/api/status')).online, true);
const session = JSON.parse(await request('/browser-play/api/session', 'POST'));
assert.equal(session.bridgeUrl, `wss://${host}/browser-play/socket`);
const address = new URL(session.bridgeUrl);
address.searchParams.set('ticket', session.ticket);
await new Promise((resolve, reject) => {
  const ws = new WebSocket(address, { origin, lookup, handshakeTimeout: 5000 });
  let text = '';
  let verified = false;
  const timer = setTimeout(() => {
    ws.terminate();
    reject(new Error('The native login prompt did not arrive.'));
  }, 8000);
  ws.on('error', error => {
    clearTimeout(timer);
    reject(new Error('WebSocket smoke check failed: ' + (error.code || error.message)));
  });
  ws.on('close', () => {
    clearTimeout(timer);
    if (verified) resolve();
    else reject(new Error('Bridge closed before the login prompt.'));
  });
  ws.on('message', data => {
    const message = JSON.parse(data);
    if (message.type !== 'output') return;
    text = (text + message.data).slice(-200);
    if (!text.includes('Please enter name: ')) return;
    verified = true;
    ws.close();
  });
});
console.log(`${host}: HTTPS client bundle, signed WSS, and native character prompt verified.`);
