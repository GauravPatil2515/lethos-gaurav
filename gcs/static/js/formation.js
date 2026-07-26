// formation.js — Phase 4, Subagent 3: Formation Planner
// ES Module — no external dependencies

// ─── HTML ────────────────────────────────────────────────────────────────────

export function getFormationHTML() {
  return /* html */`
<style>
  #formation-panel {
    display: flex;
    flex-direction: column;
    gap: 12px;
    padding: 12px;
    background: var(--bg, #0b0d11);
    color: var(--t-hi, #e2e8f0);
    font-family: var(--font-mono, 'JetBrains Mono', monospace);
    font-size: 12px;
    height: 100%;
    box-sizing: border-box;
    overflow-y: auto;
  }

  #formation-panel h3 {
    margin: 0 0 4px 0;
    font-size: 13px;
    font-weight: 600;
    color: var(--cyan, #67e8f9);
    letter-spacing: 0.08em;
    text-transform: uppercase;
  }

  /* Shape selector */
  .fp-shape-row {
    display: flex;
    gap: 6px;
    flex-wrap: wrap;
  }

  .fp-shape-btn {
    flex: 1 1 calc(50% - 6px);
    min-width: 80px;
    padding: 6px 4px;
    background: var(--bg-raised, #131620);
    border: 1px solid var(--bd, #1e2230);
    border-radius: 5px;
    color: var(--t-lo, #4a5568);
    font-family: inherit;
    font-size: 11px;
    font-weight: 600;
    letter-spacing: 0.06em;
    cursor: pointer;
    transition: border-color 0.15s, color 0.15s, background 0.15s;
    text-align: center;
  }

  .fp-shape-btn:hover {
    border-color: var(--cyan, #67e8f9);
    color: var(--t-hi, #e2e8f0);
  }

  .fp-shape-btn.active {
    border-color: var(--cyan, #67e8f9);
    background: rgba(103, 232, 249, 0.08);
    color: var(--cyan, #67e8f9);
  }

  /* Controls */
  .fp-controls {
    display: flex;
    flex-direction: column;
    gap: 8px;
  }

  .fp-row {
    display: flex;
    align-items: center;
    gap: 8px;
  }

  .fp-label {
    width: 70px;
    flex-shrink: 0;
    color: var(--t-lo, #4a5568);
    font-size: 11px;
    text-transform: uppercase;
    letter-spacing: 0.06em;
  }

  .fp-select,
  .fp-input {
    flex: 1;
    background: var(--bg-raised, #131620);
    border: 1px solid var(--bd, #1e2230);
    border-radius: 4px;
    color: var(--t-hi, #e2e8f0);
    font-family: inherit;
    font-size: 12px;
    padding: 4px 8px;
    outline: none;
    transition: border-color 0.15s;
    min-width: 0;
  }

  .fp-select:focus,
  .fp-input:focus {
    border-color: var(--cyan, #67e8f9);
  }

  .fp-unit {
    color: var(--t-lo, #4a5568);
    font-size: 11px;
    width: 24px;
    text-align: left;
    flex-shrink: 0;
  }

  /* SVG Preview */
  .fp-preview-wrap {
    display: flex;
    flex-direction: column;
    align-items: center;
    gap: 4px;
  }

  .fp-preview-label {
    align-self: flex-start;
    font-size: 10px;
    color: var(--t-lo, #4a5568);
    text-transform: uppercase;
    letter-spacing: 0.08em;
  }

  #fp-svg-preview {
    width: 100%;
    max-width: 260px;
    height: 180px;
    background: var(--bg-raised, #131620);
    border: 1px solid var(--bd, #1e2230);
    border-radius: 6px;
    display: block;
  }

  /* Action buttons */
  .fp-actions {
    display: flex;
    gap: 8px;
  }

  .fp-btn {
    flex: 1;
    padding: 7px 10px;
    border-radius: 5px;
    border: 1px solid transparent;
    font-family: inherit;
    font-size: 11px;
    font-weight: 600;
    letter-spacing: 0.06em;
    cursor: pointer;
    transition: opacity 0.15s, background 0.15s;
    text-transform: uppercase;
  }

  .fp-btn:active { opacity: 0.75; }

  .fp-btn-apply {
    background: var(--cyan, #67e8f9);
    color: #0b0d11;
    border-color: var(--cyan, #67e8f9);
  }

  .fp-btn-apply:hover { background: #a5f3fc; }

  .fp-btn-reset {
    background: transparent;
    color: var(--amber, #f59e0b);
    border-color: var(--amber, #f59e0b);
  }

  .fp-btn-reset:hover { background: rgba(245,158,11,0.1); }

  /* Offset table */
  .fp-table-wrap {
    display: flex;
    flex-direction: column;
    gap: 4px;
  }

  .fp-table-label {
    font-size: 10px;
    color: var(--t-lo, #4a5568);
    text-transform: uppercase;
    letter-spacing: 0.08em;
  }

  #fp-offset-table {
    width: 100%;
    border-collapse: collapse;
    font-size: 11px;
  }

  #fp-offset-table thead th {
    color: var(--t-lo, #4a5568);
    font-weight: 600;
    text-align: left;
    padding: 3px 6px;
    border-bottom: 1px solid var(--bd, #1e2230);
    text-transform: uppercase;
    letter-spacing: 0.05em;
    font-size: 10px;
  }

  #fp-offset-table tbody td {
    padding: 3px 6px;
    border-bottom: 1px solid rgba(30,34,48,0.5);
    color: var(--t-hi, #e2e8f0);
  }

  #fp-offset-table tbody tr:last-child td { border-bottom: none; }

  .fp-sysid-cell {
    color: var(--cyan, #67e8f9);
    font-weight: 600;
  }

  .fp-leader-badge {
    display: inline-block;
    font-size: 9px;
    padding: 1px 4px;
    border-radius: 3px;
    background: rgba(103,232,249,0.15);
    color: var(--cyan, #67e8f9);
    margin-left: 4px;
    vertical-align: middle;
  }

  /* Toast */
  .fp-toast {
    position: fixed;
    bottom: 24px;
    left: 50%;
    transform: translateX(-50%) translateY(20px);
    background: var(--bg-raised, #131620);
    border: 1px solid var(--bd, #1e2230);
    border-radius: 6px;
    padding: 8px 18px;
    font-size: 12px;
    color: var(--t-hi, #e2e8f0);
    opacity: 0;
    pointer-events: none;
    transition: opacity 0.2s, transform 0.2s;
    z-index: 9999;
    white-space: nowrap;
  }

  .fp-toast.show {
    opacity: 1;
    transform: translateX(-50%) translateY(0);
  }

  .fp-toast.success { border-color: var(--green, #4ade80); color: var(--green, #4ade80); }
  .fp-toast.error   { border-color: var(--red, #f87171);   color: var(--red, #f87171); }

  /* Empty state */
  .fp-empty {
    text-align: center;
    color: var(--t-lo, #4a5568);
    font-size: 11px;
    padding: 8px 0;
  }
</style>

<div id="formation-panel">
  <h3>Formation Planner</h3>

  <!-- Shape selector -->
  <div class="fp-shape-row" id="fp-shape-row">
    <button class="fp-shape-btn active" data-shape="LINE">LINE</button>
    <button class="fp-shape-btn" data-shape="V-FORMATION">V-FORM</button>
    <button class="fp-shape-btn" data-shape="GRID">GRID</button>
    <button class="fp-shape-btn" data-shape="STAGGER">STAGGER</button>
  </div>

  <!-- Controls -->
  <div class="fp-controls">
    <div class="fp-row">
      <span class="fp-label">Leader</span>
      <select class="fp-select" id="fp-leader-select">
        <option value="">— none selected —</option>
      </select>
    </div>
    <div class="fp-row">
      <span class="fp-label">Spacing</span>
      <input class="fp-input" id="fp-spacing" type="number" min="2" max="500" step="1" value="10">
      <span class="fp-unit">m</span>
    </div>
    <div class="fp-row">
      <span class="fp-label">Heading</span>
      <input class="fp-input" id="fp-heading" type="number" min="0" max="359" step="1" value="0">
      <span class="fp-unit">°</span>
    </div>
  </div>

  <!-- SVG Preview -->
  <div class="fp-preview-wrap">
    <span class="fp-preview-label">Preview</span>
    <svg id="fp-svg-preview" viewBox="0 0 260 180" xmlns="http://www.w3.org/2000/svg">
      <text x="130" y="95" text-anchor="middle" fill="#4a5568" font-size="11" font-family="JetBrains Mono, monospace">No vehicles</text>
    </svg>
  </div>

  <!-- Action buttons -->
  <div class="fp-actions">
    <button class="fp-btn fp-btn-apply" id="fp-apply-btn">Apply Offsets</button>
    <button class="fp-btn fp-btn-reset" id="fp-reset-btn">Reset</button>
  </div>

  <!-- Offset table -->
  <div class="fp-table-wrap">
    <span class="fp-table-label">Computed Offsets</span>
    <table id="fp-offset-table">
      <thead>
        <tr>
          <th>SysID</th>
          <th>dx (E) m</th>
          <th>dy (N) m</th>
        </tr>
      </thead>
      <tbody id="fp-offset-tbody">
        <tr><td colspan="3" class="fp-empty">Press Apply to compute</td></tr>
      </tbody>
    </table>
  </div>
</div>

<!-- Toast -->
<div class="fp-toast" id="fp-toast"></div>
`;
}

// ─── MATH ────────────────────────────────────────────────────────────────────

/**
 * Compute raw (dx_m, dy_m) offsets in local frame before heading rotation.
 * dy_m = "forward", dx_m = "right"
 * Returns array of {dx_m, dy_m} indexed by position (0 = leader).
 */
function computeRawOffsets(shape, n, spacing) {
  const offsets = [];

  switch (shape) {
    case 'LINE': {
      // Index 0 = leader (0,0)
      // Index 1 = right (+spacing, 0), Index 2 = left (-spacing, 0)
      // Index 3 = right (+2*spacing, 0), Index 4 = left (-2*spacing, 0) …
      for (let i = 0; i < n; i++) {
        if (i === 0) {
          offsets.push({ dx_m: 0, dy_m: 0 });
        } else {
          const rank = Math.ceil(i / 2);
          const sign = (i % 2 === 1) ? 1 : -1;
          offsets.push({ dx_m: sign * rank * spacing, dy_m: 0 });
        }
      }
      break;
    }

    case 'V-FORMATION': {
      // Leader at front (dy_m = 0)
      // Pair k (1-indexed): left at (-k*spacing, -k*spacing*0.6)
      //                     right at (+k*spacing, -k*spacing*0.6)
      offsets.push({ dx_m: 0, dy_m: 0 });
      let k = 1;
      let placed = 1;
      while (placed < n) {
        if (placed < n) { offsets.push({ dx_m: -k * spacing, dy_m: -k * spacing * 0.6 }); placed++; }
        if (placed < n) { offsets.push({ dx_m:  k * spacing, dy_m: -k * spacing * 0.6 }); placed++; }
        k++;
      }
      break;
    }

    case 'GRID': {
      // Find rows × cols closest to square, centered on leader
      const cols = Math.ceil(Math.sqrt(n));
      const rows = Math.ceil(n / cols);
      const cx = (cols - 1) / 2;
      const cy = (rows - 1) / 2;
      // Fill row-major, leader = index 0 maps to center cell (nearest to center)
      const cells = [];
      for (let r = 0; r < rows; r++) {
        for (let c = 0; c < cols; c++) {
          if (cells.length < n) {
            cells.push({ dx_m: (c - cx) * spacing, dy_m: (cy - r) * spacing });
          }
        }
      }
      // Put leader cell (0,0) first — find closest to center
      let leaderIdx = 0;
      let minDist = Infinity;
      cells.forEach((cell, i) => {
        const d = cell.dx_m * cell.dx_m + cell.dy_m * cell.dy_m;
        if (d < minDist) { minDist = d; leaderIdx = i; }
      });
      // Swap leader to index 0
      const tmp = cells[0];
      cells[0] = cells[leaderIdx];
      cells[leaderIdx] = tmp;
      offsets.push(...cells);
      break;
    }

    case 'STAGGER': {
      // Vehicles at (i*spacing, alternate ±spacing*0.3) staggered row
      // Index 0 = leader at (0, 0)
      for (let i = 0; i < n; i++) {
        if (i === 0) {
          offsets.push({ dx_m: 0, dy_m: 0 });
        } else {
          const sign = (i % 2 === 1) ? 1 : -1;
          offsets.push({ dx_m: i * spacing, dy_m: sign * spacing * 0.3 });
        }
      }
      break;
    }

    default:
      for (let i = 0; i < n; i++) offsets.push({ dx_m: 0, dy_m: 0 });
  }

  return offsets;
}

/**
 * Rotate offsets by heading (degrees, 0=North, 90=East).
 * Returns {dx_m: east_m, dy_m: north_m}
 */
function rotateOffset(dx_m, dy_m, headingDeg) {
  const rad = (headingDeg * Math.PI) / 180;
  const east_m  = dx_m * Math.cos(rad) - dy_m * Math.sin(rad);
  const north_m = dx_m * Math.sin(rad) + dy_m * Math.cos(rad);
  return { dx_m: east_m, dy_m: north_m };
}

/**
 * Compute final offsets keyed by sysid string.
 * @param {string[]} sysids  — ordered array, sysids[0] = leader
 * @param {string}   shape
 * @param {number}   spacing
 * @param {number}   headingDeg
 * @returns {Object} { [sysid]: {dx_m, dy_m} }
 */
function computeOffsets(sysids, shape, spacing, headingDeg) {
  const n = sysids.length;
  const raw = computeRawOffsets(shape, n, spacing);
  const result = {};
  sysids.forEach((sid, i) => {
    const r = rotateOffset(raw[i].dx_m, raw[i].dy_m, headingDeg);
    result[String(sid)] = { dx_m: r.dx_m, dy_m: r.dy_m };
  });
  return result;
}

// ─── SVG PREVIEW ─────────────────────────────────────────────────────────────

function renderPreview(svg, sysids, shape, spacing, headingDeg, leaderSysid) {
  svg.innerHTML = '';

  const W = 260, H = 180, PAD = 28;

  if (!sysids || sysids.length === 0) {
    const t = document.createElementNS('http://www.w3.org/2000/svg', 'text');
    t.setAttribute('x', W / 2); t.setAttribute('y', H / 2);
    t.setAttribute('text-anchor', 'middle');
    t.setAttribute('fill', '#4a5568');
    t.setAttribute('font-size', '11');
    t.setAttribute('font-family', 'JetBrains Mono, monospace');
    t.textContent = 'No vehicles';
    svg.appendChild(t);
    return;
  }

  // Build ordered sysid list with leader first
  const ordered = buildOrderedSysids(sysids, leaderSysid);
  const n = ordered.length;
  const raw = computeRawOffsets(shape, n, spacing);
  const rotated = raw.map(o => rotateOffset(o.dx_m, o.dy_m, headingDeg));

  // Compute bounding box for scaling
  const xs = rotated.map(p => p.dx_m);
  const ys = rotated.map(p => p.dy_m);
  const minX = Math.min(...xs), maxX = Math.max(...xs);
  const minY = Math.min(...ys), maxY = Math.max(...ys);
  const rangeX = maxX - minX || 1;
  const rangeY = maxY - minY || 1;
  const scale = Math.min((W - PAD * 2) / rangeX, (H - PAD * 2) / rangeY);
  const safeScale = Math.min(scale, 18); // max dot spread
  const midX = (minX + maxX) / 2;
  const midY = (minY + maxY) / 2;

  const toSVG = (dx, dy) => ({
    x: W / 2 + (dx - midX) * safeScale,
    y: H / 2 - (dy - midY) * safeScale, // SVG y inverted
  });

  // Draw heading arrow (small compass rose)
  drawHeadingArrow(svg, headingDeg, W, H);

  // Draw vehicle dots
  rotated.forEach((pos, i) => {
    const sid = ordered[i];
    const isLeader = String(sid) === String(leaderSysid);
    const { x, y } = toSVG(pos.dx_m, pos.dy_m);

    // Circle
    const circle = document.createElementNS('http://www.w3.org/2000/svg', 'circle');
    circle.setAttribute('cx', x.toFixed(1));
    circle.setAttribute('cy', y.toFixed(1));
    circle.setAttribute('r', isLeader ? 7 : 5);
    circle.setAttribute('fill', isLeader ? '#67e8f9' : '#e2e8f0');
    circle.setAttribute('stroke', isLeader ? '#0b0d11' : '#1e2230');
    circle.setAttribute('stroke-width', '1.5');
    svg.appendChild(circle);

    // Label
    const label = document.createElementNS('http://www.w3.org/2000/svg', 'text');
    label.setAttribute('x', (x + 9).toFixed(1));
    label.setAttribute('y', (y + 4).toFixed(1));
    label.setAttribute('fill', isLeader ? '#67e8f9' : '#94a3b8');
    label.setAttribute('font-size', '9');
    label.setAttribute('font-family', 'JetBrains Mono, monospace');
    label.textContent = String(sid);
    svg.appendChild(label);
  });
}

function drawHeadingArrow(svg, headingDeg, W, H) {
  // Small north arrow in top-right corner
  const cx = W - 18, cy = 18, len = 10;
  const rad = (headingDeg * Math.PI) / 180;
  const tx = cx + len * Math.sin(rad);
  const ty = cy - len * Math.cos(rad);

  const line = document.createElementNS('http://www.w3.org/2000/svg', 'line');
  line.setAttribute('x1', cx); line.setAttribute('y1', cy);
  line.setAttribute('x2', tx); line.setAttribute('y2', ty);
  line.setAttribute('stroke', '#f59e0b');
  line.setAttribute('stroke-width', '2');
  line.setAttribute('marker-end', 'url(#fp-arrow)');
  svg.appendChild(line);

  // Define arrowhead marker if not already there
  if (!svg.querySelector('#fp-arrow')) {
    const defs = document.createElementNS('http://www.w3.org/2000/svg', 'defs');
    defs.innerHTML = `
      <marker id="fp-arrow" markerWidth="6" markerHeight="6" refX="3" refY="3" orient="auto">
        <path d="M0,0 L0,6 L6,3 z" fill="#f59e0b"/>
      </marker>`;
    svg.insertBefore(defs, svg.firstChild);
  }

  const lbl = document.createElementNS('http://www.w3.org/2000/svg', 'text');
  lbl.setAttribute('x', cx);
  lbl.setAttribute('y', cy + 16);
  lbl.setAttribute('text-anchor', 'middle');
  lbl.setAttribute('fill', '#4a5568');
  lbl.setAttribute('font-size', '8');
  lbl.setAttribute('font-family', 'JetBrains Mono, monospace');
  lbl.textContent = `${headingDeg}°`;
  svg.appendChild(lbl);
}

// ─── HELPERS ─────────────────────────────────────────────────────────────────

function buildOrderedSysids(allSysids, leaderSysid) {
  const leaderStr = String(leaderSysid);
  const rest = allSysids.filter(s => String(s) !== leaderStr);
  // Sort remaining numerically for consistency
  rest.sort((a, b) => Number(a) - Number(b));
  return leaderSysid ? [leaderStr, ...rest] : [...allSysids].sort((a, b) => Number(a) - Number(b));
}

let _toastTimer = null;

function showToast(msg, type = 'success') {
  const toast = document.getElementById('fp-toast');
  if (!toast) return;
  toast.textContent = msg;
  toast.className = `fp-toast ${type}`;
  // Force reflow
  void toast.offsetWidth;
  toast.classList.add('show');
  clearTimeout(_toastTimer);
  _toastTimer = setTimeout(() => toast.classList.remove('show'), 2800);
}

function fmt(v) { return v.toFixed(1); }

// ─── INIT ─────────────────────────────────────────────────────────────────────

export function initFormation(store, _apiBase) {
  // State
  let selectedShape = 'LINE';
  let lastOffsets = null; // { [sysid]: {dx_m, dy_m} }

  // DOM refs (lazy — panel may not be in DOM yet; we bind after first render)
  const getEl = (id) => document.getElementById(id);

  // ── Leader select ──────────────────────────────────────────────────────────
  function updateLeaderSelect() {
    const sel = getEl('fp-leader-select');
    if (!sel) return;

    const vehicles = store.vehicles || {};
    const sysids = Object.keys(vehicles).sort((a, b) => Number(a) - Number(b));
    const prev = sel.value;

    // Rebuild options
    sel.innerHTML = '<option value="">— auto (first) —</option>';
    sysids.forEach(sid => {
      const opt = document.createElement('option');
      opt.value = sid;
      opt.textContent = `SysID ${sid}`;
      sel.appendChild(opt);
    });

    // Restore selection if still valid
    if (prev && sysids.includes(prev)) {
      sel.value = prev;
    } else if (sysids.length > 0) {
      sel.value = sysids[0];
    }
  }

  // ── Collect current form state ─────────────────────────────────────────────
  function getState() {
    const spacing = Math.max(2, Math.min(500, parseFloat(getEl('fp-spacing')?.value) || 10));
    const heading = ((parseFloat(getEl('fp-heading')?.value) || 0) % 360 + 360) % 360;
    const leaderSysid = getEl('fp-leader-select')?.value || null;

    const vehicles = store.vehicles || {};
    const allSysids = Object.keys(vehicles).sort((a, b) => Number(a) - Number(b));
    const ordered = buildOrderedSysids(allSysids, leaderSysid);

    return { spacing, heading, leaderSysid, ordered };
  }

  // ── SVG preview refresh ────────────────────────────────────────────────────
  function refreshPreview() {
    const svg = getEl('fp-svg-preview');
    if (!svg) return;
    const { spacing, heading, leaderSysid, ordered } = getState();
    renderPreview(svg, ordered, selectedShape, spacing, heading, leaderSysid || ordered[0]);
  }

  // ── Offset table ───────────────────────────────────────────────────────────
  function renderOffsetTable(offsets, leaderSysid) {
    const tbody = getEl('fp-offset-tbody');
    if (!tbody) return;

    if (!offsets || Object.keys(offsets).length === 0) {
      tbody.innerHTML = '<tr><td colspan="3" class="fp-empty">Press Apply to compute</td></tr>';
      return;
    }

    const rows = Object.entries(offsets)
      .sort(([a], [b]) => Number(a) - Number(b))
      .map(([sid, { dx_m, dy_m }]) => {
        const isLeader = String(sid) === String(leaderSysid);
        return `<tr>
          <td class="fp-sysid-cell">${sid}${isLeader ? '<span class="fp-leader-badge">LDR</span>' : ''}</td>
          <td>${fmt(dx_m)}</td>
          <td>${fmt(dy_m)}</td>
        </tr>`;
      }).join('');

    tbody.innerHTML = rows;
  }

  // ── Apply offsets ──────────────────────────────────────────────────────────
  function applyOffsets() {
    const { spacing, heading, leaderSysid, ordered } = getState();

    if (ordered.length === 0) {
      showToast('No vehicles connected', 'error');
      return;
    }

    const effectiveLeader = leaderSysid || ordered[0];
    const offsets = computeOffsets(ordered, selectedShape, spacing, heading);

    if (typeof window._swarmSetOffsets === 'function') {
      window._swarmSetOffsets(offsets);
      lastOffsets = offsets;
      renderOffsetTable(offsets, effectiveLeader);
      showToast(`${selectedShape} offsets applied to ${ordered.length} vehicle${ordered.length !== 1 ? 's' : ''}`, 'success');
    } else {
      showToast('swarm offsets API not available', 'error');
    }
  }

  // ── Reset offsets ──────────────────────────────────────────────────────────
  function resetOffsets() {
    if (typeof window._swarmSetOffsets === 'function') {
      window._swarmSetOffsets({});
      lastOffsets = null;
      renderOffsetTable(null, null);
      showToast('Formation offsets cleared', 'success');
    } else {
      showToast('swarm offsets API not available', 'error');
    }
  }

  // ── Wire events ────────────────────────────────────────────────────────────
  function wireEvents() {
    // Shape buttons
    const shapeRow = getEl('fp-shape-row');
    if (shapeRow) {
      shapeRow.addEventListener('click', (e) => {
        const btn = e.target.closest('.fp-shape-btn');
        if (!btn) return;
        shapeRow.querySelectorAll('.fp-shape-btn').forEach(b => b.classList.remove('active'));
        btn.classList.add('active');
        selectedShape = btn.dataset.shape;
        refreshPreview();
      });
    }

    // Spacing & heading inputs
    ['fp-spacing', 'fp-heading'].forEach(id => {
      const el = getEl(id);
      if (el) el.addEventListener('input', refreshPreview);
    });

    // Leader select
    const leaderSel = getEl('fp-leader-select');
    if (leaderSel) leaderSel.addEventListener('change', refreshPreview);

    // Buttons
    const applyBtn = getEl('fp-apply-btn');
    if (applyBtn) applyBtn.addEventListener('click', applyOffsets);

    const resetBtn = getEl('fp-reset-btn');
    if (resetBtn) resetBtn.addEventListener('click', resetOffsets);
  }

  // ── Store subscription ─────────────────────────────────────────────────────
  function onStoreUpdate() {
    updateLeaderSelect();
    refreshPreview();
    // If offsets were previously applied, re-render table with updated sysid set
    if (lastOffsets) {
      const { leaderSysid } = getState();
      renderOffsetTable(lastOffsets, leaderSysid || getState().ordered[0]);
    }
  }

  // Poll or subscribe to store updates
  // Prefer store.subscribe if available, otherwise poll
  if (typeof store.subscribe === 'function') {
    store.subscribe(onStoreUpdate);
  } else {
    // Fallback polling
    setInterval(onStoreUpdate, 500);
  }

  // ── Bootstrap ──────────────────────────────────────────────────────────────
  // Panel may be injected into DOM asynchronously; retry until ready
  let _bootAttempts = 0;
  function boot() {
    if (!getEl('formation-panel')) {
      if (_bootAttempts++ < 40) setTimeout(boot, 100); // wait up to 4 s
      return;
    }
    wireEvents();
    updateLeaderSelect();
    refreshPreview();
  }

  // If DOM is already ready, boot immediately; otherwise wait
  if (document.readyState === 'loading') {
    document.addEventListener('DOMContentLoaded', boot);
  } else {
    boot();
  }
}
