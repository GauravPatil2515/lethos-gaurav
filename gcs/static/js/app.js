/* ═══════════════════════════════════════════════════════════════════════
   GCS App — main entry point
   Wires together: websocket, store, map, panels, commands, horizon
   ═══════════════════════════════════════════════════════════════════════ */

import { store }              from './store.js';
import { connect, onConnectionStatus, RELAY_MODE, onBridgeList, setTargetBridge } from './websocket.js';
import {
  initMap, updateUAV, updateVPS, updateHome, updateAllVehicles,
  toggleFollowing, setFollowing, clearTrail, toggleMapStyle,
  zoomIn, zoomOut, resetCameraHome, zoomToVehicle,
  setNavMode, getNavMode, registerMapContextCallbacks,
} from './map.js';
import { initHorizon, draw as drawHorizon }
                              from './horizon.js';
import { initCommands, initConnect } from './commands.js';
// responsive.js is now a thin stub — ui.js handles all overlay logic
import {
  renderHeartbeat, renderGPS, renderBatteryPill, renderConnectionStatus,
  renderLinkStatus, renderVehicleChips, renderVehicleList,
  renderPosition, renderVelocity, renderBattery, renderNavigation,
  renderEkf, renderGPSDetail, renderExtras, renderMapInfo,
  renderStatusLog, renderRcChannels, renderServos, renderVibration,
  renderNoVehicle, renderSelectedVehicleHeader,
  initTabs,
} from './panels.js';
import {
  initMissionPlanner, setMissionEditMode,
  getMissionPanelHTML, initMissionPanel,
  addWaypoint as mpAddWaypoint,
} from './mission_planner.js';
import {
  initFencePlanner,
  getFencePanelHTML, initFencePanel,
  setFenceEditMode, setRallyEditMode,
} from './fence_planner.js';
import {
  initFlightMode, getFlightModePanelHTML,
  updateFlightModeDisplay, sendGuidedGoto, updateFlightStats,
} from './flightmode.js';
import { API_BASE } from './config.js';
import {
  getParamPanelHTML, initParamManager,
} from './param_manager.js';
import {
  getPreflightHTML, initPreflight,
} from './preflight.js';
import { initAlerts } from './alerts.js';
import {
  getCalibrationHTML, initCalibration, onCalibrationStatusText,
} from './calibration.js';
import { initUI, openDrawer, switchDrawerTab, toggleLog, toggleDrawer } from './ui.js';
import { initLayout, openPanel, activateModule, resetLayout, floatModule, openModuleSmart } from './layout.js';
import { initSearch, registerSearchItems } from './search.js';
// ── Phase 3: Telemetry & Logging ──
import {
  getChartsHTML, initCharts, onTelemetryCharts,
} from './charts.js';
import { getLogPanelHTML, initLogManager } from './log_manager.js';
import { getVideoHTML, initVideo } from './video.js';
import { getJoystickHTML, initJoystick } from './joystick.js';
// ── Phase 4: Multi-vehicle & Swarm ──
import { getVehicleListHTML, initVehicleList } from './vehicle_list.js';
import { getSwarmHTML, initSwarm } from './swarm.js';
import { getFormationHTML, initFormation } from './formation.js';
import { getAdsbHTML, initAdsb } from './adsb.js';

/* ═══════ BOOT ═══════════════════════════════════════════════════════ */

async function boot() {
  // Initialise the 3D map — capture viewer for Phase 1 modules
  const viewer = await initMap('cesiumContainer');

  // Initialise the attitude indicator
  initHorizon('horizon');

  // Wire up log-panel tabs
  initTabs();

  // Wire up command buttons
  initCommands();
  initConnect();

  /* ── Phase 1: inject flight mode panel into CTRL tab ─────────────── */
  const ctrlTab = document.getElementById('dtab-controls');
  if (ctrlTab) {
    const fmDiv = document.createElement('div');
    fmDiv.innerHTML = getFlightModePanelHTML();
    ctrlTab.insertBefore(fmDiv, ctrlTab.firstChild);
  }

  /* ── Phase 1: inject mission + fence panels into PLAN tab ────────── */
  const missionTab = document.getElementById('dtab-mission');
  if (missionTab) {
    const p1Container = document.createElement('div');
    p1Container.id = 'phase1-panels';
    p1Container.innerHTML = getMissionPanelHTML() + getFencePanelHTML();
    missionTab.appendChild(p1Container);
  }

  /* ── Phase 2: inject preflight + calibration into PREFLT tab ────── */
  const preflightTab = document.getElementById('dtab-preflight');
  if (preflightTab) {
    const p2Pf = document.createElement('div');
    p2Pf.id = 'phase2-preflight';
    p2Pf.innerHTML = getPreflightHTML() + getCalibrationHTML();
    preflightTab.appendChild(p2Pf);
  }

  /* ── Phase 2: inject param manager into LINK tab ────────────────── */
  const linkTab = document.getElementById('dtab-link');
  if (linkTab) {
    const p2Pm = document.createElement('div');
    p2Pm.id = 'phase2-link';
    p2Pm.innerHTML = getParamPanelHTML();
    linkTab.appendChild(p2Pm);
  }

  /* ── Phase 1: initialise map-aware modules ────────────────────────── */
  initMissionPlanner(viewer);
  initFencePlanner(viewer);
  initFlightMode(API_BASE);

  /* ── Phase 1: wire panel UI ───────────────────────────────────────── */
  const p1El = document.getElementById('phase1-panels');
  if (p1El) {
    initMissionPanel(p1El);
    initFencePanel(p1El);
  }

  /* ── Phase 2: initialise new modules ─────────────────────────────── */
  initAlerts(store);
  initPreflight(store);
  initParamManager(API_BASE);
  initCalibration(API_BASE);

  /* ── Phase 3: inject Telemetry & Logging panels ───────────────────── */
  const chartsTab = document.getElementById('dtab-charts');
  if (chartsTab) {
    chartsTab.innerHTML = getChartsHTML();
    initCharts();
  }

  const logsTab = document.getElementById('dtab-logs');
  if (logsTab) {
    logsTab.innerHTML = getLogPanelHTML();
    initLogManager(API_BASE);
  }

  const videoTab = document.getElementById('dtab-video');
  if (videoTab) {
    videoTab.innerHTML = getVideoHTML();
    initVideo(API_BASE);
  }

  const gamepadTab = document.getElementById('dtab-gamepad');
  if (gamepadTab) {
    gamepadTab.innerHTML = getJoystickHTML();
    initJoystick(API_BASE);
  }

  /* ── Phase 4: inject Multi-vehicle & Swarm panels ────────────────── */
  const vehiclesTab = document.getElementById('dtab-vehicles');
  if (vehiclesTab) {
    vehiclesTab.innerHTML = getVehicleListHTML();
    initVehicleList(store, API_BASE);
  }

  const swarmTab = document.getElementById('dtab-swarm');
  if (swarmTab) {
    swarmTab.innerHTML = getSwarmHTML();
    initSwarm(store, API_BASE);
  }

  const formationTab = document.getElementById('dtab-formation');
  if (formationTab) {
    formationTab.innerHTML = getFormationHTML();
    initFormation(store, API_BASE);
  }

  const adsbTab = document.getElementById('dtab-adsb');
  if (adsbTab) {
    adsbTab.innerHTML = getAdsbHTML();
    initAdsb(viewer, store);
  }

  /* ── Initialise UI overlay manager ───────────────────────────────── */
  initUI(store);

  /* ── Layout manager — dual panels, drag-to-arrange, smart populate ── */
  initLayout(store);

  /* ── Search palette (‘S’ key / Ctrl+K) ─────────────────────────────── */
  initSearch(store, { openPanel, activateModule, floatModule, openModuleSmart });
  registerSearchItems([{
    id:          'system-reset-layout',
    label:       'Reset Module Layout',
    description: 'Restore all panels to smart defaults and clear saved positions',
    category:    'SYSTEM',
    icon:        '<polyline points="1 4 1 10 7 10"/><path d="M3.51 15a9 9 0 1 0 .49-4"/>',
    keywords:    ['reset','layout','default','modules','panels','clear','restore'],
    action:      resetLayout,
  }]);

  /* ── Phase 1: register right-click context menu callbacks ─────────── */
  registerMapContextCallbacks({
    guidedGoto:  (lat, lon, alt) => sendGuidedGoto(lat, lon, alt),
    addWaypoint: (lat, lon, alt) => mpAddWaypoint(lat, lon, alt),
    setRally:    (lat, lon, alt) => {
      // Upload a single rally point via the fence planner
      import('./fence_planner.js').then(m => {
        m.clearRally && m.clearRally();
        fetch(API_BASE + '/rally/upload', {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ points: [{ lat, lon, alt }] }),
        })
          .then(r => r.json())
          .then(data => {
            if (data.result !== 'ok') console.warn('[setRally] upload error:', data.error);
            // Re-download to sync visual state with vehicle
            if (m.downloadRally) m.downloadRally();
          })
          .catch(err => console.error('[setRally] network error:', err));
      });
    },
  });

  /* ── Nav mode buttons (Free / Turntable / Heli) ─────────────────── */

  const _navBtns = document.querySelectorAll('[data-nav]');
  function _activateNavMode(mode) {
    setNavMode(mode);
    _navBtns.forEach(b => b.classList.toggle('active', b.dataset.nav === mode));
    // Update HUD label
    const hud = document.getElementById('nav-mode-hud');
    if (hud) {
      hud.textContent = { free: 'FREE', turntable: 'TABLE', heli: 'HELI FPV' }[mode] || mode.toUpperCase();
      hud.dataset.mode = mode;
    }
  }
  _navBtns.forEach(btn => {
    btn.addEventListener('click', () => _activateNavMode(btn.dataset.nav));
  });

  /* ── Map toolbar buttons ──────────────────────────────────────────── */

  // Follow / lock camera
  document.getElementById('btn-follow')?.addEventListener('click', () => {
    const following = toggleFollowing();
    const btn = document.getElementById('btn-follow');
    btn.classList.toggle('active', following);
  });

  // Home — fly to world overview
  document.getElementById('btn-home-cam')?.addEventListener('click', () => {
    resetCameraHome();
    const btn = document.getElementById('btn-follow');
    btn?.classList.remove('active');
  });

  // Go to selected vehicle
  document.getElementById('btn-goto-vehicle')?.addEventListener('click', () => {
    const summary = store.getSelectedSummary();
    if (summary?.lat != null) zoomToVehicle(summary.lat, summary.lon, summary.alt);
  });

  // Zoom in / out
  document.getElementById('btn-zoom-in')?.addEventListener('click', () => zoomIn());
  document.getElementById('btn-zoom-out')?.addEventListener('click', () => zoomOut());

  // Map style toggle — update label text
  document.getElementById('btn-map-style')?.addEventListener('click', () => {
    const style = toggleMapStyle();
    const lbl = document.querySelector('#btn-map-style span');
    if (lbl) lbl.textContent = style === 'satellite' ? 'SAT' : 'DRK';
  });

  // Clear trail
  document.getElementById('btn-clear-trail')?.addEventListener('click', clearTrail);

  /* ── Keyboard shortcuts ──────────────────────────────────────────── */
  document.addEventListener('keydown', (e) => {
    // Skip when focus is inside an input/textarea/select
    const tag = document.activeElement?.tagName;
    if (tag === 'INPUT' || tag === 'TEXTAREA' || tag === 'SELECT') return;

    switch (e.key.toLowerCase()) {
      case 'f': {                            // Follow / unlock camera
        const following = toggleFollowing();
        document.getElementById('btn-follow')?.classList.toggle('active', following);
        break;
      }
      case 'h':                              // Home camera
        resetCameraHome();
        document.getElementById('btn-follow')?.classList.remove('active');
        break;
      case 'g': {                            // Go to selected vehicle
        const summary = store.getSelectedSummary();
        if (summary?.lat != null) zoomToVehicle(summary.lat, summary.lon, summary.alt);
        break;
      }
      case 'm': {                            // Toggle map style
        const style = toggleMapStyle();
        const lbl = document.querySelector('#btn-map-style span');
        if (lbl) lbl.textContent = style === 'satellite' ? 'SAT' : 'DRK';
        break;
      }
      case 'c':                              // Clear trail
        clearTrail();
        break;
      case '+': case '=':                    // Zoom in
        zoomIn();
        break;
      case '-': case '_':                    // Zoom out
        zoomOut();
        break;
      case 'tab': {                           // Cycle nav mode: free → turntable → heli
        e.preventDefault();
        const modes = ['free', 'turntable', 'heli'];
        const next = modes[(modes.indexOf(getNavMode()) + 1) % modes.length];
        _activateNavMode(next);
        break;
      }
      case 'l':                              // Toggle log panel
        e.preventDefault();
        toggleLog();
        break;
      case 'p':                              // Toggle detail drawer
        e.preventDefault();
        toggleDrawer();
        break;
      case 'escape':                         // Deselect vehicle
        store.selectVehicle(null);
        break;
      default:
        // 1–9: select vehicle by index
        if (e.key >= '1' && e.key <= '9') {
          const sysids = Object.keys(store.vehicles).sort((a,b) => +a - +b);
          const idx = parseInt(e.key, 10) - 1;
          if (idx < sysids.length) store.selectVehicle(+sysids[idx]);
        }
    }
  });

  /* ── Live UTC clock ──────────────────────────────────────────────── */
  function _updateClock() {
    const now = new Date();
    const h = String(now.getUTCHours()).padStart(2,'0');
    const m = String(now.getUTCMinutes()).padStart(2,'0');
    const s = String(now.getUTCSeconds()).padStart(2,'0');
    const clk = document.getElementById('topbar-clock');
    if (clk) clk.textContent = `${h}:${m}:${s}Z`;
  }
  _updateClock();
  setInterval(_updateClock, 1000);

  // WebSocket status → top bar indicator
  onConnectionStatus(renderConnectionStatus);

  // Bridge device selector (relay mode only)
  (function _initBridgeSelector() {
    const wrap   = document.getElementById('bridge-selector-wrap');
    const select = document.getElementById('bridge-select');
    if (!wrap || !select) return;
    if (!RELAY_MODE) return;  // hide entirely in local mode
    wrap.style.display = '';
    select.addEventListener('change', () => {
      setTargetBridge(select.value || null);
    });
    onBridgeList(bridges => {
      // Preserve current selection if the bridge is still present
      const cur = select.value;
      select.innerHTML = '<option value="">All bridges</option>';
      bridges.forEach(b => {
        const opt = document.createElement('option');
        opt.value       = b.bridge_id;
        opt.textContent = b.device_name || b.bridge_id.slice(0, 8);
        if (b.bridge_id === cur) opt.selected = true;
        select.appendChild(opt);
      });
      // If only one bridge, auto-select it
      if (bridges.length === 1 && !cur) {
        select.value = bridges[0].bridge_id;
        setTargetBridge(bridges[0].bridge_id);
      }
    });
  })();

  // Subscribe to telemetry state changes
  store.subscribe(onTelemetry);

  // Connect WebSocket
  connect();
}

/* ═══════ TELEMETRY HANDLER ══════════════════════════════════════════ */

function onTelemetry(s) {
  /* MAVLink link health */
  if (s._link !== undefined) {
    renderLinkStatus(s._link);
    window._gcsUpdateConnDot?.(s._link, s._scan, s._vehicles, s._active, s._auto);
  }

  /* Vehicle selector chips + fleet panel (always render — shows all vehicles) */
  if (s._vehicles) {
    renderVehicleChips(s._vehicles, store.selectedVehicle);
    renderVehicleList(s._vehicles, store.selectedVehicle);
    updateAllVehicles(s._vehicles, store.selectedVehicle);
  }

  /* Get the selected vehicle's full telemetry state */
  const vs = store.getSelectedState();

  /* No vehicle selected — show placeholder, map stays free, no panel data */
  if (!vs) {
    renderNoVehicle(true);
    renderSelectedVehicleHeader(null);
    renderMapInfo(null);
    drawHorizon(0, 0, 0);
    return;
  }

  /* A vehicle IS selected — populate all panels with its data */
  renderNoVehicle(false);
  renderSelectedVehicleHeader(store.selectedVehicle, store.getSelectedSummary());

  /* Top bar — from selected vehicle */
  renderHeartbeat(vs.heartbeat || {});
  renderGPS(vs.gps || {});
  renderBatteryPill(vs.battery || {});

  /* Left panels */
  renderPosition(vs.position || {});
  renderVelocity(vs.vfr_hud || {}, vs.position || {});
  renderBattery(vs.battery || {});

  /* Attitude indicator */
  const att = vs.attitude || {};
  drawHorizon(att.roll_deg || 0, att.pitch_deg || 0, att.yaw_deg || 0);

  /* Right panels */
  renderNavigation(vs.navigation || {}, vs.mission || {});
  renderEkf(vs.ekf || {});
  renderGPSDetail(vs.gps || {});
  renderExtras(vs);

  /* Map overlay */
  renderMapInfo(vs);

  /* Map entity update — only for the selected vehicle */
  const pos = vs.position || {};
  const hud = vs.vfr_hud || {};
  updateUAV(pos.lat_deg, pos.lon_deg, pos.alt_rel_m || pos.alt_msl_m || 0, hud.heading_deg || pos.heading_deg || 0);

  const home = vs.home || {};
  if (home.lat_deg != null) updateHome(home.lat_deg, home.lon_deg, home.alt_m || 0);

  const vps = vs.vps || {};
  if (vps.lat_deg != null) {
      updateVPS(vps.lat_deg, vps.lon_deg, vps.alt_m || 0, (vps.yaw_rad != null ? (vps.yaw_rad * 180 / Math.PI) : 0));
  }

  /* Bottom bar */
  renderStatusLog(vs.statustext || {});
  renderRcChannels(vs.rc_channels || {});
  renderServos(vs.servo_outputs || {});
  renderVibration(vs.vibration || {});

  /* Phase 1 — flight mode display + stats */
  updateFlightModeDisplay(vs.heartbeat || {});
  updateFlightStats(vs.position || {}, vs.vfr_hud || {});

  /* Phase 2 — forward latest STATUSTEXT to calibration log */
  const stLog = (vs.statustext || {}).log || [];
  if (stLog.length > 0) {
    const latest = stLog[stLog.length - 1];
    if (latest?.text) onCalibrationStatusText(latest.text);
  }

  /* Phase 3 — push telemetry tick to rolling charts */
  onTelemetryCharts(vs);
}

/* ═══════ START ══════════════════════════════════════════════════════ */

boot().catch(err => console.error('[GCS] boot failed:', err));
