/**
 * charts.js — Rolling telemetry charts panel (Phase 3, Subagent 1)
 *
 * Exports:
 *   getChartsHTML()         → HTML string for the charts panel
 *   initCharts()            → instantiates Chart.js instances after HTML is in the DOM
 *   onTelemetryCharts(state)→ called each telemetry tick; pushes data, trims old points
 */

// ─── Constants ───────────────────────────────────────────────────────────────

const MAX_POINTS   = 600;   // 10 Hz × 60 s
const WINDOW_MS    = 60_000; // 60-second rolling window

// Design tokens (mirrors gcs.css — monochrome dark)
const C = {
  bgPanel  : '#131313',
  bgRaised : '#1c1c1c',
  bd       : '#262626',
  tHi      : '#e2e2e2',
  tMid     : '#6b7280',
  cyan     : '#b0bcc8',
  green    : '#4ade80',
  amber    : '#f59e0b',
  red      : '#f87171',
};

// Chart definitions — order determines render order (top → bottom)
const CHART_DEFS = [
  {
    id      : 'chart-alt',
    label   : 'Altitude',
    unit    : 'm',
    color   : C.cyan,
    getValue: s => s?.position?.alt_rel_m,
  },
  {
    id      : 'chart-airspeed',
    label   : 'Airspeed',
    unit    : 'm/s',
    color   : C.green,
    getValue: s => s?.vfr_hud?.airspeed_ms,
  },
  {
    id      : 'chart-groundspeed',
    label   : 'Groundspeed',
    unit    : 'm/s',
    color   : C.amber,
    getValue: s => s?.vfr_hud?.groundspeed_ms,
  },
  {
    id      : 'chart-batt',
    label   : 'Battery',
    unit    : 'V',
    color   : C.red,
    getValue: s => s?.battery?.voltage_v,
  },
  {
    id      : 'chart-vspeed',
    label   : 'Vert Speed',
    unit    : 'm/s',
    color   : '#a78bfa', // purple — distinct from the rest
    getValue: s => s?.vfr_hud?.climb_ms,
  },
];

// ─── State ────────────────────────────────────────────────────────────────────

/**
 * Per-chart runtime state:
 *   { chart: Chart, timestamps: number[], valueEl: HTMLElement }
 */
const _state = new Map(); // id → { chart, timestamps, valueEl }
let _resizeObserver = null; // ResizeObserver reference for cleanup

// ─── HTML ─────────────────────────────────────────────────────────────────────

/**
 * Returns the HTML string for the charts panel.
 * Each chart is a compact block: header row + canvas.
 */
export function getChartsHTML() {
  const blocks = CHART_DEFS.map(def => /* html */`
    <div class="chart-block" data-chart-id="${def.id}">
      <div class="chart-header">
        <span class="chart-label" style="color:${def.color}">${def.label}</span>
        <span class="chart-value" id="${def.id}-value" style="color:${C.tHi}">—</span>
      </div>
      <div class="chart-canvas-wrap">
        <canvas id="${def.id}"></canvas>
      </div>
    </div>
  `).join('');

  return /* html */`
    <div id="charts-container">
      <style>
        #charts-container {
          display: flex;
          flex-direction: column;
          gap: 6px;
          padding: 8px;
          background: ${C.bgPanel};
          box-sizing: border-box;
          width: 100%;
        }
        #charts-container .chart-block {
          background: ${C.bgRaised};
          border: 1px solid ${C.bd};
          border-radius: 4px;
          padding: 4px 8px 6px;
          box-sizing: border-box;
        }
        #charts-container .chart-header {
          display: flex;
          justify-content: space-between;
          align-items: baseline;
          margin-bottom: 2px;
        }
        #charts-container .chart-label {
          font-size: 10px;
          font-weight: 600;
          letter-spacing: 0.05em;
          text-transform: uppercase;
        }
        #charts-container .chart-value {
          font-size: 11px;
          font-variant-numeric: tabular-nums;
          font-weight: 500;
        }
        #charts-container .chart-canvas-wrap {
          position: relative;
          height: 84px;
        }
        #charts-container canvas {
          display: block;
          width: 100% !important;
          height: 100% !important;
        }
      </style>
      ${blocks}
    </div>
  `;
}

// ─── Chart.js helpers ─────────────────────────────────────────────────────────

/**
 * Build a Chart.js config for a single rolling time-series line.
 */
function buildChartConfig(def) {
  return {
    type: 'line',
    data: {
      labels  : [],
      datasets: [
        {
          data           : [],
          borderColor    : def.color,
          borderWidth    : 1.5,
          pointRadius    : 0,
          pointHoverRadius: 3,
          tension        : 0.3,
          fill           : false,
        },
      ],
    },
    options: {
      animation  : false,
      responsive : true,
      maintainAspectRatio: false,
      layout: {
        padding: { top: 2, right: 4, bottom: 2, left: 4 },
      },
      plugins: {
        legend: { display: false },
        tooltip: {
          enabled   : true,
          mode      : 'nearest',
          intersect : false,
          callbacks : {
            label: ctx => `${ctx.parsed.y.toFixed(2)} ${def.unit}`,
          },
          backgroundColor: C.bgRaised,
          borderColor    : C.bd,
          borderWidth    : 1,
          titleColor     : C.tMid,
          bodyColor      : C.tHi,
          padding        : 6,
        },
      },
      scales: {
        x: {
          type  : 'category',
          ticks : {
            color    : C.tMid,
            font     : { size: 9 },
            maxTicksLimit: 7,
            maxRotation : 0,
          },
          grid: {
            color      : C.bd,
            lineWidth  : 0.5,
            drawBorder : false,
          },
        },
        y: {
          ticks: {
            color    : C.tMid,
            font     : { size: 9 },
            maxTicksLimit: 4,
          },
          grid: {
            color      : C.bd,
            lineWidth  : 0.5,
            drawBorder : false,
          },
        },
      },
    },
  };
}

// ─── Public API ───────────────────────────────────────────────────────────────

/**
 * Instantiate Chart.js instances.
 * Must be called AFTER getChartsHTML() output has been injected into the DOM.
 *
 * Handles the case where the pane starts hidden (inside module-pool or a closed
 * panel) — a ResizeObserver forces chart.resize() the moment the container
 * becomes visible and gets real pixel dimensions.
 */
export function initCharts() {
  if (typeof Chart === 'undefined') {
    console.error('[charts] Chart.js is not loaded. Make sure the CDN script is present.');
    return;
  }

  // Register all built-in Chart.js components (v3/v4 tree-shaking compat)
  try {
    Chart.register(...Chart.registerables);
  } catch (e) {
    // Already registered — safe to ignore
  }

  // Destroy any previous chart instances + observer to prevent leaks on re-init
  destroyCharts();

  for (const def of CHART_DEFS) {
    const canvas = document.getElementById(def.id);
    if (!canvas) {
      console.warn(`[charts] Canvas not found: #${def.id}`);
      continue;
    }

    const valueEl = document.getElementById(`${def.id}-value`);
    const chart   = new Chart(canvas, buildChartConfig(def));

    _state.set(def.id, {
      chart,
      timestamps: [],
      valueEl,
    });
  }

  // ── ResizeObserver: force charts to adopt correct size the first time the
  //    panel containing them transitions from hidden (pool / closed panel) to
  //    visible.  Chart.js v4's own observer fires on the canvas parent, but
  //    may miss the transition when the entire ancestor subtree was display:none.
  const container = document.getElementById('charts-container');
  if (container && window.ResizeObserver) {
    let _prevW = 0;
    _resizeObserver = new ResizeObserver(() => {
      const w = container.offsetWidth;
      if (w > 0 && w !== _prevW) {
        _prevW = w;
        for (const { chart } of _state.values()) {
          try { chart.resize(); } catch (_) {}
        }
      }
    });
    _resizeObserver.observe(container);
  }
}

/**
 * Push a new telemetry tick into all charts.
 * Trims data points older than WINDOW_MS (60 s).
 *
 * @param {object|null} state — selected vehicle telemetry state from store
 */
export function onTelemetryCharts(state) {
  if (!state) return;
  if (_state.size === 0) return; // charts not yet initialised

  const now = Date.now();

  for (const def of CHART_DEFS) {
    const entry = _state.get(def.id);
    if (!entry) continue;

    const { chart, timestamps, valueEl } = entry;

    // Extract value — may be undefined/null if telemetry field absent
    const raw = def.getValue(state);
    const value = (raw != null && isFinite(raw)) ? raw : null;

    // Push new point
    timestamps.push(now);
    chart.data.datasets[0].data.push(value);

    // Build a human-readable label: seconds ago (e.g. "−58s"), oldest on left
    // We'll regenerate all labels after trimming for accuracy
    chart.data.labels.push('');

    // Enforce MAX_POINTS hard cap first
    while (timestamps.length > MAX_POINTS) {
      timestamps.shift();
      chart.data.datasets[0].data.shift();
      chart.data.labels.shift();
    }

    // Trim points outside the 60-second window
    const cutoff = now - WINDOW_MS;
    while (timestamps.length > 0 && timestamps[0] < cutoff) {
      timestamps.shift();
      chart.data.datasets[0].data.shift();
      chart.data.labels.shift();
    }

    // Rebuild x-axis labels as "seconds ago" relative to the most recent point
    const len = timestamps.length;
    if (len > 0) {
      const newest = timestamps[len - 1];
      const newLabels = timestamps.map(ts => {
        const ago = Math.round((newest - ts) / 1000);
        return ago === 0 ? 'now' : `−${ago}s`;
      });
      // Mutate in-place — Chart.js holds a reference to the original labels array
      chart.data.labels.length = 0;
      for (let i = 0; i < newLabels.length; i++) chart.data.labels.push(newLabels[i]);
    }

    // Update the current-value readout
    if (valueEl) {
      if (value != null) {
        valueEl.textContent = `${value.toFixed(1)} ${def.unit}`;
      } else {
        valueEl.textContent = '—';
      }
    }

    // Re-render without animation
    try {
      chart.update('none');
    } catch (e) {
      console.warn(`[charts] chart.update failed for ${def.id}:`, e);
    }
  }
}

/**
 * Destroy all Chart.js instances (call on panel teardown to free memory).
 */
export function destroyCharts() {
  for (const { chart } of _state.values()) {
    try { chart.destroy(); } catch (_) { /* ignore */ }
  }
  _state.clear();
  if (_resizeObserver) {
    _resizeObserver.disconnect();
    _resizeObserver = null;
  }
}
