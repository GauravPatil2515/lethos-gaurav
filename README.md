# Lethos-AI — Defense-Grade Ground Control Station with AI/ML Auditing

A modular, extensible Ground Control Station (GCS) for UAVs featuring MAVLink telemetry, real-time CesiumJS 3D mapping, distributed VPS (Visual Positioning System) nodes, hardware-free simulation, and a roadmap for defense-grade AI/ML auditing capabilities.

---

## 🎯 Project Overview

**Lethos-AI** transforms a capable open-source GCS into a **Defense Operating System (DOS)** — a system that not only controls drones but continuously audits their behavior, secures their communications, and enables intelligent autonomous operations.

### Current State (Solid Foundation)
- ✅ **FastAPI backend** with multi-vehicle MAVLink telemetry (UDP/TCP/Serial)
- ✅ **WebSocket telemetry streaming** at 20 Hz with CesiumJS 3D globe frontend
- ✅ **Complete REST API** for arm/disarm/takeoff/land/RTL/mission/waypoint/param commands
- ✅ **Hardware-free simulation stack** (synthetic camera → optical flow → localization → MAVLink bridge)
- ✅ **Distributed VPS microservices** (Rust bridge, Python optical flow/localization, camera broker)
- ✅ **Docker deployment** with multi-platform support
- ✅ **Tlog flight log recording** (binary MAVLink for post-flight analysis)

### Defense-Grade Roadmap (In Progress)
| Phase | Focus | Timeline |
|-------|-------|----------|
| **1** | Security Hardening (MAVLink signing, RBAC, tamper-evident audit logs) | Weeks 1–4 |
| **2** | AI/ML Auditing (anomaly detection, geofencing, behavior verification, mission validation) | Weeks 5–10 |
| **3** | Advanced Autonomy (AI mission planning, precision landing CV, swarm coordination) | Weeks 11–16 |
| **4** | Deployment & Validation (HIL, security testing, AI validation, certification artifacts) | Weeks 17–20 |

---

## 🏗️ Repository Structure

```
lethos-ai/
├── gcs/                          # Ground Control Station (primary)
│   ├── gcs/
│   │   ├── main.py               # FastAPI app, WebSocket, REST endpoints
│   │   ├── chatgen.py            # MAVLink parser (20+ message types)
│   │   ├── core/
│   │   │   ├── connection_manager.py  # WebSocket client manager
│   │   │   └── vehicle_manager.py     # MAVLink links + vehicle registry
│   │   ├── security/
│   │   │   └── auth.py           # JWT authentication
│   │   ├── sim/                  # Hardware-free simulation harness
│   │   │   ├── run_sim.py
│   │   │   ├── synthetic_cam.py
│   │   │   ├── mock_localization.py
│   │   │   └── mock_elevation.py
│   │   ├── vps/                  # Visual Positioning System nodes
│   │   │   ├── node_a/           # Rust MAVLink bridge (ZMQ → MAVLink)
│   │   │   ├── node_b/           # Optical flow (OpenCV)
│   │   │   ├── node_c/           # Localization + safety gating
│   │   │   ├── node_cam/         # Camera broker
│   │   │   ├── node_d/           # Elevation lookup
│   │   │   └── geo_matching/     # ORB + geometric verification pipeline
│   │   ├── tests/
│   │   │   └── test_uav_parser.py    # 26 unit tests for MAVLink parser
│   │   ├── requirements.txt      # Full dev dependencies
│   │   ├── Dockerfile
│   │   └── docker-compose.yml
│   └── docs/
├── Model/                        # ML models / computer vision (separate)
│   ├── scripts/                  # Training, export, dataset prep
│   └── deploy/
└── claude/                       # Project analysis docs (AUDIT.md, Review1.md, etc.)
```

---

## 🚀 Quick Start

### Prerequisites
- Python 3.12+
- Rust 1.70+ (for VPS Node A)
- Docker & Docker Compose (recommended)
- NVIDIA GPU (for AI/ML workloads in Phase 2+)

### Option 1: Docker (Recommended)
```bash
cd gcs/gcs
cp .env.example .env  # Configure VIDEO_URL, MAV_CONNECTION, etc.
docker compose up --build
```
Access UI at `http://localhost:8000` | API docs at `http://localhost:8000/docs`

### Option 2: Local Development
```bash
cd gcs/gcs
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt

# Build Rust VPS bridge
cd vps/node_a && cargo build --release

# Run backend
cd ../../
python main.py
```

### Option 3: Simulation-Only (No Hardware)
```bash
cd gcs/gcs/sim
python run_sim.py --duration 60
```
This runs the full VPS pipeline: synthetic camera → optical flow → localization → MAVLink bridge.

---

## 🔧 Configuration

Key environment variables (`.env`):
| Variable | Default | Description |
|----------|---------|-------------|
| `MAV_CONNECTION` | auto-scan | Lock to specific MAVLink endpoint (e.g., `udpin:0.0.0.0:14550`) |
| `SERIAL_BAUD` | 57600 | Serial baud rate |
| `VIDEO_URL` | — | MJPEG stream URL for `/video/feed` |
| `HOME_LAT` / `HOME_LON` | 0.0 / 0.0 | Reference position for VPS coordinate conversion |
| `ALLOWED_ORIGINS` | `http://localhost:8001` | CORS origins (comma-separated) |
| `GCS_JWT_SECRET` | auto-generated | JWT signing key (required in production) |
| `RELAY_URL` / `RELAY_BRIDGE_TOKEN` | — | Optional remote relay bridge |

---

## 📡 API Reference

| Method | Path | Description |
|--------|------|-------------|
| `GET` | `/health` | Health check + connection status |
| `GET` | `/ready` | Readiness probe (503 if no vehicles) |
| `GET` | `/state` | Latest telemetry snapshot (JSON) |
| `WS` | `/ws/telemetry` | Live telemetry stream (20 Hz) |
| `POST` | `/cmd/arm` | Arm motors |
| `POST` | `/cmd/disarm` | Disarm motors |
| `POST` | `/cmd/takeoff` | Takeoff — body: `{"alt": 10.0}` |
| `POST` | `/cmd/land` | Land |
| `POST` | `/cmd/rtl` | Return to launch |
| `POST` | `/cmd/loiter` | Loiter — body: `{"time": 30, "alt": 50}` |
| `POST` | `/cmd/mission` | Upload waypoints — body: `{"waypoints": [...]}` |
| `POST` | `/cmd/guided_goto` | Guided goto — body: `{"lat":.., "lon":.., "alt":..}` |
| `POST` | `/cmd/set_mode` | Change flight mode |
| `POST` | `/cmd/rc_override` | RC channel overrides |
| `GET` | `/video/feed` | MJPEG video proxy |
| `GET` | `/logs` | List flight logs (tlog) |
| `GET` | `/logs/{name}` | Download flight log |

Full interactive API docs: `GET /docs` (Swagger UI)

---

## 🧪 Testing

```bash
cd gcs/gcs
python -m pytest tests/test_uav_parser.py -v
# 26 tests covering all MAVLink message handlers
```

---

## 🤖 AI/ML Auditing (Phase 2+)

The roadmap in `lethos-plan.md` details:

- **TelemetryAnomalyDetector** — Isolation Forest on real-time telemetry streams
- **BehaviorMonitor** — Geofencing, GPS spoofing detection (IMU dead-reckoning comparison)
- **MissionValidator** — Flight envelope protection (climb rate, turn radius, min altitude)
- **AIMissionPlanner** — Threat-aware, weather-optimized path planning
- **PrecisionLandingSystem** — ArUco marker detection for computer-vision landing
- **SwarmCoordinator** — Boids-inspired flocking with collision avoidance

All AI components integrate via callbacks into the `VehicleManager` message flow.

---

## 🛡️ Security Features (Phase 1)

- **MAVLink 2 Signing** — HMAC-SHA256 message authentication
- **JWT + RBAC** — Role-based access (PILOT, MISSION_PLANNER, OBSERVER, ADMIN)
- **Tamper-Evident Audit Log** — Hash-chained + RSA-signed log entries
- **Input Validation** — Pydantic models on all API endpoints
- **CORS Hardening** — Configurable allowed origins

---

## 📖 Documentation

- `gcs/gcs/docs/RUN_GUIDE.md` — Detailed run instructions
- `gcs/gcs/docs/IMPLEMENTATION_STATUS.md` — Feature checklist
- `claude/AUDIT.md` — Comprehensive code audit (500+ lines)
- `claude/Review1.md` — Strategic review & defense positioning
- `lethos-plan.md` — Full 20-week defense-grade transformation roadmap

---

## 🤝 Contributing

1. Fork the repository
2. Create a feature branch (`git checkout -b feature/amazing-feature`)
3. Run tests: `cd gcs/gcs && python -m pytest`
3. Commit changes (`git commit -m 'feat: add amazing feature'`)
4. Push to branch (`git push origin feature/amazing-feature`)
5. Open a Pull Request

---

## 📄 License

MIT License — see [LICENSE](LICENSE) for details.

---

## 🙏 Acknowledgments

- **pymavlink** — MAVLink protocol implementation
- **CesiumJS** — 3D globe visualization
- **FastAPI** — Modern Python web framework
- **ArduPilot/PX4** — Flight stack compatibility
- **OpenCV** — Computer vision pipelines