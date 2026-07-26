/* ═══════════════════════════════════════════════════════════════════════
   calibration.js — Multi-step Preflight Calibration Wizard
   Phase 2 · Subagent 4
   ═══════════════════════════════════════════════════════════════════════ */

/* ═══════ WIZARD STEPS ══════════════════════════════════════════════════ */

const STEPS = [
  {
    type:  'accel',
    title: 'Accelerometer',
    icon:  '📐',
    desc:  'Place the vehicle level on a flat surface. Hold still during calibration.',
    cmd:   'accel',
  },
  {
    type:  'compass',
    title: 'Compass',
    icon:  '🧭',
    desc:  'Rotate the vehicle slowly through all axes (yaw, pitch, roll) until complete.',
    cmd:   'compass',
  },
  {
    type:  'rc',
    title: 'RC / Radio',
    icon:  '📡',
    desc:  'Move all sticks on your transmitter to full extents when prompted.',
    cmd:   'rc',
  },
  {
    type:  'esc',
    title: 'ESC / Motors',
    icon:  '⚡',
    desc:  '⚠ Remove propellers first. Vehicle will be armed briefly during ESC cal.',
    cmd:   'esc',
  },
];

/* ═══════ STATE ══════════════════════════════════════════════════════════ */

let _apiBase   = '';
let _stepIdx   = 0;       // currently active step
let _busy      = false;
let _logLines  = [];      // progress messages from STATUSTEXT

/* ═══════ HTML ══════════════════════════════════════════════════════════ */

export function getCalibrationHTML() {
  const stepButtons = STEPS.map((s, i) => `
<button class="cal-step-btn${i === 0 ? ' active' : ''}" data-step="${i}"
        style="display:flex;flex-direction:column;align-items:center;gap:2px;
               flex:1;padding:6px 4px;
               background:${i === 0 ? 'rgba(176,188,200,0.10)' : 'transparent'};
               border:1px solid ${i === 0 ? 'var(--cyan)' : 'var(--bd)'};
               border-radius:3px;cursor:pointer;transition:all 0.15s;">
  <span style="font-size:16px;line-height:1;">${s.icon}</span>
  <span style="font-size:8px;color:var(--t-lo);font-weight:600;
               letter-spacing:.04em;white-space:nowrap;">${s.title}</span>
</button>`).join('');

  return `
<div class="panel" id="panel-calibration">
  <div class="panel-header">
    <span class="panel-indicator" style="background:var(--amber)"></span>
    <span class="panel-title">Calibration</span>
    <span id="cal-step-badge" style="margin-left:auto;font-size:9px;color:var(--t-lo);
          font-family:var(--font-mono);">Step 1/${STEPS.length}</span>
  </div>
  <div class="panel-body" style="padding:4px 0;">

    <!-- Step selector (tab row) -->
    <div style="display:flex;gap:3px;padding:4px 8px 6px;">
      ${stepButtons}
    </div>

    <!-- Step content -->
    <div id="cal-step-content" style="padding:0 8px 4px;">
      <div style="font-size:11px;font-weight:700;color:var(--t-hi);margin-bottom:4px;" id="cal-step-title">
        ${STEPS[0].icon} ${STEPS[0].title}
      </div>
      <div style="font-size:10px;color:var(--t-mid);line-height:1.4;margin-bottom:6px;" id="cal-step-desc">
        ${STEPS[0].desc}
      </div>
    </div>

    <!-- Progress bar -->
    <div style="padding:0 8px;margin-bottom:4px;">
      <div style="height:4px;background:var(--bg-raised);border-radius:2px;overflow:hidden;">
        <div id="cal-progress-bar"
             style="height:100%;width:0%;background:var(--cyan);transition:width 0.3s;border-radius:2px;"></div>
      </div>
    </div>

    <!-- Action button -->
    <div style="padding:0 8px 6px;display:flex;gap:6px;align-items:center;">
      <button class="btn btn-accent" id="btn-cal-start"
              style="flex:1;font-size:10px;padding:4px;">
        ▶ Start Calibration
      </button>
      <button class="btn" id="btn-cal-cancel" style="font-size:10px;padding:4px;display:none;">
        ✕ Cancel
      </button>
    </div>

    <!-- Status / log -->
    <div id="cal-status"
         style="padding:2px 8px;font-size:9px;color:var(--t-lo);min-height:14px;"></div>

    <!-- STATUSTEXT log -->
    <div id="cal-log"
         style="max-height:80px;overflow-y:auto;
                border-top:1px solid var(--bd-lo);
                padding:4px 8px;
                font-family:var(--font-mono);font-size:9px;
                color:var(--t-mid);">
    </div>

  </div>
</div>`;
}

/* ═══════ INIT ══════════════════════════════════════════════════════════ */

export function initCalibration(apiBase) {
  _apiBase = apiBase;

  // Step tabs
  document.querySelectorAll('.cal-step-btn').forEach(btn => {
    btn.addEventListener('click', () => {
      if (_busy) return;
      _setStep(parseInt(btn.dataset.step, 10));
    });
  });

  // Start button
  document.getElementById('btn-cal-start')
    ?.addEventListener('click', _startCalibration);

  // Cancel (just resets UI — actual FC calibration continues until done)
  document.getElementById('btn-cal-cancel')?.addEventListener('click', () => {
    _busy = false;
    _setStatus('Cancelled (vehicle calibration may still be running).');
    _setProgress(0);
    _showCancelBtn(false);
  });
}

/**
 * Feed STATUSTEXT messages from the WebSocket into the calibration log.
 * Called by the wiring pass in app.js when a STATUSTEXT-like state arrives.
 */
export function onCalibrationStatusText(text) {
  if (!text) return;
  const lower = text.toLowerCase();
  // Only log calibration-related messages
  if (!lower.includes('cal') && !lower.includes('progress') && !lower.includes('bar') && !lower.includes('hold')) return;

  _logLines.unshift(`${_now()} ${text}`);
  if (_logLines.length > 20) _logLines.pop();
  _renderLog();

  // Simple progress parsing (ArduPilot sends "Calibrating…bar X %" style messages)
  const pctMatch = text.match(/(\d{1,3})\s*%/);
  if (pctMatch) {
    _setProgress(parseInt(pctMatch[1], 10));
  }
  // Detect completion
  if (lower.includes('calibrat') && (lower.includes('complete') || lower.includes('success'))) {
    _setProgress(100);
    _setStatus(`✓ ${STEPS[_stepIdx].title} calibration complete.`, 'var(--green)');
    _busy = false;
    _showCancelBtn(false);
    // Auto-advance to next step after 1.5 s
    setTimeout(() => {
      if (_stepIdx < STEPS.length - 1) _setStep(_stepIdx + 1);
    }, 1500);
  }
  if (lower.includes('fail') || lower.includes('error')) {
    _setStatus(`✗ Calibration failed: ${text}`, 'var(--red)');
    _setProgress(0);
    _busy = false;
    _showCancelBtn(false);
  }
}

/* ═══════ ACTIONS ═══════════════════════════════════════════════════════ */

async function _startCalibration() {
  if (_busy) return;
  _busy = true;
  _logLines = [];
  _renderLog();
  _setProgress(5);    // show "started"
  _showCancelBtn(true);

  const step = STEPS[_stepIdx];
  _setStatus(`Starting ${step.title} calibration…`, 'var(--amber)');

  try {
    const res  = await fetch(`${_apiBase}/cmd/calibrate`, {
      method:  'POST',
      headers: { 'Content-Type': 'application/json' },
      body:    JSON.stringify({ type: step.cmd }),
    });
    if (!res.ok) {
      const errText = await res.text().catch(() => `HTTP ${res.status}`);
      _setStatus(`Error: ${errText}`, 'var(--red)');
      _setProgress(0);
      _busy = false;
      _showCancelBtn(false);
      return;
    }
    const data = await res.json();
    if (data.result === 'ok') {
      _setStatus(`${step.title} calibration running — follow vehicle instructions.`, 'var(--cyan)');
    } else {
      _setStatus(`Error: ${data.error || data.detail || 'Unknown error'}`, 'var(--red)');
      _setProgress(0);
      _busy = false;
      _showCancelBtn(false);
    }
  } catch (err) {
    _setStatus(`Network error: ${err.message}`, 'var(--red)');
    _setProgress(0);
    _busy = false;
    _showCancelBtn(false);
  }
}

/* ═══════ STEP NAVIGATION ════════════════════════════════════════════════ */

function _setStep(idx) {
  _stepIdx = idx;
  _logLines = [];
  _renderLog();
  _setProgress(0);
  _setStatus('');

  const step = STEPS[idx];

  // Update tab highlights
  document.querySelectorAll('.cal-step-btn').forEach((btn, i) => {
    const active = i === idx;
    btn.style.background   = active ? 'rgba(176,188,200,0.10)' : 'transparent';
    btn.style.borderColor  = active ? 'var(--cyan)' : 'var(--bd)';
  });

  // Update content
  const title = document.getElementById('cal-step-title');
  const desc  = document.getElementById('cal-step-desc');
  const badge = document.getElementById('cal-step-badge');
  if (title) title.textContent = `${step.icon} ${step.title}`;
  if (desc)  desc.textContent  = step.desc;
  if (badge) badge.textContent = `Step ${idx + 1}/${STEPS.length}`;
}

/* ═══════ HELPERS ════════════════════════════════════════════════════════ */

function _setProgress(pct) {
  const bar = document.getElementById('cal-progress-bar');
  if (bar) bar.style.width = `${Math.min(100, pct)}%`;
}

function _setStatus(msg, color = 'var(--t-lo)') {
  const el = document.getElementById('cal-status');
  if (el) { el.textContent = msg; el.style.color = color; }
}

function _showCancelBtn(show) {
  const startBtn  = document.getElementById('btn-cal-start');
  const cancelBtn = document.getElementById('btn-cal-cancel');
  if (startBtn)  startBtn.style.display  = show ? 'none'   : '';
  if (cancelBtn) cancelBtn.style.display = show ? 'inline-block' : 'none';
}

function _renderLog() {
  const el = document.getElementById('cal-log');
  if (!el) return;
  el.innerHTML = _logLines
    .map(l => `<div style="border-bottom:1px solid rgba(255,255,255,0.04);padding:1px 0;">${_esc(l)}</div>`)
    .join('');
}

function _now() {
  const d = new Date();
  return `${String(d.getUTCHours()).padStart(2,'0')}:${String(d.getUTCMinutes()).padStart(2,'0')}:${String(d.getUTCSeconds()).padStart(2,'0')}Z`;
}

function _esc(s) {
  return String(s)
    .replace(/&/g, '&amp;')
    .replace(/</g, '&lt;')
    .replace(/>/g, '&gt;');
}
