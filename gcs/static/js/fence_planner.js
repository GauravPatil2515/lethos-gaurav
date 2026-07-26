/* ═══════════════════════════════════════════════════════════════════════
   Fence Planner — Phase 2 (multi-zone fix)
   Draw INDEPENDENT inclusion AND exclusion geofence polygons, plus rally
   points on the CesiumJS globe, then upload to vehicle via MAVLink.

   Bug fixes vs Phase 1:
   • Camera fly on vertex place: replaced scene.pickPosition() with
     globe.pick(ray) → pickEllipsoid() fallback (no depth-buffer reliance)
   • Zone architecture: each zone has its own vertices + Cesium entities;
     switching zone type no longer recolors the other zone
   ═══════════════════════════════════════════════════════════════════════ */

import { API_BASE } from './config.js';

/* ─── module state ────────────────────────────────────────────────────── */

/**
 * Per-zone state. Each zone owns its own vertices array + Cesium entities.
 * @type {{ inclusion: ZoneState, exclusion: ZoneState }}
 * @typedef {{ vertices: Array<{lat:number,lon:number,_entity:object}>, polyEntity: object|null, outlineEntity: object|null }} ZoneState
 */
const _zones = {
  inclusion: { vertices: [], polyEntity: null, outlineEntity: null },
  exclusion:  { vertices: [], polyEntity: null, outlineEntity: null },
};

/** @type {'inclusion'|'exclusion'} Active zone for click placement */
let _activeZone = 'inclusion';

/** @type {boolean} Whether left-click on globe adds a fence vertex */
let _fenceEditMode = false;

/** @type {Array<{lat:number, lon:number, alt:number, _entity:object}>} */
let _rallyPoints = [];

/** @type {boolean} Whether left-click on globe places a rally point */
let _rallyEditMode = false;

/** @type {object|null} Cesium viewer instance */
let _viewer = null;

/** @type {object|null} ScreenSpaceEventHandler */
let _clickHandler = null;

/** @type {function|null} Named Escape keydown handler for cleanup */
let _fenceEscHandler = null;

/* ─── colour helpers ──────────────────────────────────────────────────── */

const _COLORS = {
  inclusion: {
    fill:   () => Cesium.Color.fromBytes(34,  197,  94, 38),
    line:   () => Cesium.Color.fromBytes(34,  197,  94, 200),
    vertex: () => Cesium.Color.fromCssColorString('#4ade80'),
  },
  exclusion: {
    fill:   () => Cesium.Color.fromBytes(239,  68,  68, 38),
    line:   () => Cesium.Color.fromBytes(239,  68,  68, 200),
    vertex: () => Cesium.Color.fromCssColorString('#f87171'),
  },
};

/** Prefix letter for vertex labels: I0..In for inclusion, X0..Xn for exclusion */
function _zonePrefix(zoneType) { return zoneType === 'inclusion' ? 'I' : 'X'; }

/* ─── initialise ─────────────────────────────────────────────────────── */

/**
 * Initialise the fence planner with a CesiumJS Viewer.
 * Must be called before any other API.
 * @param {object} viewer — Cesium.Viewer instance
 */
export function initFencePlanner(viewer) {
  _viewer = viewer;

  _clickHandler = new Cesium.ScreenSpaceEventHandler(viewer.scene.canvas);

  _clickHandler.setInputAction((click) => {
    /* Skip if clicking on an existing entity */
    const picked = _viewer.scene.pick(click.position);
    if (Cesium.defined(picked) && Cesium.defined(picked.id)) return;

    /* ── Bug fix: use globe.pick(ray) to avoid depth-buffer camera fly ── */
    const ray = _viewer.camera.getPickRay(click.position);
    let cartesian = null;
    try { cartesian = _viewer.scene.globe.pick(ray, _viewer.scene); } catch (_) {}
    if (!cartesian) {
      cartesian = _viewer.camera.pickEllipsoid(
        click.position,
        _viewer.scene.globe.ellipsoid,
      );
    }
    if (!cartesian) return;

    const carto = Cesium.Cartographic.fromCartesian(cartesian);
    const lat   = Cesium.Math.toDegrees(carto.latitude);
    const lon   = Cesium.Math.toDegrees(carto.longitude);

    if (_fenceEditMode) {
      _addVertex(_activeZone, lat, lon);
      return;
    }
    if (_rallyEditMode) {
      _addRallyPoint(lat, lon, 50);
      return;
    }
  }, Cesium.ScreenSpaceEventType.LEFT_CLICK);
}

/* ─── fence vertices ─────────────────────────────────────────────────── */

/**
 * Add a vertex to the given zone, create its Cesium point+label entity,
 * then re-render that zone's polygon.
 * @param {'inclusion'|'exclusion'} zoneType
 */
function _addVertex(zoneType, lat, lon) {
  const zone   = _zones[zoneType];
  const n      = zone.vertices.length;
  const prefix = _zonePrefix(zoneType);
  const colors = _COLORS[zoneType];

  const entity = _viewer.entities.add({
    name: `fence-${zoneType}-${n}`,
    position: Cesium.Cartesian3.fromDegrees(lon, lat),
    point: {
      pixelSize:  8,
      color:      colors.vertex(),
      outlineColor: Cesium.Color.WHITE,
      outlineWidth: 1,
      disableDepthTestDistance: Number.POSITIVE_INFINITY,
    },
    label: {
      text:         `${prefix}${n}`,
      font:         '9px monospace',
      style:        Cesium.LabelStyle.FILL_AND_OUTLINE,
      outlineWidth: 2,
      verticalOrigin:  Cesium.VerticalOrigin.BOTTOM,
      pixelOffset:     new Cesium.Cartesian2(0, -12),
      fillColor:       colors.vertex(),
      outlineColor:    Cesium.Color.BLACK,
      disableDepthTestDistance: Number.POSITIVE_INFINITY,
      showBackground:    true,
      backgroundColor:   Cesium.Color.fromCssColorString('#080b12').withAlpha(0.75),
      backgroundPadding: new Cesium.Cartesian2(4, 2),
    },
  });

  zone.vertices.push({ lat, lon, _entity: entity });
  _renderZonePolygon(zoneType);
  _renderFenceList();
}

/**
 * Remove a vertex from a zone by index, remove its entity, re-render.
 * @param {'inclusion'|'exclusion'} zoneType
 * @param {number} index
 */
function _removeVertex(zoneType, index) {
  const zone   = _zones[zoneType];
  const prefix = _zonePrefix(zoneType);
  const v = zone.vertices[index];
  if (v && v._entity) _viewer.entities.remove(v._entity);
  zone.vertices.splice(index, 1);

  /* Re-label remaining vertices */
  zone.vertices.forEach((vx, i) => {
    if (vx._entity) {
      if (vx._entity.label) vx._entity.label.text = new Cesium.ConstantProperty(`${prefix}${i}`);
      vx._entity.name = `fence-${zoneType}-${i}`;
    }
  });

  _renderZonePolygon(zoneType);
  _renderFenceList();
}

/* ─── fence polygon ──────────────────────────────────────────────────── */

/**
 * Rebuild the polygon + outline for one zone only.
 * The other zone is completely untouched.
 * @param {'inclusion'|'exclusion'} zoneType
 */
function _renderZonePolygon(zoneType) {
  const zone   = _zones[zoneType];
  const colors = _COLORS[zoneType];

  /* Remove old entities for this zone */
  if (zone.polyEntity)    { _viewer.entities.remove(zone.polyEntity);    zone.polyEntity    = null; }
  if (zone.outlineEntity) { _viewer.entities.remove(zone.outlineEntity); zone.outlineEntity = null; }

  if (zone.vertices.length < 3) return;

  const positions = zone.vertices.map(v => Cesium.Cartesian3.fromDegrees(v.lon, v.lat));

  /* Filled polygon — no classificationType to avoid camera side-effects */
  zone.polyEntity = _viewer.entities.add({
    name: `fence-polygon-${zoneType}`,
    polygon: {
      hierarchy:         new Cesium.PolygonHierarchy(positions),
      material:          colors.fill(),
      perPositionHeight: false,
      // NOTE: classificationType intentionally omitted — it caused camera fly
    },
  });

  /* Outline polyline — close back to first vertex */
  const outlinePositions = [...positions, positions[0]];
  zone.outlineEntity = _viewer.entities.add({
    name: `fence-outline-${zoneType}`,
    polyline: {
      positions:     outlinePositions,
      width:         2,
      material:      colors.line(),
      clampToGround: true,
    },
  });
}

/* ─── rally points ───────────────────────────────────────────────────── */

function _addRallyPoint(lat, lon, alt) {
  const n = _rallyPoints.length;
  const entity = _viewer.entities.add({
    name: `rally-${n}`,
    position: Cesium.Cartesian3.fromDegrees(lon, lat),
    point: {
      pixelSize:  12,
      color:      Cesium.Color.fromCssColorString('#a855f7'),
      outlineColor: Cesium.Color.WHITE,
      outlineWidth: 1.5,
      disableDepthTestDistance: Number.POSITIVE_INFINITY,
    },
    label: {
      text:         `R-${n}`,
      font:         '9px monospace',
      style:        Cesium.LabelStyle.FILL_AND_OUTLINE,
      outlineWidth: 2,
      verticalOrigin:  Cesium.VerticalOrigin.BOTTOM,
      pixelOffset:     new Cesium.Cartesian2(0, -16),
      fillColor:       Cesium.Color.fromCssColorString('#a855f7'),
      outlineColor:    Cesium.Color.BLACK,
      disableDepthTestDistance: Number.POSITIVE_INFINITY,
      showBackground:    true,
      backgroundColor:   Cesium.Color.fromCssColorString('#080b12').withAlpha(0.75),
      backgroundPadding: new Cesium.Cartesian2(4, 2),
    },
  });

  _rallyPoints.push({ lat, lon, alt, _entity: entity });
  _renderRallyList();
}

function _removeRallyPoint(index) {
  const rp = _rallyPoints[index];
  if (rp && rp._entity) _viewer.entities.remove(rp._entity);
  _rallyPoints.splice(index, 1);

  /* Re-label remaining rally points */
  _rallyPoints.forEach((rp, i) => {
    if (rp._entity && rp._entity.label) {
      rp._entity.label.text = new Cesium.ConstantProperty(`R-${i}`);
      rp._entity.name = `rally-${i}`;
    }
  });

  _renderRallyList();
}

/* ─── public API — edit mode ─────────────────────────────────────────── */

/**
 * Enable or disable fence vertex placement mode.
 * Switching zone type does NOT alter the other zone's entities.
 * @param {boolean} enabled
 * @param {'inclusion'|'exclusion'} [type]
 */
export function setFenceEditMode(enabled, type) {
  _fenceEditMode = !!enabled;
  if (type && (type === 'inclusion' || type === 'exclusion')) {
    _activeZone = type;
    _updateFenceTypeSelect();
  }
  if (_fenceEditMode) _rallyEditMode = false;  // mutual exclusion
}

/** @returns {boolean} */
export function getFenceEditMode() { return _fenceEditMode; }

/**
 * Enable or disable rally point placement mode.
 * @param {boolean} enabled
 */
export function setRallyEditMode(enabled) {
  _rallyEditMode = !!enabled;
  if (_rallyEditMode) _fenceEditMode = false;
}

/** @returns {boolean} */
export function getRallyEditMode() { return _rallyEditMode; }

/* ─── public API — clear ─────────────────────────────────────────────── */

/**
 * Clear fence vertices and polygons.
 * @param {'inclusion'|'exclusion'|'all'} [which='all']
 */
export function clearFence(which) {
  const targets = (!which || which === 'all')
    ? ['inclusion', 'exclusion']
    : [which];

  for (const zoneType of targets) {
    const zone = _zones[zoneType];
    zone.vertices.forEach(v => { if (v._entity) _viewer.entities.remove(v._entity); });
    zone.vertices = [];
    if (zone.polyEntity)    { _viewer.entities.remove(zone.polyEntity);    zone.polyEntity    = null; }
    if (zone.outlineEntity) { _viewer.entities.remove(zone.outlineEntity); zone.outlineEntity = null; }
  }
  _renderFenceList();
}

/** Remove all rally points from the globe. */
export function clearRally() {
  _rallyPoints.forEach(rp => { if (rp._entity) _viewer.entities.remove(rp._entity); });
  _rallyPoints = [];
  _renderRallyList();
}

/* ─── public API — upload / download ────────────────────────────────── */

/**
 * POST fence vertices to /fence/upload.
 * Sends inclusion zone first (if ≥3 pts), then exclusion zone (if ≥3 pts).
 * @returns {Promise<object>}
 */
export async function uploadFence() {
  const results = [];
  _setStatus('fence-status', '⏳ Uploading fence…');

  for (const zoneType of ['inclusion', 'exclusion']) {
    const zone = _zones[zoneType];
    if (zone.vertices.length < 3) continue;

    const fence = zone.vertices.map(v => ({ lat: v.lat, lon: v.lon }));
    try {
      const res  = await fetch(`${API_BASE}/fence/upload`, {
        method:  'POST',
        headers: { 'Content-Type': 'application/json' },
        body:    JSON.stringify({ fence, type: zoneType }),
      });
      const data = await res.json();
      results.push(res.ok
        ? `✓ ${zoneType} (${fence.length} pts)`
        : `✗ ${zoneType}: ${data.detail || data.error || res.statusText}`);
    } catch (err) {
      results.push(`✗ ${zoneType}: ${err.message}`);
    }
  }

  if (results.length === 0) {
    _setStatus('fence-status', '⚠ No zones with ≥3 pts to upload');
  } else {
    _setStatus('fence-status', results.join(' | '));
  }
  return results;
}

/**
 * GET /fence/download and populate the matching zone on the globe.
 * Downloads inclusion by default; pass type param via query if backend supports it.
 * @returns {Promise<object>}
 */
export async function downloadFence() {
  _setStatus('fence-status', '⏳ Downloading fence…');
  try {
    const res  = await fetch(`${API_BASE}/fence/download`);
    const data = await res.json();
    if (!res.ok) {
      _setStatus('fence-status', `✗ ${data.detail || data.error || res.statusText}`);
      return data;
    }

    /* Populate only the zone that matches data.type; leave other zone intact */
    const zoneType = (data.type === 'exclusion') ? 'exclusion' : 'inclusion';
    clearFence(zoneType);
    (data.fence || []).forEach(pt => _addVertex(zoneType, pt.lat, pt.lon));
    _setStatus('fence-status', `✓ Loaded ${_zones[zoneType].vertices.length} pts (${zoneType})`);
    _updateFenceTypeSelect();
    return data;
  } catch (err) {
    _setStatus('fence-status', `✗ ${err.message}`);
    throw err;
  }
}

/**
 * POST rally points to /rally/upload.
 * @returns {Promise<object>}
 */
export async function uploadRally() {
  const points = _rallyPoints.map(rp => ({ lat: rp.lat, lon: rp.lon, alt: rp.alt }));
  _setStatus('rally-status', '⏳ Uploading rally…');
  try {
    const res  = await fetch(`${API_BASE}/rally/upload`, {
      method:  'POST',
      headers: { 'Content-Type': 'application/json' },
      body:    JSON.stringify({ points }),
    });
    const data = await res.json();
    _setStatus('rally-status', res.ok
      ? `✓ Rally sent (${points.length} pts)`
      : `✗ ${data.detail || data.error || res.statusText}`);
    return data;
  } catch (err) {
    _setStatus('rally-status', `✗ ${err.message}`);
    throw err;
  }
}

/**
 * GET /rally/download and populate the globe with returned points.
 * @returns {Promise<object>}
 */
export async function downloadRally() {
  _setStatus('rally-status', '⏳ Downloading rally…');
  try {
    const res  = await fetch(`${API_BASE}/rally/download`);
    const data = await res.json();
    if (!res.ok) {
      _setStatus('rally-status', `✗ ${data.detail || data.error || res.statusText}`);
      return data;
    }

    clearRally();
    (data.points || []).forEach(pt => _addRallyPoint(pt.lat, pt.lon, pt.alt ?? 50));
    _setStatus('rally-status', `✓ Loaded ${_rallyPoints.length} pts`);
    return data;
  } catch (err) {
    _setStatus('rally-status', `✗ ${err.message}`);
    throw err;
  }
}

/* ─── panel HTML ─────────────────────────────────────────────────────── */

/** @returns {string} HTML string for the Geofence & Rally panel. */
export function getFencePanelHTML() {
  return /* html */`
<div class="panel" id="panel-fence-planner">
  <div class="panel-header">
    <span class="panel-indicator" style="background:#f87171"></span>
    <span class="panel-title">Geofence &amp; Rally</span>
    <span id="fence-badge" style="margin-left:auto;font-size:9px;color:var(--t-lo);font-family:var(--font-mono)">0i 0e 0r</span>
  </div>
  <div class="panel-body" style="padding:4px 0;">

    <!-- Fence section -->
    <div style="padding:4px 8px;font-size:9px;font-weight:700;text-transform:uppercase;letter-spacing:.06em;color:var(--t-lo);">Geofence</div>
    <div style="display:flex;gap:4px;padding:2px 8px 6px;flex-wrap:wrap;align-items:center;">
      <select id="fence-type-sel" style="font-size:10px;padding:2px 4px;background:var(--bg-input,#1a1f2e);color:var(--t-hi,#e2e8f0);border:1px solid rgba(255,255,255,0.1);border-radius:3px;">
        <option value="inclusion">➕ Inclusion</option>
        <option value="exclusion">⛔ Exclusion</option>
      </select>
      <button class="btn" id="btn-fence-edit" style="font-size:10px;padding:3px 8px;">✚ Draw</button>
      <button class="btn" id="btn-fence-download" style="font-size:10px;padding:3px 8px;">↓ Get</button>
      <button class="btn btn-accent" id="btn-fence-upload" style="font-size:10px;padding:3px 8px;">↑ Send</button>
    </div>
    <div style="display:flex;gap:4px;padding:0 8px 4px;flex-wrap:wrap;">
      <button class="btn btn-danger" id="btn-fence-clear-incl" style="font-size:9px;padding:2px 6px;" title="Clear inclusion zone">✕ Incl</button>
      <button class="btn btn-danger" id="btn-fence-clear-excl" style="font-size:9px;padding:2px 6px;" title="Clear exclusion zone">✕ Excl</button>
      <button class="btn btn-danger" id="btn-fence-clear-all"  style="font-size:9px;padding:2px 6px;" title="Clear all zones">✕ All</button>
    </div>
    <div id="fence-edit-hint" style="display:none;padding:2px 8px 4px;font-size:9px;color:#4ade80;border-bottom:1px solid rgba(74,222,128,0.2);">
      ● Click map to add <span id="fence-hint-zone">inclusion</span> vertex · Esc to finish
    </div>
    <div id="fence-list" style="max-height:120px;overflow-y:auto;padding:2px 0;"></div>
    <div id="fence-status" style="padding:2px 8px;font-size:9px;color:var(--t-lo);min-height:14px;"></div>

    <div style="height:1px;background:rgba(255,255,255,0.06);margin:4px 0;"></div>

    <!-- Rally section -->
    <div style="padding:4px 8px;font-size:9px;font-weight:700;text-transform:uppercase;letter-spacing:.06em;color:var(--t-lo);">Rally Points</div>
    <div style="display:flex;gap:4px;padding:2px 8px 6px;flex-wrap:wrap;">
      <button class="btn" id="btn-rally-edit" style="font-size:10px;padding:3px 8px;">✚ Place</button>
      <button class="btn" id="btn-rally-download" style="font-size:10px;padding:3px 8px;">↓ Get</button>
      <button class="btn btn-accent" id="btn-rally-upload" style="font-size:10px;padding:3px 8px;">↑ Send</button>
      <button class="btn btn-danger" id="btn-rally-clear" style="font-size:10px;padding:3px 8px;">✕</button>
    </div>
    <div id="rally-edit-hint" style="display:none;padding:2px 8px 4px;font-size:9px;color:#a855f7;border-bottom:1px solid rgba(168,85,247,0.2);">
      ● Click map to place rally point · Esc to finish
    </div>
    <div id="rally-list" style="max-height:80px;overflow-y:auto;padding:2px 0;"></div>
    <div id="rally-status" style="padding:2px 8px;font-size:9px;color:var(--t-lo);min-height:14px;"></div>
  </div>
</div>`;
}

/* ─── panel wiring ───────────────────────────────────────────────────── */

/**
 * Wire up panel button and input event listeners.
 * @param {HTMLElement} container — element containing the panel HTML
 */
export function initFencePanel(container) {
  const btnFenceEdit = container.querySelector('#btn-fence-edit');
  const fenceHint    = container.querySelector('#fence-edit-hint');
  const fenceHintZone = container.querySelector('#fence-hint-zone');

  /* ── fence draw toggle ── */
  btnFenceEdit && btnFenceEdit.addEventListener('click', () => {
    const next = !_fenceEditMode;
    setFenceEditMode(next, _activeZone);
    btnFenceEdit.textContent = next ? '■ Stop' : '✚ Draw';
    btnFenceEdit.style.color = next
      ? (_activeZone === 'inclusion' ? '#4ade80' : '#f87171')
      : '';
    if (fenceHint) fenceHint.style.display = next ? 'block' : 'none';
    _updateFenceHintColor(fenceHint, fenceHintZone);
  });

  /* ── zone type selector — switches active zone, does NOT touch entities ── */
  const typeSelect = container.querySelector('#fence-type-sel');
  typeSelect && typeSelect.addEventListener('change', () => {
    _activeZone = typeSelect.value;
    /* Update hint color live if edit mode is active */
    _updateFenceHintColor(fenceHint, fenceHintZone);
    /* If currently drawing, update button color */
    if (_fenceEditMode && btnFenceEdit) {
      btnFenceEdit.style.color = _activeZone === 'inclusion' ? '#4ade80' : '#f87171';
    }
  });

  /* ── fence download ── */
  const btnFenceDl = container.querySelector('#btn-fence-download');
  btnFenceDl && btnFenceDl.addEventListener('click', async () => {
    await downloadFence();
    _updateFenceTypeSelect();
  });

  /* ── fence upload ── */
  const btnFenceUl = container.querySelector('#btn-fence-upload');
  btnFenceUl && btnFenceUl.addEventListener('click', () => uploadFence());

  /* ── per-zone clear buttons ── */
  const btnClearIncl = container.querySelector('#btn-fence-clear-incl');
  const btnClearExcl = container.querySelector('#btn-fence-clear-excl');
  const btnClearAll  = container.querySelector('#btn-fence-clear-all');

  btnClearIncl && btnClearIncl.addEventListener('click', () => clearFence('inclusion'));
  btnClearExcl && btnClearExcl.addEventListener('click', () => clearFence('exclusion'));
  btnClearAll  && btnClearAll.addEventListener('click', () => {
    clearFence('all');
    if (fenceHint) fenceHint.style.display = 'none';
    if (btnFenceEdit) { btnFenceEdit.textContent = '✚ Draw'; btnFenceEdit.style.color = ''; }
    setFenceEditMode(false);
  });

  /* ── rally edit toggle ── */
  const btnRallyEdit = container.querySelector('#btn-rally-edit');
  const rallyHint    = container.querySelector('#rally-edit-hint');

  btnRallyEdit && btnRallyEdit.addEventListener('click', () => {
    const next = !_rallyEditMode;
    setRallyEditMode(next);
    btnRallyEdit.textContent = next ? '■ Stop' : '✚ Place';
    btnRallyEdit.style.color = next ? '#a855f7' : '';
    if (rallyHint) rallyHint.style.display = next ? 'block' : 'none';
    /* If rally mode activated, reset fence edit button */
    if (next && !_fenceEditMode && btnFenceEdit) {
      btnFenceEdit.textContent = '✚ Draw';
      btnFenceEdit.style.color = '';
      if (fenceHint) fenceHint.style.display = 'none';
    }
  });

  /* ── rally download / upload / clear ── */
  const btnRallyDl    = container.querySelector('#btn-rally-download');
  const btnRallyUl    = container.querySelector('#btn-rally-upload');
  const btnRallyClear = container.querySelector('#btn-rally-clear');

  btnRallyDl    && btnRallyDl.addEventListener('click', () => downloadRally());
  btnRallyUl    && btnRallyUl.addEventListener('click', () => uploadRally());
  btnRallyClear && btnRallyClear.addEventListener('click', () => {
    clearRally();
    if (rallyHint) rallyHint.style.display = 'none';
    if (btnRallyEdit) { btnRallyEdit.textContent = '✚ Place'; btnRallyEdit.style.color = ''; }
    setRallyEditMode(false);
  });

  /* ── Escape → exit both edit modes (guarded against duplicate listeners) ── */
  if (_fenceEscHandler) document.removeEventListener('keydown', _fenceEscHandler);
  _fenceEscHandler = (e) => {
    if (e.key !== 'Escape') return;
    if (_fenceEditMode) {
      setFenceEditMode(false);
      if (btnFenceEdit) { btnFenceEdit.textContent = '✚ Draw'; btnFenceEdit.style.color = ''; }
      if (fenceHint) fenceHint.style.display = 'none';
    }
    if (_rallyEditMode) {
      setRallyEditMode(false);
      if (btnRallyEdit) { btnRallyEdit.textContent = '✚ Place'; btnRallyEdit.style.color = ''; }
      if (rallyHint) rallyHint.style.display = 'none';
    }
  };
  document.addEventListener('keydown', _fenceEscHandler);
}

/** Update the hint bar color and zone name to match _activeZone. */
function _updateFenceHintColor(hintEl, hintZoneEl) {
  if (!hintEl) return;
  const isIncl = _activeZone === 'inclusion';
  hintEl.style.color = isIncl ? '#4ade80' : '#f87171';
  hintEl.style.borderBottomColor = isIncl
    ? 'rgba(74,222,128,0.18)'
    : 'rgba(248,113,113,0.15)';
  if (hintZoneEl) hintZoneEl.textContent = _activeZone;
}

/* ─── internal render helpers ────────────────────────────────────────── */

/** Update #fence-list and #fence-badge in the DOM — shows both zones. */
function _renderFenceList() {
  const listEl  = document.getElementById('fence-list');
  const badgeEl = document.getElementById('fence-badge');

  if (listEl) {
    const inclCount = _zones.inclusion.vertices.length;
    const exclCount = _zones.exclusion.vertices.length;
    let html = '';

    if (inclCount > 0) {
      html += `<div style="padding:1px 8px;font-size:8px;font-weight:700;color:#4ade80;text-transform:uppercase;letter-spacing:.05em;">➕ Inclusion (${inclCount})</div>`;
      html += _zones.inclusion.vertices.map((v, i) => `
        <div style="display:flex;align-items:center;gap:4px;padding:1px 8px;font-size:9px;font-family:var(--font-mono);color:var(--t-hi,#e2e8f0);">
          <span style="color:#4ade80;min-width:24px;">I${i}</span>
          <span style="flex:1;">${v.lat.toFixed(6)}, ${v.lon.toFixed(6)}</span>
          <button data-zone="inclusion" data-fence-del="${i}"
            style="background:none;border:none;cursor:pointer;color:#f87171;font-size:10px;padding:0 2px;line-height:1;" title="Remove">✕</button>
        </div>`).join('');
    }

    if (exclCount > 0) {
      html += `<div style="padding:1px 8px;font-size:8px;font-weight:700;color:#f87171;text-transform:uppercase;letter-spacing:.05em;margin-top:2px;">⛔ Exclusion (${exclCount})</div>`;
      html += _zones.exclusion.vertices.map((v, i) => `
        <div style="display:flex;align-items:center;gap:4px;padding:1px 8px;font-size:9px;font-family:var(--font-mono);color:var(--t-hi,#e2e8f0);">
          <span style="color:#f87171;min-width:24px;">X${i}</span>
          <span style="flex:1;">${v.lat.toFixed(6)}, ${v.lon.toFixed(6)}</span>
          <button data-zone="exclusion" data-fence-del="${i}"
            style="background:none;border:none;cursor:pointer;color:#f87171;font-size:10px;padding:0 2px;line-height:1;" title="Remove">✕</button>
        </div>`).join('');
    }

    if (inclCount === 0 && exclCount === 0) {
      html = '<div style="padding:2px 8px;font-size:9px;color:var(--t-lo);">No vertices yet</div>';
    }

    listEl.innerHTML = html;

    listEl.querySelectorAll('[data-fence-del]').forEach(btn => {
      btn.addEventListener('click', () => {
        _removeVertex(btn.dataset.zone, parseInt(btn.dataset.fenceDel, 10));
      });
    });
  }

  if (badgeEl) {
    const i = _zones.inclusion.vertices.length;
    const e = _zones.exclusion.vertices.length;
    const r = _rallyPoints.length;
    badgeEl.textContent = `${i}i ${e}e ${r}r`;
  }
}

/** Update #rally-list in the DOM. */
function _renderRallyList() {
  const listEl  = document.getElementById('rally-list');
  const badgeEl = document.getElementById('fence-badge');

  if (listEl) {
    listEl.innerHTML = _rallyPoints.map((rp, i) => `
      <div style="display:flex;align-items:center;gap:4px;padding:1px 8px;font-size:9px;font-family:var(--font-mono);color:var(--t-hi,#e2e8f0);">
        <span style="color:#a855f7;min-width:28px;">R${i}</span>
        <span style="min-width:120px;">${rp.lat.toFixed(6)}, ${rp.lon.toFixed(6)}</span>
        <input
          type="number"
          data-rally-alt="${i}"
          value="${rp.alt}"
          min="0" max="1000" step="1"
          style="width:46px;font-size:9px;padding:1px 3px;background:var(--bg-input,#1a1f2e);color:var(--t-hi,#e2e8f0);border:1px solid rgba(255,255,255,0.12);border-radius:3px;"
          title="Altitude (m)" />
        <span style="font-size:8px;color:var(--t-lo);">m</span>
        <button
          data-rally-del="${i}"
          style="background:none;border:none;cursor:pointer;color:#f87171;font-size:10px;padding:0 2px;line-height:1;"
          title="Remove rally point">✕</button>
      </div>`).join('');

    /* Altitude change handlers */
    listEl.querySelectorAll('[data-rally-alt]').forEach(inp => {
      inp.addEventListener('change', () => {
        const idx = parseInt(inp.dataset.rallyAlt, 10);
        if (_rallyPoints[idx]) _rallyPoints[idx].alt = parseFloat(inp.value) || 50;
      });
    });

    /* Delete handlers */
    listEl.querySelectorAll('[data-rally-del]').forEach(btn => {
      btn.addEventListener('click', () => {
        _removeRallyPoint(parseInt(btn.dataset.rallyDel, 10));
      });
    });
  }

  if (badgeEl) {
    const i = _zones.inclusion.vertices.length;
    const e = _zones.exclusion.vertices.length;
    const r = _rallyPoints.length;
    badgeEl.textContent = `${i}i ${e}e ${r}r`;
  }
}

/* ─── misc helpers ───────────────────────────────────────────────────── */

/** Write a message to a status element by id. Clears after 5 s. */
function _setStatus(elId, msg) {
  const el = document.getElementById(elId);
  if (!el) return;
  el.textContent = msg;
  clearTimeout(el._timer);
  el._timer = setTimeout(() => { el.textContent = ''; }, 5000);
}

/** Sync the type <select> to `_activeZone` state. */
function _updateFenceTypeSelect() {
  const sel = document.getElementById('fence-type-sel');
  if (sel) sel.value = _activeZone;
}
