import { env } from 'cloudflare:workers';
import { browserBridgeSession } from '../../../lib/browser-bridge.mjs';

export function GET(request: Request) {
  return browserBridgeSession(request, env, process.env.NODE_ENV === 'development');
}

export const POST = GET;
