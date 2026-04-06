/* ═══════════════════════════════════════════════════════════════════════
   Panel Renderers — update DOM elements with live telemetry data
   ═══════════════════════════════════════════════════════════════════════ */

import { API_BASE } from './config.js';
import { getVehicleColor, zoomToVehicle } from './map.js';
import { store } from './store.js';

/* --- helpers ---------------------------------------------------------- */
const $ = id => document.getElementById(id);
const fmt  = (v, d = 1) => (v == null ? '—' : Number(v).toFixed(d));
const fmtI = v => (v == null ? '—' : Math.round(v));

function vpsAgeMs(vps) {
  if (vps?.usec == null) return null;
  return Math.max(0, (Date.now() * 1000 - Number(vps.usec)) / 1000.0);
}

function vpsHealth(vps, ekf) {
  const age = vpsAgeMs(vps);
  if (age == null || age > 2000) return 'LOST';
  const fusing = !!(ekf?.flags & (1 << 4));
  return (age <= 500 && fusing) ? 'ACTIVE' : 'WEAK';
}

function setText(id, txt, cls) {
  const el = $(id);
  if (!el) return;
  el.textContent = txt;
  if (cls !== undefined) el.className = cls;
}

function escapeHtml(str) {
  if (!str) return '';
  return str.replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;').replace(/"/g, '&quot;');
}

function haversine(lat1, lon1, lat2, lon2) {
  const R = 6_371_000;
  const dLat = (lat2 - lat1) * Math.PI / 180;
  const dLon = (lon2 - lon1) * Math.PI / 180;
  const a = Math.sin(dLat / 2) ** 2 +
            Math.cos(lat1 * Math.PI / 180) * Math.cos(lat2 * Math.PI / 180) *
            Math.sin(dLon / 2) ** 2;
  return R * 2 * Math.atan2(Math.sqrt(a), Math.sqrt(1 - a));
}

export function renderLinkStatus(linked) {
  const dot = $('mav-dot');
  const lbl = $('mav-label');
  if (linked) {
    dot.className = 'dot green'; lbl.textContent = 'MAVLink';
    lbl.style.color = 'var(--green)';
  } else {
    dot.className = 'dot red'; lbl.textContent = 'No Link';
    lbl.style.color = 'var(--red)';
  }
}

/* ═══════ TOP BAR ═══════════════════════════════════════════════════ */

export function renderHeartbeat(h) {
  const armed = h.armed;
  const dot = $('arm-dot');
  const lbl = $('arm-label');
  if (armed === true) {
    dot.className = 'dot red'; lbl.textContent = 'ARMED';
    lbl.style.color = 'var(--red)';
  } else if (armed === false) {
    dot.className = 'dot green'; lbl.textContent = 'DISARMED';
    lbl.style.color = 'var(--green)';
  } else {
    dot.className = 'dot'; lbl.textContent = 'UNKNOWN'; lbl.style.color = '';
  }
  setText('mode-label', h.mode || '—');
  setText('sys-status-label', h.system_status || '—');
}

export function renderGPS(g) {
  const fix = g.fix_type_id || 0;
  const dot = $('gps-dot');
  dot.className = fix >= 3 ? 'dot green' : fix >= 2 ? 'dot yellow' : 'dot red';
  setText('gps-fix-label', g.fix_type || 'NO GPS');
  setText('sats-label', g.satellites_visible != null ? g.satellites_visible + ' sats' : '');
}

export function renderBatteryPill(b) {
  const pct  = b.remaining_pct;
  const volt = b.voltage_v;
  setText('batt-pill-pct', (pct != null ? fmtI(pct) : '—') + '%');
  setText('batt-pill-v',   (volt != null ? fmt(volt, 1) : '—') + 'V');
}

export function renderConnectionStatus(status) {
  const dot = $('ws-dot');
  const lbl = $('ws-label');
  switch (status) {
    case 'connected':
      dot.className = 'dot green'; lbl.textContent = 'Connected'; break;
    case 'reconnecting':
      dot.className = 'dot yellow'; lbl.textContent = 'Reconnecting…'; break;
    case 'error':
      dot.className = 'dot red'; lbl.textContent = 'WS Error'; break;
    default:
      dot.className = 'dot'; lbl.textContent = 'Connecting…';
  }
}

/* ═══════ LEFT SIDEBAR PANELS ═════════════════════════════════════ */

export function renderPosition(p) {
  setText('lat',     fmt(p.lat_deg, 7));
  setText('lon',     fmt(p.lon_deg, 7));
  setText('alt-msl', fmt(p.alt_msl_m, 1));
  setText('alt-rel', fmt(p.alt_rel_m, 1));
}

export function renderVelocity(v, p) {
  setText('airspeed',  fmt(v.airspeed_mps, 1));
  setText('gndspeed',  fmt(v.groundspeed_mps, 1));
  setText('climb',     fmt(v.climb_mps, 1));
  setText('heading',   fmtI(v.heading_deg));
  setText('throttle',  fmtI(v.throttle_pct));
  setText('vz',        fmt(p.vz_mps, 2));
}

export function renderBattery(b) {
  setText('batt-v',   fmt(b.voltage_v, 2));
  setText('batt-i',   fmt(b.current_a, 1));
  setText('batt-pct', fmtI(b.remaining_pct));
  setText('batt-mah', fmtI(b.consumed_mah));

  const pct = b.remaining_pct;
  const bar = $('batt-bar');
  if (bar) {
    const p = pct != null ? Math.max(0, Math.min(100, pct)) : 0;
    bar.style.width = p + '%';
    bar.style.background = p > 50 ? 'var(--green)' : p > 20 ? 'var(--amber)' : 'var(--red)';
  }

  if (b.cell_voltages_v && b.cell_voltages_v.length) {
    setText('batt-cells', b.cell_voltages_v.map(v => v.toFixed(3) + 'V').join('  '));
  }
}

/* ═══════ RIGHT SIDEBAR PANELS ════════════════════════════════════ */

export function renderNavigation(n, m) {
  setText('wp-seq',  m.current_seq != null ? m.current_seq : '—');
  setText('wp-dist', fmtI(n.wp_dist_m));
  setText('alt-err', fmt(n.alt_error_m, 1));
  setText('xtrack',  fmt(n.xtrack_error_m, 1));
}

export function renderEkf(e) {
  const items = [
    ['ekf-vel',  'ekf-vel-v',  e.velocity_variance],
    ['ekf-ph',   'ekf-ph-v',   e.pos_horiz_variance],
    ['ekf-pv',   'ekf-pv-v',   e.pos_vert_variance],
    ['ekf-comp', 'ekf-comp-v', e.compass_variance],
    ['ekf-ter',  'ekf-ter-v',  e.terrain_alt_variance],
  ];
  for (const [barId, valId, val] of items) {
    const pct = val != null ? Math.min(100, val * 100) : 0;
    const bar = $(barId);
    if (bar) {
      bar.style.width = pct + '%';
      bar.style.background = pct < 30 ? 'var(--green)' : pct < 60 ? 'var(--amber)' : 'var(--red)';
    }
    setText(valId, val != null ? val.toFixed(3) : '—');
  }
}

export function renderGPSDetail(g) {
  setText('gps-hdop',  g.hdop != null ? fmt(g.hdop, 1) : '—');
  setText('gps-vdop',  g.vdop != null ? fmt(g.vdop, 1) : '—');
  setText('gps-speed', g.ground_speed_mps != null ? fmt(g.ground_speed_mps, 1) : '—');
  setText('gps-course', g.course_deg != null ? fmtI(g.course_deg) : '—');
}

export function renderExtras(s) {
  const pos  = s.position || {};
  const home = s.home || {};
  if (pos.lat_deg != null && home.lat_deg != null) {
    setText('home-dist', Math.round(haversine(pos.lat_deg, pos.lon_deg, home.lat_deg, home.lon_deg)));
  }
  const t = s.terrain || {};
  setText('terrain-h', t.current_height_m != null ? fmt(t.current_height_m, 1) : '—');
  const rf = s.rangefinder || {};
  setText('rangefinder', rf.distance_m != null ? fmt(rf.distance_m, 2) : '—');

  // Wind
  const w = s.wind || {};
  setText('wind-dir',   w.direction_deg != null ? fmtI(w.direction_deg) : '—');
  setText('wind-speed', w.speed_mps != null ? fmt(w.speed_mps, 1) : '—');

  // VPS observability
  const vps = s.vps || {};
  const ekf = s.ekf || {};
  const age = vpsAgeMs(vps);
  const health = vpsHealth(vps, ekf);
  const yawDeg = (vps.yaw_rad != null) ? (Number(vps.yaw_rad) * 180 / Math.PI) : null;

  setText('vps-health', health);
  setText('vps-age', age != null ? fmt(age, 0) : '—');
  setText('vps-xy', (vps.x_m != null && vps.y_m != null) ? `${fmt(vps.x_m, 1)}, ${fmt(vps.y_m, 1)}` : '—');
  setText('vps-yaw', yawDeg != null ? fmt(yawDeg, 1) : '—');
  setText('vps-ekf', !!(ekf.flags & (1 << 4)) ? 'EKF FUSE' : 'NO FUSE');

  const vpsEl = $('vps-health');
  if (vpsEl) {
    vpsEl.style.color =
      health === 'ACTIVE' ? 'var(--green)' :
      health === 'WEAK' ? 'var(--amber)' :
      'var(--red)';
  }
}

/* ═══════ MAP OVERLAY INFO ════════════════════════════════════════ */

export function renderMapInfo(s) {
  if (!s) {
    ['ov-alt','ov-agl','ov-spd','ov-climb','ov-hdg','ov-home'].forEach(id => setText(id, '—'));
    return;
  }
  const p = s.position   || {};
  const v = s.vfr_hud   || {};
  const x = s.extras     || s.extra || {};

  setText('ov-alt',   p.alt_msl_m   != null ? fmt(p.alt_msl_m,   0) : '—');
  setText('ov-agl',   p.alt_rel_m   != null ? fmt(p.alt_rel_m,   0) : '—');
  setText('ov-spd',   v.groundspeed_mps != null ? fmt(v.groundspeed_mps, 1) : '—');
  setText('ov-climb', v.climb_mps   != null ? fmt(v.climb_mps,   1) : '—');
  setText('ov-hdg',   v.heading_deg != null ? fmtI(v.heading_deg)   : '—');

  // Home distance — compute from position + home coordinates if available
  const home = s.home || {};
  let homeDist = null;
  if (p.lat_deg != null && home.lat_deg != null) {
    homeDist = haversine(p.lat_deg, p.lon_deg, home.lat_deg, home.lon_deg);
  }
  setText('ov-home', homeDist != null ? fmt(homeDist, 0) : '—');

  // Update compass heading label & arrow rotation via CSS custom property
  const hdg = v.heading_deg || 0;
  const compassLbl = document.getElementById('compass-hdg-label');
  if (compassLbl) compassLbl.textContent = String(Math.round(hdg)).padStart(3, '0') + '°';
  const arrowN = document.getElementById('compass-arrow-n');
  const arrowS = document.getElementById('compass-arrow-s');
  if (arrowN) {
    const cx = 20, cy = 20;
    const rad = (hdg) * Math.PI / 180;
    const sin = Math.sin(rad), cos = Math.cos(rad);
    // Rotate north (top) arrow points around center (cx,cy)
    function rotPt(x, y) {
      const dx = x - cx, dy = y - cy;
      return `${cx + dx * cos - dy * -sin},${cy + dx * -sin + dy * cos}`;
    }
    arrowN.setAttribute('points', `${rotPt(20,4)} ${rotPt(17,20)} ${rotPt(23,20)}`);
    arrowS.setAttribute('points', `${rotPt(20,36)} ${rotPt(17,20)} ${rotPt(23,20)}`);
  }
}

/* ═══════ BOTTOM BAR PANELS ═══════════════════════════════════════ */

/* --- Status Log --- */
const SEV_NAMES = ['EMRG','ALRT','CRIT','ERR','WARN','NOTC','INFO','DBG'];
let _lastLogKey = '';

export function renderStatusLog(st) {
  const log = st.log || [];
  // Key on count + latest entry timestamp so switching vehicles always re-renders
  const key = log.length + ':' + (log[log.length - 1]?.ts ?? '');
  if (key === _lastLogKey) return;
  _lastLogKey = key;

  const wrap = $('log-wrap');
  if (!wrap) return;
  wrap.innerHTML = '';

  [...log].reverse().forEach(entry => {
    const sev = entry.severity_id ?? 6;
    const ts = entry.ts ? new Date(entry.ts * 1000).toTimeString().slice(0, 8) : '';
    const div = document.createElement('div');
    div.className = 'log-entry';
    div.innerHTML =
      `<span class="log-sev sev-${sev}">[${escapeHtml(entry.severity || SEV_NAMES[sev])}]</span>` +
      `<span class="log-ts">${ts}</span>` +
      `<span class="log-txt">${escapeHtml(entry.text || '')}</span>`;
    wrap.appendChild(div);
  });
}

/* --- RC Channels --- */
const RC_NAMES = ['Roll','Pitch','Thr','Yaw','5','6','7','8','9','10','11','12','13','14','15','16','17','18'];

export function renderRcChannels(rc) {
  const wrap = $('rc-wrap');
  if (!wrap) return;

  const ch    = rc.channels || {};
  const count = rc.chancount || 8;
  const vis   = Math.max(count, Object.keys(ch).length);

  // Build columns lazily
  if (wrap.childElementCount !== vis) {
    wrap.innerHTML = '';
    for (let i = 1; i <= vis; i++) {
      wrap.insertAdjacentHTML('beforeend',
        `<div class="rc-col">
           <div class="rc-bar-bg"><div class="rc-bar" id="rc-bar-${i}" style="height:0%"></div></div>
           <span class="rc-label">${RC_NAMES[i - 1] || i}</span>
         </div>`);
    }
  }

  for (let i = 1; i <= vis; i++) {
    const raw = ch[`ch${i}`];
    const bar = $(`rc-bar-${i}`);
    if (bar && raw != null) {
      bar.style.height = Math.min(100, Math.max(0, (raw - 1000) / 10)) + '%';
    }
  }

  setText('rssi-badge', `RSSI ${rc.rssi != null ? rc.rssi : '—'}`);
}

/* --- Servo Outputs --- */
export function renderServos(s) {
  const wrap = $('servo-wrap');
  if (!wrap) return;

  const outs = s.outputs || {};
  const keys = Object.keys(outs).filter(k => outs[k] != null && outs[k] > 0);
  if (!keys.length) return;

  if (wrap.childElementCount !== keys.length) {
    wrap.innerHTML = '';
    keys.forEach(k => {
      const n = k.replace('servo', '');
      wrap.insertAdjacentHTML('beforeend',
        `<div class="servo-box">
           <div class="label" style="font-size:9px;color:var(--t-lo)">M${n}</div>
           <div class="sv" id="sv-${k}">—</div>
         </div>`);
    });
  }
  keys.forEach(k => {
    const el = $(`sv-${k}`);
    if (el) el.textContent = outs[k];
  });
}

/* --- Vibration --- */
export function renderVibration(v) {
  setText('vibe-x', fmt(v.vibe_x, 2));
  setText('vibe-y', fmt(v.vibe_y, 2));
  setText('vibe-z', fmt(v.vibe_z, 2));
  setText('clipping',
    [v.clipping_0, v.clipping_1, v.clipping_2]
      .map((c, i) => `IMU${i}: ${c ?? '—'}`)
      .join('  '));
}

/* ═══════ BOTTOM TAB SWITCHING ═══════════════════════════════════════ */

export function initTabs() {
  document.querySelectorAll('.tab').forEach(tab => {
    tab.addEventListener('click', () => {
      document.querySelectorAll('.tab').forEach(t => t.classList.remove('active'));
      document.querySelectorAll('.tab-content').forEach(c => c.classList.remove('active'));
      tab.classList.add('active');
      const target = document.getElementById(tab.dataset.target);
      if (target) target.classList.add('active');
    });
  });
}

/* ═══════ NO-VEHICLE PLACEHOLDER ═════════════════════════════════════ */

/** Show or hide "no vehicle selected" placeholder across sidebars */
export function renderNoVehicle(show) {
  const placeholder = $('no-vehicle-placeholder');
  const leftPanels  = document.getElementById('left-sidebar');
  const topbarPills = document.querySelectorAll('#topbar .vehicle-data');

  // Show/hide the no-vehicle message inside the DATA tab
  if (placeholder) {
    placeholder.style.display = show ? '' : 'none';
  }

  // Dim left sidebar panels in data tab when no vehicle is selected
  if (leftPanels) {
    leftPanels.querySelectorAll('.panel').forEach(p => {
      p.style.opacity = show ? '0.30' : '1';
      p.style.pointerEvents = show ? 'none' : '';
    });
  }

  // Dim vehicle-specific topbar elements
  topbarPills.forEach(p => p.style.opacity = show ? '0.35' : '1');
}

/** Render the selected vehicle header badge in the top bar + drawer header */
export function renderSelectedVehicleHeader(sysid, summary) {
  const el       = $('selected-vehicle-badge');
  const drawerEl = $('drawer-vehicle-badge');

  if (sysid == null) {
    const noVeh = '<span style="color:var(--t-lo);font-size:10px;">NO VEHICLE</span>';
    if (el) el.innerHTML = noVeh;
    if (drawerEl) drawerEl.innerHTML = '<span style="color:var(--t-lo);font-size:10px;">Select a vehicle on the map</span>';
    return;
  }
  const color = getVehicleColor(sysid);
  const name  = `UAV-${sysid}`;
  const type  = summary?.type || '';
  const inner =
    `<span style="background:${color};width:8px;height:8px;border-radius:50%;display:inline-block;flex-shrink:0"></span>` +
    `<span style="font-weight:700;color:${color};font-family:var(--font-mono)">${name}</span>` +
    (type ? `<span style="color:var(--t-lo);font-size:9px">${escapeHtml(type)}</span>` : '');
  if (el) el.innerHTML = inner;
  if (drawerEl) drawerEl.innerHTML = inner;
}

/* ═══════ VEHICLE SELECTOR CHIPS ═════════════════════════════════════ */

let _chipSysids = '';

/**
 * Render clickable vehicle chips in the map overlay bar.
 * Shows for all detected vehicles (always visible when vehicles exist).
 * @param {Object} vehicles  — keyed by string sysid, from _vehicles payload
 * @param {number|null} selectedSysid — client-side selected vehicle
 */
export function renderVehicleChips(vehicles, selectedSysid) {
  const bar = document.getElementById('vehicle-bar');
  if (!bar) return;

  const sysids = Object.keys(vehicles || {}).sort((a, b) => +a - +b);

  // vehicle-bar is hidden in the new UI; keep internal chip state for
  // any code paths that still reference it, but never un-hide the bar.
  if (sysids.length === 0) {
    _chipSysids = '';
    return;
  }

  // DO NOT set bar.style.display — bar stays hidden (fleet-float is used instead)

  // Rebuild chips when the set of vehicles (not just count) changes
  const sysidKey = sysids.join(',');
  if (_chipSysids !== sysidKey) {
    _chipSysids = sysidKey;
    bar.innerHTML = '';
    sysids.forEach(sid => {
      const chip = document.createElement('button');
      chip.className = 'vehicle-chip';
      chip.dataset.sysid = sid;
      chip.addEventListener('click', () => {
        if (+sid === store.selectedVehicle) {
          store.selectVehicle(null);
        } else {
          store.selectVehicle(+sid);
          const v = store.vehicles[sid] || store.vehicles[String(sid)];
          if (v && v.lat != null) zoomToVehicle(v.lat, v.lon, v.alt);
        }
      });
      bar.appendChild(chip);
    });
  }

  // Update chip content + active highlight
  bar.querySelectorAll('.vehicle-chip').forEach(chip => {
    const sid = chip.dataset.sysid;
    const v = vehicles[sid];
    if (!v) return;
    chip.classList.toggle('active', +sid === selectedSysid);
    const color = getVehicleColor(+sid);
    const armedHtml = v.armed
      ? '<span class="vehicle-chip-armed">ARM</span>'
      : '';
    chip.innerHTML =
      `<span class="vehicle-chip-dot" style="background:${color}"></span>` +
      `<span>UAV-${sid}</span>` +
      `<span class="vehicle-chip-mode">${escapeHtml(v.mode || '—')}</span>` +
      armedHtml;
  });
}
/* ═══════ FLEET PANEL (VNAV-style vehicle list) ═════════════════════ */

let _fleetCacheKey = '';

/**
 * Render the VNAV-style fleet panel in the right sidebar.
 * Shows one row per vehicle with status, mode, battery, GPS.
 * Clicking a row selects it client-side (no backend call).
 * Only rebuilds DOM when the data actually changes (prevents click swallowing).
 * @param {Object}     vehicles      — keyed by string sysid
 * @param {number|null} selectedSysid — client-side selected vehicle
 */
export function renderVehicleList(vehicles, selectedSysid) {
  const list   = document.getElementById('fleet-list');
  const count  = document.getElementById('fleet-count');
  const dot    = document.getElementById('fleet-dot');
  if (!list) return;

  const sysids = Object.keys(vehicles || {}).sort((a, b) => +a - +b);
  const n = sysids.length;

  if (count) count.textContent = n === 1 ? '1 vehicle' : `${n} vehicles`;
  if (dot)   dot.style.background = n > 0 ? 'var(--green)' : 'var(--red)';

  // Build a cache key from the data that affects rendering
  const cacheKey = sysids.map(sid => {
    const v = vehicles[sid];
    return `${sid}:${v.mode}:${v.armed}:${v.batt_pct}:${v.gps_fix}:${v.link}:${+sid === selectedSysid ? 1 : 0}`;
  }).join('|');

  // Skip DOM rebuild if nothing changed — prevents click event swallowing
  if (cacheKey === _fleetCacheKey) return;
  _fleetCacheKey = cacheKey;

  if (n === 0) {
    list.innerHTML = '<div style="padding:8px 10px;color:var(--t-lo);font-size:11px;">Scanning for vehicles…</div>';
    return;
  }

  // Re-render all rows (cheap — at most a handful of vehicles)
  list.innerHTML = '';
  sysids.forEach(sid => {
    const v     = vehicles[sid];
    const isAct = +sid === selectedSysid;
    const color = getVehicleColor(+sid);

    // GPS indicator color
    const fix = v.gps_fix || 0;
    const gpsColor = fix >= 3 ? 'var(--green)' : fix >= 2 ? 'var(--amber)' : 'var(--red)';

    // Battery text
    const battTxt = v.batt_pct != null ? Math.round(v.batt_pct) + '%' : '\u2014';
    const battColor = v.batt_pct == null ? 'var(--t-lo)'
      : v.batt_pct > 50 ? 'var(--green)'
      : v.batt_pct > 20 ? 'var(--amber)'
      : 'var(--red)';

    // Shorten link name for display
    const linkShort = (v.link || '').replace('/dev/', '').replace('udpin:0.0.0.0:', 'UDP:');

    // Type abbreviation
    const typeLookup = {
      FIXED_WING: 'Plane', QUADROTOR: 'Quad', HEXAROTOR: 'Hexa',
      OCTOROTOR: 'Octo', HELICOPTER: 'Heli', GROUND_ROVER: 'Rover',
      SUBMARINE: 'Sub', AIRSHIP: 'Airship',
    };
    const typeShort = typeLookup[v.type] || v.type || '?';

    const row = document.createElement('div');
    row.className = 'fleet-row' + (isAct ? ' active' : '');
    row.dataset.sysid = sid;
    row.title = `Click to select UAV-${sid}`;
    row.innerHTML =
      `<span class="fleet-dot" style="background:${color}"></span>` +
      `<span class="fleet-sysid">UAV&#8209;${sid}</span>` +
      `<span class="fleet-type">${escapeHtml(typeShort)}</span>` +
      `<span class="fleet-mode">${escapeHtml(v.mode || '\u2014')}</span>` +
      `<span class="fleet-badges">` +
        `<span class="fleet-badge ${v.armed ? 'armed' : 'disarmed'}">${v.armed ? 'ARM' : 'SAFE'}</span>` +
      `</span>` +
      `<span class="fleet-gps-dot" title="GPS fix: ${gps_fix_name(fix)}" style="background:${gpsColor}"></span>` +
      `<span class="fleet-stat" style="color:${battColor}">${battTxt}</span>` +
      `<span class="fleet-link" title="${escapeHtml(v.link || '')}">${escapeHtml(linkShort)}</span>`;

    row.addEventListener('click', () => {
      if (+sid === store.selectedVehicle) {
        store.selectVehicle(null);
      } else {
        store.selectVehicle(+sid);
        const v = store.vehicles[sid] || store.vehicles[String(sid)];
        if (v && v.lat != null) zoomToVehicle(v.lat, v.lon, v.alt);
      }
    });
    list.appendChild(row);
  });
}

function gps_fix_name(fix) {
  return ['No GPS', 'No Fix', '2D Fix', '3D Fix', 'DGPS', 'RTK Float', 'RTK Fixed'][fix] || 'Unknown';
}