/* ═══════════════════════════════════════════════════════════════════════
   ui.js — Map-first UI manager  (drawer management moved to layout.js)
   Handles: log panel, fleet float, log tabs
   ═══════════════════════════════════════════════════════════════════════ */

const $ = id => document.getElementById(id);

/* ── Element refs ────────────────────────────────────────────────────── */
let _backdrop;
let _logPanel, _logToggle, _logClose;
let _fleetFloat, _fleetHeader;
let _logTabs, _logContents;

let _logOpen = false;

/* ═══════ PUBLIC API ═════════════════════════════════════════════════ */

/** Initialise UI — call once in boot() after layout.js */
export function initUI(store) {   // store arg kept for API compat
  _backdrop    = $('drawer-backdrop');
  _logPanel    = $('log-panel');
  _logToggle   = $('btn-log-toggle');
  _logClose    = $('btn-log-close');
  _fleetFloat  = $('fleet-float');
  _fleetHeader = $('fleet-float-header');

  _logTabs    = Array.from(document.querySelectorAll('#log-panel-header .tab'));
  _logContents = Array.from(document.querySelectorAll('#log-panel-body .tab-content'));

  /* ── Log panel ───────────────────────────────────────────────────── */
  _logToggle?.addEventListener('click', toggleLog);
  _logClose?.addEventListener('click',  closeLog);

  /* ── Log panel tabs ──────────────────────────────────────────────── */
  _logTabs.forEach(tab => {
    tab.addEventListener('click', () => {
      const target = tab.dataset.target;
      _logTabs.forEach(t => t.classList.toggle('active', t.dataset.target === target));
      _logContents.forEach(c => c.classList.toggle('active', c.id === target));
    });
  });

  /* ── Backdrop (closes log when clicking outside) ─────────────────── */
  _backdrop?.addEventListener('click', () => { if (_logOpen) closeLog(); });

  /* ── Fleet float toggle ──────────────────────────────────────────── */
  _fleetHeader?.addEventListener('click', () => _fleetFloat?.classList.toggle('collapsed'));

  /* ── Keyboard shortcut: L = log ──────────────────────────────────── */
  document.addEventListener('keydown', e => {
    const tag = document.activeElement?.tagName;
    if (tag === 'INPUT' || tag === 'TEXTAREA' || tag === 'SELECT') return;
    if (e.key.toLowerCase() === 'l') { e.preventDefault(); toggleLog(); }
  });
}

/** Open the log panel */
export function openLog() {
  if (!_logPanel) return;
  _logPanel.classList.add('open');
  _logToggle?.classList.add('active');
  _backdrop?.classList.add('visible');
  _logOpen = true;
}

/** Close the log panel */
export function closeLog() {
  if (!_logPanel) return;
  _logPanel.classList.remove('open');
  _logToggle?.classList.remove('active');
  _backdrop?.classList.remove('visible');
  _logOpen = false;
}

/** Toggle the log panel */
export function toggleLog() { if (_logOpen) closeLog(); else openLog(); }

// ── Shim exports kept so existing app.js imports don't break ──────────
export function openDrawer()      { /* handled by layout.js */ }
export function closeDrawer()     { /* handled by layout.js */ }
export function toggleDrawer()    { /* handled by layout.js */ }
export function switchDrawerTab() { /* handled by layout.js */ }
export function closeAll()        { closeLog(); }
