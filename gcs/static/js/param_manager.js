/* ═══════════════════════════════════════════════════════════════════════
   param_manager.js — Vehicle Parameter Manager
   Phase 2 · Subagent 1
   ═══════════════════════════════════════════════════════════════════════ */

let _apiBase = '';
let _params  = [];        // [{name, value, type, index}]
let _dirty   = {};        // name → pendingValue (not yet committed)
let _loading = false;
let _filter  = '';

/* ═══════ HTML ══════════════════════════════════════════════════════════ */

export function getParamPanelHTML() {
  return `
<div class="panel" id="panel-params">
  <div class="panel-header">
    <span class="panel-indicator" style="background:var(--cyan)"></span>
    <span class="panel-title">Parameters</span>
    <span id="param-count-badge" style="margin-left:auto;font-size:9px;color:var(--t-lo);font-family:var(--font-mono)">0 params</span>
  </div>
  <div class="panel-body" style="padding:4px 0;">

    <!-- Toolbar: search + refresh -->
    <div style="display:flex;gap:4px;padding:4px 8px;">
      <input class="input" id="param-search" type="text" placeholder="Search params…"
             style="flex:1;font-size:10px;font-family:var(--font-mono);" autocomplete="off"/>
      <button class="btn btn-accent" id="btn-param-refresh" style="font-size:10px;padding:3px 8px;white-space:nowrap;">
        ↻ Fetch
      </button>
    </div>

    <!-- Status message -->
    <div id="param-status"
         style="padding:2px 8px 4px;font-size:9px;color:var(--t-lo);min-height:14px;font-family:var(--font-mono);">
      Press Fetch to load parameters from vehicle.
    </div>

    <!-- Param table -->
    <div id="param-table-wrap"
         style="max-height:280px;overflow-y:auto;border-top:1px solid var(--bd-lo);">
      <table id="param-table"
             style="width:100%;border-collapse:collapse;font-size:9px;font-family:var(--font-mono);">
        <thead>
          <tr style="position:sticky;top:0;background:var(--bg-raised);z-index:1;">
            <th style="text-align:left;padding:3px 8px;color:var(--t-lo);font-weight:600;border-bottom:1px solid var(--bd);">Name</th>
            <th style="text-align:right;padding:3px 8px;color:var(--t-lo);font-weight:600;border-bottom:1px solid var(--bd);">Value</th>
          </tr>
        </thead>
        <tbody id="param-tbody"></tbody>
      </table>
      <div id="param-empty"
           style="padding:12px;text-align:center;color:var(--t-lo);font-size:10px;">
      </div>
    </div>

  </div>
</div>`;
}

/* ═══════ INIT ══════════════════════════════════════════════════════════ */

export function initParamManager(apiBase) {
  _apiBase = apiBase;

  document.getElementById('btn-param-refresh')
    ?.addEventListener('click', _fetchParams);

  let _searchTimer = null;
  document.getElementById('param-search')
    ?.addEventListener('input', e => {
      _filter = e.target.value.trim().toLowerCase();
      clearTimeout(_searchTimer);
      _searchTimer = setTimeout(_renderTable, 150);
    });
}

/* ═══════ FETCH ALL ═════════════════════════════════════════════════════ */

async function _fetchParams() {
  if (_loading) return;
  _loading = true;
  _setStatus('Requesting parameters from vehicle…', 'var(--t-lo)');

  const btn = document.getElementById('btn-param-refresh');
  if (btn) { btn.disabled = true; btn.textContent = '… Loading'; }

  try {
    const res  = await fetch(`${_apiBase}/params`);
    const data = await res.json();
    if (data.result === 'ok') {
      _params = data.params || [];
      _dirty  = {};
      _renderTable();
      _setStatus(`Loaded ${_params.length} parameters.`, 'var(--green)');
      const badge = document.getElementById('param-count-badge');
      if (badge) badge.textContent = `${_params.length} params`;
    } else {
      _setStatus(`Error: ${data.error}`, 'var(--red)');
    }
  } catch (err) {
    _setStatus(`Network error: ${err.message}`, 'var(--red)');
  } finally {
    _loading = false;
    if (btn) { btn.disabled = false; btn.textContent = '↻ Fetch'; }
  }
}

/* ═══════ SET ONE PARAM ══════════════════════════════════════════════════ */

async function _setParam(name, value) {
  _setStatus(`Setting ${name} = ${value}…`, 'var(--amber)');
  try {
    const res  = await fetch(`${_apiBase}/cmd/set_param`, {
      method:  'POST',
      headers: { 'Content-Type': 'application/json' },
      body:    JSON.stringify({ name, value: parseFloat(value) }),
    });
    const data = await res.json();
    if (data.result === 'ok') {
      // Update local cache
      const idx = _params.findIndex(p => p.name === name);
      if (idx !== -1) _params[idx].value = data.value ?? parseFloat(value);
      delete _dirty[name];
      _renderTable();
      _setStatus(`✓ ${name} = ${data.value ?? value}`, 'var(--green)');
    } else {
      _setStatus(`Error setting ${name}: ${data.error}`, 'var(--red)');
    }
  } catch (err) {
    _setStatus(`Network error: ${err.message}`, 'var(--red)');
  }
}

/* ═══════ RENDER ════════════════════════════════════════════════════════ */

function _renderTable() {
  const tbody = document.getElementById('param-tbody');
  const empty = document.getElementById('param-empty');
  if (!tbody) return;

  const visible = _filter
    ? _params.filter(p => p.name.toLowerCase().includes(_filter))
    : _params;

  if (visible.length === 0) {
    tbody.innerHTML = '';
    if (empty) empty.textContent = _params.length
      ? 'No parameters match your search.'
      : '';
    return;
  }
  if (empty) empty.textContent = '';

  tbody.innerHTML = visible.map(p => {
    const isDirty  = _dirty[p.name] !== undefined;
    const dispVal  = isDirty ? _dirty[p.name] : _fmt(p.value);
    const rowClass = isDirty ? 'param-row param-row-dirty' : 'param-row';
    return `
<tr class="${rowClass}" data-name="${_esc(p.name)}">
  <td class="param-name-cell" style="padding:2px 8px;color:var(--t-hi);
       white-space:nowrap;cursor:default;" title="${_esc(p.name)}">${_esc(p.name)}</td>
  <td style="padding:2px 8px;text-align:right;">
    <input class="param-val-input"
           data-name="${_esc(p.name)}"
           value="${_esc(String(dispVal))}"
           style="width:90px;text-align:right;background:var(--bg-input);
                  border:1px solid ${isDirty ? 'var(--amber)' : 'var(--bd)'};
                  color:${isDirty ? 'var(--amber)' : 'var(--t-hi)'};
                  font-family:var(--font-mono);font-size:9px;
                  padding:2px 4px;border-radius:2px;"
           type="number" step="any"/>
  </td>
</tr>`;
  }).join('');

  // Attach events
  tbody.querySelectorAll('.param-val-input').forEach(input => {
    const name = input.dataset.name;
    // Track pending edits
    input.addEventListener('input', () => {
      _dirty[name] = input.value;
      input.style.borderColor = 'var(--amber)';
      input.style.color = 'var(--amber)';
    });
    // Commit on Enter or blur
    let _committing = false;
    const commit = async () => {
      if (_dirty[name] === undefined || _committing) return;
      _committing = true;
      const newVal = parseFloat(_dirty[name]);
      if (isNaN(newVal)) {
        delete _dirty[name];
        _committing = false;
        _renderTable();
        return;
      }
      await _setParam(name, newVal);
      _committing = false;
    };
    input.addEventListener('blur',  commit);
    input.addEventListener('keydown', e => { if (e.key === 'Enter') { e.preventDefault(); input.blur(); } });
  });
}

/* ═══════ HELPERS ═══════════════════════════════════════════════════════ */

function _fmt(v) {
  if (typeof v !== 'number') return v;
  // Show integer when possible, otherwise 6 sig-figs
  return Number.isInteger(v) ? String(v) : parseFloat(v.toPrecision(6));
}

function _esc(s) {
  return String(s)
    .replace(/&/g, '&amp;')
    .replace(/</g, '&lt;')
    .replace(/>/g, '&gt;')
    .replace(/"/g, '&quot;');
}

function _setStatus(msg, color = 'var(--t-lo)') {
  const el = document.getElementById('param-status');
  if (el) { el.textContent = msg; el.style.color = color; }
}
