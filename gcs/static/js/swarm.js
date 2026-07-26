/* ═══════════════════════════════════════════════════════════════════════
   swarm.js — Phase 4, Subagent 2: Swarm Mission Sender
   Exports: getSwarmHTML(), initSwarm(store, apiBase)
   ═══════════════════════════════════════════════════════════════════════ */

/* ── HTML / CSS ──────────────────────────────────────────────────────── */
export function getSwarmHTML() {
  return /* html */`
<style>
  /* ── Swarm panel scoped styles ──────────────────────────────────── */
  #swarm-panel {
    display: flex;
    flex-direction: column;
    gap: 12px;
    padding: 14px;
    font-family: 'JetBrains Mono', monospace;
    color: var(--t-hi, #e2e8f0);
    background: var(--bg, #0b0d11);
    height: 100%;
    box-sizing: border-box;
    overflow-y: auto;
  }

  #swarm-panel h3 {
    margin: 0 0 4px;
    font-size: 11px;
    letter-spacing: 0.12em;
    text-transform: uppercase;
    color: var(--cyan, #67e8f9);
    border-bottom: 1px solid var(--bd, #1e2230);
    padding-bottom: 6px;
  }

  /* Section card */
  .sw-card {
    background: var(--bg-raised, #131620);
    border: 1px solid var(--bd, #1e2230);
    border-radius: 6px;
    padding: 10px 12px;
  }

  .sw-card-title {
    font-size: 10px;
    letter-spacing: 0.1em;
    text-transform: uppercase;
    color: var(--t-lo, #4a5568);
    margin-bottom: 8px;
  }

  /* Vehicle list */
  #sw-vehicle-list {
    display: flex;
    flex-direction: column;
    gap: 4px;
    max-height: 150px;
    overflow-y: auto;
    margin-bottom: 8px;
  }

  .sw-vehicle-row {
    display: flex;
    align-items: center;
    gap: 8px;
    font-size: 12px;
    padding: 3px 2px;
    border-radius: 3px;
    cursor: pointer;
    user-select: none;
  }

  .sw-vehicle-row:hover {
    background: rgba(255,255,255,0.04);
  }

  .sw-vehicle-row input[type="checkbox"] {
    accent-color: var(--cyan, #67e8f9);
    width: 14px;
    height: 14px;
    cursor: pointer;
    flex-shrink: 0;
  }

  .sw-vehicle-badge {
    display: inline-block;
    background: var(--bd, #1e2230);
    border-radius: 3px;
    padding: 1px 6px;
    font-size: 10px;
    color: var(--cyan, #67e8f9);
    min-width: 28px;
    text-align: center;
  }

  .sw-vehicle-info {
    color: var(--t-lo, #4a5568);
    font-size: 10px;
    flex: 1;
    white-space: nowrap;
    overflow: hidden;
    text-overflow: ellipsis;
  }

  .sw-vehicle-status {
    width: 8px;
    height: 8px;
    border-radius: 50%;
    flex-shrink: 0;
  }

  .sw-vehicle-status.armed   { background: var(--red,   #f87171); }
  .sw-vehicle-status.disarmed{ background: var(--green, #4ade80); }

  .sw-no-vehicles {
    color: var(--t-lo, #4a5568);
    font-size: 11px;
    text-align: center;
    padding: 12px 0;
  }

  /* Selection buttons */
  .sw-sel-btns {
    display: flex;
    gap: 6px;
  }

  /* Generic small button */
  .sw-btn-sm {
    font-family: 'JetBrains Mono', monospace;
    font-size: 10px;
    letter-spacing: 0.06em;
    padding: 4px 10px;
    border: 1px solid var(--bd, #1e2230);
    border-radius: 4px;
    background: transparent;
    color: var(--t-hi, #e2e8f0);
    cursor: pointer;
    transition: border-color 0.15s, color 0.15s;
  }

  .sw-btn-sm:hover {
    border-color: var(--cyan, #67e8f9);
    color: var(--cyan, #67e8f9);
  }

  /* Mission textarea */
  #sw-mission-json {
    width: 100%;
    box-sizing: border-box;
    background: var(--bg, #0b0d11);
    border: 1px solid var(--bd, #1e2230);
    border-radius: 4px;
    color: var(--t-hi, #e2e8f0);
    font-family: 'JetBrains Mono', monospace;
    font-size: 11px;
    line-height: 1.5;
    padding: 8px;
    resize: vertical;
    min-height: 100px;
    outline: none;
    transition: border-color 0.15s;
  }

  #sw-mission-json:focus {
    border-color: var(--cyan, #67e8f9);
  }

  #sw-mission-json.error {
    border-color: var(--red, #f87171);
  }

  .sw-json-hint {
    font-size: 9px;
    color: var(--t-lo, #4a5568);
    margin-top: 4px;
  }

  /* Offset option */
  .sw-checkbox-row {
    display: flex;
    align-items: center;
    gap: 8px;
    font-size: 11px;
    cursor: pointer;
    user-select: none;
  }

  .sw-checkbox-row input[type="checkbox"] {
    accent-color: var(--cyan, #67e8f9);
    width: 14px;
    height: 14px;
    cursor: pointer;
    flex-shrink: 0;
  }

  .sw-offset-note {
    font-size: 10px;
    color: var(--amber, #f59e0b);
    margin-top: 6px;
    display: none;
    padding: 5px 8px;
    background: rgba(245,158,11,0.08);
    border-left: 2px solid var(--amber, #f59e0b);
    border-radius: 3px;
  }

  .sw-offset-note.visible {
    display: block;
  }

  /* Action buttons */
  .sw-actions {
    display: flex;
    gap: 8px;
    flex-wrap: wrap;
  }

  .sw-btn-primary {
    font-family: 'JetBrains Mono', monospace;
    font-size: 11px;
    font-weight: 600;
    letter-spacing: 0.08em;
    padding: 8px 16px;
    border: 1px solid var(--cyan, #67e8f9);
    border-radius: 4px;
    background: rgba(103,232,249,0.07);
    color: var(--cyan, #67e8f9);
    cursor: pointer;
    transition: background 0.15s, box-shadow 0.15s;
    flex: 1;
    min-width: 180px;
  }

  .sw-btn-primary:hover:not(:disabled) {
    background: rgba(103,232,249,0.15);
    box-shadow: 0 0 8px rgba(103,232,249,0.2);
  }

  .sw-btn-primary:disabled {
    opacity: 0.35;
    cursor: not-allowed;
  }

  .sw-btn-secondary {
    font-family: 'JetBrains Mono', monospace;
    font-size: 11px;
    letter-spacing: 0.06em;
    padding: 8px 14px;
    border: 1px solid var(--bd, #1e2230);
    border-radius: 4px;
    background: transparent;
    color: var(--t-hi, #e2e8f0);
    cursor: pointer;
    transition: border-color 0.15s, color 0.15s;
    flex: 1;
    min-width: 180px;
  }

  .sw-btn-secondary:hover:not(:disabled) {
    border-color: var(--t-hi, #e2e8f0);
  }

  .sw-btn-secondary:disabled {
    opacity: 0.35;
    cursor: not-allowed;
  }

  /* Status log */
  #sw-log {
    background: var(--bg, #0b0d11);
    border: 1px solid var(--bd, #1e2230);
    border-radius: 4px;
    font-size: 10px;
    line-height: 1.6;
    padding: 6px 8px;
    height: 110px;
    overflow-y: auto;
    display: flex;
    flex-direction: column;
    gap: 1px;
  }

  #sw-log::-webkit-scrollbar { width: 4px; }
  #sw-log::-webkit-scrollbar-track { background: transparent; }
  #sw-log::-webkit-scrollbar-thumb { background: var(--bd, #1e2230); border-radius: 2px; }

  .sw-log-entry {
    display: flex;
    gap: 8px;
    font-family: 'JetBrains Mono', monospace;
  }

  .sw-log-ts {
    color: var(--t-lo, #4a5568);
    flex-shrink: 0;
  }

  .sw-log-ok   { color: var(--green, #4ade80); }
  .sw-log-err  { color: var(--red,   #f87171); }
  .sw-log-info { color: var(--t-hi,  #e2e8f0); }
  .sw-log-warn { color: var(--amber, #f59e0b); }

  .sw-log-empty {
    color: var(--t-lo, #4a5568);
    text-align: center;
    align-self: center;
    margin: auto;
    font-size: 10px;
  }
</style>

<div id="swarm-panel">
  <h3>⊹ Swarm Mission Sender</h3>

  <!-- Vehicle selection -->
  <div class="sw-card">
    <div class="sw-card-title">Vehicle Selection</div>
    <div id="sw-vehicle-list">
      <div class="sw-no-vehicles">No vehicles connected</div>
    </div>
    <div class="sw-sel-btns">
      <button class="sw-btn-sm" id="sw-select-all">Select All</button>
      <button class="sw-btn-sm" id="sw-deselect-all">Deselect All</button>
    </div>
  </div>

  <!-- Mission JSON input -->
  <div class="sw-card">
    <div class="sw-card-title">Base Mission (JSON)</div>
    <textarea
      id="sw-mission-json"
      placeholder='[{"lat": 37.7749, "lon": -122.4194, "alt": 30}, ...]'
      spellcheck="false"
    ></textarea>
    <div class="sw-json-hint">Paste an array of waypoints. Same base mission sent to all selected vehicles.</div>
  </div>

  <!-- Offset option -->
  <div class="sw-card">
    <div class="sw-card-title">Formation Offsets</div>
    <label class="sw-checkbox-row">
      <input type="checkbox" id="sw-use-offsets">
      Apply per-vehicle offsets (from formation.js)
    </label>
    <div class="sw-offset-note" id="sw-offset-note">
      Formation offsets will be applied automatically via <code>window._swarmOffsets</code>.
    </div>
  </div>

  <!-- Action buttons -->
  <div class="sw-actions">
    <button class="sw-btn-primary" id="sw-send-swarm">↑ SEND TO SWARM</button>
    <button class="sw-btn-secondary" id="sw-send-single">⊙ Send single mission to selected vehicle</button>
  </div>

  <!-- Status log -->
  <div class="sw-card">
    <div class="sw-card-title">Upload Log</div>
    <div id="sw-log">
      <span class="sw-log-empty">No activity yet.</span>
    </div>
  </div>
</div>
`;
}

/* ── Init ────────────────────────────────────────────────────────────── */

/**
 * Initialise swarm panel interactivity.
 * @param {import('./store.js').TelemetryStore} store
 * @param {string} apiBase
 */
export function initSwarm(store, apiBase) {
  /* ── internal state ──────────────────────────────────────────────── */
  /** @type {Map<string, boolean>} sysid → checked */
  const _checked = new Map();

  /* ── DOM refs ─────────────────────────────────────────────────────── */
  const vehicleList  = document.getElementById('sw-vehicle-list');
  const btnSelectAll = document.getElementById('sw-select-all');
  const btnDeselectAll = document.getElementById('sw-deselect-all');
  const missionJson  = document.getElementById('sw-mission-json');
  const useOffsets   = document.getElementById('sw-use-offsets');
  const offsetNote   = document.getElementById('sw-offset-note');
  const btnSwarm     = document.getElementById('sw-send-swarm');
  const btnSingle    = document.getElementById('sw-send-single');
  const logEl        = document.getElementById('sw-log');

  if (!vehicleList || !btnSwarm || !logEl) {
    console.warn('[swarm] DOM not ready — initSwarm called too early?');
    return;
  }

  /* ── Window-level API ─────────────────────────────────────────────── */

  /** Formation.js injects {sysid: {dx_m, dy_m}} offsets here */
  window._swarmOffsets = null;

  /** Formation.js calls this to set offsets */
  window._swarmSetOffsets = function (offsets) {
    window._swarmOffsets = offsets || null;
    _log('info', `Formation offsets updated (${offsets ? Object.keys(offsets).length : 0} vehicles)`);
  };

  /** Formation.js (or any module) can query checked sysids */
  window._swarmGetSelectedSysids = function () {
    return [..._checked.entries()]
      .filter(([, v]) => v)
      .map(([k]) => Number(k));
  };

  /* ── Logging helpers ─────────────────────────────────────────────── */

  function _ts() {
    const d = new Date();
    return `${String(d.getHours()).padStart(2,'0')}:${String(d.getMinutes()).padStart(2,'0')}:${String(d.getSeconds()).padStart(2,'0')}`;
  }

  /**
   * @param {'ok'|'err'|'info'|'warn'} level
   * @param {string} msg
   */
  function _log(level, msg) {
    // Remove placeholder text on first real entry
    const placeholder = logEl.querySelector('.sw-log-empty');
    if (placeholder) placeholder.remove();

    const row = document.createElement('div');
    row.className = 'sw-log-entry';

    const ts = document.createElement('span');
    ts.className = 'sw-log-ts';
    ts.textContent = _ts();

    const text = document.createElement('span');
    text.className = `sw-log-${level}`;
    text.textContent = msg;

    row.appendChild(ts);
    row.appendChild(text);
    logEl.appendChild(row);

    // Auto-scroll
    logEl.scrollTop = logEl.scrollHeight;

    // Cap entries to avoid unbounded growth
    while (logEl.children.length > 200) {
      logEl.removeChild(logEl.firstChild);
    }
  }

  /* ── Vehicle list renderer ────────────────────────────────────────── */

  function _renderVehicleList() {
    const vehicles = store.vehicles || {};
    const sysids = Object.keys(vehicles);

    vehicleList.innerHTML = '';

    if (sysids.length === 0) {
      const empty = document.createElement('div');
      empty.className = 'sw-no-vehicles';
      empty.textContent = 'No vehicles connected';
      vehicleList.appendChild(empty);
      return;
    }

    // Prune _checked entries for vehicles that have gone away
    for (const k of _checked.keys()) {
      if (!vehicles[k]) _checked.delete(k);
    }

    sysids.forEach(sid => {
      const v = vehicles[sid];

      // Preserve previous selection state; default to true for newly-appeared vehicles
      if (!_checked.has(sid)) _checked.set(sid, true);

      const row = document.createElement('label');
      row.className = 'sw-vehicle-row';
      row.title = `SysID ${sid}`;

      const cb = document.createElement('input');
      cb.type = 'checkbox';
      cb.checked = _checked.get(sid);
      cb.addEventListener('change', () => _checked.set(sid, cb.checked));

      const badge = document.createElement('span');
      badge.className = 'sw-vehicle-badge';
      badge.textContent = `#${sid}`;

      const info = document.createElement('span');
      info.className = 'sw-vehicle-info';
      const modeStr  = v.mode  ? v.mode  : '—';
      const gpsStr   = v.gps_fix != null ? `GPS:${v.gps_fix}` : '';
      const battStr  = v.batt_pct != null ? `${Math.round(v.batt_pct)}%` : '';
      info.textContent = [modeStr, gpsStr, battStr].filter(Boolean).join('  ');

      const dot = document.createElement('span');
      dot.className = `sw-vehicle-status ${v.armed ? 'armed' : 'disarmed'}`;

      row.appendChild(cb);
      row.appendChild(badge);
      row.appendChild(info);
      row.appendChild(dot);
      vehicleList.appendChild(row);
    });
  }

  /* ── Select-all / Deselect-all ────────────────────────────────────── */

  btnSelectAll.addEventListener('click', () => {
    vehicleList.querySelectorAll('input[type="checkbox"]').forEach(cb => {
      cb.checked = true;
      const sid = _sidFromCheckbox(cb);
      if (sid) _checked.set(sid, true);
    });
  });

  btnDeselectAll.addEventListener('click', () => {
    vehicleList.querySelectorAll('input[type="checkbox"]').forEach(cb => {
      cb.checked = false;
      const sid = _sidFromCheckbox(cb);
      if (sid) _checked.set(sid, false);
    });
  });

  function _sidFromCheckbox(cb) {
    const badge = cb.parentElement?.querySelector('.sw-vehicle-badge');
    if (!badge) return null;
    return badge.textContent.replace('#', '');
  }

  /* ── Offset-note visibility ───────────────────────────────────────── */

  useOffsets.addEventListener('change', () => {
    offsetNote.classList.toggle('visible', useOffsets.checked);
  });

  /* ── JSON parsing helper ──────────────────────────────────────────── */

  function _parseWaypoints() {
    const raw = missionJson.value.trim();
    if (!raw) return null;
    try {
      const parsed = JSON.parse(raw);
      if (!Array.isArray(parsed)) throw new Error('Root must be an array');
      missionJson.classList.remove('error');
      return parsed;
    } catch (e) {
      missionJson.classList.add('error');
      _log('err', `JSON parse error: ${e.message}`);
      return null;
    }
  }

  /* ── Offset application ───────────────────────────────────────────── */

  /**
   * Given base waypoints and {dx_m, dy_m} for one vehicle,
   * shift each waypoint's lat/lon by the metric offset.
   * 1° lat ≈ 111 320 m; 1° lon ≈ 111 320 * cos(lat) m.
   */
  function _applyOffset(waypoints, dx_m, dy_m) {
    return waypoints.map(wp => {
      const lat = wp.lat ?? 0;
      const lon = wp.lon ?? 0;
      const dlat = dy_m / 111320;
      const dlon = dx_m / (111320 * Math.cos((lat * Math.PI) / 180));
      return { ...wp, lat: lat + dlat, lon: lon + dlon };
    });
  }

  /* ── Build missions payload ───────────────────────────────────────── */

  function _buildMissionsPayload(selectedSysids, baseWaypoints) {
    const applyOff = useOffsets.checked && window._swarmOffsets;

    return selectedSysids.map(sid => {
      let waypoints = baseWaypoints;
      if (applyOff) {
        const off = window._swarmOffsets[String(sid)];
        if (off && (off.dx_m != null || off.dy_m != null)) {
          waypoints = _applyOffset(baseWaypoints, off.dx_m ?? 0, off.dy_m ?? 0);
        }
      }
      return { sysid: sid, waypoints };
    });
  }

  /* ── Send to swarm ────────────────────────────────────────────────── */

  btnSwarm.addEventListener('click', async () => {
    const selectedSysids = window._swarmGetSelectedSysids();
    if (selectedSysids.length === 0) {
      _log('warn', 'No vehicles selected.');
      return;
    }

    const baseWaypoints = _parseWaypoints();
    if (!baseWaypoints) return;

    if (baseWaypoints.length === 0) {
      _log('warn', 'Waypoint list is empty.');
      return;
    }

    const missions = _buildMissionsPayload(selectedSysids, baseWaypoints);
    const url = `${apiBase}/swarm/mission`;

    btnSwarm.disabled = true;
    _log('info', `Sending swarm mission to ${selectedSysids.length} vehicle(s)…`);

    try {
      const res = await fetch(url, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ missions }),
      });

      if (res.ok) {
        let body = null;
        try { body = await res.json(); } catch { /* non-JSON response, ignore */ }
        _log('ok', `Swarm upload accepted (HTTP ${res.status}). ${body ? JSON.stringify(body) : ''}`);

        // Log per-vehicle results if the backend returns them
        if (body && Array.isArray(body.results)) {
          body.results.forEach(r => {
            const level = r.ok ? 'ok' : 'err';
            _log(level, `  #${r.sysid}: ${r.message ?? (r.ok ? 'OK' : 'Failed')}`);
          });
        }
      } else {
        const errText = await res.text().catch(() => '');
        _log('err', `HTTP ${res.status} — ${errText.slice(0, 120)}`);
      }
    } catch (e) {
      _log('err', `Network error: ${e.message}`);
    } finally {
      btnSwarm.disabled = false;
    }
  });

  /* ── Send single mission (fallback) ─────────────────────────────── */

  btnSingle.addEventListener('click', async () => {
    // Prefer store.selectedVehicle; fall back to first checked vehicle
    let targetSysid = store.selectedVehicle;
    if (targetSysid == null) {
      const checked = window._swarmGetSelectedSysids();
      if (checked.length === 0) {
        _log('warn', 'No vehicle selected. Pick one in the vehicle list or select a vehicle.');
        return;
      }
      targetSysid = checked[0];
    }

    const baseWaypoints = _parseWaypoints();
    if (!baseWaypoints) return;

    if (baseWaypoints.length === 0) {
      _log('warn', 'Waypoint list is empty.');
      return;
    }

    const url = `${apiBase}/cmd/mission`;
    btnSingle.disabled = true;
    _log('info', `Sending single mission to vehicle #${targetSysid}…`);

    try {
      const res = await fetch(url, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ sysid: targetSysid, waypoints: baseWaypoints }),
      });

      if (res.ok) {
        let body = null;
        try { body = await res.json(); } catch { /* non-JSON */ }
        _log('ok', `Single mission accepted for #${targetSysid} (HTTP ${res.status}). ${body ? JSON.stringify(body) : ''}`);
      } else {
        const errText = await res.text().catch(() => '');
        _log('err', `HTTP ${res.status} — ${errText.slice(0, 120)}`);
      }
    } catch (e) {
      _log('err', `Network error: ${e.message}`);
    } finally {
      btnSingle.disabled = false;
    }
  });

  /* ── Subscribe to store for live vehicle updates ─────────────────── */

  store.subscribe(() => {
    _renderVehicleList();
  });

  // Render immediately with whatever is already in the store
  _renderVehicleList();

  _log('info', 'Swarm panel ready.');
}
