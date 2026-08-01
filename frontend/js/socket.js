/**
 * Resilient Socket.IO wrapper.
 *
 * Features:
 *  - WSS / WS via environment config (never hardcoded).
 *  - Automatic reconnect with exponential backoff + jitter.
 *  - Heartbeat ping to detect stale connections.
 *  - Connection timeout.
 *  - Offline detection (navigator.onLine + window events).
 *  - Maximum reconnect attempts (never reconnect infinitely).
 *  - Graceful reconnect that preserves handlers.
 *  - Dynamic import of socket.io-client (code splitting + lazy load).
 */

import { config } from './config.js';
import { session } from './store.js';

const MAX_RECONNECT_ATTEMPTS = 12;
const RECONNECT_BASE_DELAY = 800; // ms
const RECONNECT_MAX_DELAY = 15000; // ms
const CONNECTION_TIMEOUT = 12000; // ms
const HEARTBEAT_INTERVAL = 25000; // ms
const HEARTBEAT_TIMEOUT = 10000; // ms

let client = null;
let pendingLib = null;
let handlers = {};
let attempt = 0;
let manualDisconnect = false;
let heartbeatTimer = null;
let heartbeatTimeoutTimer = null;
let connectionTimeoutTimer = null;
let reconnectTimer = null;
let isOnline = typeof navigator !== 'undefined' ? navigator.onLine : true;

/** Lazy-load socket.io-client only when a connection is actually needed. */
function loadLibrary() {
  if (window.io) return Promise.resolve();
  if (pendingLib) return pendingLib;
  pendingLib = import('socket.io-client')
    .then((mod) => {
      // The UMD CDN build attaches `io` to window; the npm ESM build exposes it.
      if (!window.io) window.io = mod.default || mod;
    })
    .catch(() => {
      // Fallback to the CDN if the bundled module is unavailable.
      return new Promise((resolve, reject) => {
        const script = document.createElement('script');
        script.src = 'https://cdn.socket.io/4.7.5/socket.io.min.js';
        script.async = true;
        script.crossOrigin = 'anonymous';
        script.onload = () => resolve();
        script.onerror = () => reject(new Error('Realtime connection library could not load.'));
        document.head.append(script);
      });
    });
  return pendingLib;
}

function clearTimers() {
  clearTimeout(connectionTimeoutTimer);
  clearInterval(heartbeatTimer);
  clearTimeout(heartbeatTimeoutTimer);
  clearTimeout(reconnectTimer);
  connectionTimeoutTimer = heartbeatTimer = heartbeatTimeoutTimer = reconnectTimer = null;
}

function startHeartbeat() {
  clearInterval(heartbeatTimer);
  clearTimeout(heartbeatTimeoutTimer);
  heartbeatTimer = setInterval(() => {
    if (!client?.connected) return;
    client.emit('ping', Date.now());
    clearTimeout(heartbeatTimeoutTimer);
    heartbeatTimeoutTimer = setTimeout(() => {
      // No pong — force reconnect.
      client?.disconnect();
      scheduleReconnect();
    }, HEARTBEAT_TIMEOUT);
  }, HEARTBEAT_INTERVAL);
}

function scheduleReconnect() {
  if (manualDisconnect) return;
  if (!isOnline) return; // Will reconnect when online event fires.
  if (attempt >= MAX_RECONNECT_ATTEMPTS) {
    handlers.connect_error?.(new Error('Realtime connection could not be restored after several attempts.'));
    return;
  }
  attempt += 1;
  const delay = Math.min(RECONNECT_BASE_DELAY * 2 ** attempt, RECONNECT_MAX_DELAY);
  const jitter = Math.random() * 400;
  clearTimeout(reconnectTimer);
  reconnectTimer = setTimeout(() => doConnect().catch(() => scheduleReconnect()), delay + jitter);
}

async function doConnect() {
  const token = session.get()?.accessToken;
  if (!token) return null;
  await loadLibrary();
  if (manualDisconnect) return null;

  client?.disconnect();
  clearTimers();

  client = window.io(config.wsUrl, {
    path: config.socketPath,
    auth: { token },
    transports: ['websocket', 'polling'],
    // We manage reconnection ourselves for finer control.
    reconnection: false,
    timeout: CONNECTION_TIMEOUT,
  });

  // Re-attach preserved handlers.
  Object.entries(handlers).forEach(([event, handler]) => client.on(event, handler));

  // Built-in events we hook for resilience.
  client.on('connect', () => {
    attempt = 0;
    startHeartbeat();
    handlers.authenticated?.();
  });

  client.on('pong', () => clearTimeout(heartbeatTimeoutTimer));

  client.on('disconnect', (reason) => {
    clearTimers();
    if (manualDisconnect) return;
    // io server disconnect / transport close -> try to recover.
    scheduleReconnect();
  });

  client.on('connect_error', (error) => {
    clearTimers();
    handlers.connect_error?.(error);
    scheduleReconnect();
  });

  // Connection timeout guard.
  connectionTimeoutTimer = setTimeout(() => {
    if (!client?.connected) {
      client?.disconnect();
      scheduleReconnect();
    }
  }, CONNECTION_TIMEOUT);

  return client;
}

/** Bind browser online/offline events for graceful reconnect. */
function bindConnectivity() {
  if (typeof window === 'undefined') return;
  window.addEventListener('online', () => {
    isOnline = true;
    if (!manualDisconnect && !client?.connected) {
      attempt = 0;
      doConnect().catch(() => scheduleReconnect());
    }
  });
  window.addEventListener('offline', () => {
    isOnline = false;
    clearTimers();
    client?.disconnect();
  });
}

bindConnectivity();

/**
 * Connect to the realtime server.
 * @param {Object} handlersMap - event name -> callback
 */
export async function connect(handlersMap = {}) {
  handlers = { ...handlers, ...handlersMap };
  manualDisconnect = false;
  return doConnect();
}

export const socket = {
  get: () => client,
  emit: (...args) => client?.emit(...args),
  disconnect: () => {
    manualDisconnect = true;
    clearTimers();
    client?.disconnect();
    client = null;
  },
  /** Exposed for tests / diagnostics. */
  isConnected: () => !!client?.connected,
  isOnline: () => isOnline,
};

export default socket;