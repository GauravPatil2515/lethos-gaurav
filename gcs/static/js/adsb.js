/**
 * adsb.js — Phase 4 / Subagent 4: Collision Avoidance Display (ADS-B)
 *
 * Exports:
 *   getAdsbHTML()      → HTML string for the sidebar panel
 *   initAdsb(viewer, store) → wires websocket → map entities + panel
 */

// ─── Design tokens ────────────────────────────────────────────────────────────
const T = {
  bg:      '#0b0d11',
  hdr:     'rgba(255,255,255,0.07)',
  accent:  '#67e8f9',
  warning: '#f59e0b',
  danger:  '#f87171',
  font:    "'JetBrains Mono', monospace",
};

// ─── Haversine distance (degrees → km) ────────────────────────────────────────
function haversineKm(lat1, lon1, lat2, lon2) {
  const R = 6371;
  const dLat = (lat2 - lat1) * Math.PI / 180;
  const dLon = (lon2 - lon1) * Math.PI / 180;
  const a =
    Math.sin(dLat / 2) ** 2 +
    Math.cos(lat1 * Math.PI / 180) *
    Math.cos(lat2 * Math.PI / 180) *
    Math.sin(dLon / 2) ** 2;
  return R * 2 * Math.atan2(Math.sqrt(a), Math.sqrt(1 - a));
}

// ─── Emitter type label ────────────────────────────────────────────────────────
function emitterLabel(type) {
  const map = {
    0: 'Unknown', 1: 'Light', 2: 'Small', 3: 'Large',
    4: 'High-Vortex', 5: 'Heavy', 6: 'Highly-Maneuv', 7: 'Rotorcraft',
    9: 'Glider', 10: 'Lighter-Air', 11: 'Parachute', 12: 'Ultra-Light',
    14: 'UAV', 15: 'Space', 17: 'Surface-Emerg', 18: 'Surface-Svc',
    19: 'Point-Obstacle',
  };
  return map[type] ?? `Type-${type}`;
}

// ─── Panel HTML ───────────────────────────────────────────────────────────────
export function getAdsbHTML() {
  return /* html */`
<style>
  #adsb-panel {
    background: ${T.bg};
    font-family: ${T.font};
    color: #e2e8f0;
    display: flex;
    flex-direction: column;
    height: 100%;
    overflow: hidden;
  }

  #adsb-panel .adsb-header {
    display: flex;
    align-items: center;
    gap: 8px;
    padding: 10px 12px 8px;
    border-bottom: 1px solid rgba(255,255,255,0.08);
    flex-shrink: 0;
  }

  #adsb-panel .adsb-header h3 {
    margin: 0;
    font-size: 13px;
    font-weight: 600;
    letter-spacing: 0.04em;
    color: ${T.accent};
    text-transform: uppercase;
    flex: 1;
  }

  #adsb-count-badge {
    background: rgba(103,232,249,0.18);
    color: ${T.accent};
    border: 1px solid rgba(103,232,249,0.35);
    border-radius: 10px;
    font-size: 11px;
    font-weight: 700;
    padding: 1px 8px;
    min-width: 22px;
    text-align: center;
    transition: background 0.2s;
  }

  #adsb-count-badge.has-contacts {
    background: rgba(103,232,249,0.28);
  }

  /* Closest-approach banner */
  #adsb-closest-banner {
    display: none;
    margin: 8px 10px 0;
    padding: 7px 10px;
    border-radius: 6px;
    font-size: 11px;
    background: rgba(245,158,11,0.12);
    border: 1px solid rgba(245,158,11,0.3);
    color: ${T.warning};
    flex-shrink: 0;
  }

  #adsb-closest-banner.danger {
    background: rgba(248,113,113,0.13);
    border-color: rgba(248,113,113,0.4);
    color: ${T.danger};
  }

  #adsb-closest-banner .banner-row {
    display: flex;
    justify-content: space-between;
    align-items: center;
    gap: 6px;
  }

  #adsb-closest-banner .banner-label {
    font-weight: 700;
    letter-spacing: 0.03em;
    text-transform: uppercase;
    font-size: 10px;
    opacity: 0.75;
  }

  #adsb-closest-banner .banner-callsign {
    font-weight: 700;
    font-size: 12px;
    letter-spacing: 0.05em;
  }

  #adsb-closest-banner .banner-dist {
    font-size: 13px;
    font-weight: 800;
  }

  #adsb-closest-banner .warn-badge {
    background: ${T.warning};
    color: #1a1200;
    border-radius: 4px;
    padding: 1px 5px;
    font-size: 10px;
    font-weight: 800;
    letter-spacing: 0.04em;
  }

  #adsb-closest-banner.danger .warn-badge {
    background: ${T.danger};
    color: #1a0000;
  }

  /* Table area */
  #adsb-table-wrap {
    flex: 1;
    overflow-y: auto;
    padding: 8px 0 4px;
  }

  #adsb-table-wrap::-webkit-scrollbar { width: 4px; }
  #adsb-table-wrap::-webkit-scrollbar-track { background: transparent; }
  #adsb-table-wrap::-webkit-scrollbar-thumb { background: rgba(103,232,249,0.2); border-radius: 2px; }

  #adsb-table {
    width: 100%;
    border-collapse: collapse;
    font-size: 11px;
  }

  #adsb-table thead th {
    background: ${T.hdr};
    color: rgba(255,255,255,0.45);
    font-weight: 600;
    letter-spacing: 0.05em;
    text-transform: uppercase;
    font-size: 9.5px;
    padding: 5px 8px;
    position: sticky;
    top: 0;
    z-index: 1;
    text-align: left;
    white-space: nowrap;
  }

  #adsb-table thead th:last-child { text-align: right; }

  #adsb-table tbody tr {
    cursor: pointer;
    border-bottom: 1px solid rgba(255,255,255,0.04);
    transition: background 0.15s;
  }

  #adsb-table tbody tr:hover {
    background: rgba(103,232,249,0.06);
  }

  #adsb-table tbody tr.adsb-row-selected {
    background: rgba(103,232,249,0.12);
    outline: 1px solid rgba(103,232,249,0.25);
  }

  #adsb-table tbody tr.adsb-row-closest td:first-child {
    border-left: 2px solid ${T.warning};
  }

  #adsb-table tbody tr.adsb-row-closest.danger td:first-child {
    border-left: 2px solid ${T.danger};
  }

  #adsb-table td {
    padding: 5px 8px;
    white-space: nowrap;
    vertical-align: middle;
  }

  .adsb-callsign {
    font-weight: 700;
    color: #f1f5f9;
    letter-spacing: 0.05em;
  }

  .adsb-icao {
    color: rgba(255,255,255,0.4);
    font-size: 10px;
  }

  .adsb-alt { color: #a5f3fc; }
  .adsb-hdg { color: #e2e8f0; }
  .adsb-spd { color: #e2e8f0; }

  .adsb-age {
    text-align: right;
    color: rgba(255,255,255,0.4);
    font-size: 10px;
  }

  .adsb-age.age-stale { color: ${T.warning}; }

  /* Empty state */
  #adsb-empty {
    display: flex;
    flex-direction: column;
    align-items: center;
    justify-content: center;
    height: 120px;
    color: rgba(255,255,255,0.2);
    font-size: 12px;
    gap: 6px;
  }

  #adsb-empty svg {
    opacity: 0.2;
  }
</style>

<div id="adsb-panel">
  <div class="adsb-header">
    <h3>ADS-B Traffic</h3>
    <span id="adsb-count-badge">0</span>
  </div>

  <div id="adsb-closest-banner">
    <div class="banner-row">
      <span class="banner-label">Closest Approach</span>
      <span class="warn-badge" id="adsb-warn-badge">⚠ NEAR</span>
    </div>
    <div class="banner-row" style="margin-top:4px">
      <span class="banner-callsign" id="adsb-closest-callsign">—</span>
      <span class="banner-dist" id="adsb-closest-dist">—</span>
    </div>
  </div>

  <div id="adsb-table-wrap">
    <div id="adsb-empty">
      <svg width="32" height="32" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.5">
        <path d="M12 2L4 10l8 2 8-2L12 2z"/>
        <path d="M4 10l8 12 8-12"/>
      </svg>
      <span>No ADS-B contacts</span>
    </div>
    <table id="adsb-table" style="display:none">
      <thead>
        <tr>
          <th>Callsign / ICAO</th>
          <th>Alt m</th>
          <th>Hdg°</th>
          <th>Spd m/s</th>
          <th>Age s</th>
        </tr>
      </thead>
      <tbody id="adsb-tbody"></tbody>
    </table>
  </div>
</div>
`;
}

// ─── Module-level state ────────────────────────────────────────────────────────
const _contacts   = new Map();   // icao_str → {data, lastSeen, entity}
let   _dataSource = null;        // Cesium CustomDataSource
let   _viewer     = null;
let   _store      = null;
let   _sweepTimer = null;
let   _selectedIcao = null;

// Build a Cesium billboard image using PinBuilder (red pin)
function _buildPin() {
  if (!window.Cesium) return undefined;
  try {
    const pb = new window.Cesium.PinBuilder();
    return pb.fromColor(window.Cesium.Color.fromCssColorString(T.danger), 36);
  } catch (e) {
    return undefined;
  }
}

let _pinCanvas = null;

// ─── Map helpers ──────────────────────────────────────────────────────────────
function _ensureDataSource() {
  if (!_viewer || !window.Cesium) return false;
  if (_dataSource) return true;
  try {
    _dataSource = new window.Cesium.CustomDataSource('adsb-traffic');
    _viewer.dataSources.add(_dataSource);
    return true;
  } catch (e) {
    console.warn('[adsb] Failed to create CustomDataSource:', e);
    return false;
  }
}

function _upsertEntity(icao, contact) {
  if (!_ensureDataSource()) return;
  const C = window.Cesium;
  const d = contact.data;

  if (!_pinCanvas) _pinCanvas = _buildPin();

  const pos = C.Cartesian3.fromDegrees(
    parseFloat(d.lon) || 0,
    parseFloat(d.lat) || 0,
    parseFloat(d.alt_m) || 0,
  );

  if (contact.entity) {
    try {
      contact.entity.position = new C.ConstantPositionProperty(pos);
      if (contact.entity.label) {
        contact.entity.label.text = new C.ConstantProperty(
          (d.callsign || '').trim() || icao
        );
      }
    } catch (e) {
      // entity may have been removed; recreate
      contact.entity = null;
    }
  }

  if (!contact.entity) {
    const callsign = (d.callsign || '').trim() || `0x${Number(d.icao).toString(16).toUpperCase()}`;
    const entityDef = {
      id: `adsb-${icao}`,
      name: callsign,
      position: pos,
      label: {
        text: callsign,
        font: "11px 'JetBrains Mono', monospace",
        fillColor: C.Color.WHITE,
        outlineColor: C.Color.BLACK,
        outlineWidth: 2,
        style: C.LabelStyle.FILL_AND_OUTLINE,
        verticalOrigin: C.VerticalOrigin.TOP,
        pixelOffset: new C.Cartesian2(0, 10),
        distanceDisplayCondition: new C.DistanceDisplayCondition(0, 2_000_000),
      },
    };

    if (_pinCanvas) {
      entityDef.billboard = {
        image: _pinCanvas,
        verticalOrigin: C.VerticalOrigin.BOTTOM,
        scale: 0.7,
        distanceDisplayCondition: new C.DistanceDisplayCondition(0, 4_000_000),
      };
    } else {
      entityDef.point = {
        pixelSize: 10,
        color: C.Color.fromCssColorString(T.danger),
        outlineColor: C.Color.WHITE,
        outlineWidth: 1,
      };
    }

    try {
      // Remove stale entity with same id if exists
      const prev = _dataSource.entities.getById(`adsb-${icao}`);
      if (prev) _dataSource.entities.remove(prev);
      contact.entity = _dataSource.entities.add(entityDef);
    } catch (e) {
      console.warn('[adsb] Failed to add entity:', e);
    }
  }
}

function _removeEntity(icao) {
  if (!_dataSource) return;
  try {
    const ent = _dataSource.entities.getById(`adsb-${icao}`);
    if (ent) _dataSource.entities.remove(ent);
  } catch (e) { /* ignore */ }
}

// ─── Panel rendering ──────────────────────────────────────────────────────────
function _renderPanel() {
  const badge   = document.getElementById('adsb-count-badge');
  const empty   = document.getElementById('adsb-empty');
  const table   = document.getElementById('adsb-table');
  const tbody   = document.getElementById('adsb-tbody');
  const banner  = document.getElementById('adsb-closest-banner');
  const bannerCS = document.getElementById('adsb-closest-callsign');
  const bannerDist = document.getElementById('adsb-closest-dist');
  const warnBadge = document.getElementById('adsb-warn-badge');

  if (!badge || !tbody) return; // panel not mounted yet

  const count = _contacts.size;
  badge.textContent = count;
  badge.classList.toggle('has-contacts', count > 0);

  if (count === 0) {
    empty && (empty.style.display = 'flex');
    table && (table.style.display = 'none');
    banner && (banner.style.display = 'none');
    return;
  }

  empty && (empty.style.display = 'none');
  table && (table.style.display = 'table');

  // Compute closest approach
  let closestIcao = null;
  let closestDist = Infinity;
  const ownPos = _store ? (() => { try { return _store.getSelectedSummary(); } catch(e) { return null; } })() : null;

  const now = Date.now();
  let html = '';

  const sortedContacts = [..._contacts.entries()].sort(([, a], [, b]) => {
    const callA = (a.data.callsign || '').trim();
    const callB = (b.data.callsign || '').trim();
    return callA.localeCompare(callB);
  });

  for (const [icao, contact] of sortedContacts) {
    const d = contact.data;
    const ageSec = Math.round((now - contact.lastSeen) / 1000);
    const callsign = (d.callsign || '').trim() || '—';
    const icaoHex  = '0x' + Number(d.icao || 0).toString(16).toUpperCase().padStart(6, '0');
    const alt      = d.alt_m != null ? Math.round(d.alt_m) : '—';
    const hdg      = d.heading_deg != null ? Math.round(d.heading_deg) : '—';
    const spd      = d.hor_vel_ms != null ? d.hor_vel_ms.toFixed(1) : '—';
    const stale    = ageSec > 15;

    let dist = null;
    if (ownPos && ownPos.lat != null && d.lat != null) {
      dist = haversineKm(ownPos.lat, ownPos.lon, d.lat, d.lon);
      if (dist < closestDist) {
        closestDist = dist;
        closestIcao = icao;
      }
    }

    const isSelected = icao === _selectedIcao;
    const isClosest  = icao === closestIcao;

    html += `<tr class="adsb-row${isSelected ? ' adsb-row-selected' : ''}${isClosest && closestDist < 50 ? ' adsb-row-closest' : ''}${isClosest && closestDist < 5 ? ' danger' : ''}"
               data-icao="${icao}"
               title="Emitter: ${emitterLabel(d.emitter_type)} | Squawk: ${d.squawk ?? '—'} | VVel: ${d.ver_vel_ms != null ? d.ver_vel_ms.toFixed(1) : '—'} m/s${dist != null ? ` | Dist: ${dist.toFixed(2)} km` : ''}">
      <td>
        <div class="adsb-callsign">${callsign}</div>
        <div class="adsb-icao">${icaoHex}</div>
      </td>
      <td class="adsb-alt">${alt}</td>
      <td class="adsb-hdg">${hdg}</td>
      <td class="adsb-spd">${spd}</td>
      <td class="adsb-age${stale ? ' age-stale' : ''}">${ageSec}s</td>
    </tr>`;
  }

  tbody.innerHTML = html;

  // Wire row clicks
  tbody.querySelectorAll('tr[data-icao]').forEach(row => {
    row.addEventListener('click', () => _onRowClick(row.dataset.icao));
  });

  // Closest-approach banner
  if (closestIcao && closestDist < Infinity && ownPos) {
    const near = closestDist < 5;
    banner.style.display = 'block';
    banner.className     = near ? 'danger' : '';
    const cs = (_contacts.get(closestIcao)?.data?.callsign || '').trim() ||
               `0x${Number(_contacts.get(closestIcao)?.data?.icao || 0).toString(16).toUpperCase()}`;
    bannerCS.textContent   = cs;
    bannerDist.textContent = closestDist.toFixed(2) + ' km';
    warnBadge.style.display = near ? '' : 'none';
  } else {
    banner.style.display = 'none';
  }
}

function _onRowClick(icao) {
  _selectedIcao = icao;
  _panToIcao(icao);
  _renderPanel(); // re-render to show selection
}

function _panToIcao(icao) {
  if (!_viewer || !window.Cesium) return;
  const contact = _contacts.get(icao);
  if (!contact) return;
  const d = contact.data;
  if (d.lat == null || d.lon == null) return;
  try {
    _viewer.camera.flyTo({
      destination: window.Cesium.Cartesian3.fromDegrees(
        parseFloat(d.lon),
        parseFloat(d.lat),
        Math.max(parseFloat(d.alt_m) || 0, 0) + 8000,
      ),
      duration: 1.5,
    });
  } catch (e) {
    console.warn('[adsb] Camera flyTo failed:', e);
  }
}

// ─── Stale sweep ──────────────────────────────────────────────────────────────
function _sweepStale() {
  const cutoff = Date.now() - 30_000;
  for (const [icao, contact] of _contacts.entries()) {
    if (contact.lastSeen < cutoff) {
      _removeEntity(icao);
      _contacts.delete(icao);
    }
  }
  _renderPanel();
}

// ─── Telemetry handler ────────────────────────────────────────────────────────
function _onTelemetry(payload) {
  const vehicles = payload?._adsb_vehicles;
  if (!vehicles || typeof vehicles !== 'object') return;

  for (const [icaoKey, data] of Object.entries(vehicles)) {
    const contact = _contacts.get(icaoKey);
    if (contact) {
      contact.data     = data;
      contact.lastSeen = Date.now();
    } else {
      _contacts.set(icaoKey, { data, lastSeen: Date.now(), entity: null });
    }
    _upsertEntity(icaoKey, _contacts.get(icaoKey));
  }

  _renderPanel();
}

// ─── Public init ──────────────────────────────────────────────────────────────
export function initAdsb(viewer, store) {
  _viewer = viewer;
  _store  = store;

  if (!window.Cesium) {
    console.warn('[adsb] Cesium not loaded — map rendering disabled');
  }
  if (!viewer) {
    console.warn('[adsb] viewer is null — map rendering disabled');
  }

  // Subscribe to telemetry
  if (store && typeof store.subscribe === 'function') {
    store.subscribe(_onTelemetry);
  } else {
    console.warn('[adsb] store.subscribe not available');
  }

  // Stale-contact sweep every 5 s
  if (_sweepTimer) clearInterval(_sweepTimer);
  _sweepTimer = setInterval(_sweepStale, 5_000);

  // Initial render (empty state)
  _renderPanel();
}
