/* ═══════════════════════════════════════════════════════════════════════
   preflight.js — Pre-flight Checklist
   Phase 2 · Subagent 2
   ═══════════════════════════════════════════════════════════════════════ */

/* ═══════ CHECK DEFINITIONS ═════════════════════════════════════════════
   Each check: { id, label, pass(state) → bool, detail(state) → string }
   ════════════════════════════════════════════════════════════════════════ */
const CHECKS = [
  {
    id:     'vehicle',
    label:  'Vehicle Connected',
    pass:   s => !!s._link && Object.keys(s._vehicles || {}).length > 0,
    detail: s => {
      const ids = Object.keys(s._vehicles || {});
      return ids.length > 0 ? `SysID ${ids.join(', ')}` : 'No vehicle';
    },
  },
  {
    id:     'armed',
    label:  'Disarmed (safe for checks)',
    pass:   s => {
      const hb = _getHB(s);
      return !hb.armed;          // want DISARMED for pre-flight
    },
    detail: s => {
      const hb = _getHB(s);
      return hb.armed ? '⚠ ARMED — disarm before flight checks' : 'Disarmed';
    },
  },
  {
    id:     'gps',
    label:  'GPS Fix',
    pass:   s => {
      const gps = _getGPS(s);
      return (gps.fix_type_id ?? 0) >= 3;       // 3D fix or better
    },
    detail: s => {
      const gps = _getGPS(s);
      const fix = gps.fix_type_name || `Fix ${gps.fix_type_id ?? '—'}`;
      const sats = gps.satellites_visible ?? '—';
      return `${fix} · ${sats} sats`;
    },
  },
  {
    id:     'battery',
    label:  'Battery ≥ 20 %',
    pass:   s => {
      const b = _getBatt(s);
      return b.remaining_pct == null || b.remaining_pct >= 20;
    },
    detail: s => {
      const b = _getBatt(s);
      if (b.remaining_pct == null) return 'No data';
      return `${b.remaining_pct.toFixed(0)} %  ·  ${(b.voltage_v ?? 0).toFixed(2)} V`;
    },
  },
  {
    id:     'ekf',
    label:  'EKF Healthy',
    pass:   s => {
      const ekf = _getEKF(s);
      // velocity, pos, compass, terrain, pred horiz flags all 1 → healthy
      const flags = ekf.flags ?? 0;
      // Bit 0..5 must all be set (hardware specific — basic integrity check)
      return flags === 0 || (flags & 0x1F) === 0x1F;
    },
    detail: s => {
      const ekf = _getEKF(s);
      if (ekf.flags == null) return 'No EKF data';
      return (ekf.flags & 0x1F) === 0x1F ? 'All flags healthy' : `Flags 0x${ekf.flags.toString(16)}`;
    },
  },
  {
    id:     'rc',
    label:  'RC Link Active',
    pass:   s => {
      const rc = _getRC(s);
      return rc.rssi != null && rc.rssi > 50;
    },
    detail: s => {
      const rc = _getRC(s);
      if (rc.rssi == null) return 'No RC data';
      return `RSSI ${rc.rssi}`;
    },
  },
  {
    id:     'modes',
    label:  'Flight Mode Reachable',
    pass:   s => {
      const hb = _getHB(s);
      return !!hb.mode && hb.mode !== '—';
    },
    detail: s => {
      const hb = _getHB(s);
      return hb.mode ? `Mode: ${hb.mode}` : 'Unknown mode';
    },
  },
  {
    id:     'vps_recent',
    label:  'VPS Fix Recent (<2s)',
    pass:   s => {
      const vps = _getVPS(s);
      if (vps.usec == null) return false;
      const ageMs = (Date.now() * 1000 - Number(vps.usec)) / 1000.0;
      return ageMs <= 2000;
    },
    detail: s => {
      const vps = _getVPS(s);
      if (vps.usec == null) return 'No VPS packet';
      const ageMs = Math.max(0, (Date.now() * 1000 - Number(vps.usec)) / 1000.0);
      return `Age ${Math.round(ageMs)} ms`;
    },
  },
  {
    id:     'vps_ekf_fuse',
    label:  'EKF Fusing Vision',
    pass:   s => {
      const ekf = _getEKF(s);
      return !!(ekf.flags & (1 << 4));
    },
    detail: s => {
      const ekf = _getEKF(s);
      return !!(ekf.flags & (1 << 4)) ? 'Vision fused' : 'Not fused';
    },
  },
];

/* ═══════ HTML ══════════════════════════════════════════════════════════ */

export function getPreflightHTML() {
  const rows = CHECKS.map(c => `
<div class="pf-row" id="pf-row-${c.id}">
  <div class="pf-icon" id="pf-icon-${c.id}">—</div>
  <div class="pf-text">
    <div class="pf-label">${c.label}</div>
    <div class="pf-detail" id="pf-detail-${c.id}" style="font-size:8px;color:var(--t-lo);font-family:var(--font-mono);"></div>
  </div>
</div>`).join('');

  return `
<div class="panel" id="panel-preflight">
  <div class="panel-header">
    <span class="panel-indicator" style="background:var(--green)"></span>
    <span class="panel-title">Pre-flight Checklist</span>
    <span id="pf-badge" style="margin-left:auto;font-size:9px;padding:2px 7px;border-radius:2px;
          background:var(--red-dim);color:var(--red);font-weight:700;font-family:var(--font-mono);">
      NOT READY
    </span>
  </div>
  <div class="panel-body" style="padding:4px 0;">
    <div id="pf-list" style="display:flex;flex-direction:column;gap:1px;">${rows}</div>
    <div style="padding:4px 8px;">
      <button class="btn" id="btn-pf-refresh" style="width:100%;font-size:10px;padding:3px;">
        ↻ Re-check
      </button>
    </div>
  </div>
</div>`;
}

/* ═══════ INIT ══════════════════════════════════════════════════════════ */

let _store = null;

export function initPreflight(store) {
  _store = store;

  // Re-check on button click
  document.getElementById('btn-pf-refresh')
    ?.addEventListener('click', () => _runChecks(_store.raw));

  // Subscribe to live telemetry (throttled to 1 Hz max)
  let _lastCheckTime = 0;
  store.subscribe(raw => {
    const now = Date.now();
    if (now - _lastCheckTime < 1000) return;
    _lastCheckTime = now;
    _runChecks(raw);
  });
}

/* ═══════ RUN CHECKS ════════════════════════════════════════════════════ */

function _runChecks(raw) {
  if (!raw) return;
  const selected = _store?.getSelectedState() || {};
  // Build a combined state that checks can reach into
  const s = { ...raw, _selected: selected };

  let allPass = true;

  for (const check of CHECKS) {
    let pass = false;
    let detail = '';
    try {
      pass   = check.pass(s);
      detail = check.detail(s);
    } catch (_) {
      pass   = false;
      detail = 'Error evaluating check';
    }
    if (!pass) allPass = false;
    _updateRow(check.id, pass, detail);
  }

  _updateBadge(allPass);
}

function _updateRow(id, pass, detail) {
  const row    = document.getElementById(`pf-row-${id}`);
  const icon   = document.getElementById(`pf-icon-${id}`);
  const detEl  = document.getElementById(`pf-detail-${id}`);
  if (!row) return;

  row.style.background   = pass ? 'rgba(74,222,128,0.05)' : 'rgba(248,113,113,0.05)';
  icon.textContent       = pass ? '✓' : '✗';
  icon.style.color       = pass ? 'var(--green)' : 'var(--red)';
  if (detEl) detEl.textContent = detail;
}

function _updateBadge(allPass) {
  const badge = document.getElementById('pf-badge');
  if (!badge) return;
  if (allPass) {
    badge.textContent   = 'READY';
    badge.style.background = 'var(--green-dim)';
    badge.style.color      = 'var(--green)';
  } else {
    badge.textContent   = 'NOT READY';
    badge.style.background = 'var(--red-dim)';
    badge.style.color      = 'var(--red)';
  }
}

/* ═══════ STATE HELPERS ══════════════════════════════════════════════════ */

function _getHB(s) {
  return s._selected?.heartbeat || {};
}
function _getGPS(s) {
  return s._selected?.gps || {};
}
function _getBatt(s) {
  return s._selected?.battery || {};
}
function _getEKF(s) {
  return s._selected?.ekf || {};
}
function _getRC(s) {
  return s._selected?.rc_channels || {};
}
function _getVPS(s) {
  return s._selected?.vps || {};
}
