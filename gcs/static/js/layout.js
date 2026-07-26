/**
 * layout.js — Dual-panel smart layout manager
 *
 * Architecture:
 *   · Two sliding panels  — LEFT (#left-panel) and RIGHT (#right-panel)
 *   · Floating windows    — any module can be popped out into a draggable overlay
 *   · Module tray         — modules not in any panel; accessible via the "+" picker
 *   · Smart populate      — on first vehicle select, auto-opens both panels with
 *                           the most relevant modules in the correct positions
 *   · Persistence         — layout saved to localStorage (key: gcs_layout_v3) on
 *                           every change and restored on every page load
 *
 * Public API:
 *   initLayout(store)            — wire everything up after DOM is ready
 *   openPanel(side, moduleId?)   — open 'left' or 'right' panel, optionally to a module
 *   closePanel(side)             — close a panel
 *   activateModule(side, modId)  — switch active tab inside a panel
 */

// ─── Module registry ──────────────────────────────────────────────────────────
// Each entry maps a logical module ID to its existing DOM pane element.
// Icons are inline SVG paths (24×24 viewBox).

const MODULES = [
  {
    id: 'data', label: 'DATA', paneId: 'dtab-data',
    icon: '<polyline points="22,12 18,12 15,21 9,3 6,12 2,12"/>',
    desc: 'Live telemetry — position, velocity, battery',
  },
  {
    id: 'ctrl', label: 'CTRL', paneId: 'dtab-controls',
    icon: '<circle cx="12" cy="12" r="3"/><path d="M19.07 4.93a10 10 0 010 14.14M4.93 4.93a10 10 0 000 14.14"/>',
    desc: 'Flight mode · guided goto · arm/disarm',
  },
  {
    id: 'plan', label: 'PLAN', paneId: 'dtab-mission',
    icon: '<polygon points="3,11 22,2 13,21 11,13 3,11"/>',
    desc: 'Mission waypoints · geofence · rally points',
  },
  {
    id: 'preflight', label: 'PREFLT', paneId: 'dtab-preflight',
    icon: '<polyline points="9,11 12,14 22,4"/><path d="M21 12v7a2 2 0 01-2 2H5a2 2 0 01-2-2V5a2 2 0 012-2h11"/>',
    desc: 'Pre-flight checklist · calibration wizard',
  },
  {
    id: 'sensors', label: 'SENSORS', paneId: 'dtab-sensors',
    icon: '<circle cx="12" cy="12" r="10"/><line x1="14.31" y1="8" x2="20.05" y2="17.94"/><line x1="9.69" y1="8" x2="21.17" y2="8"/><line x1="7.38" y1="12" x2="13.12" y2="2.06"/>',
    desc: 'EKF · GPS detail · RC · servo health',
  },
  {
    id: 'link', label: 'LINK', paneId: 'dtab-link',
    icon: '<path d="M10 13a5 5 0 007.54.54l3-3a5 5 0 00-7.07-7.07l-1.72 1.71"/><path d="M14 11a5 5 0 00-7.54-.54l-3 3a5 5 0 007.07 7.07l1.71-1.71"/>',
    desc: 'MAVLink connection · parameter manager',
  },
  {
    id: 'charts', label: 'CHARTS', paneId: 'dtab-charts',
    icon: '<rect x="18" y="3" width="4" height="18"/><rect x="10" y="8" width="4" height="13"/><rect x="2" y="13" width="4" height="8"/>',
    desc: 'Rolling 60-s charts — altitude, speed, battery',
  },
  {
    id: 'logs', label: 'LOGS', paneId: 'dtab-logs',
    icon: '<path d="M14 2H6a2 2 0 00-2 2v16a2 2 0 002 2h12a2 2 0 002-2V8z"/><polyline points="14,2 14,8 20,8"/>',
    desc: 'Flight log files — download · delete',
  },
  {
    id: 'video', label: 'VIDEO', paneId: 'dtab-video',
    icon: '<polygon points="23,7 16,12 23,17 23,7"/><rect x="1" y="5" width="15" height="14" rx="2" ry="2"/>',
    desc: 'MJPEG video stream with HUD crosshair',
  },
  {
    id: 'gamepad', label: 'GAMEPAD', paneId: 'dtab-gamepad',
    icon: '<rect x="2" y="6" width="20" height="12" rx="5" ry="5"/><path d="M6 12h4"/><line x1="8" y1="10" x2="8" y2="14"/><circle cx="16" cy="12" r="1" fill="currentColor"/>',
    desc: 'Gamepad RC override at 10 Hz',
  },
  // ── Phase 4: Multi-vehicle & Swarm ─────────────────────────────────────
  {
    id: 'vehicles', label: 'FLEET', paneId: 'dtab-vehicles',
    icon: '<rect x="1" y="3" width="15" height="13" rx="2"/><polygon points="16,8 20,8 23,11 23,16 16,16 16,8"/><circle cx="5.5" cy="18.5" r="2.5"/><circle cx="18.5" cy="18.5" r="2.5"/>',
    desc: 'Multi-vehicle fleet manager — select active vehicle',
  },
  {
    id: 'swarm', label: 'SWARM', paneId: 'dtab-swarm',
    icon: '<line x1="2" y1="2" x2="11" y2="11"/><polygon points="12,2 2,22 22,12 12,2"/><line x1="22" y1="22" x2="11" y2="11"/>',
    desc: 'Swarm mission — upload missions to multiple vehicles at once',
  },
  {
    id: 'formation', label: 'FORM', paneId: 'dtab-formation',
    icon: '<circle cx="12" cy="5" r="2"/><circle cx="5" cy="19" r="2"/><circle cx="19" cy="19" r="2"/><line x1="12" y1="7" x2="5" y2="17"/><line x1="12" y1="7" x2="19" y2="17"/>',
    desc: 'Formation planner — line, V, grid formations with auto offsets',
  },
  {
    id: 'adsb', label: 'ADS-B', paneId: 'dtab-adsb',
    icon: '<path d="M21 16V8a2 2 0 00-1-1.73l-7-4a2 2 0 00-2 0l-7 4A2 2 0 003 8v8a2 2 0 001 1.73l7 4a2 2 0 002 0l7-4A2 2 0 0021 16z"/><polyline points="3.27,6.96 12,12.01 20.73,6.96"/><line x1="12" y1="22.08" x2="12" y2="12"/>',
    desc: 'ADS-B traffic — nearby aircraft with collision warning',
  },
];

const MOD_BY_ID = Object.fromEntries(MODULES.map(m => [m.id, m]));

// ─── Smart defaults ────────────────────────────────────────────────────────────
// Applied when no saved layout exists.
// RIGHT panel = primary situational-awareness cluster (auto-opens on vehicle select)
// LEFT  panel = planning / monitoring cluster (auto-opens on vehicle select)
// TRAY        = less-used modules, accessible via "+" picker

const SMART_DEFAULTS = {
  right:       ['data', 'ctrl', 'sensors', 'adsb'],
  left:        ['charts', 'vehicles', 'plan', 'preflight', 'link'],
  tray:        ['logs', 'video', 'gamepad', 'swarm', 'formation'],
  floats:      [],
  rightActive: 'data',
  leftActive:  'charts',
  rightOpen:   false,
  leftOpen:    false,
  leftSlots:   [],
  rightSlots:  [],
};

const STORAGE_KEY = 'gcs_layout_v3';

// ─── Runtime state ─────────────────────────────────────────────────────────────
let _layout = null;          // hydrated from localStorage or SMART_DEFAULTS
let _floatWins = {};         // moduleId → { el, header, content }
let _dragSrc      = null;    // moduleId being dragged (set at dragstart)
let _dragSrcSide  = null;    // 'left' | 'right' | null — panel that owns the dragged tab
let _dropHandled  = false;   // true when a drop handler accepted the drag
let _trayOpen  = false;
let _leftOpen  = false;
let _rightOpen = false;
let _didAutoPopulate = false;

// ─── DOM refs ──────────────────────────────────────────────────────────────────
let _leftPanel, _leftTabBar, _leftContent, _leftToggle;
let _rightPanel, _rightTabBar, _rightContent, _rightToggle;
let _leftClose, _rightClose;
let _trayBtn, _trayMenu;
let _floatRoot;
let _pool;
let _leftSnapZone, _rightSnapZone;

// ─── Persistence ───────────────────────────────────────────────────────────────

function _loadLayout() {
  try {
    const raw = localStorage.getItem(STORAGE_KEY);
    if (raw) {
      const parsed = JSON.parse(raw);
      // Validate — make sure all IDs are known
      const known = new Set(MODULES.map(m => m.id));
      const clean = id => known.has(id);
      parsed.right   = (parsed.right   || []).filter(clean);
      parsed.left    = (parsed.left    || []).filter(clean);
      parsed.tray    = (parsed.tray    || []).filter(clean);
      parsed.floats  = (parsed.floats  || []).filter(clean);
      // Handle leftSlots / rightSlots
      parsed.leftSlots  = Array.isArray(parsed.leftSlots)  ? parsed.leftSlots  : [];
      parsed.rightSlots = Array.isArray(parsed.rightSlots) ? parsed.rightSlots : [];
      // Remove slot module IDs from tab bar lists to avoid duplicates
      const slotIds = new Set([...parsed.leftSlots.map(s => s.id), ...parsed.rightSlots.map(s => s.id)]);
      parsed.left  = parsed.left.filter(id => !slotIds.has(id));
      parsed.right = parsed.right.filter(id => !slotIds.has(id));
      // Ensure every module appears exactly once
      const allocated = new Set([...parsed.right, ...parsed.left, ...parsed.tray, ...parsed.floats, ...parsed.leftSlots.map(s => s.id), ...parsed.rightSlots.map(s => s.id)]);
      MODULES.forEach(m => { if (!allocated.has(m.id)) parsed.tray.push(m.id); });
      return parsed;
    }
  } catch (_) { /* ignore */ }
  return JSON.parse(JSON.stringify(SMART_DEFAULTS));
}

function _save() {
  try {
    localStorage.setItem(STORAGE_KEY, JSON.stringify({
      right:       _layout.right,
      left:        _layout.left,
      tray:        _layout.tray,
      floats:      _layout.floats,
      rightActive: _layout.rightActive,
      leftActive:  _layout.leftActive,
      rightOpen:   _rightOpen,
      leftOpen:    _leftOpen,
      leftSlots:   _layout.leftSlots  || [],
      rightSlots:  _layout.rightSlots || [],
    }));
  } catch (_) { /* ignore quota errors */ }
}

// ─── Pane movement ─────────────────────────────────────────────────────────────

/** Return the DOM element for a module's pane, wherever it currently lives. */
function _pane(mod) {
  return document.getElementById(mod.paneId);
}

/** Ensure the pane is visible inside a panel's content area. */
function _showInPanel(mod, side) {
  const content = side === 'left' ? _leftContent : _rightContent;
  const paneEl  = _pane(mod);
  if (!paneEl) return;
  // Hide all sibling panes in this content area
  Array.from(content.children).forEach(c => c.classList.remove('active'));
  // Move the pane into this content area if not already there
  if (paneEl.parentElement !== content) {
    content.appendChild(paneEl);
  }
  paneEl.classList.add('active');
}

/** Move a pane to the hidden pool (not shown in any panel). */
function _retractToPool(mod) {
  const paneEl = _pane(mod);
  if (paneEl && paneEl.parentElement !== _pool) {
    paneEl.classList.remove('active');
    _pool.appendChild(paneEl);
  }
}

// ─── Tab bar rendering ─────────────────────────────────────────────────────────

function _makeDragLabel(svg, label) {
  return `<svg width="10" height="10" viewBox="0 0 24 24" fill="none" stroke="currentColor"
               stroke-width="2" stroke-linecap="round" stroke-linejoin="round">${svg}</svg>
          <span>${label}</span>`;
}

/** Build one tab button element for the given module, in the given panel side. */
function _makeTabBtn(mod, side) {
  const btn = document.createElement('button');
  btn.className     = 'lm-tab';
  btn.dataset.mod   = mod.id;
  btn.dataset.side  = side;
  btn.title         = mod.desc;

  // FIX: the BUTTON itself must be draggable=true.
  // A <span draggable=true> inside a <button> is silently blocked by all major
  // browsers — the button's native pointer handling swallows the drag gesture.
  // Setting draggable on the <button> works reliably across Chrome/Safari/Firefox.
  btn.draggable = true;

  // ⠿ handle is a visual cue only — no drag logic needed on it
  const handle = document.createElement('span');
  handle.className   = 'lm-drag-handle';
  handle.textContent = '\u2807';   // ⠿
  btn.appendChild(handle);

  // Icon + label
  btn.insertAdjacentHTML('beforeend', _makeDragLabel(mod.icon, mod.label));

  // ── Drag events on the button itself ────────────────────────────────────
  btn.addEventListener('dragstart', e => {
    _dragSrc     = mod.id;
    _dragSrcSide = side;
    _dropHandled = false;
    e.dataTransfer.effectAllowed = 'move';
    e.dataTransfer.setData('text/plain', mod.id);
    // Show snap zones immediately so user can see drop targets
    _showSnapZones();
    // Delay adding .dragging so the drag ghost captures the un-dimmed tab
    requestAnimationFrame(() => btn.classList.add('dragging'));
  });

  btn.addEventListener('dragend', e => {
    const src = _dragSrc; // save before clearing
    _dragSrc     = null;
    _dragSrcSide = null;
    btn.classList.remove('dragging');
    document.querySelectorAll('.lm-tab-split-over, .lm-tab-insert-before')
            .forEach(el => el.classList.remove('lm-tab-split-over', 'lm-tab-insert-before'));
    document.querySelectorAll('.lm-drop-over')
            .forEach(el => el.classList.remove('lm-drop-over'));
    _hideSnapZones();

    // ── Drop-on-void → float at cursor position ──────────────────────────
    // If no drop handler accepted this drag, pop the module out as a float
    // window positioned where the user released.
    if (!_dropHandled && src && MOD_BY_ID[src]) {
      _floatModule(src);
      const win = _floatWins[src]?.el;
      if (win) {
        win.style.left = Math.max(0, e.clientX - 160) + 'px';
        win.style.top  = Math.max(38, e.clientY - 18) + 'px';
      }
    }
    _dropHandled = false;
  });

  // Click to activate — browsers suppress click if the user actually dragged
  btn.addEventListener('click', () => {
    activateModule(side, mod.id);
    openPanel(side);
  });

  // ── Drop ON this tab button — Chrome-like reorder / cross-panel move ───
  // Same side  → reorder: insert srcId immediately before this tab
  // Other side → move: transplant tab into this panel before this tab
  btn.addEventListener('dragover', e => {
    const hasDrag = _dragSrc || e.dataTransfer.types.includes('text/plain');
    if (!hasDrag) return;
    e.preventDefault();
    e.stopPropagation();
    if (_dragSrc === mod.id) {
      // Hovering over self — show a neutral cursor; drop will be a no-op
      e.dataTransfer.dropEffect = 'none';
      return;
    }
    e.dataTransfer.dropEffect = 'move';
    btn.classList.add('lm-tab-insert-before'); // left-edge cyan line
  });
  btn.addEventListener('dragleave', e => {
    if (!btn.contains(e.relatedTarget)) btn.classList.remove('lm-tab-insert-before');
  });
  btn.addEventListener('drop', e => {
    e.preventDefault();
    e.stopPropagation();
    _dropHandled = true;                       // always mark handled (even self-drop)
    btn.classList.remove('lm-tab-insert-before');
    const srcId = e.dataTransfer.getData('text/plain') || _dragSrc;
    if (!srcId || srcId === mod.id || !MOD_BY_ID[srcId]) return; // self-drop — no-op
    if (_dragSrcSide === side) {
      // Same panel: reorder (insert before this tab)
      _reorderTab(side, srcId, mod.id);
    } else {
      // Different panel / float / tray: move here, insert before this tab
      _moveTabToPanel(srcId, side, mod.id);
    }
  });

  // Pop-out button (⤢) — appears on hover via CSS, floats the module
  const popBtn = document.createElement('span');
  popBtn.className   = 'lm-popout';
  popBtn.title       = 'Pop out';
  popBtn.textContent = '⤢';
  popBtn.addEventListener('click', (e) => {
    e.stopPropagation();
    _floatModule(mod.id);
  });
  btn.appendChild(popBtn);

  // Close button (×) — sends module back to tray
  // NOTE: must be a <span> not <button> — nested <button> inside <button>
  // is invalid HTML; browsers eject the inner button from the DOM, which
  // silently breaks all drag events on the outer tab button.
  const closeBtn = document.createElement('span');
  closeBtn.className   = 'lm-tab-close';
  closeBtn.title       = 'Remove from panel';
  closeBtn.textContent = '\u00d7';  // ×
  closeBtn.addEventListener('mousedown', (e) => e.stopPropagation()); // don't start drag
  closeBtn.addEventListener('click', (e) => {
    e.stopPropagation();
    _moveModuleTo(mod.id, 'tray');
    _renderTrayMenu();
  });
  btn.appendChild(closeBtn);

  // Split button (⊞) — opens split picker dropdown
  const splitBtn = document.createElement('span');
  splitBtn.className = 'lm-split-btn';
  splitBtn.title     = 'Split panel';
  splitBtn.textContent = '⊞';
  splitBtn.addEventListener('click', e => {
    e.stopPropagation();
    _showSplitPicker(mod.id, side, splitBtn);
  });
  btn.appendChild(splitBtn);

  return btn;
}

/** Rebuild a panel's tab bar from _layout[side]. */
function _renderTabBar(side) {
  const bar  = side === 'left' ? _leftTabBar  : _rightTabBar;
  const mods = side === 'left' ? _layout.left : _layout.right;
  const active = side === 'left' ? _layout.leftActive : _layout.rightActive;

  // Clear existing buttons (keep the "+" tray button if present)
  Array.from(bar.querySelectorAll('.lm-tab')).forEach(b => b.remove());

  // Insert tab buttons BEFORE the tray btn (which is at the end)
  const trayEl = bar.querySelector('.lm-tray-btn');
  mods.forEach(id => {
    const mod = MOD_BY_ID[id];
    if (!mod) return;
    const inSlot = (_getSlots(side)).some(s => s.id === id);
    if (inSlot) return; // shown in split, not as a tab
    const btn = _makeTabBtn(mod, side);
    if (id === active) btn.classList.add('active');
    if (trayEl) bar.insertBefore(btn, trayEl);
    else         bar.appendChild(btn);
  });

  // Ensure active pane is in the content area (not stuck in pool)
  const activeId = side === 'left' ? _layout.leftActive : _layout.rightActive;
  const activeMod = activeId ? MOD_BY_ID[activeId] : null;
  if (activeMod && mods.includes(activeId)) {
    const content = side === 'left' ? _leftContent : _rightContent;
    const paneEl = _pane(activeMod);
    if (paneEl && paneEl.parentElement !== content) {
      content.appendChild(paneEl);
      paneEl.classList.add('active');
    }
  }
}

function _renderBothTabBars() {
  _renderTabBar('left');
  _renderTabBar('right');
}

// ─── Drop zone wiring ──────────────────────────────────────────────────────────

function _wireDropZone(el, targetSide) {
  el.addEventListener('dragover', e => {
    // Accept drags from tab handles (_dragSrc set) OR from search palette (text/plain type)
    const hasDrag = _dragSrc || e.dataTransfer.types.includes('text/plain');
    if (!hasDrag) return;
    // If the cursor is over a child tab button let that element handle it
    if (e.target !== el && e.target.closest('.lm-tab')) return;
    e.preventDefault();
    e.dataTransfer.dropEffect = 'move';
    el.classList.add('lm-drop-over');
  });
  // Don't remove highlight when cursor moves to a child tab (prevents flicker)
  el.addEventListener('dragleave', e => {
    if (el.contains(e.relatedTarget)) return;
    el.classList.remove('lm-drop-over');
  });
  el.addEventListener('drop', e => {
    e.preventDefault();
    el.classList.remove('lm-drop-over');
    // If dropped on a tab button, that button's own drop handler already ran
    // (and set _dropHandled). If it was the source tab itself, mark as handled
    // so dragend doesn't float the module.
    if (e.target !== el && e.target.closest('.lm-tab')) {
      _dropHandled = true;
      return;
    }
    _dropHandled = true;
    const id = e.dataTransfer.getData('text/plain') || _dragSrc;
    if (!id || !MOD_BY_ID[id]) return;
    _moveModuleTo(id, targetSide);
    openPanel(targetSide, id);
  });
}

/** Move moduleId to a new zone: 'left' | 'right' | 'tray' */
function _moveModuleTo(id, toSide) {
  // Remove from wherever it currently is (tab bars, tray, floats, AND slots)
  ['left', 'right', 'tray', 'floats'].forEach(zone => {
    _layout[zone] = _layout[zone].filter(x => x !== id);
  });
  // Also evict from any split slots (otherwise duplicate entries cause chaos)
  ['leftSlots', 'rightSlots'].forEach(key => {
    _layout[key] = (_layout[key] || []).filter(s => s.id !== id);
  });

  if (toSide === 'tray') {
    _retractToPool(MOD_BY_ID[id]);
    _layout.tray.push(id);
  } else {
    _layout[toSide].push(id);
    // If nothing active in destination, make this active
    const activeKey = toSide + 'Active';
    if (!_layout[activeKey] || !_layout[toSide].includes(_layout[activeKey])) {
      _layout[activeKey] = id;
    }
  }

  _renderBothTabBars();
  _renderTrayMenu();

  // If the moved module was active in its old panel, activate the first remaining
  if (toSide !== 'tray') {
    activateModule(toSide, _layout[toSide + 'Active']);
  }

  _save();
}

/**
 * Reorder tabs within the same panel — move srcId to appear immediately
 * before beforeId. Pure array manipulation; no pane movement needed.
 */
function _reorderTab(side, srcId, beforeId) {
  const arr = side === 'left' ? _layout.left : _layout.right;
  const srcIdx = arr.indexOf(srcId);
  if (srcIdx === -1) return;          // srcId not in this panel
  arr.splice(srcIdx, 1);              // remove from current position
  const tgtIdx = arr.indexOf(beforeId);
  if (tgtIdx === -1) arr.push(srcId); // beforeId gone (edge case) → append
  else arr.splice(tgtIdx, 0, srcId);  // insert before target
  _layout[side + 'Active'] = srcId;
  _renderTabBar(side);
  activateModule(side, srcId);
  _save();
}

/**
 * Move a module from any location (other panel / tray / float) into
 * targetSide, inserting immediately before beforeId.
 */
function _moveTabToPanel(srcId, targetSide, beforeId) {
  // Evict from every current zone
  ['left', 'right', 'tray', 'floats'].forEach(zone => {
    _layout[zone] = (_layout[zone] || []).filter(x => x !== srcId);
  });
  ['leftSlots', 'rightSlots'].forEach(key => {
    _layout[key] = (_layout[key] || []).filter(s => s.id !== srcId);
  });
  // Destroy float window if open
  if (_floatWins[srcId]) {
    _floatWins[srcId].el.remove();
    delete _floatWins[srcId];
  }
  // Insert before beforeId (or at end if beforeId has disappeared)
  const arr = _layout[targetSide];
  const tgtIdx = arr.indexOf(beforeId);
  if (tgtIdx === -1) arr.push(srcId);
  else arr.splice(tgtIdx, 0, srcId);
  _layout[targetSide + 'Active'] = srcId;
  _renderBothTabBars();
  _renderTrayMenu();
  openPanel(targetSide, srcId);
  _save();
}

// ─── Active module display ─────────────────────────────────────────────────────

export function activateModule(side, modId) {
  if (!modId) return;
  const mods = side === 'left' ? _layout.left : _layout.right;
  if (!mods.includes(modId)) return;

  // Update state
  if (side === 'left') _layout.leftActive  = modId;
  else                  _layout.rightActive = modId;

  // Update tab button active classes
  const bar = side === 'left' ? _leftTabBar : _rightTabBar;
  bar.querySelectorAll('.lm-tab').forEach(b => {
    b.classList.toggle('active', b.dataset.mod === modId);
  });

  // If the panel has active slots, re-render split content; otherwise show single pane
  if (_getSlots(side).length > 0) {
    _renderSplitContent(side);
  } else {
    // Move the pane into the panel content
    _showInPanel(MOD_BY_ID[modId], side);

    // Deactivate all other modules on this side
    const content = side === 'left' ? _leftContent : _rightContent;
    Array.from(content.children).forEach(el => {
      if (el.id !== MOD_BY_ID[modId]?.paneId) el.classList.remove('active');
    });
  }

  _save();
}

// ─── Panel open / close ────────────────────────────────────────────────────────

export function openPanel(side, modId) {
  const panel  = side === 'left' ? _leftPanel  : _rightPanel;
  const toggle = side === 'left' ? _leftToggle : _rightToggle;
  panel.classList.add('open');
  toggle?.classList.add('active');
  if (side === 'left') _leftOpen  = true;
  else                  _rightOpen = true;
  if (modId) activateModule(side, modId);
  else {
    const active = side === 'left' ? _layout.leftActive : _layout.rightActive;
    if (active) activateModule(side, active);
  }
  _save();
}

export function closePanel(side) {
  const panel  = side === 'left' ? _leftPanel  : _rightPanel;
  const toggle = side === 'left' ? _leftToggle : _rightToggle;
  panel.classList.remove('open');
  toggle?.classList.remove('active');
  if (side === 'left') _leftOpen  = false;
  else                  _rightOpen = false;
  _save();
}

export function togglePanel(side) {
  const open = side === 'left' ? _leftOpen : _rightOpen;
  if (open) closePanel(side); else openPanel(side);
}

// ─── Floating windows ──────────────────────────────────────────────────────────

function _floatModule(id) {
  if (_floatWins[id]) { _floatWins[id].el.style.zIndex = _nextZ(); return; }

  const mod    = MOD_BY_ID[id];
  if (!mod) return;
  const paneEl = _pane(mod);
  if (!paneEl) return;

  // Remove from panel
  _moveModuleTo(id, 'tray');
  _layout.tray = _layout.tray.filter(x => x !== id);
  _layout.floats.push(id);

  // Create float window
  const win = document.createElement('div');
  win.className  = 'lm-float-win';
  win.style.zIndex = _nextZ();
  win.innerHTML  = `
    <div class="lm-float-header" title="Drag to move">
      <svg width="10" height="10" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2">${mod.icon}</svg>
      <span>${mod.label}</span>
      <span class="lm-float-spacer"></span>
      <button class="lm-float-dock" title="Dock back to panel">⊟</button>
      <button class="lm-float-close" title="Close">✕</button>
    </div>
    <div class="lm-float-body"></div>`;

  const header  = win.querySelector('.lm-float-header');
  const body    = win.querySelector('.lm-float-body');
  const dockBtn = win.querySelector('.lm-float-dock');
  const closeBtn = win.querySelector('.lm-float-close');

  // Move pane into float body
  paneEl.classList.add('active');
  body.appendChild(paneEl);

  // Default position
  win.style.left = `${120 + Object.keys(_floatWins).length * 24}px`;
  win.style.top  = `${120 + Object.keys(_floatWins).length * 24}px`;
  _floatRoot.appendChild(win);
  _floatWins[id] = { el: win, header, body };

  // Drag to move
  _makeDraggableWindow(win, header);

  // Bring to front on click
  win.addEventListener('mousedown', () => { win.style.zIndex = _nextZ(); });

  // Dock back
  dockBtn.addEventListener('click', () => _dockModule(id));

  // Close (returns to tray)
  closeBtn.addEventListener('click', () => _closeFloat(id));

  _renderBothTabBars();
  _renderTrayMenu();
  _save();
}

let _zCounter = 1000;
function _nextZ() { return ++_zCounter; }

function _makeDraggableWindow(win, handle) {
  let ox = 0, oy = 0, mx = 0, my = 0;
  handle.style.cursor = 'grab';
  handle.addEventListener('mousedown', e => {
    if (e.target.tagName === 'BUTTON') return;
    e.preventDefault();
    mx = e.clientX; my = e.clientY;
    ox = win.offsetLeft; oy = win.offsetTop;
    handle.style.cursor = 'grabbing';
    const onMove = ev => {
      win.style.left = `${ox + ev.clientX - mx}px`;
      win.style.top  = `${oy + ev.clientY - my}px`;
    };
    const onUp = () => {
      handle.style.cursor = 'grab';
      document.removeEventListener('mousemove', onMove);
      document.removeEventListener('mouseup', onUp);
    };
    document.addEventListener('mousemove', onMove);
    document.addEventListener('mouseup', onUp);
  });
}

function _dockModule(id) {
  const mod  = MOD_BY_ID[id];
  const win  = _floatWins[id];
  if (!win || !mod) return;
  const paneEl = _pane(mod);
  paneEl.classList.remove('active');
  _pool.appendChild(paneEl);
  win.el.remove();
  delete _floatWins[id];
  _layout.floats = _layout.floats.filter(x => x !== id);
  _layout.tray.push(id);
  _renderBothTabBars();
  _renderTrayMenu();
  _save();
}

function _closeFloat(id) { _dockModule(id); }

// ─── Tray picker ───────────────────────────────────────────────────────────────

function _renderTrayMenu() {
  if (!_trayMenu) return;
  _trayMenu.innerHTML = '';

  const hasModules = _layout.tray.length > 0 || _layout.floats.length > 0;

  if (!hasModules) {
    const empty = document.createElement('div');
    empty.style.cssText = 'padding:10px 14px;color:var(--t-lo);font-size:10px;';
    empty.textContent = 'All modules are pinned';
    _trayMenu.appendChild(empty);
  } else {
    // Header
    const hdr = document.createElement('div');
    hdr.style.cssText = 'padding:6px 12px 4px;font-size:9px;font-weight:700;letter-spacing:.1em;color:var(--t-lo);text-transform:uppercase;border-bottom:1px solid var(--bd);';
    hdr.textContent = 'Available modules';
    _trayMenu.appendChild(hdr);
  }

  [..._layout.tray, ..._layout.floats].forEach(id => {
    const mod = MOD_BY_ID[id];
    if (!mod) return;
    const isFloat = _layout.floats.includes(id);

    const row = document.createElement('div');
    row.className = 'lm-tray-row';
    row.innerHTML = `
      <svg width="11" height="11" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2">${mod.icon}</svg>
      <span class="lm-tray-label">${mod.label}</span>
      ${isFloat ? '<span class="lm-tray-badge">floating</span>' : ''}
      <button class="lm-tray-add" data-mod="${id}" data-target="left"  title="Add to left panel">← L</button>
      <button class="lm-tray-add" data-mod="${id}" data-target="right" title="Add to right panel">R →</button>
      <button class="lm-tray-float" data-mod="${id}" title="Open as floating window">⤢</button>`;

    row.querySelectorAll('.lm-tray-add').forEach(btn => {
      btn.addEventListener('click', e => {
        e.stopPropagation();
        const target = btn.dataset.target;
        _moveModuleTo(id, target);
        openPanel(target, id);
        _trayMenu.classList.remove('open');
        _trayOpen = false;
      });
    });
    row.querySelector('.lm-tray-float').addEventListener('click', e => {
      e.stopPropagation();
      if (!isFloat) _floatModule(id);
      _trayMenu.classList.remove('open');
      _trayOpen = false;
    });

    _trayMenu.appendChild(row);
  });

  // ── Reset footer — always visible ─────────────────────────────────────────
  const footer = document.createElement('div');
  footer.style.cssText = 'border-top:1px solid var(--bd);padding:6px 8px 6px;display:flex;justify-content:flex-end;';
  const resetBtn = document.createElement('button');
  resetBtn.className = 'lm-tray-reset-btn';
  resetBtn.title = 'Reset all module positions to smart defaults';
  resetBtn.innerHTML = `
    <svg width="10" height="10" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round">
      <polyline points="1 4 1 10 7 10"/>
      <path d="M3.51 15a9 9 0 1 0 .49-4"/>
    </svg>
    Reset to defaults`;
  resetBtn.addEventListener('click', e => {
    e.stopPropagation();
    _trayMenu.classList.remove('open');
    _trayOpen = false;
    resetLayout();
  });
  footer.appendChild(resetBtn);
  _trayMenu.appendChild(footer);
}

// ─── Smart auto-populate ───────────────────────────────────────────────────────

function _smartPopulate(sysid) {
  if (_didAutoPopulate || sysid == null) return;
  _didAutoPopulate = true;

  // If operator already has panels open, don't override them
  if (_leftOpen || _rightOpen) return;

  // Animate both panels open with the primary modules
  openPanel('right', _layout.rightActive || _layout.right[0]);
  setTimeout(() => openPanel('left', _layout.leftActive || _layout.left[0]), 220);
}

// ─── Split-panel system ────────────────────────────────────────────────────────

function _getSlotsKey(side) { return side === 'left' ? 'leftSlots' : 'rightSlots'; }
function _getSlots(side) { return _layout[_getSlotsKey(side)] || []; }

function _renderSplitContent(side) {
  const content = side === 'left' ? _leftContent : _rightContent;
  const slots = _getSlots(side);

  // Remove only lm-slot and lm-splitter children; leave dtab-pane children in place
  Array.from(content.children).forEach(c => {
    if (c.classList.contains('lm-slot') || c.classList.contains('lm-splitter')) {
      c.remove();
    }
  });

  if (slots.length === 0) {
    // No-split mode: ensure only the active pane is shown
    const activeId = side === 'left' ? _layout.leftActive : _layout.rightActive;
    Array.from(content.children).forEach(c => c.classList.remove('active'));
    if (activeId) {
      const mod = MOD_BY_ID[activeId];
      const paneEl = mod ? _pane(mod) : null;
      if (paneEl) {
        if (paneEl.parentElement !== content) content.appendChild(paneEl);
        paneEl.classList.add('active');
      }
    }
    return;
  }

  // Split mode: return any non-slot panes to pool, then build slot layout
  Array.from(content.children).forEach(el => {
    if (el.classList.contains('dtab-pane')) {
      _pool.appendChild(el);
      el.classList.remove('active');
    }
  });

  slots.forEach((slot, i) => {
    // Create slot wrapper
    const slotEl = document.createElement('div');
    slotEl.className = 'lm-slot';
    slotEl.style.flex = `0 0 ${slot.size}%`;
    slotEl.dataset.slotIndex = i;
    slotEl.dataset.side = side;

    // Slot header
    const mod = MOD_BY_ID[slot.id];
    const slotHdr = document.createElement('div');
    slotHdr.className = 'lm-slot-header';
    slotHdr.innerHTML = `<span class="lm-slot-title">${mod ? mod.label : slot.id}</span>`;
    const closeBtn = document.createElement('button');
    closeBtn.className = 'lm-slot-close';
    closeBtn.title = 'Remove this split';
    closeBtn.textContent = '×';
    closeBtn.addEventListener('click', () => _removeSlot(side, i));
    slotHdr.appendChild(closeBtn);
    slotEl.appendChild(slotHdr);

    // ── Drop onto slot header → replace this slot's module ─────────────────
    // Drag a tab and drop it on a slot header to swap the module in that slot.
    slotHdr.addEventListener('dragover', e => {
      const hasDrag = _dragSrc || e.dataTransfer.types.includes('text/plain');
      if (!hasDrag) return;
      if (_dragSrc === slot.id) return;
      e.preventDefault(); e.stopPropagation();
      e.dataTransfer.dropEffect = 'move';
      slotHdr.classList.add('lm-drop-over');
    });
    slotHdr.addEventListener('dragleave', e => {
      if (!slotHdr.contains(e.relatedTarget)) slotHdr.classList.remove('lm-drop-over');
    });
    slotHdr.addEventListener('drop', e => {
      e.preventDefault(); e.stopPropagation();
      _dropHandled = true;
      slotHdr.classList.remove('lm-drop-over');
      const srcId = e.dataTransfer.getData('text/plain') || _dragSrc;
      if (!srcId || srcId === slot.id || !MOD_BY_ID[srcId]) return;

      // Displace the current slot occupant back to the tab bar
      const displaced = slot.id;
      if (_floatWins[srcId]) { _floatWins[srcId].el.remove(); delete _floatWins[srcId]; }
      // Strip srcId from every zone
      ['left', 'right', 'tray', 'floats'].forEach(z => {
        _layout[z] = (_layout[z] || []).filter(x => x !== srcId);
      });
      ['leftSlots', 'rightSlots'].forEach(k => {
        _layout[k] = (_layout[k] || []).filter(s => s.id !== srcId);
      });
      // Return displaced module to the side's tab bar
      if (!_layout[side].includes(displaced)) _layout[side].push(displaced);
      // Swap the slot
      slot.id = srcId;
      _layout[_getSlotsKey(side)] = _getSlots(side);

      _renderBothTabBars();
      _renderSplitContent(side);
      _renderTrayMenu();
      _save();
    });

    // ── Invisible snap overlay covering the slot body ──────────────────────
    // Accepts drops while any module drag is in flight (body.any-dragging),
    // performing the same swap as the slot header drop.
    // Sits INSIDE the pane so it doesn't cover the slot header.
    const snapOverlay = document.createElement('div');
    snapOverlay.className = 'lm-slot-snap';

    // Module pane — append snap overlay inside it so it only covers the content
    if (mod) {
      const paneEl = _pane(mod);
      if (paneEl) {
        paneEl.classList.add('active');
        paneEl.style.position = 'relative';  // anchor for overlay
        paneEl.appendChild(snapOverlay);
        slotEl.appendChild(paneEl);
      }
    } else {
      slotEl.style.position = 'relative';
      slotEl.appendChild(snapOverlay);
    }

    snapOverlay.addEventListener('dragover', e => {
      const hasDrag = _dragSrc || e.dataTransfer.types.includes('text/plain');
      if (!hasDrag) return;
      const srcId = _dragSrc || e.dataTransfer.getData('text/plain');
      if (srcId && srcId === slot.id) return; // dragging onto itself — ignore
      e.preventDefault();
      e.stopPropagation();
      e.dataTransfer.dropEffect = 'move';
      snapOverlay.classList.add('drag-over');
    });
    snapOverlay.addEventListener('dragleave', e => {
      if (!snapOverlay.contains(e.relatedTarget)) snapOverlay.classList.remove('drag-over');
    });
    snapOverlay.addEventListener('drop', e => {
      e.preventDefault();
      e.stopPropagation();
      _dropHandled = true;
      snapOverlay.classList.remove('drag-over');
      const srcId = e.dataTransfer.getData('text/plain') || _dragSrc;
      if (!srcId || srcId === slot.id || !MOD_BY_ID[srcId]) return;

      // Same swap logic as slot header drop
      const displaced = slot.id;
      if (_floatWins[srcId]) { _floatWins[srcId].el.remove(); delete _floatWins[srcId]; }
      ['left', 'right', 'tray', 'floats'].forEach(z => {
        _layout[z] = (_layout[z] || []).filter(x => x !== srcId);
      });
      ['leftSlots', 'rightSlots'].forEach(k => {
        _layout[k] = (_layout[k] || []).filter(s => s.id !== srcId);
      });
      if (!_layout[side].includes(displaced)) _layout[side].push(displaced);
      slot.id = srcId;
      _layout[_getSlotsKey(side)] = _getSlots(side);

      _renderBothTabBars();
      _renderSplitContent(side);
      _renderTrayMenu();
      _save();
    });

    content.appendChild(slotEl);

    // Add splitter between slots (not after the last)
    if (i < slots.length - 1) {
      const splitter = document.createElement('div');
      splitter.className = 'lm-splitter';
      splitter.dataset.slotIndex = i;
      splitter.dataset.side = side;
      _wireSplitter(splitter, side, i);
      content.appendChild(splitter);
    }
  });
}

/**
 * Drag-drop split: move srcId out of wherever it lives, then
 * create a split between targetModId and srcId inside targetSide.
 */
function _splitModuleOnto(targetSide, targetModId, srcId) {
  if (srcId === targetModId) return;

  // Close float window if srcId is floating
  if (_floatWins[srcId]) {
    _floatWins[srcId].el.remove();
    delete _floatWins[srcId];
  }

  // Remove srcId from every zone
  ['left', 'right', 'tray', 'floats'].forEach(zone => {
    _layout[zone] = (_layout[zone] || []).filter(x => x !== srcId);
  });
  // Remove from slots on both sides
  ['leftSlots', 'rightSlots'].forEach(key => {
    _layout[key] = (_layout[key] || []).filter(s => s.id !== srcId);
  });

  // Ensure targetModId is registered in the target panel (it should be)
  if (!_layout[targetSide].includes(targetModId) &&
      !_getSlots(targetSide).some(s => s.id === targetModId)) {
    _layout[targetSide].push(targetModId);
  }

  _addSplit(targetSide, targetModId, srcId);

  // Ensure the target panel is open so the split is immediately visible
  openPanel(targetSide);
}

function _addSplit(side, existingId, newId) {
  // Move newId out of the tab bar
  _layout[side] = _layout[side].filter(x => x !== newId);

  const slots = _getSlots(side);
  if (slots.length === 0) {
    // First split: move existingId into slots too
    _layout[side] = _layout[side].filter(x => x !== existingId);
    slots.push({ id: existingId, size: 50 });
    slots.push({ id: newId, size: 50 });
  } else {
    // Add another slot: shrink all existing slots proportionally
    const newSize = Math.max(15, Math.floor(100 / (slots.length + 1)));
    const remaining = 100 - newSize;
    const factor = remaining / 100;
    slots.forEach(s => { s.size = Math.max(15, Math.round(s.size * factor)); });
    slots.push({ id: newId, size: newSize });
  }
  _layout[_getSlotsKey(side)] = slots;

  _renderBothTabBars();   // refresh BOTH so the source panel loses the moved tab
  _renderSplitContent(side);
  _renderTrayMenu();       // remove srcId from tray if it came from there
  _save();
}

function _removeSlot(side, slotIndex) {
  const slots = _getSlots(side);
  const removed = slots.splice(slotIndex, 1)[0];

  if (slots.length === 0) {
    // No more splits — return module to regular tab bar
    if (!_layout[side].includes(removed.id)) {
      _layout[side].push(removed.id);
      _layout[side + 'Active'] = removed.id;
    }
    _layout[_getSlotsKey(side)] = [];
    _renderTabBar(side);
    _renderSplitContent(side); // triggers no-split mode
    _save();
    return;
  }

  // Return module to tab bar
  if (!_layout[side].includes(removed.id)) {
    _layout[side].push(removed.id);
  }

  // Redistribute sizes to fill 100%
  const total = slots.reduce((s, x) => s + x.size, 0);
  const scale = 100 / total;
  slots.forEach(s => { s.size = Math.round(s.size * scale); });
  _layout[_getSlotsKey(side)] = slots;

  _renderTabBar(side);
  _renderSplitContent(side);
  _save();
}

function _wireSplitter(splitter, side, slotIndex) {
  splitter.addEventListener('mousedown', e => {
    e.preventDefault();
    const content = side === 'left' ? _leftContent : _rightContent;
    const totalH  = content.getBoundingClientRect().height;
    const startY  = e.clientY;
    const slots   = _getSlots(side);
    const slotA   = slots[slotIndex];
    const slotB   = slots[slotIndex + 1];
    if (!slotA || !slotB) return;
    const startSizeA = slotA.size;
    const startSizeB = slotB.size;
    splitter.classList.add('dragging');

    const onMove = ev => {
      const dy = ev.clientY - startY;
      const deltaPct = (dy / totalH) * 100;
      const newA = Math.max(15, Math.min(startSizeA + startSizeB - 15, startSizeA + deltaPct));
      const newB = startSizeA + startSizeB - newA;
      slotA.size = Math.round(newA);
      slotB.size = Math.round(newB);
      // Live-update slot elements
      Array.from(content.querySelectorAll('.lm-slot')).forEach((el, i) => {
        if (slots[i]) el.style.flex = `0 0 ${slots[i].size}%`;
      });
    };

    const onUp = () => {
      splitter.classList.remove('dragging');
      document.removeEventListener('mousemove', onMove);
      document.removeEventListener('mouseup', onUp);
      _save();
    };

    document.addEventListener('mousemove', onMove);
    document.addEventListener('mouseup', onUp);
  });
}

function _showSplitPicker(fromId, side, anchorEl) {
  // Remove any existing picker
  document.querySelectorAll('.lm-split-picker').forEach(p => p.remove());

  const mods = side === 'left' ? _layout.left : _layout.right;
  const candidates = mods.filter(id => id !== fromId);
  if (candidates.length === 0) return;

  const picker = document.createElement('div');
  picker.className = 'lm-split-picker';
  const rect = anchorEl.getBoundingClientRect();
  picker.style.cssText = `position:fixed;top:${rect.bottom + 4}px;left:${rect.left}px;z-index:9999;`;

  candidates.forEach(id => {
    const m = MOD_BY_ID[id];
    if (!m) return;
    const row = document.createElement('button');
    row.className = 'lm-split-picker-row';
    row.textContent = `Split with ${m.label}`;
    row.addEventListener('click', e => {
      e.stopPropagation();
      picker.remove();
      _addSplit(side, fromId, id);
    });
    picker.appendChild(row);
  });

  document.body.appendChild(picker);
  // Close picker when clicking elsewhere
  setTimeout(() => {
    document.addEventListener('click', () => picker.remove(), { once: true });
  }, 0);
}

// ─── Snap zones ────────────────────────────────────────────────────────────────
// Large translucent drop targets that slide in on any module drag, giving the
// user an obvious target for left-panel or right-panel placement.

function _showSnapZones() {
  _leftSnapZone?.classList.add('visible');
  _rightSnapZone?.classList.add('visible');
  document.body.classList.add('any-dragging');
}

function _hideSnapZones() {
  _leftSnapZone?.classList.remove('visible', 'drag-over');
  _rightSnapZone?.classList.remove('visible', 'drag-over');
  document.body.classList.remove('any-dragging');
}

function _wireSnapZone(zone, side) {
  zone.addEventListener('dragover', e => {
    const hasDrag = _dragSrc || e.dataTransfer.types.includes('text/plain');
    if (!hasDrag) return;
    e.preventDefault();
    e.dataTransfer.dropEffect = 'move';
    zone.classList.add('drag-over');
  });
  zone.addEventListener('dragleave', e => {
    if (!zone.contains(e.relatedTarget)) zone.classList.remove('drag-over');
  });
  zone.addEventListener('drop', e => {
    e.preventDefault();
    _dropHandled = true;
    zone.classList.remove('drag-over');
    const id = e.dataTransfer.getData('text/plain') || _dragSrc;
    if (!id || !MOD_BY_ID[id]) return;
    _moveModuleTo(id, side);
    openPanel(side, id);
    _hideSnapZones();
  });
}

// ─── Smart module opener ───────────────────────────────────────────────────────

/**
 * Open a module in the most sensible location:
 *   1. Already floating → bring to front
 *   2. Already in left/right panel (tab or slot) → open that panel
 *   3. In tray → add to whichever panel is open, or left panel as fallback
 */
export function openModuleSmart(id) {
  if (!MOD_BY_ID[id]) return;

  // Already floating: bring to front
  if (_floatWins[id]) {
    _floatWins[id].el.style.zIndex = _nextZ();
    return;
  }

  // In left panel tabs
  if (_layout.left.includes(id)) { openPanel('left', id); return; }

  // In left slots
  if ((_layout.leftSlots || []).some(s => s.id === id)) { openPanel('left'); return; }

  // In right panel tabs
  if (_layout.right.includes(id)) { openPanel('right', id); return; }

  // In right slots
  if ((_layout.rightSlots || []).some(s => s.id === id)) { openPanel('right'); return; }

  // In tray → add to an open panel, or default to left
  const targetSide = _leftOpen ? 'left' : _rightOpen ? 'right' : 'left';
  _moveModuleTo(id, targetSide);
  openPanel(targetSide, id);
}

// ─── Full initialisation ───────────────────────────────────────────────────────

/**
 * Initialise the layout manager.
 * @param {object} store — GCS store with .onSelectionChange()
 */
export function initLayout(store) {
  // Load persisted layout (or defaults)
  _layout = _loadLayout();

  // DOM refs — left panel (new)
  _leftPanel   = document.getElementById('left-panel');
  _leftTabBar  = document.getElementById('left-panel-tabbar');
  _leftContent = document.getElementById('left-panel-content');
  _leftToggle  = document.getElementById('btn-left-panel-toggle');
  _leftClose   = document.getElementById('btn-left-panel-close');

  // DOM refs — right panel (existing detail-drawer, kept for compatibility)
  _rightPanel   = document.getElementById('detail-drawer');
  _rightTabBar  = document.getElementById('drawer-tabs');
  _rightContent = document.getElementById('drawer-content');
  _rightToggle  = document.getElementById('btn-drawer-toggle');
  _rightClose   = document.getElementById('btn-drawer-close');

  // DOM refs — shared
  _floatRoot = document.getElementById('float-root');
  _trayBtn   = document.getElementById('btn-module-tray');
  _trayMenu  = document.getElementById('module-tray-menu');

  // Hidden pool — holds panes not currently mounted in any panel
  _pool = document.getElementById('module-pool');

  if (!_leftPanel || !_rightPanel || !_pool) {
    console.error('[layout] Required DOM elements not found. Check index.html.');
    return;
  }

  // ── Close buttons ─────────────────────────────────────────────────────────
  _leftClose?.addEventListener('click',  () => closePanel('left'));
  _rightClose?.addEventListener('click', () => closePanel('right'));

  // ── Toggle buttons (topbar) ───────────────────────────────────────────────
  _leftToggle?.addEventListener('click',  () => togglePanel('left'));
  _rightToggle?.addEventListener('click', () => togglePanel('right'));

  // ── Drop zones ────────────────────────────────────────────────────────────
  _wireDropZone(_leftTabBar,  'left');
  _wireDropZone(_rightTabBar, 'right');

  // ── Snap zones — large visual targets that appear during any module drag ──
  _leftSnapZone = document.createElement('div');
  _leftSnapZone.className = 'lm-snap-zone lm-snap-zone-left';
  _leftSnapZone.innerHTML = '<span class="lm-snap-label">← Left Panel</span>';
  document.body.appendChild(_leftSnapZone);

  _rightSnapZone = document.createElement('div');
  _rightSnapZone.className = 'lm-snap-zone lm-snap-zone-right';
  _rightSnapZone.innerHTML = '<span class="lm-snap-label">Right Panel →</span>';
  document.body.appendChild(_rightSnapZone);

  _wireSnapZone(_leftSnapZone,  'left');
  _wireSnapZone(_rightSnapZone, 'right');

  // Global dragend cleanup — hides snap zones even if the element-level
  // dragend didn't fire (e.g. drag cancelled with Escape).
  document.addEventListener('dragend', () => {
    _hideSnapZones();
    document.body.classList.remove('any-dragging');
  });
  document.addEventListener('drop', () => {
    _hideSnapZones();
    document.body.classList.remove('any-dragging');
  });

  // ── Tray picker toggle ────────────────────────────────────────────────────
  _trayBtn?.addEventListener('click', e => {
    e.stopPropagation();
    _trayOpen = !_trayOpen;
    _trayMenu?.classList.toggle('open', _trayOpen);
    _renderTrayMenu();
  });

  // Close tray when clicking elsewhere
  document.addEventListener('click', () => {
    if (_trayOpen) {
      _trayOpen = false;
      _trayMenu?.classList.remove('open');
    }
  });

  // ── Keyboard shortcuts ────────────────────────────────────────────────────
  document.addEventListener('keydown', e => {
    const tag = document.activeElement?.tagName;
    if (tag === 'INPUT' || tag === 'TEXTAREA' || tag === 'SELECT') return;
    if (e.key.toLowerCase() === 'p') { e.preventDefault(); togglePanel('right'); }
    if (e.key.toLowerCase() === 'o') { e.preventDefault(); togglePanel('left');  }
  });
  // ── Move all pane divs into the pool (layout will distribute them) ───────────
  MODULES.forEach(mod => {
    const paneEl = _pane(mod);
    if (paneEl && paneEl.parentElement !== _pool) {
      paneEl.classList.remove('active');
      _pool.appendChild(paneEl);
    }
  });
  // ── Render tab bars ───────────────────────────────────────────────────────
  _renderBothTabBars();
  _renderSplitContent('left');
  _renderSplitContent('right');
  _renderTrayMenu();

  // ── Show active modules in correct panels ─────────────────────────────────
  if (_layout.leftActive  && _layout.left.includes(_layout.leftActive))
    activateModule('left',  _layout.leftActive);

  if (_layout.rightActive && _layout.right.includes(_layout.rightActive))
    activateModule('right', _layout.rightActive);

  // ── Restore panel open state from last session ────────────────────────────
  if (_layout.leftOpen)  openPanel('left');
  if (_layout.rightOpen) openPanel('right');

  // ── Restore floating windows ──────────────────────────────────────────────
  const toRestore = [...(_layout.floats || [])];
  _layout.floats = [];
  toRestore.forEach(id => _floatModule(id));

  // ── Smart populate — fires on first vehicle selection ─────────────────────
  if (store?.onSelectionChange) {
    store.onSelectionChange(sysid => {
      _smartPopulate(sysid);
    });
  }

  console.log('[layout] Initialised — left:', _layout.left, '| right:', _layout.right, '| tray:', _layout.tray);
}

// ─── Reset layout ──────────────────────────────────────────────────────────────

/** Reset all module positions to smart defaults and clear saved state. */
/** Float a module by ID — callable externally (e.g. from search palette). */
export function floatModule(id) { _floatModule(id); }

export function resetLayout() {
  // 1. Destroy all floating windows
  Object.keys(_floatWins).forEach(id => {
    _floatWins[id]?.el?.remove();
    delete _floatWins[id];
  });

  // 2. Close both panels
  [_leftPanel, _rightPanel].forEach(p => p?.classList.remove('open'));
  [_leftToggle, _rightToggle].forEach(t => t?.classList.remove('active'));
  _leftOpen = false;
  _rightOpen = false;

  // 3. Move all panes back to pool
  MODULES.forEach(mod => {
    const paneEl = _pane(mod);
    if (paneEl) {
      paneEl.classList.remove('active');
      if (paneEl.parentElement !== _pool) _pool.appendChild(paneEl);
    }
  });

  // 4. Reset layout state
  _layout = JSON.parse(JSON.stringify(SMART_DEFAULTS));
  _didAutoPopulate = false;

  // 5. Clear persistence
  try { localStorage.removeItem(STORAGE_KEY); } catch (_) {}

  // 6. Re-render everything
  _renderBothTabBars();
  _renderSplitContent('left');
  _renderSplitContent('right');
  _renderTrayMenu();

  console.log('[layout] Layout reset to smart defaults');
}
