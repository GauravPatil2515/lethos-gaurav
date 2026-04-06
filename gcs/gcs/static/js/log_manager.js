/**
 * log_manager.js — Flight Log Manager panel
 * Phase 3 · Subagent 2
 *
 * Exports:
 *   getLogPanelHTML()       → HTML string for the panel (inject once into DOM)
 *   initLogManager(apiBase) → wire up buttons, load initial list
 */

// ---------------------------------------------------------------------------
// HTML template
// ---------------------------------------------------------------------------

export function getLogPanelHTML() {
  return /* html */ `
<div id="log-manager-panel" style="
  background: var(--bg-panel, #131313);
  border: 1px solid var(--bd, #262626);
  border-radius: 8px;
  display: flex;
  flex-direction: column;
  overflow: hidden;
  min-height: 200px;
  font-family: inherit;
">
  <!-- Header -->
  <div style="
    display: flex;
    align-items: center;
    justify-content: space-between;
    padding: 10px 14px;
    border-bottom: 1px solid var(--bd, #262626);
    background: var(--bg-raised, #1c1c1c);
    flex-shrink: 0;
  ">
    <span style="
      font-size: 11px;
      font-weight: 700;
      letter-spacing: 0.1em;
      color: var(--t-mid, #6b7280);
      text-transform: uppercase;
    ">Flight Logs</span>
    <button id="log-refresh-btn" title="Refresh log list" style="
      background: none;
      border: 1px solid var(--bd, #262626);
      border-radius: 5px;
      padding: 3px 9px;
      cursor: pointer;
      color: var(--cyan, #b0bcc8);
      font-size: 13px;
      line-height: 1;
      transition: background 0.15s;
    " onmouseover="this.style.background='rgba(176,188,200,0.08)'"
       onmouseout="this.style.background='none'">
      ↻
    </button>
  </div>

  <!-- Scrollable log list -->
  <div id="log-list-container" style="
    flex: 1;
    overflow-y: auto;
    padding: 6px 0;
    scrollbar-width: thin;
    scrollbar-color: var(--bd, #262626) transparent;
  ">
    <!-- rows injected by JS -->
  </div>
</div>
`;
}

// ---------------------------------------------------------------------------
// Utilities
// ---------------------------------------------------------------------------

/** Format raw byte count to human-readable KB / MB / GB. */
function humanSize(bytes) {
  if (bytes < 1024) return `${bytes} B`;
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`;
  if (bytes < 1024 * 1024 * 1024) return `${(bytes / (1024 * 1024)).toFixed(2)} MB`;
  return `${(bytes / (1024 * 1024 * 1024)).toFixed(2)} GB`;
}

/** Format a Unix timestamp (seconds) to a short locale date-time string. */
function fmtDate(ts) {
  const d = new Date(ts * 1000);
  return d.toLocaleString(undefined, {
    year:   'numeric',
    month:  '2-digit',
    day:    '2-digit',
    hour:   '2-digit',
    minute: '2-digit',
  });
}

// ---------------------------------------------------------------------------
// Render helpers
// ---------------------------------------------------------------------------

/** Render the empty-state placeholder. */
function renderEmpty(container) {
  container.innerHTML = `
    <div style="
      padding: 32px 16px;
      text-align: center;
      color: var(--t-mid, #6b7280);
      font-size: 13px;
    ">
      No log files found.
    </div>`;
}

/** Render an error message inside the container. */
function renderError(container, message) {
  container.innerHTML = `
    <div style="
      padding: 20px 16px;
      text-align: center;
      color: var(--red, #f87171);
      font-size: 12px;
    ">
      ⚠ ${message}
    </div>`;
}

/** Build a single log-row element. */
function buildRow(entry, apiBase, onDeleted) {
  const { name, size_bytes, modified, size_human } = entry;

  const row = document.createElement('div');
  row.dataset.logName = name;
  row.style.cssText = `
    display: flex;
    align-items: center;
    gap: 8px;
    padding: 7px 14px;
    border-bottom: 1px solid var(--bd, #262626);
    transition: background 0.12s;
  `;
  row.onmouseover = () => { row.style.background = 'rgba(255,255,255,0.025)'; };
  row.onmouseout  = () => { row.style.background = 'transparent'; };

  // --- filename + meta ---
  const info = document.createElement('div');
  info.style.cssText = 'flex: 1; min-width: 0; overflow: hidden;';
  info.innerHTML = `
    <div style="
      font-size: 12px;
      font-weight: 600;
      color: var(--t-hi, #e2e2e2);
      white-space: nowrap;
      overflow: hidden;
      text-overflow: ellipsis;
    " title="${name}">${name}</div>
    <div style="
      font-size: 10px;
      color: var(--t-mid, #6b7280);
      margin-top: 2px;
    ">${size_human}  ·  ${fmtDate(modified)}</div>
  `;
  row.appendChild(info);

  // --- Download button ---
  const dlBtn = document.createElement('a');
  dlBtn.href     = `${apiBase}/logs/${encodeURIComponent(name)}`;
  dlBtn.download = name;
  dlBtn.title    = 'Download';
  dlBtn.style.cssText = `
    flex-shrink: 0;
    padding: 3px 9px;
    border: 1px solid var(--bd, #262626);
    border-radius: 5px;
    font-size: 11px;
    font-weight: 600;
    color: var(--cyan, #b0bcc8);
    text-decoration: none;
    background: none;
    cursor: pointer;
    transition: background 0.15s;
    white-space: nowrap;
  `;
  dlBtn.textContent = '↓ DL';
  dlBtn.onmouseover = () => { dlBtn.style.background = 'rgba(176,188,200,0.08)'; };
  dlBtn.onmouseout  = () => { dlBtn.style.background = 'none'; };
  row.appendChild(dlBtn);

  // --- Delete button ---
  const delBtn = document.createElement('button');
  delBtn.title = 'Delete';
  delBtn.textContent = '✕';
  delBtn.style.cssText = `
    flex-shrink: 0;
    padding: 3px 8px;
    border: 1px solid rgba(248,113,113,0.30);
    border-radius: 5px;
    font-size: 11px;
    font-weight: 700;
    color: var(--red, #f87171);
    background: none;
    cursor: pointer;
    transition: background 0.15s;
  `;
  delBtn.onmouseover = () => { delBtn.style.background = 'rgba(248,113,113,0.10)'; };
  delBtn.onmouseout  = () => { delBtn.style.background = 'none'; };

  delBtn.addEventListener('click', async () => {
    if (!confirm(`Delete "${name}"?`)) return;
    delBtn.disabled  = true;
    delBtn.textContent = '…';
    try {
      const res = await fetch(`${apiBase}/logs/${encodeURIComponent(name)}`, {
        method: 'DELETE',
      });
      if (!res.ok) {
        const body = await res.json().catch(() => ({}));
        alert(`Delete failed: ${body.detail ?? res.statusText}`);
        delBtn.disabled  = false;
        delBtn.textContent = '✕';
        return;
      }
      // Fade out the row then callback
      row.style.transition = 'opacity 0.2s';
      row.style.opacity    = '0';
      setTimeout(() => onDeleted(), 220);
    } catch (err) {
      alert(`Delete error: ${err.message}`);
      delBtn.disabled  = false;
      delBtn.textContent = '✕';
    }
  });

  row.appendChild(delBtn);
  return row;
}

// ---------------------------------------------------------------------------
// Core init
// ---------------------------------------------------------------------------

/**
 * Wire up all interactivity for the log manager panel.
 *
 * @param {string} apiBase  Base URL for the backend API, e.g. ""  or  "http://localhost:8000"
 */
export function initLogManager(apiBase = '') {
  const container = document.getElementById('log-list-container');
  const refreshBtn = document.getElementById('log-refresh-btn');

  if (!container || !refreshBtn) {
    console.warn('[log_manager] Panel elements not found in DOM — call getLogPanelHTML() first.');
    return;
  }

  /** Fetch the log list and re-render the container. */
  async function loadLogs() {
    // Show a subtle loading indicator
    container.innerHTML = `
      <div style="
        padding: 20px 16px;
        text-align: center;
        color: var(--t-mid, #6b7280);
        font-size: 12px;
      ">Loading…</div>`;

    let data;
    try {
      const res = await fetch(`${apiBase}/logs`);
      if (!res.ok) {
        const body = await res.json().catch(() => ({}));
        renderError(container, body.detail ?? `HTTP ${res.status}`);
        return;
      }
      data = await res.json();
    } catch (err) {
      renderError(container, `Network error: ${err.message}`);
      return;
    }

    const logs = data.logs ?? [];
    if (logs.length === 0) {
      renderEmpty(container);
      return;
    }

    // Build rows
    container.innerHTML = '';
    for (const entry of logs) {
      const row = buildRow(entry, apiBase, loadLogs);
      container.appendChild(row);
    }
  }

  // Wire the refresh button
  refreshBtn.addEventListener('click', loadLogs);

  // Auto-load on init
  loadLogs();
}
