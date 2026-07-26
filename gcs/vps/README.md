# VPS — Visual Positioning System

Onboard computer vision stack for GPS-denied flight on a **Raspberry Pi 5** + **Google Coral TPU**.  
Designed to run alongside ArduPilot and feed `VISION_POSITION_ESTIMATE` MAVLink messages to the flight controller's built-in EKF3.

> **Agent quick-start:** Read this file top-to-bottom. Everything is self-contained. Start at [Build Order](#build-order).

---

## Table of Contents

1. [System Overview](#system-overview)
2. [Hardware](#hardware)
3. [Architecture](#architecture)
4. [Directory Layout](#directory-layout)
5. [Environment Variables](#environment-variables)
6. [ZMQ Interface Contract](#zmq-interface-contract)
7. [Build Order](#build-order)
8. [Deployment](#deployment)
9. [Testing Checklist](#testing-checklist)
10. [What Is Not Yet Done](#what-is-not-yet-done)
11. [Moving to a Separate Repository](#moving-to-a-separate-repository)
12. [GCS Integration Reference](#gcs-integration-reference)

---

## System Overview

The VPS sits entirely on the Raspberry Pi 5. It runs as a set of Docker containers that communicate over **ZeroMQ** sockets and forward fused position data to **ArduPilot EKF3** via MAVLink. The GCS (separate repo/service) receives identical telemetry over both the SiK radio and the cellular VPN — no special GCS changes are required for basic operation.

```
FC (SpeedyBee F405)
    │ USB /dev/ttyACM0
    ▼
mavlink-router  ─────────────────────────────────────────────────────┐
    │                                                                 │
    ├─► SiK Radio /dev/serial0 ──► GCS (local RF)                   │
    └─► UDP <GCS_IP>:14550 ──────► GCS (Tailscale / cellular)        │
                                                                      │ UDP 127.0.0.1:14551
Node A  (Rust)  ◄── ZMQ SUB ── Node B  (Optical Flow)               │
    │            ◄── ZMQ SUB ── Node C  (Abs. Localization)          │
    └───────────────────────────────────────────────────────────────►┘

Node B  ◄── ZMQ REQ ── Node D  (Elevation Server)

Camera (down) ──► Node B + Node C
Camera (fwd)  ──► MediaMTX ──► WebRTC ──► GCS browser :8889
```

---

## Hardware

| Component | Role | Interface |
|---|---|---|
| Raspberry Pi 5 (4/8 GB) | Onboard computer | — |
| SpeedyBee F405 (ArduPilot) | Flight controller | USB → `/dev/ttyACM0` |
| 3DR SiK 900 MHz (3.3 V) | RF telemetry to local GCS | GPIO UART → `/dev/serial0` |
| USB LTE/5G modem | Cellular internet uplink | USB → `wwan0` / `usb0` |
| Google Coral USB TPU ×2 | MobileNetV2 inference (Node C) | USB 3.0 |
| Down-facing camera | Optical flow + localization | `/dev/video0` |
| Forward-facing camera | WebRTC live video to GCS | `/dev/video1` |

**GPIO wiring for SiK radio:**  
`Pi GPIO 8 (TXD0) ─► SiK RX`  
`Pi GPIO 10 (RXD0) ◄─ SiK TX`  
`Pi GPIO 6 (GND) ─── SiK GND`  
3.3 V TTL — no level shifter needed.

---

## Architecture

### Services

| Service | Language | Image | Role |
|---|---|---|---|
| `mavlink-router` | C++ | built from source | MAVLink hub: FC ↔ SiK ↔ GCS ↔ Node A |
| `mediamtx` | Go | `bluenviern/mediamtx` | Camera → WebRTC + RTSP |
| `node_d` | Python 3.11 | `python:3.11-slim-bookworm` | Elevation (DEM) → AGL altitude |
| `node_b` | Python 3.11 | `python:3.11-slim-bookworm` | Optical flow → velocity |
| `node_c` | Python 3.11 | `debian:bookworm-slim` | Coral TPU → absolute position |
| `node_a` | Rust 1.75 | multi-stage ARM64 | ZMQ → `VISION_POSITION_ESTIMATE` |

All services run with `restart: always` via Docker Compose — they auto-recover from crashes.

### Data flow (step by step)

1. **Node D** loads the GeoTIFF DEM into RAM on startup. Listens on ZMQ REP `:5555`.
2. **Node B** reads frames from `/dev/video0`, computes Farneback optical flow, asks Node D for AGL, scales pixels → m/s, publishes `vel` on ZMQ PUB `:5556`.
3. **Node C** runs MobileNetV2 on Coral TPU(s), searches FAISS index of satellite tile embeddings, publishes `pos` on ZMQ PUB `:5557` when match confidence ≥ threshold.
4. **Node A** subscribes to `vel` + `pos`, converts to local NED frame, builds a `VISION_POSITION_ESTIMATE` MAVLink message, sends it over UDP to `127.0.0.1:14551`.
5. **mavlink-router** receives that UDP packet and forwards it to both the SiK serial port and the GCS UDP endpoint.
6. **ArduPilot EKF3** receives `VISION_POSITION_ESTIMATE` and blends it with IMU, baro, and GPS data.

---

## Directory Layout

```
vps/
├── README.md                    ← you are here
├── INTEGRATION.md               ← changes needed in the GCS repo
├── WORKPLAN.md                  ← full 5-phase build plan + subagent assignments
├── docker-compose.yml           ← orchestrates all services
├── .env.example                 ← copy to .env and configure
├── .gitignore                   ← excludes data files and build artefacts
│
├── mavlink-router/
│   ├── Dockerfile               ← builds mavlink-router from source (ARM64)
│   └── main.conf                ← uart/udp endpoints
│
├── mediamtx/
│   └── mediamtx.yml             ← rpicamera → WebRTC :8889
│
├── node_a/                      ← Rust MAVLink bridge
│   ├── Cargo.toml
│   ├── Dockerfile               ← multi-stage ARM64 cross-compile
│   └── src/main.rs
│
├── node_b/                      ← Python optical flow
│   ├── Dockerfile
│   ├── requirements.txt
│   └── optical_flow.py
│
├── node_c/                      ← Python + Coral TPU localization
│   ├── Dockerfile
│   ├── requirements.txt
│   └── localization.py
│
├── node_d/                      ← Python elevation server
│   ├── Dockerfile
│   ├── requirements.txt
│   ├── elevation_server.py
│   └── test_elevation.py
│
├── data/                        ← NOT committed (large binary data)
│   ├── dem/                     ← GeoTIFF DEM files
│   └── satellite_db/            ← FAISS index + metadata.json
│
└── scripts/
    ├── setup_pi_uart.sh         ← disable GPIO serial console on Pi
    ├── setup_tailscale.sh       ← install + authenticate Tailscale VPN
    ├── deploy_to_pi.sh          ← rsync + build + systemd install
    ├── download_dem.py          ← fetch NASA DEM from OpenTopography
    ├── build_satellite_db.py    ← slice satellite GeoTIFF → FAISS index
    ├── test_zmq_listener.py     ← subscribe to Node B + C and print msgs
    └── requirements-scripts.txt ← deps for offline scripts
```

---

## Environment Variables

Copy `.env.example` to `.env` before running anything.

| Variable | Default | Description |
|---|---|---|
| `FC_DEVICE` | `/dev/ttyACM0` | Flight controller USB serial |
| `FC_BAUD` | `57600` | FC baud rate |
| `SIK_DEVICE` | `/dev/serial0` | 3DR SiK GPIO UART |
| `SIK_BAUD` | `57600` | SiK baud rate |
| `GCS_IP` | `10.10.10.5` | GCS machine Tailscale IP |
| `GCS_PORT` | `14550` | GCS MAVLink UDP port |
| `CAMERA_DOWN` | `/dev/video0` | Down-facing camera |
| `CAMERA_FWD` | `/dev/video1` | Forward-facing camera (WebRTC) |
| `DEM_PATH` | `/data/dem/` | GeoTIFF DEM directory |
| `SATELLITE_DB_PATH` | `/data/satellite_db/` | FAISS index directory |
| `HOME_LAT` | `0.0` | Reference latitude for NED conversion |
| `HOME_LON` | `0.0` | Reference longitude for NED conversion |
| `NODE_A_HZ` | `30` | `VISION_POSITION_ESTIMATE` publish rate |
| `MATCH_THRESHOLD` | `0.7` | Node C cosine similarity threshold |
| `FOCAL_LENGTH_PX` | `800` | Down-camera focal length in pixels |

---

## ZMQ Interface Contract

MessagePack-encoded payloads over ZeroMQ. All sockets are localhost unless otherwise noted.

### Node D — Elevation Server
- **Socket:** `tcp://*:5555`, pattern `REP`
- **Request:** `{"lat": float, "lon": float, "baro_alt_m": float}`
- **Reply (success):** `{"agl_m": float, "ground_elev_m": float}`
- **Reply (error):** `{"error": "out_of_bounds" | "nodata" | <string>}`

### Node B — Velocity Publisher
- **Socket:** `tcp://*:5556`, pattern `PUB`
- **Topic prefix:** `b"vel"`
- **Payload:** `{"vx": float, "vy": float, "confidence": float, "ts": int (µs)}`
- **Rate:** Target FPS (default 30), configurable via `TARGET_FPS`

### Node C — Position Publisher
- **Socket:** `tcp://*:5557`, pattern `PUB`
- **Topic prefix:** `b"pos"`
- **Payload:** `{"lat": float, "lon": float, "confidence": float, "ts": int (µs)}`
- **Rate:** ~5 FPS (TPU inference bound); no message sent when confidence < `MATCH_THRESHOLD`

---

## Build Order

Follow this sequence. Phases within a phase can be parallelised across agents.

### Prerequisites (do first, once)

```bash
# 1. Pi UART setup (run on Pi, then reboot)
sudo bash vps/scripts/setup_pi_uart.sh
sudo reboot

# 2. VPN (run on Pi)
sudo bash vps/scripts/setup_tailscale.sh

# 3. Get the Pi's Tailscale IP, put it in .env
# GCS_IP=<tailscale-pi-ip>  (on the GCS machine)
# GCS_IP=<tailscale-gcs-ip> (in vps/.env on the Pi)

# 4. Download DEM (run on dev machine or Pi; needs bbox for your flight area)
python vps/scripts/download_dem.py \
    --bbox <south> <west> <north> <east> \
    --output-dir vps/data/dem/

# 5. Build satellite database (run on dev machine with GPU/CPU)
python vps/scripts/build_satellite_db.py \
    --ortho /path/to/satellite.tif \
    --output-dir vps/data/satellite_db/
```

### Phase 1 — Infra (no vision code needed)

Tasks (all parallel):
- `mavlink-router` container running and connecting to FC
- `mediamtx` container streaming camera
- Tailscale VPN verified
- `docker-compose.yml` starts all services

Verify:
```bash
# On Pi
cd /opt/vps && docker compose up -d
docker compose logs -f mavlink-router

# On GCS
# Open QGroundControl → connect to <pi-tailscale-ip>:14550
# Open browser → http://<pi-tailscale-ip>:8889
```

### Phase 2 — Python Nodes (B, C, D)

Build order within phase: D first (or parallel with C), then B (depends on D's interface).

```bash
# Quick local test for Node D (on dev machine, no Pi needed)
cd vps/node_d
pip install -r requirements.txt
python elevation_server.py &
python test_elevation.py --addr tcp://localhost:5555 --lat 33.2 --lon -117.3

# Monitor ZMQ output from nodes B and C
python vps/scripts/test_zmq_listener.py
```

### Phase 3 — Rust Node A

```bash
# Build ARM64 image on Ubuntu using buildx
cd vps
docker buildx create --use --name vps-builder 2>/dev/null || true
docker buildx build --platform linux/arm64 \
    -t vps-node-a:arm64 ./node_a --load
```

**Known incomplete items in `node_a/src/main.rs`:**
- MAVLink CRC is a placeholder `0` — replace with proper CRC-16/MCRF4XX using the `mavlink` crate's message builder (`mavlink::write_versioned_msg`) before flying.
- Coordinate conversion uses a flat-Earth approximation (fine for < 5 km radius).

### Phase 4 — Integration & Hardening (see `WORKPLAN.md`)

Full list of hardening tasks is in [WORKPLAN.md](./WORKPLAN.md) Phase 4.

---

## Deployment

```bash
# Deploy from dev machine to Pi (rsync + build + systemd enable + start)
bash vps/scripts/deploy_to_pi.sh pi@<pi-ip-or-tailscale-ip>

# Check status on Pi
ssh pi@<pi-ip> "sudo systemctl status vps.service"
ssh pi@<pi-ip> "cd /opt/vps && docker compose logs -f"
```

The deploy script:
1. `rsync`s `vps/` → `/opt/vps/` on the Pi (excludes `data/`, `.env`, `node_a/target`).
2. Runs `docker compose build` on the Pi.
3. Installs a `systemd` service that starts the stack on boot (`restart: always`).

---

## Testing Checklist

### Static ground test (no props)
- [ ] GCS sees heartbeat over SiK radio
- [ ] GCS sees heartbeat over Tailscale/cellular
- [ ] WebRTC video visible at `http://<pi-tailscale-ip>:8889`
- [ ] `VISION_POSITION_ESTIMATE` appears in MAVLink Inspector
- [ ] Node D responds to elevation queries
- [ ] Node B publishes velocity vectors
- [ ] Node C publishes position fixes (requires satellite DB)

### Walk test (carry powered aircraft outdoors)
- [ ] Optical flow velocity tracks walking direction and speed
- [ ] Absolute localization returns fixes with > 0.7 confidence
- [ ] ArduPilot EKF3 fuses vision (check `EKF_STATUS_REPORT`)

### Flight test progression
1. GPS-assisted mode — compare GPS vs VPS trajectory, tune EKF3 weights
2. GPS-denied mode — only after step 1 shows convergence

---

## What Is Not Yet Done

These items must be completed before the system is flight-ready:

| Item | File | Work needed |
|---|---|---|
| MAVLink CRC | `node_a/src/main.rs` | Replace placeholder `0` with real CRC-16/MCRF4XX; use `mavlink::write_versioned_msg` |
| Edge TPU model | `node_c/` | Download + compile MobileNetV2 feature extractor `.tflite` with `edgetpu_compiler`; place in `/models/` |
| DEM data | `data/dem/` | Run `download_dem.py` for your flight area |
| Satellite DB | `data/satellite_db/` | Run `build_satellite_db.py` with your georef satellite orthoimage |
| `HOME_LAT`/`HOME_LON` | `.env` | Set to your actual takeoff coordinates before flight |
| mavlink-router ARM64 | `mavlink-router/Dockerfile` | Test build on Pi; optionally use prebuilt APT package if available |
| Healthcheck server | `scripts/` | Phase 4 Subagent 1: HTTP `/health` endpoint aggregating all node states |
| Log viewer UI | `scripts/` | Phase 4 Subagent 4: FastAPI + HTML dashboard on `:8081` |
| Degradation hardening | all nodes | Phase 4 Subagent 2: camera reconnect loops, stale-data guards |
| Systemd install tested | `scripts/deploy_to_pi.sh` | End-to-end reboot test on real Pi |

---

## Moving to a Separate Repository

`vps/` is fully self-contained. To extract it:

```bash
# 1. Clone the GCS repo and filter-branch (preserves git history for vps/)
git clone https://github.com/Adityadikonda10/gcs.git gcs-full
cd gcs-full
git subtree split --prefix vps --branch vps-standalone

# 2. Create new repo on GitHub (e.g. Adityadikonda10/vps)
# 3. Push the split branch as main
git remote add vps-origin https://github.com/Adityadikonda10/vps.git
git push vps-origin vps-standalone:main

# 4. Clone and verify
git clone https://github.com/Adityadikonda10/vps.git
ls vps/   # should show README.md, docker-compose.yml, node_a/, …
```

No files in `vps/` depend on anything outside `vps/`. The GCS repo root is untouched.

---

## GCS Integration Reference

See [INTEGRATION.md](./INTEGRATION.md) for the full list of changes to make in the GCS repo to display VPS telemetry, live video, and health status in the browser UI.
