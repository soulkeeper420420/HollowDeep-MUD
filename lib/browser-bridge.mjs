import { createSessionTicket } from './session-ticket.mjs';

const headers = { 'Cache-Control': 'no-store' };

export async function browserBridgeSession(request, runtime, development = false, socketPath = '/socket') {
  const url = new URL(request.url);
  const local = development && ['localhost', '127.0.0.1', '[::1]'].includes(url.hostname);
  const port = Number(runtime.MUD_PUBLIC_PORT);
  const native = runtime.MUD_PUBLIC_HOST && Number.isInteger(port) && port > 0 && port <= 65535
    ? { host: runtime.MUD_PUBLIC_HOST, port }
    : null;
  const configured = local || !!(runtime.BRIDGE_URL && (runtime.BRIDGE_SIGNING_KEY_PKCS8 || runtime.BRIDGE_SECRET));
  const status = { configured, native, ...(configured && runtime.ACCOUNT_MAP_ENABLED === '1' ? { accountMap: true } : {}) };
  if (request.method === 'GET') return Response.json(status, { headers });
  if (request.headers.get('origin') !== url.origin) {
    return Response.json({ error: 'Open a game connection from the HollowDeep website.' }, { status: 403, headers });
  }
  if (!configured) return Response.json(status, { headers });
  if (local) return Response.json({ ...status, bridgeUrl: 'ws://127.0.0.1:8788/socket' }, { headers });

  try {
    const target = new URL(runtime.BRIDGE_URL);
    if (target.protocol !== 'wss:' || target.username || target.password || target.search || target.hash || target.pathname !== socketPath) {
      throw new Error('Secure bridge configuration required');
    }

    // This identifies a connection quota, never a player account. Only Mordor
    // authenticates the character. Requests without an edge IP share a quota.
    const address = request.headers.get('cf-connecting-ip') ?? '';
    const source = /^[a-fA-F0-9:.]{1,45}$/.test(address) ? address : 'unknown';
    const digest = await crypto.subtle.digest('SHA-256', new TextEncoder().encode(source));
    const key = Array.from(new Uint8Array(digest), byte => byte.toString(16).padStart(2, '0')).join('');
    const ticket = await createSessionTicket({
      userId: 'browser:' + key,
      privateKeyPkcs8: runtime.BRIDGE_SIGNING_KEY_PKCS8,
      secret: runtime.BRIDGE_SECRET,
    });
    return Response.json({ ...status, bridgeUrl: target.toString(), ticket }, { headers });
  } catch {
    return Response.json({ error: 'The realm connection is being configured.' }, { status: 503, headers });
  }
}
