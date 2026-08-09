/* ═══════════════════════════════════════════════════════════════════════
   WebSocket Manager — connects, reconnects, feeds the store.

   Two modes:
     Local  — ws://<host>/ws/telemetry        (default, no config needed)
     Relay  — wss://<relay>/ws/gcs?token=JWT  (set RELAY_URL + RELAY_TOKEN)
   ═══════════════════════════════════════════════════════════════════════ */

import { WS_URL, RELAY_URL, RELAY_TOKEN } from './config.js';
import { getToken } from './auth.js';
import { store } from './store.js';

/**
 * True when the GCS is connecting via a relay server rather than a local
 * backend.  Read-only — set by config.js constants.
 */
export const RELAY_MODE = !!(RELAY_URL && RELAY_TOKEN);

let socket         = null;
let reconnectTimer = null;
let _onStatus      = () => {};
let _onBridgeList  = () => {};

// Pending relay commands awaiting command_ack: mid → { resolve, reject, timer }
const _pendingCmds = new Map();

/**
 * bridge_id of the device that commands will be routed to.
 * null = broadcast to all bridges in the channel (default).
 */
let _targetBridgeId = null;

/** Current list of bridges: [{bridge_id, device_name, connected_at}, ...] */
let _bridges = [];

/** Generate a random message-correlation ID. */
function _mid() {
  return Math.random().toString(36).slice(2) + Date.now().toString(36);
}

/** Register a callback for connection-status changes: 'connected' | 'reconnecting' | 'error' */
export function onConnectionStatus(fn) { _onStatus = fn; }

/**
 * Register a callback invoked whenever the bridge list changes.
 * fn(bridges) where bridges = [{bridge_id, device_name, connected_at}, ...]
 */
export function onBridgeList(fn) { _onBridgeList = fn; }

/** Return the current connected bridges snapshot. */
export function getBridges() { return _bridges; }

/**
 * Pin commands to a specific bridge device.
 * Pass null to send commands to all bridges (default).
 * @param {string|null} bridgeId
 */
export function setTargetBridge(bridgeId) { _targetBridgeId = bridgeId; }

/** Return the currently selected bridge_id (null = all bridges). */
export function getTargetBridge() { return _targetBridgeId; }

/** Open (or re-open) the WebSocket (local or relay). */
export function connect() {
  if (socket && (socket.readyState === WebSocket.OPEN ||
                 socket.readyState === WebSocket.CONNECTING)) return;

  const token = RELAY_MODE ? RELAY_TOKEN : getToken();
  
  if (!token) {
    console.warn('[WS] No auth token available — WebSocket will fail');
    _onStatus('error');
    return;
  }

  const url = RELAY_MODE
    ? `${RELAY_URL.replace(/\/$/, '')}/ws/gcs?token=${encodeURIComponent(RELAY_TOKEN)}`
    : `${WS_URL}?token=${encodeURIComponent(token)}`;

  socket = new WebSocket(url);

  socket.addEventListener('open', () => {
    _onStatus('connected');
    clearTimeout(reconnectTimer);
  });

  socket.addEventListener('message', e => {
    try {
      const data = JSON.parse(e.data);
      if (RELAY_MODE) {
        // Relay wraps messages: { type, payload } or { type, mid, result }
        if (data.type === 'telemetry') {
          store.update(data.payload);
        } else if (data.type === 'command_ack') {
          _resolveCmd(data.mid, data.result);
        } else if (data.type === 'bridge_list') {
          _bridges = data.bridges || [];
          // Auto-select the only bridge when there is exactly one connected.
          // Reset to broadcast (null) when zero or multiple.
          if (_bridges.length === 1 && !_targetBridgeId) {
            _targetBridgeId = _bridges[0].bridge_id;
          } else if (_bridges.length === 0) {
            _targetBridgeId = null;
          }
          _onBridgeList(_bridges);
        }
        // 'pong' / 'welcome' are silently ignored
      } else {
        // Local backend sends raw telemetry JSON
        store.update(data);
      }
    } catch (_) { /* malformed frame — ignore */ }
  });

  socket.addEventListener('close', () => {
    _onStatus('reconnecting');
    // Immediately fail all in-flight relay commands
    _rejectAllPending(new Error('WebSocket disconnected'));
    reconnectTimer = setTimeout(connect, 2000);
  });

  socket.addEventListener('error', () => {
    _onStatus('error');
    socket.close();
  });
}

// ---------------------------------------------------------------------------
// Unified command API
// ---------------------------------------------------------------------------

/** Build fetch options with auth header */
function _fetchOptions(body = null) {
  const token = getToken();
  const opts = { 
    method: 'POST', 
    headers: { 'Content-Type': 'application/json' } 
  };
  if (token) {
    opts.headers['Authorization'] = `Bearer ${token}`;
  }
  if (body !== null && body !== undefined) {
    opts.body = JSON.stringify(body);
  }
  return opts;
}

/**
 * Send a command to the vehicle — works in both local and relay mode.
 *
 * @param {string} endpoint  REST-style path, e.g. '/cmd/arm'
 * @param {object|null} body JSON body (may be null or {})
 * @returns {Promise<object>} Resolves with the command result object.
 *
 * Local mode  → HTTP POST to `endpoint`
 * Relay mode  → WebSocket message; resolves on command_ack or rejects on timeout
 */
export function sendCommand(endpoint, body = null) {
  if (!RELAY_MODE) {
    // Local backend — standard HTTP POST with auth
    return fetch(endpoint, _fetchOptions(body)).then(r => r.json());
  }

  // Relay mode — send through the live WebSocket, wait for ack
  return new Promise((resolve, reject) => {
    if (!socket || socket.readyState !== WebSocket.OPEN) {
      reject(new Error('Relay WebSocket is not connected'));
      return;
    }
    const mid   = _mid();
    const timer = setTimeout(() => {
      _pendingCmds.delete(mid);
      reject(new Error('Command timed out — no ack from bridge within 10 s'));
    }, 10_000);
    _pendingCmds.set(mid, { resolve, reject, timer });
    const msg = { type: 'command', endpoint, body: body ?? {}, mid };
    // Include bridge_id when targeting a specific device
    if (_targetBridgeId) msg.bridge_id = _targetBridgeId;
    socket.send(JSON.stringify(msg));
  });
}

function _resolveCmd(mid, result) {
  const p = _pendingCmds.get(mid);
  if (!p) return;
  clearTimeout(p.timer);
  _pendingCmds.delete(mid);
  p.resolve(result);
}

function _rejectAllPending(err) {
  for (const [, p] of _pendingCmds) {
    clearTimeout(p.timer);
    p.reject(err);
  }
  _pendingCmds.clear();
}