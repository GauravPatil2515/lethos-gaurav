/* vehicle_list.js — Phase 4, Vehicle Manager UI */

export function getVehicleListHTML() {
  return `
<style>
  .vl-panel {
    display: flex;
    flex-direction: column;
    height: 100%;
    font-family: 'JetBrains Mono', monospace;
    background: #0b0d11;
    color: #e2e8f0;
  }

  .vl-header {
    display: flex;
    align-items: center;
    justify-content: space-between;
    padding: 10px 14px;
    border-bottom: 1px solid #1e2230;
    background: #131620;
    flex-shrink: 0;
  }

  .vl-header-title {
    font-size: 11px;
    font-weight: 700;
    letter-spacing: 0.08em;
    text-transform: uppercase;
    color: #4a5568;
  }

  .vl-count-badge {
    font-size: 11px;
    font-weight: 700;
    color: #67e8f9;
    background: rgba(103, 232, 249, 0.08);
    border: 1px solid rgba(103, 232, 249, 0.2);
    border-radius: 10px;
    padding: 1px 8px;
    min-width: 20px;
    text-align: center;
  }

  .vl-list {
    flex: 1;
    overflow-y: auto;
    padding: 8px;
    display: flex;
    flex-direction: column;
    gap: 6px;
  }

  .vl-list::-webkit-scrollbar {
    width: 4px;
  }
  .vl-list::-webkit-scrollbar-track {
    background: transparent;
  }
  .vl-list::-webkit-scrollbar-thumb {
    background: #1e2230;
    border-radius: 2px;
  }

  .vl-empty {
    flex: 1;
    display: flex;
    align-items: center;
    justify-content: center;
    flex-direction: column;
    gap: 8px;
    color: #4a5568;
    font-size: 12px;
    padding: 32px 16px;
    text-align: center;
  }

  .vl-empty-icon {
    font-size: 28px;
    opacity: 0.3;
  }

  .vl-card {
    background: #131620;
    border: 1px solid #1e2230;
    border-left: 3px solid transparent;
    border-radius: 6px;
    padding: 10px 12px;
    cursor: pointer;
    transition: border-color 0.15s, background 0.15s;
    user-select: none;
    position: relative;
  }

  .vl-card:hover {
    background: #161b26;
    border-color: #2a3045;
    border-left-color: rgba(103, 232, 249, 0.4);
  }

  .vl-card.selected {
    border-left-color: #67e8f9;
    background: rgba(103, 232, 249, 0.04);
  }

  .vl-card-row1 {
    display: flex;
    align-items: center;
    gap: 8px;
    margin-bottom: 7px;
  }

  .vl-sysid-badge {
    font-size: 10px;
    font-weight: 700;
    color: #67e8f9;
    background: rgba(103, 232, 249, 0.1);
    border: 1px solid rgba(103, 232, 249, 0.25);
    border-radius: 4px;
    padding: 2px 6px;
    flex-shrink: 0;
    letter-spacing: 0.05em;
  }

  .vl-type-label {
    font-size: 11px;
    color: #4a5568;
    flex: 1;
    white-space: nowrap;
    overflow: hidden;
    text-overflow: ellipsis;
    text-transform: uppercase;
    letter-spacing: 0.04em;
  }

  .vl-armed-badge {
    font-size: 10px;
    font-weight: 700;
    border-radius: 4px;
    padding: 2px 6px;
    letter-spacing: 0.06em;
    flex-shrink: 0;
  }

  .vl-armed-badge.armed {
    color: #f87171;
    background: rgba(248, 113, 113, 0.1);
    border: 1px solid rgba(248, 113, 113, 0.3);
  }

  .vl-armed-badge.safe {
    color: #4ade80;
    background: rgba(74, 222, 128, 0.1);
    border: 1px solid rgba(74, 222, 128, 0.25);
  }

  .vl-card-row2 {
    display: flex;
    align-items: center;
    gap: 10px;
    flex-wrap: wrap;
  }

  .vl-mode-label {
    font-size: 11px;
    font-weight: 600;
    padding: 1px 0;
    letter-spacing: 0.03em;
  }

  .vl-mode-label.armed {
    color: #f87171;
  }

  .vl-mode-label.safe {
    color: #4ade80;
  }

  .vl-sep {
    width: 1px;
    height: 10px;
    background: #1e2230;
    flex-shrink: 0;
  }

  .vl-batt {
    display: flex;
    align-items: center;
    gap: 4px;
    font-size: 11px;
  }

  .vl-batt-icon {
    font-size: 12px;
  }

  .vl-batt-pct {
    font-weight: 600;
  }

  .vl-batt-pct.crit  { color: #f87171; }
  .vl-batt-pct.warn  { color: #f59e0b; }
  .vl-batt-pct.ok    { color: #4ade80; }
  .vl-batt-pct.none  { color: #4a5568; }

  .vl-batt-v {
    color: #4a5568;
    font-size: 10px;
  }

  .vl-gps {
    display: flex;
    align-items: center;
    gap: 3px;
    font-size: 11px;
  }

  .vl-gps-icon {
    font-size: 12px;
  }

  .vl-gps-icon.fix   { color: #4ade80; }
  .vl-gps-icon.nofix { color: #f87171; }
  .vl-gps-icon.none  { color: #4a5568; }

  .vl-gps-sats {
    font-size: 10px;
    color: #4a5568;
  }

  .vl-age {
    margin-left: auto;
    font-size: 10px;
    letter-spacing: 0.02em;
  }

  .vl-age.fresh { color: #4a5568; }
  .vl-age.stale { color: #f59e0b; }
  .vl-age.dead  { color: #f87171; }
</style>

<div class="vl-panel" id="vl-panel">
  <div class="vl-header">
    <span class="vl-header-title">Vehicles</span>
    <span class="vl-count-badge" id="vl-count">0</span>
  </div>
  <div class="vl-list" id="vl-list">
    <div class="vl-empty">
      <span class="vl-empty-icon">📡</span>
      <span>No vehicles connected</span>
    </div>
  </div>
</div>
`;
}

export function initVehicleList(store, apiBase) {
  // ── helpers ──────────────────────────────────────────────────────────────

  const VEHICLE_TYPES = {
    0:  'Generic',
    1:  'Fixed-Wing',
    2:  'Quadrotor',
    3:  'Coaxial',
    4:  'Helicopter',
    5:  'Antenna Tracker',
    6:  'GCS',
    7:  'Airship',
    8:  'Free Balloon',
    9:  'Rocket',
    10: 'Ground Rover',
    11: 'Surface Boat',
    12: 'Submarine',
    13: 'Hexarotor',
    14: 'Octorotor',
    15: 'Tricopter',
    16: 'Flapping Wing',
    17: 'Kite',
    18: 'Onboard Controller',
    19: 'VTOL Duo Tailsitter',
    20: 'VTOL Quad Tailsitter',
    21: 'VTOL Tiltrotor',
    22: 'VTOL Reserved',
    23: 'VTOL Reserved',
    24: 'VTOL Reserved',
    25: 'VTOL Reserved',
    26: 'Gimbal',
    27: 'ADSB',
    28: 'Parafoil',
    29: 'Dodecarotor',
  };

  function _vehicleTypeName(type) {
    if (type == null) return 'Unknown';
    return VEHICLE_TYPES[type] || `Type ${type}`;
  }

  function _battClass(pct) {
    if (pct == null) return 'none';
    if (pct <= 15) return 'crit';
    if (pct <= 30) return 'warn';
    return 'ok';
  }

  function _battIcon(pct) {
    if (pct == null) return '🔋';
    if (pct <= 15) return '🪫';
    if (pct <= 50) return '🔋';
    return '🔋';
  }

  function _gpsClass(fix) {
    if (fix == null) return 'none';
    return fix >= 3 ? 'fix' : 'nofix';
  }

  function _ageInfo(age) {
    // age is in seconds (float) or null
    if (age == null) return { text: '—', cls: 'fresh' };
    const s = Math.round(age);
    if (s > 10) return { text: `${s}s`, cls: 'dead' };
    if (s > 5)  return { text: `${s}s`, cls: 'stale' };
    return { text: `${s}s`, cls: 'fresh' };
  }

  function _cardHTML(v, isSelected) {
    const armed     = !!v.armed;
    const typeName  = _vehicleTypeName(v.type);
    const modeText  = v.mode || '—';
    const modeClass = armed ? 'armed' : 'safe';

    // Battery
    const battPct   = v.batt_pct != null ? Math.round(v.batt_pct) : null;
    const battV     = v.batt_v   != null ? v.batt_v.toFixed(1)    : null;
    const battCls   = _battClass(battPct);
    const battIcon  = _battIcon(battPct);
    const battPctStr = battPct != null ? `${battPct}%` : '—';
    const battVStr   = battV   != null ? `${battV}V`  : '';

    // GPS
    const gpsFix  = v.gps_fix;
    const gpsSats = v.gps_sats;
    const gpsCls  = _gpsClass(gpsFix);
    const gpsIcon = gpsCls === 'fix' ? '📡' : (gpsCls === 'nofix' ? '❌' : '❔');
    const gpsSatsStr = gpsSats != null ? `${gpsSats} sat` : '';

    // Link age
    const { text: ageText, cls: ageCls } = _ageInfo(v.age);

    return `
<div class="vl-card${isSelected ? ' selected' : ''}"
     data-sysid="${v.sysid}"
     role="button"
     tabindex="0"
     aria-label="Vehicle ${v.sysid}">
  <div class="vl-card-row1">
    <span class="vl-sysid-badge">SYS ${v.sysid}</span>
    <span class="vl-type-label">${typeName}</span>
    <span class="vl-armed-badge ${armed ? 'armed' : 'safe'}">${armed ? 'ARMED' : 'SAFE'}</span>
  </div>
  <div class="vl-card-row2">
    <span class="vl-mode-label ${modeClass}">${modeText}</span>
    <span class="vl-sep"></span>
    <span class="vl-batt">
      <span class="vl-batt-icon">${battIcon}</span>
      <span class="vl-batt-pct ${battCls}">${battPctStr}</span>
      ${battVStr ? `<span class="vl-batt-v">${battVStr}</span>` : ''}
    </span>
    <span class="vl-sep"></span>
    <span class="vl-gps">
      <span class="vl-gps-icon ${gpsCls}">${gpsIcon}</span>
      ${gpsSatsStr ? `<span class="vl-gps-sats">${gpsSatsStr}</span>` : ''}
    </span>
    <span class="vl-age ${ageCls}">${ageText}</span>
  </div>
</div>
`;
  }

  // ── render ────────────────────────────────────────────────────────────────

  function _render() {
    const listEl  = document.getElementById('vl-list');
    const countEl = document.getElementById('vl-count');
    if (!listEl || !countEl) return;

    const vehicles = store.vehicles || {};
    const sysids   = Object.keys(vehicles).map(Number).sort((a, b) => a - b);
    const selected = store.selectedVehicle;

    countEl.textContent = sysids.length;

    if (sysids.length === 0) {
      listEl.innerHTML = `
<div class="vl-empty">
  <span class="vl-empty-icon">📡</span>
  <span>No vehicles connected</span>
</div>`;
      return;
    }

    listEl.innerHTML = sysids
      .map(sid => _cardHTML(vehicles[sid], sid === selected))
      .join('');

    // Attach click handlers
    listEl.querySelectorAll('.vl-card').forEach(card => {
      const sysid = Number(card.dataset.sysid);

      const activate = () => {
        // Update store selection immediately for snappy UI
        if (typeof store.selectVehicle === 'function') {
          store.selectVehicle(sysid);
        }
        // Notify backend
        fetch(`${apiBase}/vehicles/${sysid}/select`, { method: 'POST' })
          .catch(err => console.warn('[vehicle_list] select POST failed:', err));
      };

      card.addEventListener('click', activate);
      card.addEventListener('keydown', e => {
        if (e.key === 'Enter' || e.key === ' ') {
          e.preventDefault();
          activate();
        }
      });
    });
  }

  // ── subscription ──────────────────────────────────────────────────────────

  // Initial render
  _render();

  // Subscribe to store changes if the store supports it
  if (typeof store.subscribe === 'function') {
    store.subscribe(_render);
  } else {
    // Fallback: poll every 500 ms
    setInterval(_render, 500);
  }
}
