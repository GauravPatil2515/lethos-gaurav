/* ═══════════════════════════════════════════════════════════════════════
   flightmode.js — Flight Mode Switcher, Guided Goto & Flight Stats
   ═══════════════════════════════════════════════════════════════════════ */

/* ── Module-level state ─────────────────────────────────────────────── */
let _apiBase = '';

// Armed / timer state
let _armed         = false;
let _flightStartTime = null;   // Date.now() when armed, null when not
let _timerInterval = null;

// Trip statistics
let _tripDist   = 0;           // metres accumulated
let _maxAlt     = null;        // metres
let _maxSpd     = null;        // m/s
let _lastLat    = null;
let _lastLon    = null;

// Currently active flight mode (string, upper-cased)
let _currentMode = '';

/* ── DOM helper ─────────────────────────────────────────────────────── */
const $ = id => document.getElementById(id);

/* ── Mode definitions (tab → mode list) ─────────────────────────────── */
const FLIGHT_MODE_GROUPS = {
  assisted: ['LOITER', 'POSHOLD', 'GUIDED', 'CIRCLE', 'DRIFT', 'FLOWHOLD'],
  auto:     ['AUTO', 'RTL', 'LAND', 'BRAKE', 'SMART_RTL', 'FOLLOW'],
  manual:   ['STABILIZE', 'ACRO', 'ALT_HOLD', 'SPORT', 'SYSTEMID'],
};

/* ════════════════════════════════════════════════════════════════════════
   PUBLIC — getFlightModePanelHTML
   ════════════════════════════════════════════════════════════════════════ */
export function getFlightModePanelHTML() {
  return `
<div class="panel" id="panel-flightmode">
  <div class="panel-header">
    <span class="panel-indicator" style="background:var(--cyan)"></span>
    <span class="panel-title">Flight Mode</span>
    <span id="current-mode-badge" style="margin-left:auto;font-size:9px;padding:2px 6px;border-radius:2px;background:rgba(0,229,255,0.15);color:var(--cyan);font-family:var(--font-mono);font-weight:700;">—</span>
  </div>
  <div class="panel-body" style="padding:4px 0;">

    <!-- Mode tabs -->
    <div style="display:flex;gap:1px;padding:4px 8px 2px;font-size:9px;">
      <button class="fm-tab active" data-ftab="assisted" style="flex:1;padding:3px 4px;font-size:9px;background:rgba(0,229,255,0.1);border:1px solid rgba(0,229,255,0.2);color:var(--cyan);border-radius:2px;cursor:pointer;">Assisted</button>
      <button class="fm-tab" data-ftab="auto" style="flex:1;padding:3px 4px;font-size:9px;background:transparent;border:1px solid rgba(255,255,255,0.08);color:var(--t-lo);border-radius:2px;cursor:pointer;">Auto</button>
      <button class="fm-tab" data-ftab="manual" style="flex:1;padding:3px 4px;font-size:9px;background:transparent;border:1px solid rgba(255,255,255,0.08);color:var(--t-lo);border-radius:2px;cursor:pointer;">Manual</button>
    </div>

    <!-- Mode groups (one visible at a time) -->
    <div id="fm-group-assisted" class="fm-group" style="display:flex;flex-wrap:wrap;gap:3px;padding:4px 8px;"></div>
    <div id="fm-group-auto"     class="fm-group" style="display:none;flex-wrap:wrap;gap:3px;padding:4px 8px;"></div>
    <div id="fm-group-manual"   class="fm-group" style="display:none;flex-wrap:wrap;gap:3px;padding:4px 8px;"></div>

    <div id="fm-status" style="padding:2px 8px;font-size:9px;color:var(--t-lo);min-height:14px;"></div>

    <div style="height:1px;background:rgba(255,255,255,0.06);margin:4px 0;"></div>

    <!-- Guided goto -->
    <div style="padding:4px 8px;font-size:9px;font-weight:700;text-transform:uppercase;letter-spacing:.06em;color:var(--t-lo);">Click-to-Fly</div>
    <div style="display:flex;gap:4px;padding:2px 8px 4px;align-items:center;flex-wrap:wrap;">
      <input class="input" id="guided-lat" type="number" step="0.00001" placeholder="Lat"
             style="max-width:80px;font-size:10px;"/>
      <input class="input" id="guided-lon" type="number" step="0.00001" placeholder="Lon"
             style="max-width:80px;font-size:10px;"/>
      <div style="display:flex;align-items:center;gap:2px;">
        <input class="input" id="guided-alt" type="number" step="1" min="1" max="9999"
               placeholder="Alt" value="30"
               style="max-width:52px;font-size:10px;text-align:right;"/>
        <span style="font-size:9px;color:var(--t-lo);white-space:nowrap;">m AGL</span>
      </div>
      <button class="btn btn-accent" id="btn-guided-goto" style="font-size:10px;padding:3px 8px;">↗ Fly</button>
    </div>
    <div id="guided-status" style="padding:2px 8px;font-size:9px;color:var(--t-lo);min-height:14px;"></div>

    <div style="height:1px;background:rgba(255,255,255,0.06);margin:4px 0;"></div>

    <!-- Flight timer + stats -->
    <div style="padding:4px 8px;font-size:9px;font-weight:700;text-transform:uppercase;letter-spacing:.06em;color:var(--t-lo);">Flight Stats</div>
    <div style="padding:2px 8px 6px;">
      <div class="dr"><span class="dr-label">Flight Time</span><span class="dr-val v-cyan" id="stat-flight-time">00:00</span></div>
      <div class="dr"><span class="dr-label">Trip Dist</span><span class="dr-val" id="stat-trip-dist">—</span><span class="dr-unit">m</span></div>
      <div class="dr"><span class="dr-label">Max Alt</span><span class="dr-val" id="stat-max-alt">—</span><span class="dr-unit">m</span></div>
      <div class="dr"><span class="dr-label">Max Speed</span><span class="dr-val" id="stat-max-spd">—</span><span class="dr-unit">m/s</span></div>
      <button class="btn" id="btn-stats-reset" style="font-size:10px;padding:2px 8px;margin-top:4px;">Reset Stats</button>
    </div>

  </div>
</div>`.trim();
}

/* ════════════════════════════════════════════════════════════════════════
   PUBLIC — initFlightMode
   ════════════════════════════════════════════════════════════════════════ */
export function initFlightMode(apiBase) {
  _apiBase = apiBase ?? '';

  _buildModeButtons();
  _wireTabs();
  _wireGuidedGoto();
  _wireStatsReset();
}

/* ── Build mode buttons ─────────────────────────────────────────────── */
function _buildModeButtons() {
  for (const [group, modes] of Object.entries(FLIGHT_MODE_GROUPS)) {
    const container = $(`fm-group-${group}`);
    if (!container) continue;

    for (const mode of modes) {
      const btn = document.createElement('button');
      btn.className      = 'btn';
      btn.dataset.mode   = mode;
      btn.textContent    = mode;
      btn.style.cssText  = 'font-size:10px;padding:3px 6px;border-color:rgba(255,255,255,0.08);color:var(--t-lo);background:transparent;';
      btn.addEventListener('click', () => _setMode(mode));
      container.appendChild(btn);
    }
  }
}

/* ── Wire tab switching ─────────────────────────────────────────────── */
function _wireTabs() {
  const tabs   = document.querySelectorAll('.fm-tab');
  const groups = document.querySelectorAll('.fm-group');

  tabs.forEach(tab => {
    tab.addEventListener('click', () => {
      const target = tab.dataset.ftab;

      // Update tab styles
      tabs.forEach(t => {
        const active = t.dataset.ftab === target;
        t.style.background = active ? 'rgba(0,229,255,0.1)' : 'transparent';
        t.style.borderColor = active ? 'rgba(0,229,255,0.2)' : 'rgba(255,255,255,0.08)';
        t.style.color      = active ? 'var(--cyan)' : 'var(--t-lo)';
        if (active) t.classList.add('active');
        else        t.classList.remove('active');
      });

      // Show/hide groups
      groups.forEach(g => {
        g.style.display = g.id === `fm-group-${target}` ? 'flex' : 'none';
      });
    });
  });
}

/* ── Wire Guided Goto button ────────────────────────────────────────── */
function _wireGuidedGoto() {
  $('btn-guided-goto')?.addEventListener('click', () => {
    const lat = parseFloat($('guided-lat')?.value);
    const lon = parseFloat($('guided-lon')?.value);
    const alt = parseFloat($('guided-alt')?.value ?? '30');
    if (!_validateLatLonAlt(lat, lon, alt)) return;
    sendGuidedGoto(lat, lon, alt);
  });
}

/* ── Wire stats reset button ────────────────────────────────────────── */
function _wireStatsReset() {
  $('btn-stats-reset')?.addEventListener('click', _resetStats);
}

/* ── Input validation helper ────────────────────────────────────────── */
function _validateLatLonAlt(lat, lon, alt) {
  const statusEl = $('guided-status');
  if (isNaN(lat) || lat < -90  || lat > 90) {
    _setStatus(statusEl, 'Invalid latitude (-90…90)', 'var(--red)');
    return false;
  }
  if (isNaN(lon) || lon < -180 || lon > 180) {
    _setStatus(statusEl, 'Invalid longitude (-180…180)', 'var(--red)');
    return false;
  }
  if (isNaN(alt) || alt < 1 || alt > 9999) {
    _setStatus(statusEl, 'Altitude must be 1–9999 m AGL', 'var(--red)');
    return false;
  }
  return true;
}

/* ── Generic status helper ──────────────────────────────────────────── */
function _setStatus(el, text, color) {
  if (!el) return;
  el.textContent  = text;
  el.style.color  = color || 'var(--t-lo)';
}

/* ── Send set_mode command ──────────────────────────────────────────── */
async function _setMode(mode) {
  const statusEl = $('fm-status');
  _setStatus(statusEl, `Setting ${mode}…`, 'var(--t-lo)');
  try {
    const res = await fetch(_apiBase + '/cmd/set_mode', {
      method:  'POST',
      headers: { 'Content-Type': 'application/json' },
      body:    JSON.stringify({ mode }),
    });
    const json = await res.json();
    if (json?.result === 'ok') {
      _setStatus(statusEl, `Mode set: ${mode}`, 'var(--green)');
    } else {
      _setStatus(statusEl, `ERR: ${json?.error ?? JSON.stringify(json)}`, 'var(--red)');
    }
  } catch (e) {
    _setStatus(statusEl, 'Network error', 'var(--red)');
  }
}

/* ════════════════════════════════════════════════════════════════════════
   PUBLIC — sendGuidedGoto
   ════════════════════════════════════════════════════════════════════════ */
export function sendGuidedGoto(lat, lon, alt) {
  if (lat == null || lon == null || alt == null) return Promise.resolve({ result: 'error', error: 'Missing coordinates' });
  // Clamp altitude to valid AGL range
  alt = Math.max(1, Math.min(9999, alt));

  // Fill inputs so the UI reflects the programmatic call
  const latEl = $('guided-lat');
  const lonEl = $('guided-lon');
  const altEl = $('guided-alt');
  if (latEl) latEl.value = lat;
  if (lonEl) lonEl.value = lon;
  if (altEl) altEl.value = alt;

  const statusEl = $('guided-status');
  _setStatus(statusEl, `Flying to ${lat.toFixed(5)}, ${lon.toFixed(5)} @ ${alt}m…`, 'var(--t-lo)');

  const promise = fetch(_apiBase + '/cmd/guided_goto', {
    method:  'POST',
    headers: { 'Content-Type': 'application/json' },
    body:    JSON.stringify({ lat, lon, alt }),
  })
    .then(r => r.json())
    .then(json => {
      if (json?.result === 'ok') {
        _setStatus(statusEl, `Guided: ${lat.toFixed(5)}, ${lon.toFixed(5)} @ ${alt}m`, 'var(--green)');
      } else {
        _setStatus(statusEl, `ERR: ${json?.error ?? JSON.stringify(json)}`, 'var(--red)');
      }
      return json;
    })
    .catch(e => {
      _setStatus(statusEl, 'Network error', 'var(--red)');
      return { result: 'error', error: String(e) };
    });

  return promise;
}

/* ════════════════════════════════════════════════════════════════════════
   PUBLIC — updateFlightModeDisplay
   Called on every heartbeat telemetry update.
   ════════════════════════════════════════════════════════════════════════ */
export function updateFlightModeDisplay(heartbeatData) {
  if (!heartbeatData) return;

  /* ── Current mode badge ─────────────────────────────────────────── */
  const mode = (heartbeatData.mode ?? '').toUpperCase();
  if (mode && mode !== _currentMode) {
    _currentMode = mode;
    const badge = $('current-mode-badge');
    if (badge) badge.textContent = mode || '—';

    // Re-style all mode buttons
    _refreshModeButtonStyles(mode);
  }

  /* ── Armed state / timer ────────────────────────────────────────── */
  const nowArmed = heartbeatData.armed === true;
  if (nowArmed && !_armed) {
    // Transition: disarmed → armed
    _armed           = true;
    _flightStartTime = Date.now();
    _clearTimer();
    _timerInterval = setInterval(_tickTimer, 1000);
  } else if (!nowArmed && _armed) {
    // Transition: armed → disarmed
    _armed = false;
    _clearTimer();
    // Reset last-position so first point after re-arm is clean
    _lastLat = null;
    _lastLon = null;
  }
}

/* ── Re-apply active/inactive styles to every mode button ─────────── */
function _refreshModeButtonStyles(activeMode) {
  document.querySelectorAll('[data-mode]').forEach(btn => {
    const match = btn.dataset.mode === activeMode;
    if (match) {
      btn.style.borderColor = 'var(--cyan)';
      btn.style.color       = 'var(--cyan)';
      btn.style.background  = 'rgba(0,229,255,0.1)';
    } else {
      btn.style.borderColor = 'rgba(255,255,255,0.08)';
      btn.style.color       = 'var(--t-lo)';
      btn.style.background  = 'transparent';
    }
  });
}

/* ════════════════════════════════════════════════════════════════════════
   PUBLIC — updateFlightStats
   Feed position + VFR-HUD telemetry to update stats display.
   ════════════════════════════════════════════════════════════════════════ */
export function updateFlightStats(positionData, vfrHudData) {
  if (!_armed) return;   // Only accumulate when motor is running

  const lat   = positionData?.lat_deg;
  const lon   = positionData?.lon_deg;
  const alt   = positionData?.alt_rel_m;
  const spd   = vfrHudData?.gndspeed_ms;

  /* ── Trip distance ──────────────────────────────────────────────── */
  if (lat != null && lon != null) {
    if (_lastLat != null && _lastLon != null) {
      const d = _haversine(_lastLat, _lastLon, lat, lon);
      // Ignore tiny jitter (< 0.3 m) to prevent GPS noise accumulation
      if (d >= 0.3) {
        _tripDist += d;
        _lastLat = lat;
        _lastLon = lon;
      }
    } else {
      _lastLat = lat;
      _lastLon = lon;
    }
  }

  /* ── Max altitude ───────────────────────────────────────────────── */
  if (alt != null) {
    if (_maxAlt == null || alt > _maxAlt) _maxAlt = alt;
  }

  /* ── Max speed ──────────────────────────────────────────────────── */
  if (spd != null) {
    if (_maxSpd == null || spd > _maxSpd) _maxSpd = spd;
  }

  /* ── Update DOM ─────────────────────────────────────────────────── */
  _renderStats();
}

/* ── Render stats to DOM ────────────────────────────────────────────── */
function _renderStats() {
  const distEl = $('stat-trip-dist');
  const altEl  = $('stat-max-alt');
  const spdEl  = $('stat-max-spd');

  if (distEl) distEl.textContent = _tripDist > 0 ? _tripDist.toFixed(1) : '—';
  if (altEl)  altEl.textContent  = _maxAlt  != null ? _maxAlt.toFixed(1)  : '—';
  if (spdEl)  spdEl.textContent  = _maxSpd  != null ? _maxSpd.toFixed(1)  : '—';
}

/* ── Reset all stats ────────────────────────────────────────────────── */
function _resetStats() {
  _tripDist = 0;
  _maxAlt   = null;
  _maxSpd   = null;
  _lastLat  = null;
  _lastLon  = null;

  // Also zero out the flight timer display (but keep running if armed)
  if (!_armed) {
    const timeEl = $('stat-flight-time');
    if (timeEl) timeEl.textContent = '00:00';
  }

  _renderStats();
}

/* ── Flight timer tick ──────────────────────────────────────────────── */
function _tickTimer() {
  if (!_flightStartTime) return;
  const elapsed = Math.floor((Date.now() - _flightStartTime) / 1000);
  const mm      = String(Math.floor(elapsed / 60)).padStart(2, '0');
  const ss      = String(elapsed % 60).padStart(2, '0');
  const timeEl  = $('stat-flight-time');
  if (timeEl) timeEl.textContent = `${mm}:${ss}`;
}

/* ── Clear interval safely ──────────────────────────────────────────── */
function _clearTimer() {
  if (_timerInterval != null) {
    clearInterval(_timerInterval);
    _timerInterval = null;
  }
}

/* ════════════════════════════════════════════════════════════════════════
   INTERNAL — Haversine distance (metres)
   ════════════════════════════════════════════════════════════════════════ */
function _haversine(lat1, lon1, lat2, lon2) {
  const R    = 6_371_000;
  const dLat = (lat2 - lat1) * Math.PI / 180;
  const dLon = (lon2 - lon1) * Math.PI / 180;
  const a    = Math.sin(dLat / 2) ** 2 +
               Math.cos(lat1 * Math.PI / 180) * Math.cos(lat2 * Math.PI / 180) *
               Math.sin(dLon / 2) ** 2;
  return R * 2 * Math.atan2(Math.sqrt(a), Math.sqrt(1 - a));
}
