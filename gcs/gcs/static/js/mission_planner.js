/* ═══════════════════════════════════════════════════════════════════════
   Mission Planner — Phase 1
   Visual waypoint editor on CesiumJS globe.

   Features:
   - Click-on-map to place waypoints
   - Waypoint list table with reorder (drag handles), delete, altitude/speed editing
   - Mission path polyline visualization on map
   - Download mission from vehicle and display
   - Upload mission to vehicle
   - Clear mission
   - Right-click context menu integrated
   ═══════════════════════════════════════════════════════════════════════ */

import { API_BASE } from './config.js';

/* ═══════════════════════════════════════════════════════════════════════
   Module state
   ═══════════════════════════════════════════════════════════════════════ */

/** @type {Array<{seq:number, lat:number, lon:number, alt:number, speed:number, _point:object|null, _label:object|null}>} */
let _waypoints        = [];
let _viewer           = null;         // Cesium.Viewer
let _pathEntity       = null;         // single polyline connecting all WPs
let _editMode         = false;
let _clickHandler     = null;         // Cesium.ScreenSpaceEventHandler for WP placement
let _panelRoot        = null;         // HTMLElement — the panel container we wired up
let _nextSeq          = 0;            // monotonically increasing WP id
let _pointCollection  = null;         // Cesium.PointPrimitiveCollection
let _labelCollection  = null;         // Cesium.LabelCollection
let _escHandler       = null;         // named keydown handler for cleanup

/* ── colour constants ────────────────────────────────────────────────── */
const COL_AMBER = '#f59e0b';
const COL_GREEN = '#4ade80';
const COL_RED   = '#f87171';

/* ═══════════════════════════════════════════════════════════════════════
   Public API — initialisation
   ═══════════════════════════════════════════════════════════════════════ */

/**
 * Initialise the mission planner with a CesiumJS viewer.
 * Must be called before any other function.
 * @param {object} viewer  Cesium.Viewer instance
 */
export function initMissionPlanner(viewer) {
  _viewer = viewer;

  /* ── Primitives collections for WP markers (never trigger camera reframe) ── */
  _pointCollection = new Cesium.PointPrimitiveCollection();
  _labelCollection = new Cesium.LabelCollection();
  _viewer.scene.primitives.add(_pointCollection);
  _viewer.scene.primitives.add(_labelCollection);

  /* ── persistent path polyline (CallbackProperty updates live) ─────── */
  _pathEntity = _viewer.entities.add({
    name: '__mission_path__',
    polyline: {
      positions: new Cesium.CallbackProperty(() => {
        if (_waypoints.length < 2) return [];
        return _waypoints.map(wp =>
          Cesium.Cartesian3.fromDegrees(wp.lon, wp.lat, wp.alt));
      }, false),
      width: 2,
      material: new Cesium.PolylineGlowMaterialProperty({
        glowPower: 0.25,
        color: Cesium.Color.fromCssColorString(COL_AMBER).withAlpha(0.85),
      }),
      clampToGround: false,
    },
  });

  /* ── click handler for WP placement ──────────────────────────────── */
  _clickHandler = new Cesium.ScreenSpaceEventHandler(_viewer.scene.canvas);
  _clickHandler.setInputAction((click) => {
    if (!_editMode) return;

    /* ignore clicks on existing entities */
    const picked = _viewer.scene.pick(click.position);
    if (Cesium.defined(picked) && Cesium.defined(picked.id)) return;

    /* terrain-aware pick → fallback to ellipsoid */
    let cartesian = null;
    if (_viewer.scene.mode === Cesium.SceneMode.SCENE3D) {
      const ray = _viewer.camera.getPickRay(click.position);
      cartesian  = _viewer.scene.globe.pick(ray, _viewer.scene);
    }
    if (!cartesian) {
      cartesian = _viewer.camera.pickEllipsoid(
        click.position, _viewer.scene.globe.ellipsoid);
    }
    if (!cartesian) return;

    const carto = Cesium.Cartographic.fromCartesian(cartesian);
    const lat   = Cesium.Math.toDegrees(carto.latitude);
    const lon   = Cesium.Math.toDegrees(carto.longitude);
    /* Read default alt from the panel input */
    const rawAlt = parseFloat(document.getElementById('wp-default-alt')?.value);
    const alt    = isNaN(rawAlt) ? 30 : Math.max(1, Math.min(9999, rawAlt));
    addWaypoint(lat, lon, alt, 5);
    _renderList();
  }, Cesium.ScreenSpaceEventType.LEFT_CLICK);
}

/* ═══════════════════════════════════════════════════════════════════════
   Edit mode
   ═══════════════════════════════════════════════════════════════════════ */

/**
 * Enable or disable "place waypoint by clicking map" mode.
 * @param {boolean} enabled
 */
export function setMissionEditMode(enabled) {
  _editMode = enabled;
  _syncEditHint();
  _syncEditButton();
}

/** @returns {boolean} */
export function getMissionEditMode() { return _editMode; }

/* ═══════════════════════════════════════════════════════════════════════
   Waypoint CRUD
   ═══════════════════════════════════════════════════════════════════════ */

/** @returns {Array<{seq,lat,lon,alt,speed}>} */
export function getWaypoints() {
  return _waypoints.map(({ seq, lat, lon, alt, speed }) =>
    ({ seq, lat, lon, alt, speed }));
}

/**
 * Add a waypoint and place a Cesium entity on the globe.
 * @param {number} lat
 * @param {number} lon
 * @param {number} [alt=30]
 * @param {number} [speed=5]
 * @returns {{seq,lat,lon,alt,speed,_point,_label}}
 */
export function addWaypoint(lat, lon, alt = 30, speed = 5) {
  const seq    = _nextSeq++;
  const isHome = _waypoints.length === 0;
  const color  = Cesium.Color.fromCssColorString(isHome ? COL_GREEN : COL_AMBER);
  const pos3d  = Cesium.Cartesian3.fromDegrees(lon, lat, alt);

  /* Use Primitives (not Entity API) — primitives never trigger camera reframe */
  const point = _pointCollection.add({
    position:                 pos3d,
    color,
    pixelSize:                12,
    outlineColor:             Cesium.Color.WHITE,
    outlineWidth:             1.5,
    disableDepthTestDistance: Number.POSITIVE_INFINITY,
    id:                       `__wp_${seq}__`,
  });

  const label = _labelCollection.add({
    position:                 pos3d,
    text:                     `WP-${_waypoints.length}\n${alt}m`,
    font:                     '10px monospace',
    style:                    Cesium.LabelStyle.FILL_AND_OUTLINE,
    outlineWidth:             2,
    outlineColor:             Cesium.Color.BLACK,
    fillColor:                color,
    verticalOrigin:           Cesium.VerticalOrigin.BOTTOM,
    pixelOffset:              new Cesium.Cartesian2(0, -16),
    disableDepthTestDistance: Number.POSITIVE_INFINITY,
    showBackground:           true,
    backgroundColor:          Cesium.Color.fromCssColorString('#080b12').withAlpha(0.75),
    backgroundPadding:        new Cesium.Cartesian2(4, 2),
    id:                       `__wp_lbl_${seq}__`,
  });

  const wp = { seq, lat, lon, alt, speed, _point: point, _label: label };
  _waypoints.push(wp);

  _refreshHomeColor();
  return wp;
}

/**
 * Remove a waypoint by its sequence number.
 * @param {number} seq
 */
export function removeWaypoint(seq) {
  const idx = _waypoints.findIndex(w => w.seq === seq);
  if (idx === -1) return;
  const [wp] = _waypoints.splice(idx, 1);
  if (wp._point) _pointCollection.remove(wp._point);
  if (wp._label) _labelCollection.remove(wp._label);
  _refreshHomeColor();
  /* Relabel remaining WPs after removal */
  _relabelAll();
}

/** Remove all waypoints and the path. */
export function clearMission() {
  _pointCollection.removeAll();
  _labelCollection.removeAll();
  _waypoints = [];
  _nextSeq   = 0;
  _renderList();
  _setStatus('Mission cleared.');
}

/* ═══════════════════════════════════════════════════════════════════════
   Network — Upload / Download
   ═══════════════════════════════════════════════════════════════════════ */

/**
 * POST current waypoints to `/cmd/mission`.
 * @returns {Promise<object>}
 */
export async function uploadMission() {
  _setStatus('Uploading mission…');
  try {
    const payload = {
      waypoints: _waypoints.map(({ lat, lon, alt, speed }) =>
        ({ lat, lon, alt, speed })),
    };
    const res  = await fetch(API_BASE + '/cmd/mission', {
      method:  'POST',
      headers: { 'Content-Type': 'application/json' },
      body:    JSON.stringify(payload),
    });
    const data = await res.json().catch(() => ({}));
    if (res.ok) {
      _setStatus(`✓ Uploaded ${_waypoints.length} waypoints.`);
    } else {
      _setStatus(`✗ Upload failed: ${data.detail || res.statusText}`);
    }
    return data;
  } catch (err) {
    _setStatus(`✗ Upload error: ${err.message}`);
    throw err;
  }
}

/**
 * GET `/mission/download`, load waypoints from the vehicle.
 * @returns {Promise<object>}
 */
export async function downloadMission() {
  _setStatus('Downloading mission…');
  try {
    const res  = await fetch(API_BASE + '/mission/download');
    const data = await res.json().catch(() => ({}));
    if (!res.ok) {
      _setStatus(`✗ Download failed: ${data.detail || res.statusText}`);
      return data;
    }

    /* clear existing */
    _pointCollection.removeAll();
    _labelCollection.removeAll();
    _waypoints = [];
    _nextSeq   = 0;

    const incoming = Array.isArray(data.waypoints)
      ? data.waypoints
      : Array.isArray(data)
        ? data
        : [];

    for (const item of incoming) {
      addWaypoint(
        Number(item.lat  ?? item.latitude  ?? 0),
        Number(item.lon  ?? item.longitude ?? 0),
        Number(item.alt  ?? item.altitude  ?? 30),
        Number(item.speed ?? 5),
      );
    }

    renderMissionOnMap();
    _renderList();
    _setStatus(`✓ Loaded ${_waypoints.length} waypoints from vehicle.`);
    return data;
  } catch (err) {
    _setStatus(`✗ Download error: ${err.message}`);
    throw err;
  }
}

/* ═══════════════════════════════════════════════════════════════════════
   Map rendering
   ═══════════════════════════════════════════════════════════════════════ */

/**
 * Re-sync all Cesium entity positions with the current _waypoints array.
 * The polyline updates automatically via CallbackProperty.
 */
export function renderMissionOnMap() {
  for (const wp of _waypoints) {
    const pos = Cesium.Cartesian3.fromDegrees(wp.lon, wp.lat, wp.alt);
    if (wp._point) wp._point.position = pos;
    if (wp._label) {
      wp._label.position = pos;
      const idx = _waypoints.indexOf(wp);
      wp._label.text = `${idx === 0 ? 'HOME' : `WP-${idx}`}\n${wp.alt}m`;
    }
  }
  _refreshHomeColor();
}

/**
 * Place a waypoint at an explicit position (called from right-click "Add to Mission").
 * @param {number} lat
 * @param {number} lon
 * @param {number} [alt=30]
 */
export function placeWaypointAtPosition(lat, lon, alt = 30) {
  const rawAlt = parseFloat(document.getElementById('wp-default-alt')?.value);
  const useAlt = (alt !== 30) ? alt : (isNaN(rawAlt) ? 30 : Math.max(1, Math.min(9999, rawAlt)));
  addWaypoint(lat, lon, useAlt, 5);
  _renderList();
  _setStatus(`Added WP-${_waypoints.length - 1} @ ${useAlt}m AGL`);
}

/* ═══════════════════════════════════════════════════════════════════════
   Panel HTML + wiring
   ═══════════════════════════════════════════════════════════════════════ */

/** @returns {string} HTML string for the mission planning sidebar panel */
export function getMissionPanelHTML() {
  return /* html */`
<div class="panel" id="panel-mission-planner">
  <div class="panel-header">
    <span class="panel-indicator" style="background:var(--amber)"></span>
    <span class="panel-title">Mission Planner</span>
    <span id="wp-count-badge"
          style="margin-left:auto;font-size:9px;color:var(--t-lo);font-family:var(--font-mono)">
      0 WPs
    </span>
  </div>
  <div class="panel-body" style="padding:4px 0">
    <!-- Toolbar -->
    <div style="display:flex;gap:4px;padding:4px 8px 4px;flex-wrap:wrap;align-items:center;">
      <button class="btn btn-accent" id="btn-wp-edit-toggle"
              style="font-size:10px;padding:3px 8px;">
        ✚ Add WP
      </button>
      <button class="btn" id="btn-wp-download"
              style="font-size:10px;padding:3px 8px;">
        ↓ Download
      </button>
      <button class="btn btn-accent" id="btn-wp-upload"
              style="font-size:10px;padding:3px 8px;">
        ↑ Upload
      </button>
      <button class="btn btn-danger" id="btn-wp-clear"
              style="font-size:10px;padding:3px 8px;">
        ✕ Clear
      </button>
    </div>
    <!-- Default altitude row -->
    <div style="display:flex;align-items:center;gap:5px;padding:2px 8px 5px;
                border-bottom:1px solid rgba(255,255,255,0.06);">
      <span style="font-size:9px;color:var(--t-lo);white-space:nowrap;">Default Alt</span>
      <input id="wp-default-alt" type="number" min="1" max="9999" step="1" value="30"
             style="flex:1;min-width:0;max-width:60px;padding:2px 4px;font-size:10px;
                    font-family:var(--font-mono);border-radius:3px;text-align:right;
                    border:1px solid rgba(255,255,255,0.12);
                    background:var(--bg-deep,#0b1220);color:var(--t-hi);"
             title="Default altitude for new waypoints (m AGL)"/>
      <span style="font-size:9px;color:var(--t-lo);">m AGL</span>
    </div>
    <!-- Edit mode hint -->
    <div id="wp-edit-hint"
         style="display:none;padding:2px 8px 4px;font-size:9px;
                color:var(--amber);border-bottom:1px solid rgba(245,158,11,0.2)">
      ● Click map to place waypoints · Esc to exit
    </div>
    <!-- Status -->
    <div id="wp-status"
         style="padding:2px 8px;font-size:9px;color:var(--t-lo);min-height:14px;">
    </div>
    <!-- Waypoint table -->
    <div id="wp-list" style="max-height:240px;overflow-y:auto;">
      <div style="padding:8px;color:var(--t-lo);font-size:10px;text-align:center;">
        No waypoints — click "Add WP" then click on the map
      </div>
    </div>
  </div>
</div>`;
}

/**
 * Wire up all event listeners for the mission panel.
 * @param {HTMLElement} panelContainer  The element that contains the panel HTML
 */
export function initMissionPanel(panelContainer) {
  _panelRoot = panelContainer;

  /* ── toolbar buttons ─────────────────────────────────────────────── */
  _on('btn-wp-edit-toggle', 'click', () => {
    setMissionEditMode(!_editMode);
  });

  _on('btn-wp-download', 'click', () => {
    downloadMission();
  });

  _on('btn-wp-upload', 'click', () => {
    if (_waypoints.length === 0) {
      _setStatus('No waypoints to upload.');
      return;
    }
    uploadMission();
  });

  _on('btn-wp-clear', 'click', () => {
    clearMission();
  });

  /* ── Escape key exits edit mode (guarded against duplicate listeners) ── */
  if (_escHandler) document.removeEventListener('keydown', _escHandler);
  _escHandler = (e) => {
    if (e.key === 'Escape' && _editMode) {
      setMissionEditMode(false);
    }
  };
  document.addEventListener('keydown', _escHandler);

  /* ── Prevent Cesium from stealing keys when editing default alt ──── */
  const defAltEl = document.getElementById('wp-default-alt');
  if (defAltEl) {
    defAltEl.addEventListener('keydown', e => e.stopPropagation());
    defAltEl.addEventListener('click',   e => e.stopPropagation());
  }

  /* initial render */
  _renderList();
}

/* ═══════════════════════════════════════════════════════════════════════
   Internal helpers
   ═══════════════════════════════════════════════════════════════════════ */

/** Bind a click listener to an element by id (within the panel root or document). */
function _on(id, event, handler) {
  const el = document.getElementById(id);
  if (el) el.addEventListener(event, handler);
}

/** Set the #wp-status text. */
function _setStatus(msg) {
  const el = document.getElementById('wp-status');
  if (el) el.textContent = msg;
}

/** Show / hide the edit mode hint banner. */
function _syncEditHint() {
  const hint = document.getElementById('wp-edit-hint');
  if (hint) hint.style.display = _editMode ? 'block' : 'none';
}

/** Update the Add WP / Exit Edit toggle button label. */
function _syncEditButton() {
  const btn = document.getElementById('btn-wp-edit-toggle');
  if (!btn) return;
  if (_editMode) {
    btn.textContent = '✕ Exit Edit';
    btn.style.background = 'rgba(245,158,11,0.25)';
    btn.style.borderColor = 'var(--amber)';
    btn.style.color       = 'var(--amber)';
  } else {
    btn.textContent = '✚ Add WP';
    btn.style.background = '';
    btn.style.borderColor = '';
    btn.style.color       = '';
  }
}

/**
 * Re-colour the first waypoint entity green (home) and the rest amber.
 * Called after any add/remove operation.
 */
function _refreshHomeColor() {
  _waypoints.forEach((wp, idx) => {
    const col = Cesium.Color.fromCssColorString(
      idx === 0 ? COL_GREEN : COL_AMBER);
    if (wp._point) wp._point.color = col;
    if (wp._label) wp._label.fillColor = col;
  });
}

/** Re-sync all label texts after a remove (indices shift). */
function _relabelAll() {
  _waypoints.forEach((wp, idx) => {
    if (wp._label) {
      wp._label.text = `${idx === 0 ? 'HOME' : `WP-${idx}`}\n${wp.alt}m`;
    }
  });
}

/**
 * Rebuild the #wp-list div from the current _waypoints array.
 * Draws a table row per waypoint with editable altitude and a delete button.
 */
function _renderList() {
  const listEl = document.getElementById('wp-list');
  const badge  = document.getElementById('wp-count-badge');
  if (!listEl) return;

  if (badge) badge.textContent = `${_waypoints.length} WP${_waypoints.length !== 1 ? 's' : ''}`;

  if (_waypoints.length === 0) {
    listEl.innerHTML = `<div style="padding:8px;color:var(--t-lo);font-size:10px;text-align:center;">
      No waypoints — click "Add WP" then click on the map
    </div>`;
    return;
  }

  /* ── build table ─────────────────────────────────────────────────── */
  const rows = _waypoints.map((wp, idx) => {
    const isHome = idx === 0;
    const dotCol = isHome ? 'var(--green)' : 'var(--amber)';
    return `
<div class="dr" data-seq="${wp.seq}"
     style="display:grid;grid-template-columns:18px 28px 1fr 1fr 52px 28px;
            align-items:center;gap:4px;padding:3px 8px;
            border-bottom:1px solid rgba(255,255,255,0.04);font-size:10px;">
  <!-- home/wp dot -->
  <span style="width:8px;height:8px;border-radius:50%;
               background:${dotCol};display:inline-block;flex-shrink:0;"></span>
  <!-- sequence label -->
  <span style="color:var(--t-lo);font-family:var(--font-mono);">
    ${isHome ? 'HOME' : `WP-${idx}`}
  </span>
  <!-- lat -->
  <span style="color:var(--t-hi);font-family:var(--font-mono);
               overflow:hidden;text-overflow:ellipsis;white-space:nowrap;"
        title="${wp.lat.toFixed(7)}">
    ${wp.lat.toFixed(5)}
  </span>
  <!-- lon -->
  <span style="color:var(--t-hi);font-family:var(--font-mono);
               overflow:hidden;text-overflow:ellipsis;white-space:nowrap;"
        title="${wp.lon.toFixed(7)}">
    ${wp.lon.toFixed(5)}
  </span>
  <!-- alt input -->
  <input type="number" class="wp-alt-input" data-seq="${wp.seq}"
         value="${wp.alt}" min="1" max="9999" step="1"
         style="width:100%;padding:1px 3px;font-size:10px;
                font-family:var(--font-mono);border-radius:3px;
                border:1px solid rgba(255,255,255,0.12);
                background:var(--bg-deep,#0b1220);color:var(--t-hi);
                text-align:right;"
         title="Altitude (m)" />
  <!-- delete -->
  <button class="btn btn-danger wp-del-btn" data-seq="${wp.seq}"
          style="padding:1px 5px;font-size:9px;line-height:1.4;">
    ✕
  </button>
</div>`;
  }).join('');

  /* ── distance / total info footer ────────────────────────────────── */
  let totalDist = 0;
  for (let i = 1; i < _waypoints.length; i++) {
    totalDist += _haversine(
      _waypoints[i - 1].lat, _waypoints[i - 1].lon,
      _waypoints[i].lat,     _waypoints[i].lon);
  }
  const footer = `
<div style="padding:4px 8px;font-size:9px;color:var(--t-lo);
            border-top:1px solid rgba(255,255,255,0.06);
            display:flex;justify-content:space-between;">
  <span>Total distance</span>
  <span style="font-family:var(--font-mono);">${(totalDist / 1000).toFixed(2)} km</span>
</div>`;

  listEl.innerHTML = rows + footer;

  /* ── wire altitude inputs ────────────────────────────────────────── */
  listEl.querySelectorAll('.wp-alt-input').forEach(el => {
    el.addEventListener('change', () => {
      const seq = Number(el.dataset.seq);
      const wp  = _waypoints.find(w => w.seq === seq);
      if (!wp) return;
      const newAlt = Math.max(1, Math.min(9999, Number(el.value) || 30));
      el.value = newAlt;
      wp.alt   = newAlt;
      /* sync primitive position & label */
      const pos = Cesium.Cartesian3.fromDegrees(wp.lon, wp.lat, newAlt);
      if (wp._point) wp._point.position = pos;
      if (wp._label) {
        wp._label.position = pos;
        const idx = _waypoints.indexOf(wp);
        wp._label.text = `${idx === 0 ? 'HOME' : `WP-${idx}`}\n${newAlt}m`;
      }
    });
    /* prevent Cesium keyboard shortcuts from intercepting number keys */
    el.addEventListener('keydown', e => e.stopPropagation());
  });

  /* ── wire delete buttons ─────────────────────────────────────────── */
  listEl.querySelectorAll('.wp-del-btn').forEach(btn => {
    btn.addEventListener('click', () => {
      const seq = Number(btn.dataset.seq);
      removeWaypoint(seq);
      _renderList();
      _setStatus(`Removed WP (seq ${seq}).`);
    });
  });
}

/* ── simple haversine for distance display ─────────────────────────── */
function _haversine(lat1, lon1, lat2, lon2) {
  const R    = 6_371_000;
  const dLat = (lat2 - lat1) * Math.PI / 180;
  const dLon = (lon2 - lon1) * Math.PI / 180;
  const a    = Math.sin(dLat / 2) ** 2 +
               Math.cos(lat1 * Math.PI / 180) *
               Math.cos(lat2 * Math.PI / 180) *
               Math.sin(dLon / 2) ** 2;
  return R * 2 * Math.atan2(Math.sqrt(a), Math.sqrt(1 - a));
}
