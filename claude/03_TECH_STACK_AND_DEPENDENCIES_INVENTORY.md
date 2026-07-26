# Lethos-AI: Tech Stack & Dependencies Inventory

## 1. Subsystem Technology Matrix

The Lethos-AI project integrates a modern polyglot technology stack optimized for high-speed MAVLink telemetry processing, 3D browser visualization, high-speed computer vision, and low-latency edge inference:

```
┌────────────────────────────────────────────────────────────────────────────────────────┐
│                                 LETHOS-AI TECH STACK                                   │
├───────────────────┬───────────────────┬───────────────────┬────────────────────────────┤
│    GCS BACKEND    │    WEB FRONTEND   │   VPS NAVIGATION  │   EDGE AI OBJECT DETECT    │
├───────────────────┼───────────────────┼───────────────────┼────────────────────────────┤
│ Python 3.12/3.13  │ HTML5 / CSS3      │ Rust 1.75 (Tokio) │ PyTorch / Ultralytics YOLO │
│ FastAPI 0.129     │ Vanilla JS ES6+   │ Python 3.11       │ TensorFlow / TFLite INT8   │
│ pymavlink 2.4.49  │ CesiumJS 3D       │ ZeroMQ (ZMQ)      │ Coral EdgeTPU Compiler     │
│ Uvicorn 0.41      │ Chart.js          │ OpenCV / FAISS    │ OpenCV / Albumentations    │
│ WebSockets 16.0   │ HTML Canvas 2D    │ GeoTIFF / Rasterio│ Raspberry Pi 5 + Coral TPU │
│ Passlib / PyJWT   │ REST & WS Clients │ MediaMTX / RTSP   │ Python 3.10+               │
└───────────────────┴───────────────────┴───────────────────┴────────────────────────────┘
```

---

## 2. Comprehensive Subsystem Technology Breakdown

### A. Ground Control Station Backend Engine (`gcs/gcs/`)
* **Core Language:** Python 3.12 / 3.13.
* **Web Framework:** **FastAPI** (v0.129.0) — High-speed asynchronous ASGI web framework.
* **Server Runtime:** **Uvicorn** (v0.41.0) — Lightning-fast ASGI server implementation.
* **Data Validation:** **Pydantic** (v2.12.5) — Schema definition and strict type checking.
* **MAVLink Communications:** **pymavlink** (v2.4.49) — Authoritative Python MAVLink dialect parser and message generator.
* **Real-time Streaming:** **websockets** (v16.0) — Async WebSocket client/server engine driving 20 Hz client updates.
* **HTTP Client:** **HTTPX** (v0.28.1) — Asynchronous HTTP client for video proxying and external API calls.
* **Security & Authentication:** **Passlib** (bcrypt hashing) and **python-jose** (JWT token creation and validation).
* **Serial Communications:** **pyserial** — Low-level UART communication with physical flight controllers (`/dev/ttyACM*`, `/dev/ttyUSB*`).

### B. Visual Positioning System — VPS (`gcs/gcs/vps/`)
* **Node A (Rust Bridge):**
  * **Language:** Rust 1.75+ (edition 2021).
  * **Async Engine:** `tokio` (v1.35) — High-throughput multi-threaded async runtime.
  * **Messaging:** `zmq` (v0.9) — High-speed ZeroMQ socket binding.
  * **MAVLink Engine:** `mavlink` (v0.12) — Native Rust MAVLink message serializer.
  * **Serialization:** `serde` & `rmp-serde` (MessagePack format).
* **Node B (Optical Flow) & Node C (Localization):**
  * **Vision Library:** **OpenCV** (`opencv-python-headless`) — Image processing, Farneback optical flow, ORB feature extraction, RANSAC geometric verification.
  * **Vector Search:** **FAISS** (`faiss-cpu`) — High-dimensional index search for matching down-camera embeddings against precomputed satellite tiles.
* **Node D (Elevation DEM Server):**
  * **GIS Processing:** **Rasterio** & **GDAL** — Digital Elevation Model (DEM) GeoTIFF indexing and altitude lookup.
* **Infrastructure Services:**
  * **Media Server:** **MediaMTX** (`bluenviern/mediamtx`) — RTSP/WebRTC zero-latency video streaming server.
  * **MAVLink Router:** **mavlink-router** (C++) — High-speed MAVLink message hub bridging serial, UDP, and internal nodes.

### C. Edge AI Vision Pipeline (`Model/`)
* **Training Framework:** **PyTorch** 2.0+ & **Ultralytics YOLO** (v8 / v11).
* **Augmentation:** **Albumentations** — High-performance image transform library (Mosaic, Mixup, HSV shifts).
* **Quantization & Export:** **TensorFlow** 2.13+ / **TFLite** INT8 Converter.
* **Edge Compiler:** Google **Edge TPU Compiler** (v16) — Compiles TFLite models into Coral USB hardware bytecode.
* **Onboard Deployment:** **Raspberry Pi 5** (Debian Bookworm ARM64) with `tflite_runtime` and `pycoral`.

### D. Tactical Web Frontend (`gcs/gcs/static/`)
* **Markup & Layout:** Semantic **HTML5** and **Vanilla CSS3** featuring CSS variables, flexbox/grid, dynamic panels, and a sleek tactical dark palette (inspired by defense interfaces).
* **Logic:** Vanilla **JavaScript ES6+** structured as modular ES scripts without external heavy framework overhead (React/Angular) for ultra-low memory footprint.
* **3D Globe Engine:** **CesiumJS** (v1.115+) — WebGL-powered 3D spatial globe for real-time UAV track rendering, 3D model overlays, and spatial geofences.
* **Data Visualization:** **Chart.js** — Live telemetry graphing (altitude, airspeed, battery, satellite counts).
* **HUD Graphics:** **HTML5 Canvas 2D API** — Custom-rendered artificial horizon / attitude indicator (`horizon.js`).

---

## 3. Detailed Dependency Inventory

### GCS Backend Dependencies (`gcs/gcs/requirements.txt`)
```ini
fastapi>=0.110.0,<0.130.0
uvicorn[standard]>=0.28.0,<0.42.0
pymavlink>=2.4.40
pydantic>=2.6.0,<3.0.0
websockets>=12.0
httpx>=0.27.0
pyserial>=3.5
python-jose[cryptography]>=3.3.0
passlib[bcrypt]>=1.7.4
python-multipart>=0.0.9
pyyaml>=6.0.1
numpy>=1.26.0
```

### Rust VPS Node A Dependencies (`gcs/gcs/vps/node_a/Cargo.toml`)
```toml
[package]
name = "vps-node-a"
version = "0.1.0"
edition = "2021"

[dependencies]
tokio = { version = "1.35", features = ["full"] }
zmq = "0.9"
mavlink = "0.12"
serde = { version = "1.0", features = ["derive"] }
rmp-serde = "1.1"
anyhow = "1.0"
log = "0.4"
env_logger = "0.10"
```

### VPS Python Node Dependencies (`gcs/gcs/vps/node_b/requirements.txt`, `node_c/requirements.txt`, `node_d/requirements.txt`)
```ini
opencv-python-headless>=4.8.0
numpy>=1.24.0
pyzmq>=25.0.0
msgpack>=1.0.5
pyyaml>=6.0
rasterio>=1.3.0
faiss-cpu>=1.7.4
```

### Edge AI Training & RP5 Inference Dependencies (`Model/deploy/requirements_rp5.txt`)
```ini
ultralytics>=8.1.0
torch>=2.0.0
torchvision>=0.15.0
tensorflow>=2.13.0
numpy>=1.24.0
opencv-python>=4.8.0
tflite-runtime>=2.13.0
pycoral>=2.0.0
```
