import { readFile } from 'node:fs/promises';
import { isIP } from 'node:net';
import { fileURLToPath, pathToFileURL } from 'node:url';
import { createBridge } from '../../server/index.mjs';
import { browserBridgeSession } from '../../lib/browser-bridge.mjs';

const hosts = new Set(['hollowdeepmud.com', 'www.hollowdeepmud.com']);
const pages = new Set(['/codex', '/guides']);

export async function createOfficialBrowser({ staticRoot, publicKey, privateKey, port = 8788, mordorPort = 4040, accountMapEnabled = false }) {
  if (!publicKey || !privateKey) throw new Error('Browser play needs its bridge key pair.');
  const index = new URL('index.html', pathToFileURL(staticRoot + '/'));
  return createBridge({
    host: '127.0.0.1', port, mordorPort, staticRoot, publicKeySpki: publicKey,
    allowedOrigins: [...hosts].map(host => 'https://' + host), loopbackProxy: true,
    async handleHttp(req, res, url, probeEngine) {
      if (/^\/(?:workshop|workshop-files)(?:\/|$)/.test(url.pathname)) {
        res.writeHead(404).end(); return true;
      }
      if (pages.has(url.pathname.replace(/\/$/, ''))) {
        const body = req.method === 'GET' ? await readFile(index) : undefined;
        res.writeHead(req.method === 'GET' || req.method === 'HEAD' ? 200 : 405, { 'Content-Type': 'text/html; charset=utf-8' });
        res.end(body);
        return true;
      }
      if (url.pathname !== '/api/session' && url.pathname !== '/api/status') return false;
      const host = req.headers.host;
      const origin = 'https://' + host;
      if (!hosts.has(host)) { res.writeHead(421).end(); return true; }
      if (url.pathname === '/api/status') {
        if (req.method !== 'GET') { res.writeHead(405).end(); return true; }
        res.writeHead(200, { 'Content-Type': 'application/json' });
        res.end(JSON.stringify({ configured: true, online: await probeEngine() }));
        return true;
      }
      if (req.method !== 'GET' && req.method !== 'POST') { res.writeHead(405).end(); return true; }
      if (req.headers['transfer-encoding'] || Number(req.headers['content-length'] || 0) !== 0) {
        res.writeHead(400).end(); return true;
      }
      const headers = new Headers();
      if (req.headers.origin) headers.set('origin', req.headers.origin);
      const ip = req.headers['x-hollowdeep-ip'];
      if (isIP(ip || '')) headers.set('cf-connecting-ip', ip);
      const result = await browserBridgeSession(
        new Request(origin + '/browser-play/api/session', { method: req.method, headers }),
        {
          MUD_PUBLIC_HOST: 'hollowdeepmud.com', MUD_PUBLIC_PORT: String(mordorPort),
          BRIDGE_URL: `wss://${host}/browser-play/socket`, BRIDGE_SIGNING_KEY_PKCS8: privateKey,
          ACCOUNT_MAP_ENABLED: accountMapEnabled === true ? '1' : undefined,
        },
        false, '/browser-play/socket',
      );
      res.writeHead(result.status, Object.fromEntries(result.headers));
      res.end(await result.text());
      return true;
    },
  });
}

if (process.argv[1] && import.meta.url === pathToFileURL(process.argv[1]).href) {
  const bridge = await createOfficialBrowser({
    staticRoot: fileURLToPath(new URL('../../dist/linode-browser', import.meta.url)),
    publicKey: process.env.BRIDGE_PUBLIC_KEY_SPKI,
    privateKey: process.env.BRIDGE_SIGNING_KEY_PKCS8,
    accountMapEnabled: process.env.HOLLOWDEEP_ACCOUNT_MAP === '1',
  });
  await bridge.listen();
  console.log('HollowDeep browser play is listening on localhost.');
  for (const signal of ['SIGINT', 'SIGTERM']) {
    process.once(signal, () => { bridge.close().then(() => process.exit(0)); });
  }
}
