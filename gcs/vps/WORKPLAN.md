# VPS (Visual Positioning System) — Final Workplan

> **Target hardware:** Raspberry Pi 5 (4/8 GB) + 2× Google Coral USB TPU  
> **Flight controller:** SpeedyBee F405 (ArduPilot)  
> **Radio:** 3DR SiK 900 MHz (3.3 V air module)  
> **Cellular:** USB LTE/5G modem  
> **VPN:** Tailscale (or ZeroTier)  
> **EKF strategy:** ArduPilot EKF3 fusion — Node A is a thin bridge, **not** a custom EKF  
> **DEM source:** NASA DEM 3 m (OpenTopography)  
> **Dev machine:** Ubuntu PC (native)  
> **Flight area:** Medium, 1–10 km²

---

## Locked-in Wiring

| Connection | Cable | Pi device | Baud / Notes |
|---|---|---|---|
| SpeedyBee F405 → Pi 5 | USB cable | `/dev/ttyACM0` | 57 600 bps |
| 3DR SiK 900 MHz → Pi 5 | Jumper wires (TX↔RX, GND) | `/dev/serial0` → `/dev/ttyAMA0` | 57 600 bps, 3.3 V TTL — safe, no level shifter needed |
| Cellular USB modem → Pi 5 | USB cable | Network interface (e.g. `wwan0` / `usb0`) | Provides internet uplink |
| Coral TPU #1 → Pi 5 | USB 3.0 | Auto-detected by `libedgetpu` | Dedicated to Node C |
| Coral TPU #2 → Pi 5 | USB 3.0 | Auto-detected by `libedgetpu` | Dedicated to Node C |
| Down-camera → Pi 5 | CSI / USB | `/dev/video0` | Used by Node B (Optical Flow) |
| Forward-camera → Pi 5 | CSI / USB | `/dev/video1` | Used by MediaMTX (WebRTC to GCS) |

---

## Data Flow

```
                        ┌──────────────────────────────┐
                        │   SpeedyBee F405 (ArduPilot) │
                        │   MAVLink telemetry source    │
                        └──────────┬───────────────────┘
                             USB (/dev/ttyACM0)
                                   │
                                   ▼
             ┌─────────────────────────────────────────────┐
             │            mavlink-router  (Pi 5 hub)       │
             │                                             │
             │  Inputs:                                    │
             │   • FC  → /dev/ttyACM0  (serial)            │
             │   • Node A → 127.0.0.1:14551  (UDP)         │
             │                                             │
             │  Outputs (simultaneous):                    │
             │   • SiK radio → /dev/serial0  (serial)      │
             │   • GCS → <tailscale-ip>:14550  (UDP)       │
             │   • FC  → /dev/ttyACM0  (bidirectional)     │
             └──────┬──────────────┬───────────────────────┘
                    │              │
        ┌───────────┘              └──────────────┐
        ▼                                         ▼
  SiK 900 MHz RF                        Cellular + Tailscale VPN
  (local GCS / QGC)                     (remote GCS / web browser)
        │                                         │
        └────────────── GCS receives both ────────┘
                 (de-duplication by seq number)

             ┌─────────────────────────────────────┐
             │         Node A  (Rust bridge)        │
             │  SUB ← Node B velocity (ZMQ 5556)   │
             │  SUB ← Node C position  (ZMQ 5557)  │
             │  Formats VISION_POSITION_ESTIMATE    │
             │  Sends UDP → 127.0.0.1:14551         │
             │  → mavlink-router → FC + GCS         │
             └──────────▲──────────▲───────────────┘
                        │          │
                   ZMQ PUB    ZMQ PUB
                        │          │
              ┌─────────┘          └──────────┐
              │                               │
    ┌─────────┴──────────┐        ┌───────────┴──────────┐
    │  Node B  (Python)   │        │  Node C  (Python)    │
    │  Optical Flow       │        │  Absolute Localizer  │
    │  cv2 Farneback      │        │  PyCoral + FAISS     │
    │  PUB → :5556        │        │  PUB → :5557         │
    │  REQ → Node D :5555 │        │  2× Coral TPU        │
    └─────────────────────┘        └──────────────────────┘
              │
         ZMQ REQ/REP
              │
    ┌─────────┴──────────┐
    │  Node D  (Python)   │
    │  Elevation Server   │
    │  rasterio + DEM     │
    │  REP → :5555        │
    └─────────────────────┘

    ┌─────────────────────────────────┐
    │  MediaMTX  (Go binary)          │
    │  rpicamera / v4l2 → WebRTC      │
    │  Viewer: http://<ip>:8889       │
    └─────────────────────────────────┘
```

---

## Repository Layout

All VPS code lives under `vps/` in the same repo:

```
vps/
├── WORKPLAN.md               ← this file
├── docker-compose.yml        ← orchestrates all VPS services
├── .env.example              ← device paths, IPs, baud rates
│
├── mavlink-router/
│   └── main.conf             ← mavlink-router configuration
│
├── mediamtx/
│   └── mediamtx.yml          ← MediaMTX camera → WebRTC config
│
├── node_a/                   ← Rust — MAVLink bridge
│   ├── Cargo.toml
│   ├── Dockerfile
│   └── src/
│       └── main.rs
│
├── node_b/                   ← Python — Optical Flow
│   ├── Dockerfile
│   ├── requirements.txt
│   └── optical_flow.py
│
├── node_c/                   ← Python — Absolute Localization
│   ├── Dockerfile
│   ├── requirements.txt
│   └── localization.py
│
├── node_d/                   ← Python — Elevation Server
│   ├── Dockerfile
│   ├── requirements.txt
│   └── elevation_server.py
│
├── data/                     ← mounted volume on Pi 5
│   ├── dem/                  ← GeoTIFF DEM tiles
│   └── satellite_db/        ← FAISS index + tile metadata
│
└── scripts/
    ├── setup_tailscale.sh    ← one-time VPN setup
    ├── setup_pi_uart.sh      ← disable getty, prep serial
    ├── build_satellite_db.py ← offline: generate FAISS index
    └── download_dem.py       ← offline: fetch DEM from OpenTopography
```

---

## ZMQ Interface Contract

All nodes communicate over localhost ZeroMQ sockets with MessagePack-encoded payloads:

| Socket | Port | Pattern | Publisher | Subscriber | Payload |
|---|---|---|---|---|---|
| Elevation | 5555 | REQ/REP | — | Node B → Node D | **REQ:** `{"lat": f64, "lon": f64, "baro_alt_m": f64}` **REP:** `{"agl_m": f64, "ground_elev_m": f64}` |
| Velocity | 5556 | PUB/SUB | Node B | Node A | `{"vx": f64, "vy": f64, "confidence": f64, "ts": u64}` |
| Position | 5557 | PUB/SUB | Node C | Node A | `{"lat": f64, "lon": f64, "confidence": f64, "ts": u64}` |

**Encoding:** MessagePack (fast, compact, cross-language). Topic prefix = `b"vel"` / `b"pos"` for PUB/SUB filtering.

---

## Build Phases & Subagent Assignments

### PHASE 1 — Infrastructure & Comms (no vision code)

> **Goal:** Pi boots, mavlink-router runs, GCS sees telemetry over SiK **and** cellular, video streams over WebRTC.  
> **Can be tested on bench with FC + Pi + SiK + camera. No ML required.**

#### Subagent 1 — mavlink-router container
**Assignment:** Create `vps/mavlink-router/main.conf` and a Docker service definition. The config must:
- Read FC on `/dev/ttyACM0` at 57600 baud.
- Output to SiK on `/dev/serial0` at 57600 baud.
- Output UDP to the GCS Tailscale IP (read from `$GCS_IP` env var), port 14550.
- Accept Node A vision input on `127.0.0.1:14551` UDP.
- Use the `mavlink-router` Docker image (`docker.io/mavlink/mavlink-router`), or build from source if no official ARM64 image exists.
- Log to `/var/log/mavlink-router/`.

#### Subagent 2 — MediaMTX container
**Assignment:** Create `vps/mediamtx/mediamtx.yml` and a Docker service definition. The config must:
- Capture from the forward-facing camera using `rpicamera` source (or fallback to `v4l2` for `/dev/video1`).
- Expose WebRTC viewer on port 8889.
- Expose RTSP on port 8554 (optional secondary consumer).
- Use the `bluenviern/mediamtx` ARM64 image.

#### Subagent 3 — Tailscale setup & Pi prep scripts
**Assignment:** Create `vps/scripts/setup_tailscale.sh` and `vps/scripts/setup_pi_uart.sh`:
- `setup_tailscale.sh`: Install Tailscale, authenticate (prompt for auth key), enable IP forwarding, confirm virtual IP is reachable.
- `setup_pi_uart.sh`: Disable serial-getty on `/dev/ttyAMA0`, remove `console=serial0` from `/boot/cmdline.txt`, verify `/dev/serial0` symlink exists. Reboot reminder.
- Both scripts must be idempotent (safe to run twice).

#### Subagent 4 — docker-compose.yml + .env.example
**Assignment:** Create `vps/docker-compose.yml` orchestrating all services (mavlink-router, mediamtx, node_a, node_b, node_c, node_d) with:
- `restart: always` on every service.
- Shared `vps-net` bridge network.
- Device passthrough for `/dev/ttyACM0`, `/dev/serial0`, `/dev/video0`, `/dev/video1`.
- Volume mounts for `./data/dem` and `./data/satellite_db`.
- Environment variables sourced from `.env`.
- Create `vps/.env.example` with all configurable values and sensible defaults.
- Node services can use placeholder images initially (e.g. `alpine:latest` with `sleep infinity`) — real Dockerfiles come later.

#### Wiring pass (sequential, after all 4)
- Verify `docker compose config` parses cleanly.
- Boot on Pi, confirm mavlink-router sees FC heartbeat, SiK transmits, GCS receives over Tailscale.
- Confirm MediaMTX WebRTC feed visible at `http://<tailscale-ip>:8889`.

---

### PHASE 2 — Python Vision Nodes (B, C, D)

> **Goal:** All three Python nodes run in Docker, communicate over ZMQ, produce real outputs.  
> **Node D has no dependencies. Node B depends on Node D. Node C is independent.**  
> **Build order: D first (or parallel with C), then B.**

#### Subagent 1 — Node D: Elevation Server
**Assignment:** Create `vps/node_d/elevation_server.py`, `requirements.txt`, `Dockerfile`:
- Load a GeoTIFF DEM (NASA DEM 3 m) from `/data/dem/` into memory using `rasterio`.
- Listen on ZMQ REP socket `tcp://*:5555`.
- On receiving `{"lat", "lon", "baro_alt_m"}`, sample the DEM at that coordinate, compute `agl_m = baro_alt_m - ground_elev_m`, reply `{"agl_m", "ground_elev_m"}`.
- Handle out-of-bounds coordinates gracefully (return `{"error": "out_of_bounds"}`).
- Log startup, DEM bounding box, and query rate.
- Dockerfile: `arm64v8/python:3.11-slim`, install `rasterio`, `pyzmq`, `msgpack`.
- Include a `test_elevation.py` that sends a sample query and prints the response.

#### Subagent 2 — Node B: Optical Flow
**Assignment:** Create `vps/node_b/optical_flow.py`, `requirements.txt`, `Dockerfile`:
- Capture frames from `/dev/video0` (down-camera) using OpenCV `VideoCapture`.
- Compute dense optical flow with `cv2.calcOpticalFlowFarneback` between consecutive gray frames.
- Request current AGL from Node D via ZMQ REQ to `tcp://node_d:5555`.
- Scale pixel displacement to metric velocity: `v = (pixel_shift * agl) / (focal_length * dt)`.
- Publish `{"vx", "vy", "confidence", "ts"}` on ZMQ PUB socket `tcp://*:5556` with topic prefix `b"vel"`.
- Configurable: camera index, focal length (pixels), target FPS.
- Graceful degradation: if Node D is unreachable, use last-known AGL; if camera fails, stop publishing (don't crash).
- Dockerfile: `arm64v8/python:3.11-slim`, install `opencv-python-headless`, `pyzmq`, `msgpack`, `numpy`.

#### Subagent 3 — Node C: Absolute Localization
**Assignment:** Create `vps/node_c/localization.py`, `requirements.txt`, `Dockerfile`:
- Load a pre-built FAISS index and metadata (lat/lon per tile) from `/data/satellite_db/`.
- Capture frames from `/dev/video0` (same down-camera, or configurable).
- Run inference on Coral TPU: load a MobileNetV2 feature extractor compiled for Edge TPU (`.tflite` model).
- Use `pycoral` / `tflite_runtime` to extract a 1280-d embedding from each frame.
- Search the FAISS index (`IndexFlatIP`) for the nearest satellite tile.
- If cosine similarity > configurable threshold (e.g. 0.7), publish `{"lat", "lon", "confidence", "ts"}` on ZMQ PUB `tcp://*:5557` with topic prefix `b"pos"`.
- If below threshold, publish nothing (no fix).
- Distribute inference across 2 TPUs using round-robin or pipeline (frame N on TPU 1, frame N+1 on TPU 2).
- Dockerfile: based on `debian:bookworm-slim` ARM64, install `libedgetpu`, `pycoral`, `faiss-cpu`, `pyzmq`, `msgpack`, `numpy`, `Pillow`.
- **Note:** The `.tflite` model and FAISS index are created offline by `scripts/build_satellite_db.py` (Phase 2 Subagent 4).

#### Subagent 4 — Offline Data Pipeline Scripts
**Assignment:** Create `vps/scripts/download_dem.py` and `vps/scripts/build_satellite_db.py`:
- `download_dem.py`:
  - Accept `--bbox` (min_lat, min_lon, max_lat, max_lon) and `--output-dir` (default `../data/dem/`).
  - Download NASA DEM 3 m tiles from OpenTopography API (or direct HTTPS).
  - Merge tiles into a single GeoTIFF using `rasterio` merge.
  - Print coverage summary (bounding box, resolution, file size).
- `build_satellite_db.py`:
  - Accept `--ortho` (path to a geo-referenced satellite GeoTIFF) and `--output-dir` (default `../data/satellite_db/`).
  - Slice the orthoimage into tiles (configurable size, e.g. 256×256 px with geo-coords).
  - Run each tile through a MobileNetV2 TFLite model (CPU mode for offline prep) to extract embeddings.
  - Build a FAISS `IndexFlatIP` from all embeddings.
  - Save `index.faiss` + `metadata.json` (tile index → lat/lon center).
  - Print stats (tile count, index size, time taken).
- Both scripts: `argparse` CLI, progress bars (`tqdm`), requirements in `vps/scripts/requirements-scripts.txt`.

#### Wiring pass (sequential)
- Replace placeholder images in `docker-compose.yml` with real Dockerfile builds.
- Boot all Python nodes. Verify:
  - Node D responds to ZMQ elevation queries.
  - Node B publishes velocity vectors when camera sees ground.
  - Node C publishes position fixes when satellite DB is loaded.
- Use `scripts/test_zmq_listener.py` (create a small script) to subscribe to ports 5556 and 5557 and print messages.

---

### PHASE 3 — Rust Node A (MAVLink Bridge)

> **Goal:** Node A subscribes to Nodes B + C over ZMQ, formats `VISION_POSITION_ESTIMATE`, sends to mavlink-router.  
> **Single subagent — Rust expertise required.**

#### Subagent 1 — Node A: Core State Bridge (Rust)
**Assignment:** Create `vps/node_a/Cargo.toml`, `vps/node_a/src/main.rs`, `vps/node_a/Dockerfile`:
- **Dependencies:** `mavlink` (rust-mavlink crate, `ardupilotmega` feature), `zmq` (zeromq crate), `rmp-serde` (MessagePack), `tokio` (async runtime), `log` + `env_logger`.
- **Logic:**
  1. Subscribe to Node B velocity on `tcp://node_b:5556` (topic `b"vel"`).
  2. Subscribe to Node C position on `tcp://node_c:5557` (topic `b"pos"`).
  3. Maintain latest velocity + position in memory with timestamps.
  4. At configurable rate (default 30 Hz), if data is fresh (< 500 ms old):
     - Package into `VISION_POSITION_ESTIMATE` message (x, y, z from Node C lat/lon converted to local NED; vx, vy from Node B).
     - Send via UDP to `127.0.0.1:14551` (mavlink-router picks it up).
  5. If data is stale, stop sending (let ArduPilot EKF3 coast on IMU alone — safe degradation).
- **Coordinate conversion:** Use a fixed reference point (home lat/lon from env or first Node C fix) to convert lat/lon to local NED meters.
- **Dockerfile:** Multi-stage build:
  - Stage 1: `rust:1.75-slim-bookworm` → `cargo build --release --target aarch64-unknown-linux-gnu`.
  - Stage 2: `debian:bookworm-slim` ARM64 → copy binary, install `libzmq5`.
  - Cache `apt` and `cargo registry` layers aggressively.
- **Config:** All parameters via environment variables (`NODE_B_ADDR`, `NODE_C_ADDR`, `MAVLINK_OUT_ADDR`, `PUBLISH_HZ`, `HOME_LAT`, `HOME_LON`).

#### Wiring pass
- Build ARM64 image on Ubuntu PC: `docker buildx build --platform linux/arm64 -t vps-node-a ./node_a`.
- Verify Node A connects to ZMQ sockets and emits UDP MAVLink.
- On Pi: check `VISION_POSITION_ESTIMATE` appears in MAVLink Inspector (QGroundControl or GCS web UI).

---

### PHASE 4 — Integration & Hardening

> **Goal:** Full system boots reliably, recovers from crashes, handles all failure modes.

#### Subagent 1 — Watchdog & Health Monitoring
**Assignment:** Create `vps/scripts/healthcheck.py`:
- Periodic health probe for each node:
  - mavlink-router: check heartbeat count on UDP 14550.
  - Node D: send ZMQ REQ, expect REP within 1 s.
  - Node B: subscribe to ZMQ PUB 5556, expect message within 2 s.
  - Node C: subscribe to ZMQ PUB 5557, expect message within 5 s (lower rate OK).
  - Node A: check UDP packets on 14551.
- Expose as HTTP `/health` endpoint (port 8080) for docker-compose healthcheck.
- Log warnings when nodes go unhealthy; optionally send MAVLink `STATUSTEXT` warning to GCS.

#### Subagent 2 — Graceful Degradation Logic
**Assignment:** Harden all nodes:
- Node B: if camera disconnects, log error, retry every 2 s, stop publishing velocity (Node A will notice stale data).
- Node C: if TPU detaches, fall back to CPU inference (slower but alive). If FAISS index missing, refuse to start with clear error. If no match found, don't publish garbage.
- Node D: if DEM file missing at startup, exit with clear error (don't silently return 0 elevation).
- Node A: if no ZMQ data for > 1 s, stop sending `VISION_POSITION_ESTIMATE` (ArduPilot EKF3 will gracefully coast on IMU). Log the dropout.
- All nodes: structured JSON logging to stdout (Docker captures it).

#### Subagent 3 — Systemd + Boot Persistence
**Assignment:** Create `vps/scripts/install_service.sh`:
- Install a systemd service that runs `docker compose up` in `/opt/vps/` on boot.
- `Restart=always`, `RestartSec=5`.
- `WantedBy=multi-user.target`.
- Include `ExecStartPre` to wait for network (Tailscale interface up).
- Create `vps/scripts/deploy_to_pi.sh`: rsync `vps/` to Pi, build images, install service, start.

#### Subagent 4 — Logging & Telemetry Dashboard
**Assignment:** Create `vps/scripts/log_viewer.py`:
- Simple web UI (FastAPI + HTML) on port 8081 showing:
  - Live docker logs from all containers (via Docker API or `docker compose logs -f`).
  - Node health status (green/yellow/red) from healthcheck endpoint.
  - Latest ZMQ message from each node (velocity, position, elevation).
  - MAVLink message rate (msgs/sec) to FC and GCS.
- Accessible via Tailscale from the GCS machine.

#### Wiring pass
- Full power-cycle test: unplug Pi, replug, verify all services auto-start within 60 s.
- Kill individual containers, verify they auto-restart.
- Disconnect camera, verify Node B degrades gracefully.
- Disconnect cellular, verify SiK still carries telemetry.

---

### PHASE 5 — Testing & Tuning

> **Goal:** Validate the full pipeline from bench to flight.**

#### Task 5.1 — Static Ground Test (no props)
- Power up full system on bench.
- Verify in GCS:
  - [ ] Telemetry arrives over SiK radio.
  - [ ] Telemetry arrives over Tailscale/cellular.
  - [ ] WebRTC video feed visible at `http://<tailscale-ip>:8889`.
  - [ ] `VISION_POSITION_ESTIMATE` messages appear in MAVLink Inspector.
  - [ ] Elevation queries return correct AGL for known coordinates.

#### Task 5.2 — Walk Test
- Carry the aircraft outside (powered, no props).
- Walk around an open area.
- Monitor:
  - [ ] Optical flow velocity tracks walking speed/direction.
  - [ ] Absolute localization returns fixes with >0.7 confidence.
  - [ ] `VISION_POSITION_ESTIMATE` updates position in real-time.
  - [ ] ArduPilot EKF3 fuses vision data (check EKF status flags).

#### Task 5.3 — Flight Test (GPS-assisted first)
- Fly in normal GPS mode.
- Log both GPS trajectory and VPS trajectory.
- Compare in post-flight analysis.
- Tune:
  - ArduPilot `EK3_SRC1_POSXY`, `EK3_SRC1_VELXY` parameters to blend vision.
  - Node A publish rate vs. EKF3 acceptance rate.
  - Node C confidence threshold.
  - Optical flow focal length calibration.

#### Task 5.4 — GPS-Denied Flight
- Only after 5.3 shows convergence.
- Disable GPS in ArduPilot (`GPS_TYPE=0` or `SIM_GPS_DISABLE=1`).
- Fly short patterns, monitor EKF health.
- If EKF rejects vision data, check timestamp sync and coordinate frame.

---

## Subagent Parallelism Map

```
TIME ──────────────────────────────────────────────────────►

PHASE 1 (Infra)
  ├─ Subagent 1 (mavlink-router)  ─┐
  ├─ Subagent 2 (MediaMTX)        ─┤─── all parallel ─── Wiring Pass 1
  ├─ Subagent 3 (Tailscale/UART)  ─┤
  └─ Subagent 4 (compose + env)   ─┘

PHASE 2 (Python Nodes)
  ├─ Subagent 1 (Node D elevation) ─┐
  ├─ Subagent 3 (Node C localize)  ─┤─ parallel (no deps)
  ├─ Subagent 4 (offline scripts)  ─┤
  │                                  │
  │   after Node D interface defined:│
  └─ Subagent 2 (Node B opt.flow)  ─┘─── Wiring Pass 2

PHASE 3 (Rust Node A)
  └─ Subagent 1 (Node A bridge)   ───── Wiring Pass 3

PHASE 4 (Hardening)
  ├─ Subagent 1 (healthcheck)     ─┐
  ├─ Subagent 2 (degradation)     ─┤─── all parallel ─── Wiring Pass 4
  ├─ Subagent 3 (systemd/deploy)  ─┤
  └─ Subagent 4 (log viewer)      ─┘

PHASE 5 (Testing)
  └─ Sequential: 5.1 → 5.2 → 5.3 → 5.4
```

---

## Robustness Guarantees

| Failure | System behavior |
|---|---|
| Camera disconnects | Node B stops publishing; Node A detects stale data, stops VISION msgs; EKF3 coasts on IMU |
| Coral TPU detaches | Node C falls back to CPU inference (slower); or stops publishing → same as above |
| DEM file missing | Node D refuses to start (clear error); Node B can't get AGL → uses last-known or stops |
| Cellular drops | SiK radio still carries full telemetry; GCS auto-switches (MAVLink seq dedup) |
| SiK radio drops | Cellular still carries full telemetry; same dedup logic |
| Both comms drop | Aircraft is on its own — ArduPilot failsafe (RTL/land) triggers on GCS heartbeat timeout |
| Node A crash | Docker restarts it (`restart: always`); FC doesn't receive VISION → EKF3 falls back to IMU+GPS |
| Pi 5 reboots | systemd restarts docker-compose; full stack recovers in ~30 s |
| FAISS index corrupt | Node C detects load error, refuses to start; clean error in logs |
| All VPS nodes down | mavlink-router still forwards raw FC telemetry; aircraft flies normally on GPS if available |

---

## Environment Variables (`.env`)

| Variable | Default | Description |
|---|---|---|
| `FC_DEVICE` | `/dev/ttyACM0` | Flight controller serial device |
| `FC_BAUD` | `57600` | FC baud rate |
| `SIK_DEVICE` | `/dev/serial0` | SiK radio serial device |
| `SIK_BAUD` | `57600` | SiK baud rate |
| `GCS_IP` | `10.10.10.5` | GCS Tailscale IP |
| `GCS_PORT` | `14550` | GCS MAVLink UDP port |
| `CAMERA_DOWN` | `/dev/video0` | Down-facing camera device |
| `CAMERA_FWD` | `/dev/video1` | Forward-facing camera device |
| `DEM_PATH` | `/data/dem/` | Path to GeoTIFF DEM files |
| `SATELLITE_DB_PATH` | `/data/satellite_db/` | Path to FAISS index |
| `HOME_LAT` | `0.0` | Reference home latitude for NED conversion |
| `HOME_LON` | `0.0` | Reference home longitude for NED conversion |
| `NODE_A_HZ` | `30` | VISION_POSITION_ESTIMATE publish rate |
| `MATCH_THRESHOLD` | `0.7` | Node C cosine similarity threshold |
| `FOCAL_LENGTH_PX` | `800` | Down-camera focal length in pixels |

---

## Quick-start Commands

```bash
# 1. Prepare the Pi (run once)
ssh pi@<pi-ip>
sudo bash vps/scripts/setup_pi_uart.sh
sudo bash vps/scripts/setup_tailscale.sh

# 2. Download DEM data (run on dev machine or Pi)
cd vps
python scripts/download_dem.py --bbox 33.0 -117.5 33.5 -117.0 --output-dir data/dem/

# 3. Build satellite image database (run on dev machine)
python scripts/build_satellite_db.py --ortho /path/to/satellite.tif --output-dir data/satellite_db/

# 4. Deploy to Pi
bash scripts/deploy_to_pi.sh pi@<pi-ip>

# 5. Start everything
ssh pi@<pi-ip>
cd /opt/vps && docker compose up -d

# 6. Verify
# Open http://<tailscale-ip>:8889 for video
# Open QGroundControl/GCS → connect to <tailscale-ip>:14550
# Open http://<tailscale-ip>:8081 for VPS dashboard
```
