/**
 * Environment-aware configuration.
 *
 * In ALL-IN RAILWAY mode, the frontend is served by the same backend,
 * so API and WebSocket use same-origin by default (no CORS needed).
 *
 * No secrets, no API keys, no private credentials live here.
 */

const env = import.meta.env;

/**
 * Derive the API base URL.
 * Priority: VITE_PUBLIC_API_URL -> same-origin (Railway ALL-IN).
 */
function resolveApiBase() {
  const explicit = env.VITE_PUBLIC_API_URL;
  if (explicit && String(explicit).length) return String(explicit).replace(/\/$/, '');
  // ALL-IN RAILWAY: same origin for API + frontend
  if (typeof window !== 'undefined') return window.location.origin;
  return '';
}

/**
 * Derive the WebSocket URL. Always coerces to wss:// or ws://.
 * Priority: VITE_PUBLIC_WS_URL -> derive from API base.
 */
function resolveWsUrl(apiBase) {
  const explicit = env.VITE_PUBLIC_WS_URL;
  if (explicit && String(explicit).length) return String(explicit).replace(/\/$/, '');
  // Derive from apiBase, upgrading http(s):// to ws(s)://.
  return apiBase.replace(/^http/i, 'ws');
}

const apiBase = resolveApiBase();

export const config = Object.freeze({
  apiBase,
  wsUrl: resolveWsUrl(apiBase),
  socketPath: '/socket.io',
  appName: env.VITE_PUBLIC_SITE_NAME || 'Mingle',
  googleClientId: env.VITE_PUBLIC_GOOGLE_CLIENT_ID || '',
  env: env.MODE || (typeof window !== 'undefined' && window.location.hostname === 'localhost' ? 'development' : 'production'),
  isProd: (env.MODE || 'production') === 'production',
});

export default config;