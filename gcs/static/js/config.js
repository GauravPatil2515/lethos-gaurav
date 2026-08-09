/* ═══════════════════════════════════════════════════════════════════════
   GCS Configuration
   ═══════════════════════════════════════════════════════════════════════ */

// Cesium Ion access token — get yours free at https://ion.cesium.com/signup
// Replace this placeholder with your actual token
export const CESIUM_ION_TOKEN = import.meta.env?.VITE_CESIUM_ION_TOKEN || 'YOUR_CESIUM_ION_TOKEN';

// WebSocket URL (auto-detects current host)
const _wsProto = window.location.protocol === 'https:' ? 'wss:' : 'ws:';
export const WS_URL = `${_wsProto}//${window.location.host}/ws/telemetry`;

// API base (empty = same origin)
export const API_BASE = `${window.location.protocol}//${window.location.host}`;

// Map configuration
export const MAP = {
  TRAIL_MAX_POINTS: 2000,
  TRAIL_MIN_DISTANCE: 0.5,       // meters — skip points closer than this
  DEFAULT_CAMERA_PITCH: -35,     // degrees
  DEFAULT_CAMERA_RANGE: 400,     // meters
  HEADING_ARROW_LENGTH: 60,      // meters
};

// Tile layer URLs  (all free, no extra token required)
export const MAP_STYLES = {
  // ESRI World Imagery — high-res satellite
  satellite: 'https://server.arcgisonline.com/ArcGIS/rest/services/World_Imagery/MapServer/tile/{z}/{y}/{x}',
  // ESRI Boundaries + Places label overlay for satellite mode
  labels:    'https://server.arcgisonline.com/ArcGIS/rest/services/Reference/World_Boundaries_and_Places/MapServer/tile/{z}/{y}/{x}',
  // CartoDB Dark Matter — clean dark vector map
  dark:      'https://basemaps.cartocdn.com/dark_all/{z}/{x}/{y}{r}.png',
};

// ── Relay mode (optional) ──────────────────────────────────────────────────
// Connect this GCS remotely via the relay server instead of a local backend.
// Leave both values as empty strings to use the local backend (default).
//
// How to get tokens:
//   cd relay
//   RELAY_SECRET=<your-secret> python auth.py generate --channel my-fleet --role operator
//
// Relay URL — use your Mac's LAN IP so phone/tablet on the same WiFi can reach it.
// Switch to wss:// when deploying to a public cloud relay with TLS.
export const RELAY_URL   = '';
// Operator token — grants full command authority. Keep private.
export const RELAY_TOKEN = '';
