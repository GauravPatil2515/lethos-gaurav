# Lethos-AI: Git Commit History & Development Timeline

## 1. Complete Git Commit Chronology

The Lethos-AI repository tracks a structured development history. Below is the complete record of git commits, including commit hashes, authors, timestamps, commit messages, and affected files:

| Commit Hash | Author | Timestamp | Message / Subject | Key Changes & Artifacts |
|---|---|---|---|---|
| `a508b3f` | GauravPatil2515 | Mon Apr 6 10:25:08 2026 | `Initial commit` | Initial repository baseline push containing GCS backend (`main.py`, `chatgen.py`), web frontend UI (`static/`), hardware-free simulation (`sim/`), Visual Positioning System microservices (`vps/`), Edge AI model scripts (`Model/`), and documentation. |
| `459c8a5` | GauravPatil2515 | Mon Apr 6 10:27:41 2026 | `Update .gitignore to exclude virtual environments and build artifacts` | Cleaned repository tracking by ignoring Python virtual environments (`.venv`, `gcsenv`), Rust build outputs (`target/`), binary model artifacts, and temporary log directories. |
| `448b77f` | GauravPatil2515 | Fri Jul 24 20:37:13 2026 | `feat: create ConnectionManager class in core/connection_manager.py` | Extracted and modularized the WebSocket connection manager into `gcs/gcs/core/connection_manager.py` for cleaner separation of concerns. |
| `84aeef3` | GauravPatil2515 | Fri Jul 24 20:38:07 2026 | `feat: create VehicleManager class in core/vehicle_manager.py` | Refactored multi-vehicle tracking, telemetry state parsing, and serial/UDP/TCP auto-discovery into a dedicated `VehicleManager` module in `gcs/gcs/core/vehicle_manager.py`. |
| `378bc1d` | GauravPatil2515 | Fri Jul 24 20:39:50 2026 | `feat: create command_router helper functions in core/command_router.py` | Introduced command routing abstractions in `gcs/gcs/core/command_router.py` to route MAVLink commands (`arm`, `takeoff`, `land`, `rtl`, `mission`) to active vehicles. |
| `119a2f4` | GauravPatil2515 | Fri Jul 24 20:40:08 2026 | `feat: create JWT authentication system in security/auth.py` | Implemented JSON Web Token (JWT) authorization infrastructure in `gcs/gcs/security/auth.py` with password hashing and OAuth2 scheme integration. |
| `a866fbf` | GauravPatil2515 | Fri Jul 24 20:40:36 2026 | `feat: add python-jose and passlib dependencies for authentication` | Updated backend dependencies to include `python-jose` (with cryptography) and `passlib` for production token validation and password security. |

---

## 2. Project Development Phase History

The repository architecture reflects four major engineering development phases:

```
┌──────────────────────────────────────────────────────────────────────────────────┐
│                             DEVELOPMENT TIMELINE                                 │
├──────────────────┬───────────────────┬───────────────────┬───────────────────────┤
│     PHASE 1      │      PHASE 2      │      PHASE 3      │        PHASE 4        │
│  GCS Core & 3D   │ VPS GPS-Denied    │ Edge AI Vision    │ Security & Architecture│
│    Web Engine    │   Microservices   │ Model Pipeline    │ Modular Refactoring   │
│  (FastAPI / JS)  │  (Rust / ZeroMQ)  │ (YOLOv8 / EdgeTPU)│ (JWT / Core Modules)  │
└──────────────────┴───────────────────┴───────────────────┴───────────────────────┘
```

### Phase 1: Core GCS Infrastructure & 3D Web UI
* **Focus:** Establishing robust UAV telemetry parsing and interactive web control.
* **Key Achievements:**
  * Developed custom `UAVParser` in `chatgen.py` handling 20+ MAVLink message types (HEARTBEAT, GLOBAL_POSITION_INT, ATTITUDE, SYS_STATUS, BATTERY_STATUS, VFR_HUD, ADSB_VEHICLE, etc.).
  * Built FastAPI backend with 20 Hz WebSocket broadcasting (`main.py`).
  * Implemented pure HTML5/CSS3/JS frontend integrated with **CesiumJS 3D Globe**, HUD telemetry panels, real-time horizon Canvas gauge, and command uplink buttons.

### Phase 2: Onboard Visual Positioning System (VPS) Integration
* **Focus:** Enabling GPS-denied navigation capabilities for ArduPilot EKF3.
* **Key Achievements:**
  * Architecture designed around a distributed ZeroMQ container mesh on Raspberry Pi 5.
  * Developed **Node B (Optical Flow)** for real-time velocity calculations ($v_x, v_y$).
  * Developed **Node C (Visual Localization)** using FAISS feature matching against satellite tiles, backed by ORB feature extraction, geometric verification (RANSAC, homography), and dynamic fallback.
  * Implemented **Node D (Elevation Server)** using GeoTIFF DEM raster files.
  * Implemented high-speed Rust bridge (**Node A**) translating ZMQ fixes into `VISION_POSITION_ESTIMATE` MAVLink packets injected via `mavlink-router`.
  * Built **`sim/` hardware-free test harness** (`run_sim.py`) for offline validation without drones.

### Phase 3: Edge AI Vision & Aerial Object Detection
* **Focus:** Onboard intelligence for detecting targets from drone footage.
* **Key Achievements:**
  * Prepared dataset pipeline (`prepare_visdrone.py`) for VisDrone DET-2019 dataset (6,471 images, 324,666 bounding boxes across person, vehicle, motorcycle).
  * Executed 2-phase training using YOLOv8n (nano architecture).
  * Quantized model to INT8 TFLite format (`best_int8.tflite`) and compiled for Google Coral Edge TPU (`best_int8_edgetpu.tflite`), achieving 93% EdgeTPU op acceleration.
  * Created Raspberry Pi 5 inference script (`infer_rp5.py`) with support for RTSP, webcam, and video streams.

### Phase 4: Security Hardening & Modular Code Base Refactoring
* **Focus:** Enterprise modularity and defense-grade security.
* **Key Achievements:**
  * Separated legacy monolithic logic into distinct domain modules (`core/connection_manager.py`, `core/vehicle_manager.py`, `core/command_router.py`).
  * Implemented `security/auth.py` providing JWT authentication token generation and `get_current_user` FastAPI dependency guards.
  * Enhanced multi-vehicle telemetry payloads to include ADS-B traffic overlays and VPS safety status monitoring.
