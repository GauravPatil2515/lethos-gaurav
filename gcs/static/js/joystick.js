/**
 * joystick.js — Gamepad RC override controller for the GCS
 *
 * Public API:
 *   initJoystick(apiBase)   — start polling loop and wire up panel UI
 *   getJoystickStatus()     — { connected, gamepadId, axes }
 *   getJoystickHTML()       — HTML string for the joystick status panel
 */

// ---------------------------------------------------------------------------
// Module state
// ---------------------------------------------------------------------------

let _apiBase        = '';
let _pollTimer      = null;
let _connected      = false;
let _gamepadIndex   = -1;
let _gamepadId      = '';
let _axes           = [0, 0, 0, 0];   // raw axis values [-1..1]
let _channels       = [1500, 1500, 1500, 1500, 0, 0, 0, 0];
let _deadZone       = 0.05;
let _lastSendTime   = 0;
let _sendPending    = false;          // prevent send queue pile-up
let _onGPConnect    = null;           // named gamepad event handlers for cleanup
let _onGPDisconnect = null;

// ---------------------------------------------------------------------------
// Axis → PWM helpers
// ---------------------------------------------------------------------------

/**
 * Map a raw gamepad axis value to a PWM value [1000-2000].
 * Dead zone: values within ±deadZone are centred at 1500.
 * @param {number} axis   Raw axis value in [-1, 1]
 * @param {boolean} invert  If true, flip the axis direction
 * @returns {number} PWM integer in [1000, 2000]
 */
function _axisToPwm(axis, invert = false) {
  const v = invert ? -axis : axis;
  const effective = Math.abs(v) < _deadZone ? 0 : v;
  return Math.max(1000, Math.min(2000, Math.round(1500 + effective * 500)));
}

/**
 * Build the 8-channel array from the current gamepad state.
 * Channel mapping:
 *   Axis 0 (left  H) → ch1 Roll
 *   Axis 1 (left  V) → ch2 Pitch   (inverted)
 *   Axis 3 (right V) → ch3 Throttle (inverted)
 *   Axis 2 (right H) → ch4 Yaw
 *   ch5-ch8 = 0 (ignore)
 */
function _buildChannels(gp) {
  const a = gp.axes;
  return [
    _axisToPwm(a[0] ?? 0, false),  // ch1 Roll
    _axisToPwm(a[1] ?? 0, true),   // ch2 Pitch (inverted)
    _axisToPwm(a[3] ?? 0, true),   // ch3 Throttle (inverted)
    _axisToPwm(a[2] ?? 0, false),  // ch4 Yaw
    0, 0, 0, 0,                    // ch5-ch8 ignore
  ];
}

// ---------------------------------------------------------------------------
// RC override send (non-blocking — drops if previous fetch is still in-flight)
// ---------------------------------------------------------------------------

async function _sendRcOverride(channels) {
  if (_sendPending) return;
  _sendPending = true;
  try {
    await fetch(`${_apiBase}/cmd/rc_override`, {
      method:  'POST',
      headers: { 'Content-Type': 'application/json' },
      body:    JSON.stringify({ channels }),
    });
  } catch (_err) {
    // Network error — silently ignore; the vehicle side-channel timeout handles safety
  } finally {
    _sendPending = false;
  }
}

// ---------------------------------------------------------------------------
// Panel UI helpers
// ---------------------------------------------------------------------------

function _updatePanel() {
  const panel = document.getElementById('joystick-panel');
  if (!panel) return;

  // Connection indicator dot
  const dot = panel.querySelector('.js-indicator');
  if (dot) {
    dot.style.background = _connected
      ? 'var(--green, #4ade80)'
      : 'var(--t-mid, #6b7280)';
  }

  // State label
  const stateEl = panel.querySelector('.js-state');
  if (stateEl) {
    stateEl.textContent = _connected
      ? `CONNECTED: ${_gamepadId || 'Unknown'}`
      : 'NO GAMEPAD';
    stateEl.style.color = _connected
      ? 'var(--green, #4ade80)'
      : 'var(--t-mid, #6b7280)';
  }

  // Channel bars  [ROLL, PITCH, THROTTLE, YAW] → channels 0-3
  const labels = ['ROLL', 'PITCH', 'THROTTLE', 'YAW'];
  labels.forEach((label, i) => {
    const pwm   = _channels[i] || 1500;
    const pct   = ((pwm - 1000) / 1000) * 100;   // 0 % at 1000, 100 % at 2000

    const fill  = panel.querySelector(`.js-bar-fill[data-ch="${i}"]`);
    const value = panel.querySelector(`.js-bar-value[data-ch="${i}"]`);
    if (fill)  fill.style.width = `${pct.toFixed(1)}%`;
    if (value) value.textContent = pwm;
  });

  // Dead zone input (keep in sync if changed externally)
  const dzInput = panel.querySelector('#js-deadzone');
  if (dzInput && document.activeElement !== dzInput) {
    dzInput.value = _deadZone.toFixed(2);
  }
}

// ---------------------------------------------------------------------------
// Main polling loop (10 Hz)
// ---------------------------------------------------------------------------

function _poll() {
  const gamepads = navigator.getGamepads ? navigator.getGamepads() : [];

  // Attempt to (re-)locate a connected gamepad
  if (_gamepadIndex >= 0) {
    const gp = gamepads[_gamepadIndex];
    if (!gp || !gp.connected) {
      // Gamepad at our index disappeared — scan for another
      _connected    = false;
      _gamepadIndex = -1;
      _gamepadId    = '';
      _axes         = [0, 0, 0, 0];
      _channels     = [1500, 1500, 1500, 1500, 0, 0, 0, 0];
    }
  }

  // If not tracking anyone, look for the first available gamepad
  if (_gamepadIndex < 0) {
    for (let i = 0; i < gamepads.length; i++) {
      if (gamepads[i] && gamepads[i].connected) {
        _gamepadIndex = i;
        _connected    = true;
        _gamepadId    = gamepads[i].id;
        break;
      }
    }
  }

  // Read axes and compute channels
  if (_connected && _gamepadIndex >= 0) {
    const gp  = gamepads[_gamepadIndex];
    _axes     = Array.from(gp.axes).slice(0, 4).map(v => parseFloat(v.toFixed(4)));
    const newChannels = _buildChannels(gp);
    // Only send RC override when channel values actually changed
    const changed = newChannels.some((v, i) => v !== _channels[i]);
    _channels = newChannels;
    if (changed) _sendRcOverride(_channels);
  }

  _updatePanel();
}

// ---------------------------------------------------------------------------
// Public API
// ---------------------------------------------------------------------------

/**
 * Returns the current joystick status snapshot.
 * @returns {{ connected: boolean, gamepadId: string, axes: number[] }}
 */
export function getJoystickStatus() {
  return {
    connected: _connected,
    gamepadId: _gamepadId,
    axes:      [..._axes],
  };
}

/**
 * Returns the HTML string for the joystick status panel.
 * Must be injected into the DOM before calling initJoystick().
 * @returns {string}
 */
export function getJoystickHTML() {
  const labels = ['ROLL', 'PITCH', 'THROTTLE', 'YAW'];

  const bars = labels.map((label, i) => /* html */`
    <div class="js-channel-row">
      <span class="js-ch-label">${label}</span>
      <div class="js-bar-track">
        <div class="js-bar-fill" data-ch="${i}" style="width:50%"></div>
        <div class="js-bar-center"></div>
      </div>
      <span class="js-bar-value" data-ch="${i}">1500</span>
    </div>`).join('');

  return /* html */`
<div id="joystick-panel" style="
  background: var(--bg-panel, #131313);
  border: 1px solid var(--bd, #262626);
  border-radius: 6px;
  padding: 10px 12px;
  min-width: 220px;
  font-family: monospace;
  font-size: 11px;
  color: var(--t-hi, #e2e2e2);
">
  <!-- Header -->
  <div style="display:flex; align-items:center; gap:7px; margin-bottom:8px;">
    <span class="js-indicator" style="
      display: inline-block;
      width: 9px; height: 9px;
      border-radius: 50%;
      background: var(--t-mid, #6b7280);
      flex-shrink: 0;
    "></span>
    <span style="
      letter-spacing: 0.1em;
      font-weight: 700;
      color: var(--cyan, #b0bcc8);
      font-size: 12px;
    ">JOYSTICK</span>
  </div>

  <!-- State row -->
  <div class="js-state" style="
    color: var(--t-mid, #6b7280);
    margin-bottom: 10px;
    font-size: 11px;
    white-space: nowrap;
    overflow: hidden;
    text-overflow: ellipsis;
    max-width: 100%;
  ">NO GAMEPAD</div>

  <!-- Channel bars -->
  <div class="js-channels" style="display:flex; flex-direction:column; gap:5px; margin-bottom:10px;">
    ${bars}
  </div>

  <!-- Dead zone control -->
  <div style="display:flex; align-items:center; gap:6px; margin-top:6px;">
    <label for="js-deadzone" style="color:var(--t-mid, #6b7280); white-space:nowrap;">DEAD ZONE</label>
    <input id="js-deadzone"
           type="number"
           min="0.00" max="0.20" step="0.01"
           value="0.05"
           style="
             width: 58px;
             background: var(--bg-raised, #1c1c1c);
             border: 1px solid var(--bd, #262626);
             color: var(--t-hi, #e2e2e2);
             border-radius: 3px;
             padding: 2px 5px;
             font-family: monospace;
             font-size: 11px;
           "
    />
  </div>
</div>

<style>
  .js-channel-row {
    display: flex;
    align-items: center;
    gap: 6px;
  }
  .js-ch-label {
    width: 62px;
    color: var(--t-mid, #6b7280);
    flex-shrink: 0;
    text-align: right;
  }
  .js-bar-track {
    position: relative;
    flex: 1;
    height: 8px;
    background: var(--bg-raised, #1c1c1c);
    border: 1px solid var(--bd, #262626);
    border-radius: 3px;
    overflow: hidden;
  }
  .js-bar-fill {
    height: 100%;
    background: var(--cyan, #b0bcc8);
    border-radius: 2px;
    transition: width 0.07s linear;
  }
  .js-bar-center {
    position: absolute;
    top: 0; bottom: 0;
    left: 50%;
    width: 1px;
    background: var(--bd, #262626);
    opacity: 0.7;
  }
  .js-bar-value {
    width: 34px;
    text-align: right;
    color: var(--t-hi, #e2e2e2);
    flex-shrink: 0;
  }
</style>`;
}

/**
 * Initialise the joystick controller.
 * Starts the 10 Hz polling loop and attaches gamepad connect/disconnect
 * event listeners.  Also wires up the dead zone input inside the panel.
 *
 * @param {string} apiBase  Base URL for the GCS API (e.g. '' or 'http://localhost:8000')
 */
export function initJoystick(apiBase = '') {
  _apiBase = apiBase;

  // Guard against double-init — remove old listeners and timers
  if (_pollTimer !== null) {
    clearInterval(_pollTimer);
    _pollTimer = null;
  }
  if (_onGPConnect) window.removeEventListener('gamepadconnected', _onGPConnect);
  if (_onGPDisconnect) window.removeEventListener('gamepaddisconnected', _onGPDisconnect);

  // Gamepad connect / disconnect events
  _onGPConnect = (e) => {
    if (_gamepadIndex < 0) {
      _gamepadIndex = e.gamepad.index;
      _connected    = true;
      _gamepadId    = e.gamepad.id;
      console.log('[Joystick] Gamepad connected:', e.gamepad.id);
    }
  };
  _onGPDisconnect = (e) => {
    if (e.gamepad.index === _gamepadIndex) {
      _connected    = false;
      _gamepadIndex = -1;
      _gamepadId    = '';
      _axes         = [0, 0, 0, 0];
      _channels     = [1500, 1500, 1500, 1500, 0, 0, 0, 0];
      console.log('[Joystick] Gamepad disconnected:', e.gamepad.id);
    }
  };
  window.addEventListener('gamepadconnected', _onGPConnect);
  window.addEventListener('gamepaddisconnected', _onGPDisconnect);

  // Dead zone input (wired up after panel is in the DOM)
  // We defer this with a short timer to allow the panel HTML to be inserted.
  setTimeout(() => {
    const dzInput = document.getElementById('js-deadzone');
    if (dzInput) {
      dzInput.addEventListener('input', () => {
        const v = parseFloat(dzInput.value);
        if (!isNaN(v) && v >= 0 && v <= 0.20) {
          _deadZone = v;
        }
      });
    }
  }, 100);

  // Start polling loop at 10 Hz
  if (_pollTimer !== null) clearInterval(_pollTimer);
  _pollTimer = setInterval(_poll, 100);

  console.log('[Joystick] Initialised. apiBase =', _apiBase || '(same origin)');
}
