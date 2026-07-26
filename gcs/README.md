# GCS — Ground Control Station

A fully functional UAV ground control station with a 3D CesiumJS globe, real-time MAVLink telemetry, and command uplink. Inspired by Palantir Gotham / Anduril Lattice.

**Stack:** FastAPI · WebSocket · pymavlink · CesiumJS

## Current Status

- VPS UI observability is integrated (status, age, alerts, preflight checks).
- Hardware-free simulation is available in `sim/` for end-to-end testing.
- Practical implementation progress log: `docs/IMPLEMENTATION_STATUS.md`.
- Run and validation steps: `docs/RUN_GUIDE.md`.

---

## Running with Docker (recommended — cross-platform)

### Prerequisites
- [Docker Desktop](https://www.docker.com/products/docker-desktop/) (macOS / Windows / Linux)

### 1 · Configure

```bash
cp .env.example .env
# Edit .env if needed (default: SITL over UDP on port 14550)
```

### 2 · SITL mode (no hardware — works on all platforms)

Start ArduPilot SITL on the **host**, outputting to UDP 14550:

```bash
# In your ArduPilot directory:
sim_vehicle.py -v ArduCopter --out=127.0.0.1:14550
```

Then start the GCS:

```bash
docker compose up --build
```

Open **http://localhost:8000** in your browser.

### 3 · Real hardware (Linux only via Docker)

On **Linux** only — USB serial devices can be passed through to the container.

```bash
# Grant serial port access once (then log out and back in):
sudo usermod -aG dialout $USER

# Set your port in .env:
echo "SERIAL_DEVICE=/dev/ttyACM0" >> .env

docker compose -f docker-compose.yml -f docker-compose.hardware.yml up --build
```

### 4 · Real hardware on macOS / Windows

Docker Desktop runs inside a VM so USB serial is **not** directly accessible.
Use a MAVProxy UDP bridge instead — run this on your host:

```bash
# Install once:
pip install MAVProxy

# Bridge serial → UDP (replace /dev/cu.usbmodem* with your port):
mavproxy.py --master=/dev/cu.usbmodem14201 --baudrate=57600 \
            --out=udp:127.0.0.1:14550
```

Then start GCS normally (`docker compose up --build`). The container receives
telemetry over UDP from the MAVProxy bridge.

---

## Running without Docker (local dev)

```bash
python -m venv gcsenv
source gcsenv/bin/activate          # Windows: gcsenv\Scripts\activate
pip install -r requirements.txt

# SITL:
SERIAL_DEVICE=udpin:0.0.0.0:14550 uvicorn main:app --reload

# Hardware (macOS/Linux):
SERIAL_DEVICE=/dev/ttyACM0 uvicorn main:app --reload
```

Open **http://localhost:8000**.

### Direct run (now supported)

```bash
/home/gaurav/miniconda3/bin/python main.py
```

Then open:

- Backend: `http://127.0.0.1:8000`
- Frontend: `http://127.0.0.1:8001` (run `python serve.py 8001`)

---

## Configuration

All settings via environment variables (or `.env` file):

| Variable | Default | Description |
|---|---|---|
| `SERIAL_DEVICE` | `/dev/ttyACM0` | MAVLink connection string |
| `SERIAL_BAUD` | `57600` | Serial baud rate |
| `BROADCAST_HZ` | `20` | Telemetry WebSocket broadcast rate |
| `GCS_PORT` | `8000` | Host port (Docker only) |
| `SITL_UDP_PORT` | `14550` | SITL UDP port (Docker only) |

**MAVLink connection string examples:**

| String | Use case |
|---|---|
| `/dev/ttyACM0` | Linux USB serial |
| `/dev/cu.usbmodem14201` | macOS USB serial (on-host only) |
| `udpin:0.0.0.0:14550` | Receive UDP from SITL |
| `tcp:192.168.1.10:5760` | TCP MAVProxy endpoint |

---

## REST API

| Method | Path | Description |
|---|---|---|
| `GET` | `/health` | Health check + client count |
| `GET` | `/state` | Latest telemetry snapshot (JSON) |
| `WS` | `/ws/telemetry` | Live telemetry stream (20 Hz) |
| `POST` | `/cmd/arm` | Arm motors |
| `POST` | `/cmd/disarm` | Disarm motors |
| `POST` | `/cmd/takeoff` | Takeoff — body: `{"alt": 10.0}` |
| `POST` | `/cmd/land` | Land |
| `POST` | `/cmd/rtl` | Return to launch |
| `POST` | `/cmd/loiter` | Loiter — body: `{"time": 30, "alt": 50}` |
| `POST` | `/cmd/mission` | Upload waypoints — body: `{"waypoints": [...]}` |

---

## Project structure

```
gcs/
├── docs/
│   ├── IMPLEMENTATION_STATUS.md
│   └── RUN_GUIDE.md
├── main.py                  # FastAPI app, WebSocket, command endpoints
├── chatgen.py               # MAVLink parser (20+ message types)
├── requirements.txt         # Full dev dependencies
├── requirements-docker.txt  # Minimal production dependencies
├── Dockerfile
├── docker-compose.yml       # SITL / UDP mode (default)
├── docker-compose.hardware.yml  # Serial hardware override (Linux)
├── .env.example
└── static/
    ├── index.html           # UI entry point
    ├── css/gcs.css          # Dark tactical theme
    └── js/
        ├── app.js           # Entry point — wires everything
        ├── config.js        # Cesium token + constants
        ├── store.js         # Observable telemetry state
        ├── websocket.js     # WS connection manager
        ├── map.js           # CesiumJS 3D globe
        ├── panels.js        # Telemetry DOM renderers
        ├── commands.js      # Command button handlers
        └── horizon.js       # Canvas attitude indicator

├── sim/
│   ├── run_sim.py           # Full software-only VPS test harness
│   ├── synthetic_cam.py     # Camera stream simulator
│   ├── mock_localization.py # Position publisher mock
│   └── mock_elevation.py    # Elevation service mock

└── vps/
    ├── node_a/              # Rust MAVLink bridge
    ├── node_b/              # Optical flow
    ├── node_c/              # Localization + safety gating + dynamic fallback
    ├── node_cam/            # Camera broker
    ├── geo_matching/        # ORB / geometric verification pipeline
    └── docker-compose.yml   # VPS stack orchestration
```
