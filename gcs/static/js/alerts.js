/* ═══════════════════════════════════════════════════════════════════════
   alerts.js — Visual Toast + Audio Alert System
   Phase 2 · Subagent 3
   ═══════════════════════════════════════════════════════════════════════ */

/* ═══════ CONFIG ════════════════════════════════════════════════════════ */

const ALERT_RULES = [
  {
    id:        'low_battery',
    label:     '⚠ LOW BATTERY',
    level:     'warning',
    check:     (s, prev) => {
      const pct = _batt(s).remaining_pct;
      return pct != null && pct < 20;
    },
    // Only re-alert on level transitions (don't spam)
    edge: false,
  },
  {
    id:        'critical_battery',
    label:     '🔴 CRITICAL BATTERY',
    level:     'danger',
    check:     (s, prev) => {
      const pct = _batt(s).remaining_pct;
      return pct != null && pct < 10;
    },
    edge: false,
  },
  {
    id:        'gps_lost',
    label:     '📡 GPS LOST',
    level:     'danger',
    check:     (s, prev) => {
      const fix = _gps(s).fix_type_id ?? 0;
      const prevFix = _gps(prev).fix_type_id ?? 0;
      return fix < 2 && prevFix >= 2;        // transition: had GPS, now lost
    },
    edge: true,
  },
  {
    id:        'gps_recovered',
    label:     '📡 GPS RECOVERED',
    level:     'success',
    check:     (s, prev) => {
      const fix = _gps(s).fix_type_id ?? 0;
      const prevFix = _gps(prev).fix_type_id ?? 0;
      return fix >= 3 && prevFix < 3;
    },
    edge: true,
  },
  {
    id:        'ekf_bad',
    label:     '⚠ EKF UNHEALTHY',
    level:     'danger',
    check:     (s, prev) => {
      const f  = (_ekf(s).flags  ?? null);
      const fp = (_ekf(prev).flags ?? null);
      if (f === null) return false;
      const bad  = (f  & 0x1F) !== 0x1F;
      const wasBad = fp === null || (fp & 0x1F) !== 0x1F;
      return bad && !wasBad;                 // just became bad
    },
    edge: true,
  },
  {
    id:        'armed',
    label:     '✅ VEHICLE ARMED',
    level:     'warning',
    check:     (s, prev) => {
      return !!_hb(s).armed && !_hb(prev).armed;
    },
    edge: true,
  },
  {
    id:        'disarmed',
    label:     '🔒 VEHICLE DISARMED',
    level:     'info',
    check:     (s, prev) => {
      return !_hb(s).armed && !!_hb(prev).armed;
    },
    edge: true,
  },
  {
    id:        'geofence_breach',
    label:     '🚫 GEOFENCE BREACH',
    level:     'danger',
    check:     (s, prev) => {
      const breach  = (s._selected?.extras?.fence_breach ?? 0);
      const prevBr  = (prev._selected?.extras?.fence_breach ?? 0);
      return breach && !prevBr;
    },
    edge: true,
  },
  {
    id:        'vps_lost',
    label:     '🛰️ VPS LOST',
    level:     'danger',
    check:     (s, prev) => {
      const age = _vpsAgeMs(s);
      const prevAge = _vpsAgeMs(prev);
      return age != null && prevAge != null && age > 2000 && prevAge <= 2000;
    },
    edge: true,
  },
  {
    id:        'vps_recovered',
    label:     '🛰️ VPS RECOVERED',
    level:     'success',
    check:     (s, prev) => {
      const age = _vpsAgeMs(s);
      const prevAge = _vpsAgeMs(prev);
      return age != null && prevAge != null && age <= 1000 && prevAge > 1000;
    },
    edge: true,
  },
  {
    id:        'ekf_vision_fusing',
    label:     '✅ EKF FUSING VPS',
    level:     'info',
    check:     (s, prev) => {
      const nowFuse = (_ekf(s).flags ?? 0) & (1 << 4);
      const prevFuse = (_ekf(prev).flags ?? 0) & (1 << 4);
      return !!nowFuse && !prevFuse;
    },
    edge: true,
  },
];

/* ─── cooldown tracking (avoid spam for non-edge alerts) ─────────────── */
const _cooldown   = {};   // id → timestamp of last fire
const COOLDOWN_MS = 30_000;   // 30 s between repeated non-edge alerts

/* ═══════ STATE ══════════════════════════════════════════════════════ */

let _prevState   = null;
let _audioCtx    = null;
let _muted       = false;

/* ═══════ PUBLIC ════════════════════════════════════════════════════════ */

export function initAlerts(store) {
  _injectToastContainer();
  _injectMuteButton();

  store.subscribe(raw => {
    const selectedState = store.getSelectedState();
    const enriched = { ...raw, _selected: selectedState || {} };
    _evaluate(enriched);
  });
}

/**
 * Programmatically trigger an alert (for use by other modules).
 * level: 'info' | 'success' | 'warning' | 'danger'
 */
export function triggerAlert(label, level = 'info', beep = true) {
  _showToast(label, level);
  if (beep && !_muted) _playBeep(level);
}

/* ═══════ EVALUATION ════════════════════════════════════════════════════ */

function _evaluate(raw) {
  // Skip first evaluation — use it only as baseline to avoid spurious alerts
  if (_prevState === null) {
    _prevState = raw;
    return;
  }
  const now = Date.now();

  for (const rule of ALERT_RULES) {
    try {
      const fired = rule.check(raw, _prevState);
      if (!fired) continue;

      if (!rule.edge) {
        // Rate-limit continuous alerts
        const last = _cooldown[rule.id] || 0;
        if (now - last < COOLDOWN_MS) continue;
        _cooldown[rule.id] = now;
      }

      _showToast(rule.label, rule.level);
      if (!_muted) _playBeep(rule.level);

    } catch (_) { /* safe */ }
  }

  _prevState = raw;
}

/* ═══════ TOAST UI ══════════════════════════════════════════════════════ */

function _injectToastContainer() {
  if (document.getElementById('alert-container')) return;
  const wrap = document.createElement('div');
  wrap.id = 'alert-container';
  wrap.style.cssText = [
    'position:fixed',
    'bottom:176px',    // sit above the bottom bar
    'right:270px',     // left of right sidebar
    'z-index:9999',
    'display:flex',
    'flex-direction:column-reverse',
    'gap:6px',
    'pointer-events:none',
  ].join(';');
  document.body.appendChild(wrap);
}

function _injectMuteButton() {
  if (document.getElementById('btn-alert-mute')) return;
  const btn = document.createElement('button');
  btn.id        = 'btn-alert-mute';
  btn.title     = 'Toggle audio alerts';
  btn.className = 'map-tool-btn';
  btn.innerHTML = '🔔';
  btn.style.cssText = [
    'position:fixed',
    'bottom:176px',
    'right:10px',
    'z-index:9999',
    'font-size:14px',
    'width:30px',
    'height:30px',
  ].join(';');
  btn.addEventListener('click', () => {
    _muted = !_muted;
    btn.innerHTML = _muted ? '🔇' : '🔔';
    btn.style.opacity = _muted ? '0.5' : '1';
  });
  document.body.appendChild(btn);
}

const LEVEL_COLORS = {
  info:    { bg: 'rgba(176,188,200,0.14)', bd: '#b0bcc8', txt: '#e2e2e2' },
  success: { bg: 'rgba(74,222,128,0.18)',  bd: '#4ade80', txt: '#bbf7d0' },
  warning: { bg: 'rgba(245,158,11,0.18)',  bd: '#f59e0b', txt: '#fde68a' },
  danger:  { bg: 'rgba(248,113,113,0.18)', bd: '#f87171', txt: '#fecaca' },
};

function _showToast(label, level = 'info') {
  const container = document.getElementById('alert-container');
  if (!container) return;

  const col = LEVEL_COLORS[level] || LEVEL_COLORS.info;
  const toast = document.createElement('div');
  toast.className = 'alert-toast';
  toast.style.cssText = [
    `background:${col.bg}`,
    `border:1px solid ${col.bd}`,
    `color:${col.txt}`,
    'padding:6px 12px',
    'border-radius:4px',
    'font-size:11px',
    'font-weight:600',
    'font-family:var(--font-sans,system-ui)',
    'backdrop-filter:blur(6px)',
    'box-shadow:0 2px 12px rgba(0,0,0,0.5)',
    'pointer-events:auto',
    'cursor:pointer',
    'max-width:240px',
    'white-space:nowrap',
    'overflow:hidden',
    'text-overflow:ellipsis',
    'animation:alert-in 0.2s ease',
    'transition:opacity 0.4s',
  ].join(';');
  toast.textContent = label;
  // Click to dismiss
  toast.addEventListener('click', () => _dismiss(toast));
  container.appendChild(toast);

  // Auto-dismiss
  const dur = level === 'danger' ? 8000 : level === 'warning' ? 5000 : 3500;
  setTimeout(() => _dismiss(toast), dur);
}

function _dismiss(toast) {
  toast.style.opacity = '0';
  setTimeout(() => toast.remove(), 400);
}

/* ═══════ WEB AUDIO BEEPS ════════════════════════════════════════════════ */

function _getAudioCtx() {
  if (!_audioCtx) {
    try {
      _audioCtx = new (window.AudioContext || window.webkitAudioContext)();
    } catch (_) {}
  }
  if (_audioCtx?.state === 'suspended') {
    _audioCtx.resume().catch(() => {});
  }
  return _audioCtx;
}

/**
 * Beep patterns per alert level:
 *   info    →  one short low beep
 *   success →  two rising beeps
 *   warning →  two medium beeps
 *   danger  →  three high fast beeps
 */
function _playBeep(level = 'info') {
  const ctx = _getAudioCtx();
  if (!ctx) return;

  const patterns = {
    info:    [{ f: 440, d: 0.08, t: 0.00 }],
    success: [{ f: 523, d: 0.07, t: 0.00 }, { f: 659, d: 0.10, t: 0.10 }],
    warning: [{ f: 740, d: 0.10, t: 0.00 }, { f: 740, d: 0.10, t: 0.18 }],
    danger:  [
      { f: 880, d: 0.08, t: 0.00 },
      { f: 880, d: 0.08, t: 0.12 },
      { f: 1047, d: 0.12, t: 0.24 },
    ],
  };
  const beats = patterns[level] || patterns.info;
  const now   = ctx.currentTime;
  for (const { f, d, t } of beats) {
    const osc  = ctx.createOscillator();
    const gain = ctx.createGain();
    osc.connect(gain);
    gain.connect(ctx.destination);
    osc.type      = 'sine';
    osc.frequency.setValueAtTime(f, now + t);
    gain.gain.setValueAtTime(0.18, now + t);
    gain.gain.exponentialRampToValueAtTime(0.001, now + t + d);
    osc.start(now + t);
    osc.stop(now + t + d + 0.02);
  }
}

/* ═══════ STATE HELPERS ══════════════════════════════════════════════════ */

function _hb(s)   { return s._selected?.heartbeat || {}; }
function _gps(s)  { return s._selected?.gps        || {}; }
function _batt(s) { return s._selected?.battery    || {}; }
function _ekf(s)  { return s._selected?.ekf        || {}; }
function _vps(s)  { return s._selected?.vps        || {}; }

function _vpsAgeMs(s) {
  const usec = _vps(s).usec;
  if (usec == null) return null;
  return Math.max(0, (Date.now() * 1000 - Number(usec)) / 1000.0);
}

/* ═══════ CSS ANIMATION (injected once) ══════════════════════════════════ */

(function _injectCSS() {
  if (document.getElementById('alert-anim-style')) return;
  const style = document.createElement('style');
  style.id = 'alert-anim-style';
  style.textContent = `
@keyframes alert-in {
  from { opacity:0; transform:translateX(20px); }
  to   { opacity:1; transform:translateX(0);    }
}`;
  document.head.appendChild(style);
})();
