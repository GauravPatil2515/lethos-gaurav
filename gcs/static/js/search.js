/**
 * search.js — Fusion-360-style command palette / quick-access search
 *
 * Trigger:   S key  (when not in an input)  OR  Cmd/Ctrl+K
 * Topbar:    #btn-search click
 *
 * Registry entries are registered via registerSearchItems() so other
 * modules can contribute their own actions at init time.
 *
 * Public API:
 *   initSearch(store)               — call once after DOM ready
 *   registerSearchItems(items[])    — add custom entries from any module
 *   openSearch(prefill?)            — open the palette
 */

/* ─── Registry ───────────────────────────────────────────────────────────────
   Each entry:
   {
     id:          string       unique key
     label:       string       primary display name (title-case)
     description: string       one-liner shown below the label
     category:    string       badge shown on the right (MODULE / COMMAND / VIEW / SYSTEM)
     icon:        string       SVG path data (24×24 viewBox)
     keywords:    string[]     extra match tokens
     action:      () => void   called when user selects this result
   }
*/
const _registry = [];

export function registerSearchItems(items) {
  items.forEach(item => {
    if (!_registry.find(r => r.id === item.id)) _registry.push(item);
  });
}

// ─── Built-in registry ────────────────────────────────────────────────────────

const _MODULE_ICON = {
  data:     '<polyline points="22,12 18,12 15,21 9,3 6,12 2,12"/>',
  ctrl:     '<circle cx="12" cy="12" r="3"/><path d="M19.07 4.93a10 10 0 010 14.14M4.93 4.93a10 10 0 000 14.14"/>',
  plan:     '<polygon points="3,11 22,2 13,21 11,13 3,11"/>',
  preflight:'<polyline points="9,11 12,14 22,4"/><path d="M21 12v7a2 2 0 01-2 2H5a2 2 0 01-2-2V5a2 2 0 012-2h11"/>',
  sensors:  '<circle cx="12" cy="12" r="10"/><line x1="14.31" y1="8" x2="20.05" y2="17.94"/>',
  link:     '<path d="M10 13a5 5 0 007.54.54l3-3a5 5 0 00-7.07-7.07l-1.72 1.71"/><path d="M14 11a5 5 0 00-7.54-.54l-3 3a5 5 0 007.07 7.07l1.71-1.71"/>',
  charts:   '<rect x="18" y="3" width="4" height="18"/><rect x="10" y="8" width="4" height="13"/><rect x="2" y="13" width="4" height="8"/>',
  logs:     '<path d="M14 2H6a2 2 0 00-2 2v16a2 2 0 002 2h12a2 2 0 002-2V8z"/><polyline points="14,2 14,8 20,8"/>',
  video:    '<polygon points="23,7 16,12 23,17 23,7"/><rect x="1" y="5" width="15" height="14" rx="2" ry="2"/>',
  gamepad:  '<rect x="2" y="6" width="20" height="12" rx="5" ry="5"/><path d="M6 12h4"/><line x1="8" y1="10" x2="8" y2="14"/><circle cx="16" cy="12" r="1" fill="currentColor"/>',
};

// Panels — open left / right / float
const _PANEL_MODULES = [
  { id: 'data',     label: 'Telemetry Data',      desc: 'Live position, velocity, battery',           kw: ['telemetry','attitude','gps','altitude'] },
  { id: 'ctrl',     label: 'Flight Controls',      desc: 'Mode switch · arm/disarm · guided goto',    kw: ['arm','disarm','guided','loiter','auto'] },
  { id: 'plan',     label: 'Mission Planner',      desc: 'Waypoints · geofence · rally points',       kw: ['waypoint','fence','mission','rally','route'] },
  { id: 'preflight',label: 'Pre-flight Checklist', desc: 'Pre-flight checks & calibration wizard',    kw: ['checklist','calibrate','preflight','safety'] },
  { id: 'sensors',  label: 'Sensor Status',        desc: 'EKF · GPS · RC · servo health',             kw: ['ekf','gps','rc','servo','imu','health'] },
  { id: 'link',     label: 'Link & Params',        desc: 'MAVLink connection · parameter manager',    kw: ['mavlink','param','parameter','connect','link'] },
  { id: 'charts',   label: 'Telemetry Charts',     desc: 'Rolling 60-s charts — alt, speed, battery', kw: ['chart','graph','plot','altitude','speed'] },
  { id: 'logs',     label: 'Flight Logs',          desc: 'Download & delete .tlog / .bin log files',  kw: ['log','tlog','bin','download','file'] },
  { id: 'video',    label: 'Video Stream',         desc: 'MJPEG feed with HUD crosshair overlay',     kw: ['video','stream','camera','feed','mjpeg'] },
  { id: 'gamepad',  label: 'Gamepad / Joystick',   desc: 'RC override via gamepad at 10 Hz',          kw: ['joystick','gamepad','rc','override','controller'] },
];

function _buildModuleEntries() {
  _PANEL_MODULES.forEach(m => {
    registerSearchItems([{
      id:          `mod-${m.id}`,
      label:       m.label,
      description: m.desc + ' — click to open · drag to a panel',
      category:    'MODULE',
      icon:        _MODULE_ICON[m.id] || '',
      keywords:    [...(m.kw || []), 'open', 'panel', m.id],
      modId:       m.id,                       // signals drag-and-drop support
      action:      () => _layoutRef.openModuleSmart(m.id),
    }]);
  });
}

// Panel / view actions
function _buildViewEntries() {
  registerSearchItems([
    {
      id: 'view-toggle-right',
      label: 'Toggle Right Panel',
      description: 'Open or close the right information panel [P]',
      category: 'VIEW',
      icon: '<rect x="3" y="3" width="18" height="18" rx="2"/><line x1="15" y1="3" x2="15" y2="21"/>',
      keywords: ['panel', 'right', 'sidebar', 'drawer', 'toggle'],
      action: () => document.getElementById('btn-drawer-toggle')?.click(),
    },
    {
      id: 'view-toggle-left',
      label: 'Toggle Left Panel',
      description: 'Open or close the left monitoring panel [O]',
      category: 'VIEW',
      icon: '<rect x="3" y="3" width="18" height="18" rx="2"/><line x1="9" y1="3" x2="9" y2="21"/>',
      keywords: ['panel', 'left', 'sidebar', 'toggle'],
      action: () => document.getElementById('btn-left-panel-toggle')?.click(),
    },
    {
      id: 'view-toggle-log',
      label: 'Toggle Console Log',
      description: 'Show or hide the bottom console/log panel [L]',
      category: 'VIEW',
      icon: '<rect x="3" y="3" width="18" height="18" rx="2"/><line x1="3" y1="15" x2="21" y2="15"/>',
      keywords: ['log', 'console', 'terminal', 'bottom', 'messages'],
      action: () => document.getElementById('btn-log-toggle')?.click(),
    },
    {
      id: 'view-modules',
      label: 'Module Picker',
      description: 'Open the MODS tray to arrange panels',
      category: 'VIEW',
      icon: '<rect x="3" y="3" width="7" height="7" rx="1"/><rect x="14" y="3" width="7" height="7" rx="1"/><rect x="3" y="14" width="7" height="7" rx="1"/><rect x="14" y="14" width="7" height="7" rx="1"/>',
      keywords: ['mods', 'module', 'tray', 'arrange', 'layout'],
      action: () => document.getElementById('btn-module-tray')?.click(),
    },
    {
      id: 'view-zoom-in',
      label: 'Zoom In',
      description: 'Zoom the map camera in',
      category: 'VIEW',
      icon: '<circle cx="11" cy="11" r="8"/><line x1="21" y1="21" x2="16.65" y2="16.65"/><line x1="11" y1="8" x2="11" y2="14"/><line x1="8" y1="11" x2="14" y2="11"/>',
      keywords: ['zoom', 'map', 'camera', 'in', '+'],
      action: () => document.getElementById('btn-zoom-in')?.click(),
    },
    {
      id: 'view-zoom-out',
      label: 'Zoom Out',
      description: 'Zoom the map camera out',
      category: 'VIEW',
      icon: '<circle cx="11" cy="11" r="8"/><line x1="21" y1="21" x2="16.65" y2="16.65"/><line x1="8" y1="11" x2="14" y2="11"/>',
      keywords: ['zoom', 'map', 'camera', 'out', '-'],
      action: () => document.getElementById('btn-zoom-out')?.click(),
    },
    {
      id: 'view-reset-camera',
      label: 'Reset Camera Home',
      description: 'Centre the map on home position',
      category: 'VIEW',
      icon: '<path d="M3 9l9-7 9 7v11a2 2 0 01-2 2H5a2 2 0 01-2-2z"/>',
      keywords: ['reset', 'home', 'camera', 'centre', 'center', 'map'],
      action: () => document.getElementById('btn-reset-camera')?.click(),
    },
    {
      id: 'view-follow',
      label: 'Toggle Follow UAV',
      description: 'Lock the map camera to follow the selected vehicle',
      category: 'VIEW',
      icon: '<path d="M12 22s-8-4.5-8-11.8A8 8 0 0112 2a8 8 0 018 8.2c0 7.3-8 11.8-8 11.8z"/><circle cx="12" cy="10" r="3"/>',
      keywords: ['follow', 'track', 'uav', 'vehicle', 'lock', 'camera'],
      action: () => document.getElementById('btn-follow')?.click(),
    },
    {
      id: 'view-map-style',
      label: 'Toggle Map Style',
      description: 'Switch between satellite and terrain map styles',
      category: 'VIEW',
      icon: '<polygon points="1,6 1,22 8,18 16,22 23,18 23,2 16,6 8,2 1,6"/>',
      keywords: ['map', 'style', 'satellite', 'terrain', 'imagery'],
      action: () => document.getElementById('btn-map-style')?.click(),
    },
  ]);
}

// System commands
function _buildCommandEntries() {
  registerSearchItems([
    {
      id: 'cmd-arm',
      label: 'Arm Vehicle',
      description: 'Send ARM command to the selected vehicle',
      category: 'COMMAND',
      icon: '<polyline points="22,12 18,12 15,21 9,3 6,12 2,12"/>',
      keywords: ['arm', 'motors', 'power', 'enable'],
      action: () => document.getElementById('btn-arm')?.click(),
    },
    {
      id: 'cmd-disarm',
      label: 'Disarm Vehicle',
      description: 'Send DISARM command to the selected vehicle',
      category: 'COMMAND',
      icon: '<path d="M10.29 3.86L1.82 18a2 2 0 001.71 3h16.94a2 2 0 001.71-3L13.71 3.86a2 2 0 00-3.42 0z"/>',
      keywords: ['disarm', 'motors', 'kill', 'stop', 'disable'],
      action: () => document.getElementById('btn-disarm')?.click(),
    },
    {
      id: 'cmd-rtl',
      label: 'Return to Launch (RTL)',
      description: 'Command vehicle to fly back to home position',
      category: 'COMMAND',
      icon: '<polyline points="9,14 4,9 9,4"/><path d="M20 20v-7a4 4 0 00-4-4H4"/>',
      keywords: ['rtl', 'return', 'home', 'launch', 'rth'],
      action: () => document.getElementById('btn-rtl')?.click(),
    },
    {
      id: 'cmd-land',
      label: 'Land',
      description: 'Command vehicle to land at current position',
      category: 'COMMAND',
      icon: '<polyline points="22,17 12,17"/><path d="M12 3v14"/><polyline points="5,10 12,17 19,10"/>',
      keywords: ['land', 'descend', 'touchdown'],
      action: () => document.getElementById('btn-land')?.click(),
    },
    {
      id: 'cmd-loiter',
      label: 'Loiter',
      description: 'Set vehicle to loiter (hold position)',
      category: 'COMMAND',
      icon: '<circle cx="12" cy="12" r="10"/><path d="M12 8v4"/><path d="M12 16h.01"/>',
      keywords: ['loiter', 'hold', 'hover', 'stay', 'circle'],
      action: () => document.getElementById('btn-loiter')?.click(),
    },
    {
      id: 'cmd-connect',
      label: 'Connect',
      description: 'Open connection dialog / connect to vehicle',
      category: 'SYSTEM',
      icon: '<path d="M5 12.55a11 11 0 0114.08 0"/><path d="M1.42 9a16 16 0 0121.16 0"/><path d="M8.53 16.11a6 6 0 016.95 0"/><line x1="12" y1="20" x2="12.01" y2="20"/>',
      keywords: ['connect', 'serial', 'udp', 'tcp', 'mavlink', 'vehicle'],
      action: () => document.getElementById('btn-connect')?.click(),
    },
    {
      id: 'cmd-clear-alerts',
      label: 'Clear Alerts',
      description: 'Dismiss all active alerts and warnings',
      category: 'SYSTEM',
      icon: '<polyline points="3,6 5,6 21,6"/><path d="M19 6l-1 14H6L5 6"/><path d="M10 11v6"/><path d="M14 11v6"/>',
      keywords: ['clear', 'alerts', 'warnings', 'dismiss', 'notifications'],
      action: () => document.querySelectorAll('.alert-dismiss')?.forEach(b => b.click()),
    },
  ]);
}

// ─── State ────────────────────────────────────────────────────────────────────
let _overlayEl   = null;
let _inputEl     = null;
let _resultsEl   = null;
let _selectedIdx = -1;
let _lastResults = [];
let _layoutRef   = { openPanel: () => {}, activateModule: () => {}, floatModule: () => {}, openModuleSmart: () => {} };
let _open        = false;

// ─── Scoring / fuzzy search ───────────────────────────────────────────────────

function _score(entry, query) {
  if (!query) return 1; // show all when empty
  const q  = query.toLowerCase().trim();
  const haystack = [
    entry.label,
    entry.description,
    entry.category,
    ...(entry.keywords || []),
  ].join(' ').toLowerCase();

  if (haystack.includes(q)) {
    // Score: label match > description match
    const labelPos = entry.label.toLowerCase().indexOf(q);
    if (labelPos === 0) return 100;
    if (labelPos > 0)   return 80;
    return 50;
  }

  // Token-level partial match
  const tokens = q.split(/\s+/);
  const matched = tokens.filter(t => t && haystack.includes(t));
  if (matched.length === tokens.length) return 30;
  if (matched.length > 0) return 10 * (matched.length / tokens.length);
  return 0;
}

function _search(query) {
  return _registry
    .map(e => ({ entry: e, score: _score(e, query) }))
    .filter(r => r.score > 0)
    .sort((a, b) => b.score - a.score)
    .slice(0, 12)
    .map(r => r.entry);
}

// ─── DOM rendering ────────────────────────────────────────────────────────────

const CAT_COLOR = {
  MODULE:  'var(--cyan)',
  COMMAND: 'var(--amber)',
  VIEW:    'var(--green)',
  SYSTEM:  'var(--t-mid)',
};

function _renderResults(results) {
  _lastResults = results;
  _selectedIdx = results.length > 0 ? 0 : -1;
  _resultsEl.innerHTML = '';

  if (results.length === 0) {
    _resultsEl.innerHTML = `<div class="sp-empty">No results — try a different term</div>`;
    return;
  }

  results.forEach((entry, i) => {
    const row = document.createElement('div');
    const isDraggable = !!entry.modId;
    row.className = 'sp-row' + (i === 0 ? ' selected' : '') + (isDraggable ? ' sp-draggable' : '');
    row.dataset.idx = i;
    if (isDraggable) row.draggable = true;
    const catColor = CAT_COLOR[entry.category] || 'var(--t-lo)';
    const dragHint = isDraggable
      ? `<span class="sp-drag-hint" title="Drag to a panel">⠿</span>`
      : '';
    row.innerHTML = `
      <div class="sp-row-icon">
        <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor"
             stroke-width="2" stroke-linecap="round" stroke-linejoin="round">
          ${entry.icon}
        </svg>
      </div>
      <div class="sp-row-body">
        <div class="sp-row-label">${_highlight(entry.label, _inputEl.value)}</div>
        <div class="sp-row-desc">${entry.description}</div>
      </div>
      <div class="sp-row-cat" style="color:${catColor}">${entry.category}</div>
      ${dragHint}`;

    row.addEventListener('mouseenter', () => _select(i));
    // Normal left-click → execute action (float the module)
    row.addEventListener('mousedown', e => { if (e.button !== 0) return; e.preventDefault(); _execute(i); });

    // Drag-and-drop for module rows — lets user drag directly onto a panel tab bar
    if (isDraggable) {
      row.addEventListener('dragstart', e => {
        e.dataTransfer.effectAllowed = 'move';
        e.dataTransfer.setData('text/plain', entry.modId);
        // Make backdrop transparent so panel drop zones are reachable
        _overlayEl.classList.add('sp-dragging');
        document.body.classList.add('search-dragging', 'any-dragging');
        row.classList.add('sp-drag-active');
      });
      row.addEventListener('dragend', () => {
        _overlayEl.classList.remove('sp-dragging');
        document.body.classList.remove('search-dragging', 'any-dragging');
        row.classList.remove('sp-drag-active');
        // Close palette after drag finishes
        setTimeout(closeSearch, 80);
      });
    }

    _resultsEl.appendChild(row);
  });
}

function _highlight(text, query) {
  if (!query) return text;
  const q = query.trim();
  if (!q) return text;
  try {
    const re = new RegExp(`(${q.replace(/[.*+?^${}()|[\]\\]/g, '\\$&')})`, 'gi');
    return text.replace(re, '<mark class="sp-mark">$1</mark>');
  } catch (_) { return text; }
}

function _select(idx) {
  if (idx < 0 || idx >= _lastResults.length) return;
  _selectedIdx = idx;
  Array.from(_resultsEl.querySelectorAll('.sp-row')).forEach((r, i) => {
    r.classList.toggle('selected', i === idx);
    if (i === idx) r.scrollIntoView({ block: 'nearest' });
  });
}

function _execute(idx) {
  const entry = _lastResults[idx ?? _selectedIdx];
  if (!entry) return;
  closeSearch();
  // Small delay so the overlay closes before running the action
  requestAnimationFrame(() => { try { entry.action(); } catch (e) { console.error('[search]', e); } });
}

// ─── Open / close ─────────────────────────────────────────────────────────────

export function openSearch(prefill = '') {
  if (_open) return;
  _open = true;
  _overlayEl.classList.add('open');
  _inputEl.value = prefill;
  _inputEl.focus();
  _inputEl.select();
  _renderResults(_search(prefill));
}

export function closeSearch() {
  if (!_open) return;
  _open = false;
  _overlayEl.classList.remove('open');
  _inputEl.value = '';
  _resultsEl.innerHTML = '';
}

// ─── Initialisation ───────────────────────────────────────────────────────────

export function initSearch(store, layoutRef) {
  // Capture layout API
  if (layoutRef) _layoutRef = layoutRef;

  // Build built-in entries
  _buildModuleEntries();
  _buildViewEntries();
  _buildCommandEntries();

  // DOM refs
  _overlayEl = document.getElementById('search-palette');
  _inputEl   = document.getElementById('search-input');
  _resultsEl = document.getElementById('search-results');

  if (!_overlayEl || !_inputEl || !_resultsEl) {
    console.error('[search] DOM elements not found');
    return;
  }

  // Input handler
  _inputEl.addEventListener('input', () => {
    _renderResults(_search(_inputEl.value));
  });

  // Keyboard navigation
  _inputEl.addEventListener('keydown', e => {
    if (e.key === 'Escape') { closeSearch(); return; }
    if (e.key === 'ArrowDown') {
      e.preventDefault();
      _select(Math.min(_selectedIdx + 1, _lastResults.length - 1));
    }
    if (e.key === 'ArrowUp') {
      e.preventDefault();
      _select(Math.max(_selectedIdx - 1, 0));
    }
    if (e.key === 'Enter') {
      e.preventDefault();
      _execute(_selectedIdx);
    }
    if (e.key === 'Tab') {
      e.preventDefault();
      _select(e.shiftKey
        ? Math.max(_selectedIdx - 1, 0)
        : Math.min(_selectedIdx + 1, _lastResults.length - 1));
    }
  });

  // Click backdrop to close
  _overlayEl.addEventListener('mousedown', e => {
    if (e.target === _overlayEl) closeSearch();
  });

  // Topbar search button
  document.getElementById('btn-search')?.addEventListener('click', openSearch);

  // Global keyboard shortcut: S (not in input) or Ctrl/Cmd+K anywhere
  document.addEventListener('keydown', e => {
    const tag = document.activeElement?.tagName;
    const inInput = tag === 'INPUT' || tag === 'TEXTAREA' || tag === 'SELECT';

    if ((e.metaKey || e.ctrlKey) && e.key.toLowerCase() === 'k') {
      e.preventDefault();
      _open ? closeSearch() : openSearch();
      return;
    }

    if (!inInput && !e.metaKey && !e.ctrlKey && !e.altKey && e.key.toLowerCase() === 's') {
      e.preventDefault();
      _open ? closeSearch() : openSearch();
    }
  });

  console.log('[search] Initialised — %d entries', _registry.length);
}
