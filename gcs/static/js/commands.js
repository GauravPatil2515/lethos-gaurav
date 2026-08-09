/* ══════════════════════════════════════════════════════════════════════
   Command Handlers — wire control buttons to backend REST endpoints
   ═════════════════════════════════════════════════════════════════════ */

import { API_BASE } from './config.js';
import { sendCommand, RELAY_MODE } from './websocket.js';
import { getToken } from './auth.js';

const $ = id => document.getElementById(id);

/* --- Generic command sender ------------------------------------------- */
async function sendCmd(path, body = null) {
  const status = $('cmd-status');
  try {
    const json = await sendCommand(API_BASE + path, body);
    if (status) {
      if (json?.result === 'ok') {
        status.textContent = `OK: ${json.command ?? ''}`;
        status.style.color = 'var(--green)';
      } else if (json?.detail) {
        status.textContent = `ERR: ${json.detail}`;
        status.style.color = 'var(--red)';
      } else {
        status.textContent = `ERR: ${json.error ?? JSON.stringify(json)}`;
        status.style.color = 'var(--red)';
      }
    }
    return json;
  } catch (e) {
    if (status) { status.textContent = 'Network error'; status.style.color = 'var(--red)'; }
    return { result: 'error', error: String(e) };
  }
}

/* --- Connection panel ------------------------------------------------- */
export async function initConnect() {
  const scanStatusEl = document.getElementById('conn-scan-status');
  const connDot      = document.getElementById('conn-panel-dot');
  const activeRow    = document.getElementById('conn-active-row');
  const modeBadge    = document.getElementById('conn-mode-badge');
  const connInput    = document.getElementById('conn-string');
  const baudSel      = document.getElementById('conn-baud');
  const btnRescan    = document.getElementById('btn-rescan');
  const btnConnect   = document.getElementById('btn-connect');
  const btnAuto      = document.getElementById('btn-connect-auto');

  // In relay mode the local backend is not accessible — show relay status
  // and hide the manual connection controls (they don’t apply).
  if (RELAY_MODE) {
    if (modeBadge) {
      modeBadge.textContent    = 'RELAY';
      modeBadge.style.background = 'var(--purple, #8b5cf6)';
    }
    if (scanStatusEl) {
      scanStatusEl.textContent = 'Connected via relay…';
      scanStatusEl.style.color = 'var(--cyan)';
    }
    // Hide controls that are only relevant to a local backend
    for (const el of [connInput, baudSel, btnRescan, btnConnect, btnAuto]) {
      if (el) el.style.display = 'none';
    }
    // Active row will be updated from telemetry just like local mode
    window._gcsUpdateConnDot = (linked, scanStatus, vehicles, activeSysid, autoMode) => {
      _applyStatus(linked, scanStatus, vehicles, activeSysid, false /* relay */);
      if (modeBadge) {
        modeBadge.textContent    = 'RELAY';
        modeBadge.style.background = 'var(--purple, #8b5cf6)';
      }
    };
    return;
  }

  /* Fetch current health to prefill the manual input */
  try {
    const h = await fetch(API_BASE + '/health').then(r => r.json());
    // health returns: { status, clients, auto_mode, vehicles (count),
    //                  links (count), active_sysid, scan_status }
    const linked = (h.links > 0) && (h.vehicles > 0);
    _applyStatus(linked, h.scan_status, null, h.active_sysid, h.auto_mode);
  } catch (_) {}

  /* Rescan button — trigger immediate re-scan in auto mode */
  btnRescan?.addEventListener('click', async () => {
    btnRescan.disabled = true;
    try {
      await fetch(API_BASE + '/connect', {
        method: 'POST', headers: {'Content-Type': 'application/json'},
        body: JSON.stringify({ connection: 'auto', baud: 57600 }),
      });
      if (scanStatusEl) scanStatusEl.textContent = 'Scanning…';
    } finally {
      setTimeout(() => { btnRescan.disabled = false; }, 3000);
    }
  });

  /* Manual connect */
  btnConnect?.addEventListener('click', async () => {
    const connection = connInput?.value?.trim();
    if (!connection) return;
    const baud = parseInt(baudSel?.value || '57600', 10);
    btnConnect.disabled = true;
    if (scanStatusEl) scanStatusEl.textContent = 'Connecting…';
    try {
      await fetch(API_BASE + '/connect', {
        method: 'POST', headers: {'Content-Type': 'application/json'},
        body: JSON.stringify({ connection, baud }),
      });
    } finally { btnConnect.disabled = false; }
  });

  /* Switch back to auto */
  btnAuto?.addEventListener('click', async () => {
    await fetch(API_BASE + '/connect', {
      method: 'POST', headers: {'Content-Type': 'application/json'},
      body: JSON.stringify({ connection: 'auto', baud: 57600 }),
    });
    if (scanStatusEl) scanStatusEl.textContent = 'Scanning…';
  });

  /* Public hook — called from app.js on every WS ping */
  window._gcsUpdateConnDot = (linked, scanStatus, vehicles, activeSysid, autoMode) => {
    _applyStatus(linked, scanStatus, vehicles, activeSysid, autoMode);
  };

  function _applyStatus(linked, scanStatus, vehicles, activeSysid, autoMode) {
    if (connDot) {
      connDot.style.background = linked ? 'var(--green)' : 'var(--red)';
    }
    if (modeBadge) {
      modeBadge.textContent = autoMode ? 'AUTO' : 'MANUAL';
      modeBadge.style.background = autoMode ? 'var(--cyan)' : 'var(--amber)';
    }
    if (scanStatusEl) {
      scanStatusEl.textContent = scanStatus ?? (linked ? 'Linked' : 'Scanning…');
      scanStatusEl.style.color = linked ? 'var(--green)' : 'var(--t-lo)';
    }
    if (activeRow) {
      const activeV = vehicles?.[String(activeSysid)];
      if (linked && activeV?.link) {
        activeRow.style.display = 'block';
        activeRow.textContent   = `sysid=${activeSysid} on ${activeV.link}`;
      } else {
        activeRow.style.display = 'none';
      }
    }
  }
}

/* --- Wire up buttons -------------------------------------------------- */
export function initCommands() {
  $('btn-arm')?.addEventListener('click',     () => sendCmd('/cmd/arm'));
  $('btn-disarm')?.addEventListener('click',  () => sendCmd('/cmd/disarm'));
  $('btn-rtl')?.addEventListener('click',     () => sendCmd('/cmd/rtl'));

  $('btn-takeoff')?.addEventListener('click', () => {
    const alt = parseFloat($('takeoff-alt')?.value || '10');
    sendCmd('/cmd/takeoff', { alt });
  });

  $('btn-land')?.addEventListener('click', () => {
    const alt = parseFloat($('takeoff-alt')?.value || '0');
    sendCmd('/cmd/land', { alt });
  });

  $('btn-loiter')?.addEventListener('click', () => {
    const time = parseFloat($('loiter-time')?.value || '10');
    const alt  = parseFloat($('loiter-alt')?.value  || '0');
    sendCmd('/cmd/loiter', { time, alt });
  });

  $('btn-mission')?.addEventListener('click', () => {
    const txt = $('mission-txt')?.value;
    const status = $('cmd-status');
    try {
      const obj  = JSON.parse(txt);
      const body = Array.isArray(obj) ? { waypoints: obj } : obj;
      sendCmd('/cmd/mission', body);
    } catch (e) {
      if (status) { status.textContent = 'Invalid JSON'; status.style.color = 'var(--red)'; }
    }
  });
}
