# Lethos-AI: Comprehensive Code & Project Audit
### Prepared based on full codebase review + Review1.md strategic context
---

> [!IMPORTANT]
> **Bottom line from Review1.md (the honest context):** The reviewer is right — this is a genuinely impressive student project, and the gap to *market-grade defense product* is a positioning and team problem, not primarily a code problem. This audit focuses on what to fix in the **code and architecture** to make it a rock-solid portfolio/demo-grade system and the base for a potential iDEX/DISC pitch.

---

## AUDIT OVERVIEW

| Category | Severity | Count |
|---|---|---|
| 🔴 Critical Bugs / Broken at Runtime | Critical | 6 |
| 🟠 Structural / Architecture Gaps | High | 8 |
| 🟡 Code Quality / Security Issues | Medium | 9 |
| 🟢 Polish / Enhancement Opportunities | Low | 7 |

---

## 🔴 CRITICAL BUGS — Fix These First (System Won't Work Without These)

### 1. `security/auth.py` Has a Hardcoded Secret Key in Production Code

**File:** [`gcs/gcs/security/auth.py`, Line 17](file:///home/gaurav/Desktop/gaurav%20code%20/Project/lethos-ai/gcs/gcs/security/auth.py#L17)

```python
# BROKEN — This is in the committed source code:
SECRET_KEY = "your-secret-key-here"  # TODO: Replace with environment variable
```

**What's wrong:** The secret key is hardcoded and the TODO was never resolved. If the JWT system is ever used, every token can be forged because the signing key is public. This would be a critical security vulnerability in any deployment.

**Fix:**
```python
import os
import secrets

SECRET_KEY = os.environ.get("GCS_JWT_SECRET")
if not SECRET_KEY:
    # Generate a random key for dev; fail loudly in production
    if os.environ.get("ENV", "dev") == "production":
        raise RuntimeError("GCS_JWT_SECRET environment variable is required in production")
    SECRET_KEY = secrets.token_hex(32)
```

---

### 2. `core/connection_manager.py` and `core/command_router.py` Are Stubs — But `main.py` Has the Real Code

**Files:** [`gcs/gcs/core/connection_manager.py`](file:///home/gaurav/Desktop/gaurav%20code%20/Project/lethos-ai/gcs/gcs/core/connection_manager.py), [`gcs/gcs/core/command_router.py`](file:///home/gaurav/Desktop/gaurav%20code%20/Project/lethos-ai/gcs/gcs/core/command_router.py)

```python
# connection_manager.py — the whole file:
# Placeholder for ConnectionManager class

# command_router.py — the whole file:
# Placeholder for command_router
```

**What's wrong:** These two modules were created in commits `448b77f` and `378bc1d` but are empty stubs. `main.py` contains the *full* `ConnectionManager` and `VehicleManager` implementations (lines 115–450). Nothing in `main.py` imports from these modules. This means:
- The refactoring commits `448b77f`, `84aeef3`, `378bc1d` are technically **misleading** — they created files but never moved code.
- `core/vehicle_manager.py` has a *copy* of the `VehicleManager` class but `main.py` still has its own independent copy, creating two separate class definitions for the same thing.
- Any import of `from core.vehicle_manager import VehicleManager` will give a *different class* than what `main.py` instantiates.

**Fix (choose one):**
- Option A (correct, clean): Move the implementations from `main.py` into the `core/` modules and import them into `main.py`.
- Option B (quick): Delete the stub files and the duplicate `vehicle_manager.py`, add a comment explaining the code lives in `main.py` until refactoring is complete.

---

### 3. `VehicleManager.log` Is Undefined — Will Crash at Runtime

**File:** [`gcs/gcs/core/vehicle_manager.py`](file:///home/gaurav/Desktop/gaurav%20code%20/Project/lethos-ai/gcs/gcs/core/vehicle_manager.py), Lines 168, 327, 330, 339, 360

```python
# Line 168 — inside VehicleManager.on_message():
self.log.info("Vehicle discovered: sysid=%d on %s", sysid, link_str)
# But VehicleManager.__init__() never defines self.log!
```

The `VehicleManager` class in `core/vehicle_manager.py` calls `self.log.info()` and `self.log.warning()` throughout, but `__init__` never assigns `self.log`. This will throw `AttributeError: 'VehicleManager' object has no attribute 'log'` on first MAVLink message received.

**Fix:**
```python
class VehicleManager:
    def __init__(self):
        self.log = logging.getLogger(__name__)  # Add this line
        self._lock = threading.Lock()
        # ... rest of init
```

---

### 4. `_handle_vision_position_estimate` Re-imports `os` Every Message Invocation

**File:** [`gcs/gcs/chatgen.py`, Line 325](file:///home/gaurav/Desktop/gaurav%20code%20/Project/lethos-ai/gcs/gcs/chatgen.py#L325-L349)

```python
def _handle_vision_position_estimate(self, msg) -> None:
    import os   # ← imports os on EVERY VPS message (30 Hz!)
    home_lat = float(os.environ.get("HOME_LAT", 37.7749))
    home_lon = float(os.environ.get("HOME_LON", -122.4194))
```

**What's wrong:** Two issues:
1. `import os` is inside a hot handler called 30 times/second. Python caches module imports, but this is still a bad practice that confuses code readers and has non-zero overhead.
2. The default `HOME_LAT=37.7749, HOME_LON=-122.4194` (San Francisco!) is hardcoded. Any user who doesn't set these env vars will see GPS-denied position plotted in San Francisco regardless of their actual location, silently giving wrong coordinates on the map.

**Fix:**
```python
# At module top — os is already imported in chatgen.py
_HOME_LAT: float = float(os.environ.get("HOME_LAT", "0.0"))
_HOME_LON: float = float(os.environ.get("HOME_LON", "0.0"))

def _handle_vision_position_estimate(self, msg) -> None:
    # Use module-level constants, not re-reading env on every message
    ...
```

---

### 5. `cmd_takeoff` Accepts `payload: dict | None = None` but FastAPI Will Reject Non-JSON Bodies

**File:** [`gcs/gcs/main.py`, Line 1077](file:///home/gaurav/Desktop/gaurav%20code%20/Project/lethos-ai/gcs/gcs/main.py#L1077)

```python
@app.post("/cmd/takeoff")
async def cmd_takeoff(payload: dict | None = None):
```

**What's wrong:** FastAPI infers that `dict` body parameters require `Content-Type: application/json`. If the frontend sends a `POST /cmd/takeoff` with no body (just clicking a button), FastAPI may respond with a `422 Unprocessable Entity`. The same pattern appears in `cmd_land`, `cmd_loiter`. This causes intermittent frontend failures.

**Fix:** Use a Pydantic model with defaults:
```python
class TakeoffBody(BaseModel):
    alt: float = 10.0

@app.post("/cmd/takeoff")
async def cmd_takeoff(body: TakeoffBody = TakeoffBody()):
    ...
```

---

### 6. CORS Wildcard `allow_origins=["*"]` — Critical Security Hole

**File:** [`gcs/gcs/main.py`, Lines 940-945](file:///home/gaurav/Desktop/gaurav%20code%20/Project/lethos-ai/gcs/gcs/main.py#L940-L945)

```python
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],       # ← Any website can send armed/takeoff/land commands!
    allow_methods=["*"],
    allow_headers=["*"],
)
```

**What's wrong:** With wildcard CORS, any malicious website a GCS operator visits in the same browser can fire `POST /cmd/arm`, `POST /cmd/takeoff`, `POST /cmd/rtl` cross-origin — this is a CSRF-equivalent attack vector. For a system controlling physical aircraft, this is unacceptable.

**Fix:**
```python
import os
ALLOWED_ORIGINS = os.getenv("ALLOWED_ORIGINS", "http://localhost:8001").split(",")

app.add_middleware(
    CORSMiddleware,
    allow_origins=ALLOWED_ORIGINS,
    allow_methods=["GET", "POST", "DELETE"],
    allow_headers=["Authorization", "Content-Type"],
)
```

---

## 🟠 HIGH-SEVERITY STRUCTURAL GAPS

### 7. `main.py` Is 1940 Lines — Unmaintainable Monolith

The entire backend lives in one file: connection management, vehicle tracking, WebSocket broadcasting, command handlers, mission protocol, fence protocol, parameter protocol, video proxy, log management, relay bridge — all in `main.py`.

**Problem:** With the `core/` refactoring commits already in git history, the intent was clear but the execution stalled. The monolith makes it impossible to unit test individual components.

**Recommended split:**
```
gcs/gcs/
├── main.py              (~200 lines — app wiring only)
├── core/
│   ├── connection_manager.py   (WebSocket manager)
│   ├── vehicle_manager.py      (MAVLink link/vehicle registry)
│   ├── command_router.py       (all _send_command_long, _conn_targets)
│   └── mission_protocol.py    (upload/download mission blocking fns)
├── api/
│   ├── commands.py             (arm, disarm, takeoff, land, rtl...)
│   ├── vehicles.py             (vehicle list, select, scan)
│   ├── mission.py              (mission upload/download/fence/rally)
│   ├── params.py               (parameter get/set)
│   ├── video.py                (video proxy)
│   └── logs.py                 (log list/download/delete)
└── security/
    └── auth.py
```

---

### 8. No Tlog (Binary Flight Log) Recording — Data Is Being Thrown Away

**File:** [`gcs/gcs/main.py`, Lines 901-903](file:///home/gaurav/Desktop/gaurav%20code%20/Project/lethos-ai/gcs/gcs/main.py#L901-L903)

```python
# TODO: auto-tlog on connection — wire into VehicleManager to open
#   logs/flight_YYYYMMDD_HHMMSS.tlog and stream raw MAVLink bytes as
#   each link is established.
```

This TODO has been in the code since the initial commit. Every MAVLink byte received is **discarded** after parsing — nothing is written to disk. Without tlog files:
- No post-flight analysis is possible (via Mission Planner, APM Planner, MAVExplorer).
- No incident investigation capability.
- No proof-of-flight for any demo or regulatory context.

**Fix priority: HIGH.** Each `mavlink_reader` call should open a binary file and write raw bytes before parsing.

---

### 9. `swarm_mission` Directly Accesses Private VehicleManager Internals

**File:** [`gcs/gcs/main.py`, Lines 1225-1230](file:///home/gaurav/Desktop/gaurav%20code%20/Project/lethos-ai/gcs/gcs/main.py#L1225-L1230)

```python
with vm._lock:        # ← accessing a private lock from outside the class
    v = vm._vehicles.get(sysid)
    link = vm._links.get(v.link) if v else None
```

**What's wrong:** Bypasses the class's public interface. If `VehicleManager` is ever refactored, this will silently break. The lock access is also unsafe — the lock is held while calling `run_in_executor` further down, which can deadlock.

**Fix:** Add a `get_conn_for_sysid(sysid) -> mavfile | None` public method to `VehicleManager`.

---

### 10. Node A (Rust) Sends `z=0.0` for Altitude — Altitude Is Always Wrong

**File:** [`gcs/gcs/vps/node_a/src/main.rs`, Line 309](file:///home/gaurav/Desktop/gaurav%20code%20/Project/lethos-ai/gcs/gcs/vps/node_a/src/main.rs#L309)

```rust
match build_vision_position_estimate(
    x as f32, y as f32, 0.0, // z = 0 (let baro/EKF handle altitude)
```

**What's wrong:** `VISION_POSITION_ESTIMATE` z-field is altitude (positive down in NED). Sending `z=0.0` always means "drone is at home altitude." ArduPilot's EKF3 receives this as a vision altitude anchor of zero — this will distort the EKF height estimate in GPS-denied flight. Node D (elevation server) exists precisely to provide the AGL altitude, but Node A never receives it.

**Fix:** Node A should subscribe to Node D's AGL altitude (or receive it embedded in Node B/C messages) and use it as the `z` field (negated for NED frame: `z = -agl_m`).

---

### 11. `fence_upload` Calls `_time.sleep(0.3)` Inside an `async` Endpoint

**File:** [`gcs/gcs/main.py`, Line 1448](file:///home/gaurav/Desktop/gaurav%20code%20/Project/lethos-ai/gcs/gcs/main.py#L1448)

```python
def _send():
    ...
    _time.sleep(0.3)   # ← blocking sleep inside executor function
```

Technically `_send()` runs in a thread pool executor, so this is not an asyncio-blocking bug. However, the `0.3` sleep is a magic number with no comment explaining *why* it exists (likely waiting for the FC to process the clear command). This is a race condition waiting to happen — if the FC is slow, 0.3s may not be enough; if it's fast, it wastes time. **Use `wait_for_message` with MISSION_ACK instead.**

---

### 12. `requirements.txt` Contains Dozens of Irrelevant Packages

**File:** [`gcs/gcs/requirements.txt`](file:///home/gaurav/Desktop/gaurav%20code%20/Project/lethos-ai/gcs/gcs/requirements.txt)

The requirements file contains packages that have nothing to do with the GCS:
- `Flask==3.1.2`, `Flask-SocketIO==5.6.0`, `Werkzeug==3.1.5` — Flask is not used anywhere in the FastAPI codebase
- `scikit-learn==1.5.9`, `scipy==1.17.1`, `joblib` — ML libraries not imported in backend
- `sentry-sdk==2.53.0` — Error reporting SDK never configured or used
- `narwhals`, `syrupy`, `structlog`, `rignore`, `fastar` — Unknown utility packages
- `hermes-agent==0.19.0` — This shouldn't be in a production requirements file

This suggests the requirements were generated from a broad `pip freeze` of a shared venv rather than being curated. Every container build pulls ~50 unnecessary packages, bloating the Docker image significantly.

**Fix:** Create a clean minimal requirements file:
```ini
fastapi==0.129.0
uvicorn[standard]==0.41.0
pymavlink==2.4.49
pydantic==2.12.5
websockets==16.0
httpx==0.28.1
pyserial==3.5
python-jose[cryptography]>=3.3.0
passlib[bcrypt]>=1.7.4
python-multipart==0.0.22
```

---

### 13. No Health Check for Any VPS Node — Silent Failures Are Invisible

The GCS shows VPS status in the UI (age, XY, EKF fusion flag) but there is no endpoint or monitoring that checks whether Node B, C, D are actually running. If Node C crashes silently, the GCS shows "VPS not received" with no indication of root cause.

The VPS `WORKPLAN.md` acknowledges a "Healthcheck server (Phase 4 Subagent 1)" as not implemented. This should be a simple `/health` endpoint on the Pi 5 that polls all ZMQ sockets.

---

### 14. No `.env` File Setup Validation — Silent Misconfiguration

If a user runs `python main.py` without setting `HOME_LAT`/`HOME_LON`, the VPS position will be plotted in San Francisco. If they run without setting `VIDEO_URL`, the video endpoint silently returns 503. There's no startup validation that warns about missing critical environment variables.

**Fix:** Add an environment validation function in `lifespan()`:
```python
async def lifespan(app):
    _validate_env()
    ...

def _validate_env():
    warnings = []
    if not os.getenv("HOME_LAT") or not os.getenv("HOME_LON"):
        warnings.append("HOME_LAT/HOME_LON not set — VPS position will default to (0,0)")
    if not os.getenv("VIDEO_URL"):
        warnings.append("VIDEO_URL not set — /video/feed will return 503")
    for w in warnings:
        log.warning("CONFIGURATION: %s", w)
```

---

## 🟡 MEDIUM-SEVERITY CODE QUALITY / SECURITY ISSUES

### 15. `auth.py` Uses Deprecated `datetime.utcnow()`

**File:** [`gcs/gcs/security/auth.py`, Lines 27 & 30](file:///home/gaurav/Desktop/gaurav%20code%20/Project/lethos-ai/gcs/gcs/security/auth.py#L27-L30)

```python
expire = datetime.utcnow() + expires_delta
# → Use: datetime.now(timezone.utc) instead
```

`datetime.utcnow()` is deprecated in Python 3.12+ and generates DeprecationWarnings. Use `datetime.now(timezone.utc)`.

---

### 16. `mavlink_reader` Prints to `stderr` Instead of Using the Logger

**File:** [`gcs/gcs/chatgen.py`, Lines 474, 484, 486](file:///home/gaurav/Desktop/gaurav%20code%20/Project/lethos-ai/gcs/gcs/chatgen.py#L474-L486)

```python
print(f"[mavlink_reader] {silence_timeout:.0f}s silence — returning", file=sys.stderr)
# Should be: log.warning(...)
```

All error messages in `mavlink_reader` use `print(..., file=sys.stderr)` instead of the logging module. This means these messages are invisible in structured logging systems and can't be suppressed/filtered.

---

### 17. `_download_mission_blocking` Has a Bug — `conn` From Wrong Scope

**File:** [`gcs/gcs/main.py`, Lines 1375-1379](file:///home/gaurav/Desktop/gaurav%20code%20/Project/lethos-ai/gcs/gcs/main.py#L1375-L1379)

```python
for seq in range(count):
    conn2, _, _ = _conn_targets()   # ← Gets a SECOND connection reference
    if conn2 is None:
        return {"result": "error", "error": "Connection lost during download"}
    with _cmd_lock:
        conn2.mav.mission_request_int_send(...)  # Sends on conn2
```

In the same function, `conn` (line 1362) was obtained from `_conn_targets()` at the top, but inside the loop it fetches `conn2` again. If `_conn_targets()` returns connections from a thread-safe manager this is fine, but the inconsistency is a potential bug — `conn` and `conn2` could theoretically be different objects if active sysid changes mid-download.

---

### 18. `_safe_log_path` Only Checks Forward Slash, Not URL-Encoded Traversal

**File:** [`gcs/gcs/main.py`, Lines 1834-1844](file:///home/gaurav/Desktop/guarav%20code%20/Project/lethos-ai/gcs/gcs/main.py#L1834-L1844)

```python
if any(c in name for c in ("/", "\\", "\0")) or name.startswith("."):
    return None
candidate = (LOGS_DIR / name).resolve()
```

The `resolve()` + `relative_to()` check at the end is the correct defence and would catch traversal. The early-check string filtering is redundant but harmless. This is actually fine — just note the `resolve()` approach is the real protection here.

---

### 19. `VehicleManager.log` in `core/vehicle_manager.py` Is Module-Level, Not Instance-Level

**File:** [`gcs/gcs/core/vehicle_manager.py`, Lines 372-376](file:///home/gaurav/Desktop/gaurav%20code%20/Project/lethos-ai/gcs/gcs/core/vehicle_manager.py#L372-L376)

```python
# At module bottom, outside the class:
logging.basicConfig(...)
log = logging.getLogger(__name__)
```

The class methods call `self.log` (as if it's an instance attribute) but `log` is a module-level variable. This will crash with `AttributeError`. See Critical Bug #3.

---

### 20. ADS-B Vehicles Never Get Pruned on `get_broadcast_payload()` Call

**File:** [`gcs/gcs/core/vehicle_manager.py`, Line 226-234](file:///home/gaurav/Desktop/gaurav%20code%20/Project/lethos-ai/gcs/gcs/core/vehicle_manager.py#L226-L234)

ADS-B contacts are pruned only in `prune_stale()`, which is called from the connector loop. If the connector loop is not running (e.g., running `vehicle_manager.py` standalone), ADS-B contacts will accumulate forever.

---

### 21. `node_a/main.rs` Logs at `info` Level on EVERY Message — Extremely Noisy

**File:** [`gcs/gcs/vps/node_a/src/main.rs`, Lines 157, 160, 189](file:///home/gaurav/Desktop/gaurav%20code%20/Project/lethos-ai/gcs/gcs/vps/node_a/src/main.rs#L157-L160)

```rust
info!("Received multipart with {} parts, topic: {:?}", parts.len(), parts[0]);
info!("vel: vx={:.3} vy={:.3} conf={:.2}", msg.vx, msg.vy, msg.confidence);
```

At 30 Hz, this is 60 `info!` log lines per second — 216,000 lines per hour. The Pi's SD card will be thrashed. Change to `debug!()` and only log at `info!()` for mode changes and periodic summaries (which are already implemented at line 257).

---

### 22. `chatgen.py` `_HANDLERS` Dict Is a Class Variable Shared Across All Instances

**File:** [`gcs/gcs/chatgen.py`, Lines 355-377](file:///home/gaurav/Desktop/gaurav%20code%20/Project/lethos-ai/gcs/gcs/chatgen.py#L355-L377)

This is correct Python — class-level `_HANDLERS` is fine as a method dispatch table. Not a bug, just noting it's intentional and correct.

---

### 23. `sim/run_sim.py` Has No Argument Validation or Error Messages

The `--duration` argument is the only user-facing control but there's no usage help if something goes wrong. Minor but affects usability during demo.

---

## 🟢 LOW PRIORITY — POLISH & ENHANCEMENT OPPORTUNITIES

### 24. Add a `/ready` Endpoint Distinct From `/health`
Currently `/health` returns 200 even if no MAVLink connection is established. A `/ready` endpoint should return 503 until at least one vehicle is connected. This enables proper Kubernetes/Docker readiness probes and load balancer checks.

### 25. Static Files Served From `main.py` — Should Use `serve.py`
`app.mount("/static", StaticFiles(directory="static"))` serves both the backend API and static files on the same port 8000. For production, these should be split: Nginx or a separate serve.py on a different port handles static, port 8000 is pure API. Already partially implemented with `serve.py` but not clearly documented.

### 26. No API Versioning
All endpoints are at root `/cmd/arm`, `/state`, etc. No versioning prefix (`/api/v1/`). When you add new endpoint behaviors, old clients will break with no migration path.

### 27. `node_a/main.rs` Yaw Field Is Computed Incorrectly
```rust
yaw: vx.atan2(vy), // heading from velocity vector as coarse yaw hint
```
`atan2(vx, vy)` gives heading relative to North in radians, which is mathematically correct for a North/East velocity vector. However, EKF3's `VISION_POSITION_ESTIMATE.yaw` is supposed to be the vehicle body yaw (nose direction), not the velocity vector direction. When hovering with zero velocity, `atan2(0,0)` is undefined. Consider sending yaw=NaN (or `f32::NAN`) to tell ArduPilot to ignore the yaw field if no reliable heading source exists.

### 28. VPS `geo_matching/pipeline.py` Not Wired Into Node C
The `geo_matching/` module contains a sophisticated pipeline (ORB matching, RANSAC geometric verification, temporal Kalman filter). But `node_c/localization.py` appears to implement its own matching logic separately rather than importing `geo_matching`. The two implementations may have diverged.

### 29. Model Export Script `export_edgetpu.py` Has No Fallback for Missing `edgetpu_compiler`
If `edgetpu_compiler` is not on `PATH`, the script silently skips compilation. It should explicitly check for the tool and fail with a clear error message.

### 30. No Structured Test Suite for the GCS Backend
`tests/integration/test_vps.py` and `test_node_a.py` exist but there are no unit tests for the GCS backend (no `pytest` tests for `chatgen.py`, no API test client for the FastAPI endpoints). At minimum, add parametrized tests for `UAVParser.update()` for every message type.

---

## ✅ WHAT IS ACTUALLY WORKING WELL

These parts are solid and should be kept as-is:

| Component | What's Good |
|---|---|
| `chatgen.py` `UAVParser` | Clean handler dispatch table, correct unit conversions (degE7, mV→V, cA→A), proper enum lookups via pymavlink. One of the best-written parts of the project. |
| `mavlink_reader()` | Correct silence timeout logic, stop_event integration, bad-data filtering. |
| `_safe_log_path()` | Correct path traversal protection using `resolve()` + `relative_to()`. |
| `node_a/src/main.rs` | Correct MAVLink v2 packet generation using `mavlink::write_v2_msg`. Dead-reckoning fallback logic is thoughtful. Stale timeout correctly implemented. |
| `VehicleManager.get_broadcast_payload()` | Good design — multi-vehicle state at top-level with backward compatibility. |
| `_upload_mission_blocking()` | Correct MAVLink mission upload protocol implementation using request/respond pattern. |
| `sim/` harness | Complete ZMQ pub/sub simulation pipeline is genuinely useful for testing. |

---

## PRIORITIZED ACTION PLAN

### Week 1 — Make It Run Without Bugs
1. **Fix `self.log` undefined** in `core/vehicle_manager.py` (30 min)
2. **Fix hardcoded JWT secret** in `security/auth.py` (30 min)
3. **Fix CORS wildcard** to allow only localhost origins (15 min)
4. **Fix `HOME_LAT/HOME_LON` default** to `(0,0)` and add startup env warning (30 min)
5. **Fix `cmd_takeoff/land/loiter`** to use proper Pydantic models (1 hr)
6. **Slim `requirements.txt`** to only what's actually imported (1 hr)

### Week 2 — Structural Cleanup
7. **Implement tlog recording** — wire raw byte write into `mavlink_reader` (3 hrs)
8. **Move `ConnectionManager` into `core/connection_manager.py`** and import from `main.py` (2 hrs)
9. **Move `VehicleManager` into `core/vehicle_manager.py`** (fix the self.log bug simultaneously) (3 hrs)
10. **Fix Node A altitude** — pass AGL from Node D into the z field (4 hrs Rust)
11. **Fix Node A logging** — downgrade per-message logs from `info!` to `debug!` (30 min)

### Week 3 — Demo Polish
12. **Add environment validation** on startup (2 hrs)
13. **Add `/ready` endpoint** (30 min)
14. **Write 5 pytest tests** for `UAVParser` (3 hrs)
15. **Wire `geo_matching/`** into `node_c/localization.py` or document the divergence (2 hrs)
