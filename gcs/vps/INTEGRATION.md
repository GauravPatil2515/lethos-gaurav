# VPS ↔ GCS Integration Guide

This document lists every change that must be made to the **GCS repo** (`main.py`, `static/`) to surface VPS telemetry, live video, and health status in the browser UI.

No GCS changes are required for the aircraft to fly using VPS — the `VISION_POSITION_ESTIMATE` messages arrive transparently as MAVLink and ArduPilot fuses them internally. The items below are purely for **operator visibility** in the GCS web UI.

---

## 1 · Live Video Panel (Phase 3 Subagent 3 — already in ROADMAP)

The ROADMAP already assigns this. This is the first integration point and requires zero new backend endpoints.

**File:** `static/js/video.js` (new)

```js
// Embed MediaMTX WebRTC feed as an <iframe> or WebRTC client.
// The Pi's Tailscale IP + port 8889 is set in config.js.
// Lowest-latency option: use native WebRTC via RTCPeerConnection.
// Simple fallback: <img src="http://<pi-ip>:8554/cam_forward"> (RTSP MJPEG snapshot)
```

**config.js** — add one constant:

```js
// VPS Pi Tailscale IP (set to empty string if no VPS)
export const VPS_IP = '';          // e.g. '100.64.0.5'
export const VPS_WEBRTC_PORT = 8889;
export const VPS_HEALTH_PORT = 8081;   // log viewer / healthcheck (Phase 4)
```

No backend (`main.py`) changes needed — the browser connects directly to the Pi via Tailscale.

---

## 2 · VISION_POSITION_ESTIMATE Display in Telemetry Panel

MAVLink message ID **102** (`VISION_POSITION_ESTIMATE`). ArduPilot reflects the fused result in `LOCAL_POSITION_NED` (msg 32) and `GLOBAL_POSITION_INT` (msg 33), which the GCS already parses.

For raw VPS display (pre-fusion, exactly what Node A sends):

**File:** `main.py` — add to the existing websocket telemetry push loop:

```python
# In the MAVLink reader loop where messages are dispatched:
elif msg_type == 'VISION_POSITION_ESTIMATE':
    state['vision'] = {
        'x':   msg.x,
        'y':   msg.y,
        'z':   msg.z,
        'roll':  msg.roll,
        'pitch': msg.pitch,
        'yaw':   msg.yaw,
        'usec':  msg.usec,
    }
```

**File:** `static/js/store.js` — no change needed; `state.vision` will appear automatically when `main.py` pushes it.

**File:** `static/js/panels.js` (or a new `vps_panel.js`) — add a small read-only display:

```js
// VPS position overlay — show raw Node A output alongside GPS
function renderVpsPanel(state) {
    if (!state.vision) return '';
    return `<div class="vps-panel">
        <b>VPS</b>
        N ${state.vision.x?.toFixed(1)} m &nbsp;
        E ${state.vision.y?.toFixed(1)} m &nbsp;
        D ${state.vision.z?.toFixed(1)} m
    </div>`;
}
```

---

## 3 · EKF3 Vision Status Badge

ArduPilot sends `EKF_STATUS_REPORT` (msg 193). Parse the `flags` bitmask to show whether EKF3 is actively fusing vision.

**File:** `main.py` — add to state push:

```python
elif msg_type == 'EKF_STATUS_REPORT':
    state['ekf'] = {
        'flags':              msg.flags,
        'velocity_variance':  msg.velocity_variance,
        'pos_horiz_variance': msg.pos_horiz_variance,
        'pos_vert_variance':  msg.pos_vert_variance,
        'compass_variance':   msg.compass_variance,
        'terrain_alt_variance': msg.terrain_alt_variance,
    }
```

**EKF status flag bits relevant to VPS (ArduPilot EKF3):**

| Bit | Meaning |
|---|---|
| 0 | Attitude estimate good |
| 1 | Horizontal velocity estimate good |
| 2 | Vertical velocity estimate good |
| 3 | Horizontal position (relative) good |
| 4 | Horizontal position (absolute) good |
| 5 | Vertical position (absolute) good |
| 6 | Terrain altitude estimate good |
| 7 | Constant position mode (not estimating velocity) |

```js
// In preflight.js or alerts.js:
const EKF_POS_ABS = (1 << 4);
const visionFusing = (state.ekf?.flags & EKF_POS_ABS) !== 0;
```

---

## 4 · Pre-flight Checklist Items (Phase 2 Subagent 2 — already in ROADMAP)

Add these VPS-specific checks to `static/js/preflight.js`:

```js
{
    label: 'VPS Node A heartbeat',
    check: () => {
        // Check if a VISION_POSITION_ESTIMATE arrived in the last 2s
        const ts = store.getState().vision?.usec ?? 0;
        const now = Date.now() * 1000; // µs
        return (now - ts) < 2_000_000;
    }
},
{
    label: 'EKF3 fusing vision',
    check: () => {
        const EKF_POS_ABS = (1 << 4);
        return (store.getState().ekf?.flags & EKF_POS_ABS) !== 0;
    }
},
{
    label: 'VPS video stream up',
    check: async () => {
        // Lightweight reachability check
        try {
            const r = await fetch(`http://${VPS_IP}:${VPS_WEBRTC_PORT}`, { mode: 'no-cors', signal: AbortSignal.timeout(1000) });
            return true;
        } catch { return false; }
    }
},
```

---

## 5 · Alert / Audio Events (Phase 2 Subagent 3 — already in ROADMAP)

Add these to `static/js/alerts.js`:

```js
// VPS dropout — Node A stopped sending
if (wasVisionFusing && !visionFusing) {
    triggerAlert('VPS POSITION LOST — reverting to GPS', 'critical');
}

// EKF3 accepted vision for the first time (startup confirmation)
if (!wasVisionFusing && visionFusing) {
    triggerAlert('EKF3 fusing VPS position', 'info');
}
```

---

## 6 · ArduPilot Parameters to Set via GCS

These ArduPilot parameters must be set (via QGroundControl or the GCS Parameter Manager) for EKF3 to fuse the VPS data. The Parameter Manager is a planned GCS feature (ROADMAP Phase 2 Subagent 1).

| Parameter | Value | Reason |
|---|---|---|
| `EK3_ENABLE` | `1` | Enable EKF3 |
| `EK3_SRC1_POSXY` | `6` | Source 1 horizontal position = Vision |
| `EK3_SRC1_VELXY` | `6` | Source 1 horizontal velocity = Vision |
| `EK3_SRC1_POSZ` | `1` | Source 1 vertical position = Baro (VPS does not send altitude) |
| `VISO_TYPE` | `1` | Enable visual odometry input |
| `VISO_POS_X/Y/Z` | measured | Camera offset from IMU in metres |
| `GPS_TYPE` | `1` | Keep GPS enabled initially for blended mode; set to `0` for GPS-denied |
| `AHRS_EKF_TYPE` | `3` | Use EKF3 |

---

## 7 · Terrain Elevation API (Phase 5 Subagent 1 — already in ROADMAP)

Node D already provides an elevation lookup service. The GCS terrain API (`GET /terrain/elevation`) can proxy to Node D instead of using the `srtm` Python package, eliminating a dependency:

**File:** `main.py` — replace or extend `GET /terrain/elevation`:

```python
import zmq as _zmq
import msgpack as _msgpack

_zmq_ctx = _zmq.Context()

@app.get("/terrain/elevation")
async def terrain_elevation(lat: float, lon: float):
    """Proxy to VPS Node D elevation server (if available)."""
    node_d_addr = os.getenv("NODE_D_ADDR", "")
    if not node_d_addr:
        raise HTTPException(503, "NODE_D_ADDR not configured")
    sock = _zmq_ctx.socket(_zmq.REQ)
    sock.setsockopt(_zmq.RCVTIMEO, 1000)
    sock.connect(node_d_addr)
    try:
        sock.send(_msgpack.packb({"lat": lat, "lon": lon, "baro_alt_m": 0.0}))
        resp = _msgpack.unpackb(sock.recv(), raw=False)
        return {"elevation": resp.get("ground_elev_m", 0)}
    except _zmq.Again:
        raise HTTPException(504, "Node D timeout")
    finally:
        sock.close()
```

Set `NODE_D_ADDR=tcp://<pi-tailscale-ip>:5555` in the GCS `.env`.

---

## 8 · `config.js` Constants to Add

```js
// vps/
export const VPS_IP            = '';      // Pi Tailscale IP (empty = VPS disabled in UI)
export const VPS_WEBRTC_PORT   = 8889;
export const VPS_HEALTH_PORT   = 8081;
```

Do **not** hardcode the Tailscale IP — load it from the GCS `.env` and inject via the FastAPI backend, or let the operator set it in the GCS settings panel.

---

## Summary of Files to Change in GCS Repo

| File | Change | Priority |
|---|---|---|
| `static/js/config.js` | Add `VPS_IP`, `VPS_WEBRTC_PORT`, `VPS_HEALTH_PORT` | High |
| `main.py` | Push `VISION_POSITION_ESTIMATE` + `EKF_STATUS_REPORT` to WebSocket state | High |
| `static/js/video.js` | WebRTC embed from MediaMTX (already in ROADMAP Phase 3) | High |
| `static/js/preflight.js` | VPS-specific checklist items | Medium |
| `static/js/alerts.js` | VPS dropout / EKF fusion alerts | Medium |
| `main.py` | `GET /terrain/elevation` proxy to Node D | Low (Phase 5) |
| GCS `.env` | Add `NODE_D_ADDR=tcp://<pi-ip>:5555` | Low (Phase 5) |
