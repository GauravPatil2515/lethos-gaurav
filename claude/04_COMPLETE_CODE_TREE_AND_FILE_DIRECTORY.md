# Lethos-AI: Complete Code Tree & File Directory Inventory

## 1. Annotated Repository Code Tree

Below is the complete directory structure of the Lethos-AI repository, detailing every file and directory across the root workspace, GCS backend, Web static assets, VPS microservice stack, hardware-free simulation, and Edge AI vision pipeline:

```
lethos-ai/
├── claude/                                 ← Project Documentation Suite (Generated)
│   ├── 01_PROJECT_OVERVIEW_AND_PROBLEM_SOLUTION.md
│   ├── 02_GIT_COMMIT_HISTORY_AND_DEVELOPMENT_TIMELINE.md
│   ├── 03_TECH_STACK_AND_DEPENDENCIES_INVENTORY.md
│   ├── 04_COMPLETE_CODE_TREE_AND_FILE_DIRECTORY.md
│   ├── 05_SYSTEM_ARCHITECTURE_AND_SUBSYSTEM_DEEP_DIVE.md
│   └── 06_DEFENSE_OS_TRANSFORMATION_ROADMAP_AND_OPERATIONAL_GUIDE.md
├── lethos-plan.md                           ← Extensive project architecture analysis & evolution roadmap
├── anduit.md                              ← Placeholder file for additional project notes
├── .gitignore                             ← Global Git ignore rules (venv, target, logs, binaries)
│
├── gcs/                                    ← Ground Control Station Subsystem Container
│   └── gcs/                                ← Active GCS Python & Web Root
│       ├── main.py                         ← Core FastAPI Application, WebSocket broadcaster, REST API
│       ├── chatgen.py                      ← MAVLink dialect parser & UAVParser telemetry state tracker
│       ├── serve.py                        ← HTTP server runner for static frontend (:8001)
│       ├── run.py                          ← Standalone backend launcher script
│       ├── start_all.py                    ← Multi-process orchestrator (Backend + Frontend)
│       ├── parse.py                        ← Offline MAVLink packet verification tool
│       ├── render.yaml                     ← Cloud deployment configuration for Render.com
│       ├── Dockerfile                      ← Multi-stage Docker image for GCS backend
│       ├── docker-compose.yml              ← Default Docker compose config for SITL/UDP mode
│       ├── docker-compose.hardware.yml     ← Docker compose override for physical USB serial passthrough
│       ├── pyrightconfig.json              ← Pyright static analyzer configuration
│       ├── requirements.txt                ← Master Python dependencies for local development
│       ├── requirements-docker.txt         ← Lightweight dependencies for production container
│       ├── .env.example                    ← Template environment variables
│       │
│       ├── docs/                           ← Operational Documentation
│       │   ├── IMPLEMENTATION_STATUS.md    ← Live progress log & integration checklist
│       │   └── RUN_GUIDE.md                ← Step-by-step setup and verification commands
│       │
│       ├── core/                           ← Core Modular Infrastructure
│       │   ├── connection_manager.py       ← WebSocket client connection registry & broadcasting
│       │   ├── vehicle_manager.py          ← Multi-vehicle link manager, auto-discovery & ADS-B tracking
│       │   └── command_router.py           ← MAVLink flight command routing helper functions
│       │
│       ├── security/                       ← Security & Access Control
│       │   └── auth.py                     ← JWT token generation, OAuth2 password hashing & guards
│       │
│       ├── relay/                          ← Cloud Telemetry Relay Proxy (Fly.io)
│       │   ├── server.py                   ← Relay WebSocket broker (bridges GCS ↔ Remote Clients)
│       │   ├── tunnel.py                   ← Async client bridge forwarding local GCS telemetry
│       │   ├── auth.py                     ← Relay bridge JWT authentication system
│       │   ├── deploy.py                   ← Deployment script for Fly.io relay server
│       │   ├── generate_tokens.py          ← Token generation utility for relay channels
│       │   ├── fly.toml                    ← Fly.io app configuration file
│       │   ├── Dockerfile                  ← Dockerfile for relay proxy
│       │   └── requirements.txt            ← Minimal relay server dependencies
│       │
│       ├── sim/                            ← Hardware-Free VPS Simulation Harness
│       │   ├── run_sim.py                  ← Simulation master orchestrator
│       │   ├── synthetic_cam.py            ← ZMQ publisher simulating down-facing camera frames
│       │   ├── mock_localization.py        ← ZMQ publisher simulating visual position fixes
│       │   └── mock_elevation.py           ← ZMQ responder simulating DEM elevation queries
│       │
│       ├── static/                         ← Web Ground Control Station Frontend
│       │   ├── index.html                  ← Main Web UI HTML5 entry point & layout grid
│       │   ├── css/
│       │   │   └── gcs.css                 ← Tactical dark glassmorphism stylesheet (2500+ lines)
│       │   └── js/                         ← Modular ES6+ Frontend JavaScript Engine
│       │       ├── app.js                  ← Core UI bootstrap script — wires all modules
│       │       ├── config.js               ← CesiumJS API keys & global system constants
│       │       ├── store.js                ← Reactive state store for telemetry data
│       │       ├── websocket.js            ← WebSocket client connection & auto-reconnect manager
│       │       ├── map.js                  ← CesiumJS 3D Globe manager, 3D models & trajectories
│       │       ├── panels.js               ← Dynamic DOM renderers for HUD telemetry panels
│       │       ├── commands.js             ← Event handlers for flight command buttons
│       │       ├── horizon.js              ← HTML5 Canvas artificial horizon / attitude gauge
│       │       ├── vehicle_list.js         ← Multi-vehicle dropdown selector & vehicle grid
│       │       ├── adsb.js                 ← ADS-B traffic map overlay & collision alert logic
│       │       ├── swarm.js                ← Multi-vehicle swarm telemetry & status tracking
│       │       ├── formation.js            ← Tactical drone formation planner (V-Shape, Line, Grid)
│       │       ├── fence_planner.js        ← Interactive geofence drawing & spatial boundary upload
│       │       ├── mission_planner.js      ← Waypoint mission planner & path generator
│       │       ├── log_manager.js          ← Flight log downloader & viewer panel
│       │       ├── param_manager.js        ← ArduPilot parameter read/write interface
│       │       ├── preflight.js            ← Automated pre-flight checklist validator
│       │       ├── alerts.js               ← Audio & visual tactical warning notifications
│       │       ├── charts.js               ← Real-time telemetry graph plotter (Chart.js)
│       │       ├── joystick.js             ← Virtual screen joystick for manual control
│       │       ├── calibration.js          ← IMU/Compass calibration wizard UI
│       │       ├── video.js                ← WebRTC / MJPEG video feed player
│       │       ├── search.js               ← Location search & quick coordinate jump
│       │       ├── layout.js               ← Workspace panel docking, resizing & layout state
│       │       ├── ui.js                   ← Generic modal, tooltip & notification utilities
│       │       └── responsive.js           ← Mobile & tablet layout adapter
│       │
│       └── vps/                            ← Visual Positioning System (Onboard Microservices)
│           ├── README.md                   ← Master VPS architecture and operational guide
│           ├── INTEGRATION.md              ← GCS integration guide for VPS telemetry display
│           ├── WORKPLAN.md                 ← VPS multi-phase development plan
│           ├── docker-compose.yml          ← Docker compose file for onboard Pi 5 service mesh
│           ├── .env.example                ← VPS environment configuration template
│           │
│           ├── node_a/                     ← Rust MAVLink Bridge Node
│           │   ├── Cargo.toml              ← Rust manifest file
│           │   ├── Cargo.lock              ← Locked dependency graph
│           │   ├── Dockerfile              ← ARM64 multi-stage Rust build container
│           │   └── src/
│           │       └── main.rs             ← Rust ZMQ subscriber → MAVLink packet generator
│           │
│           ├── node_b/                     ← Optical Flow Velocity Node
│           │   ├── optical_flow.py         ← Farneback optical flow velocity calculation ($v_x, v_y$)
│           │   ├── Dockerfile              ← Container definition for Node B
│           │   └── requirements.txt        ← Python dependencies (OpenCV, PyZMQ)
│           │
│           ├── node_c/                     ← Visual Terrain Matching & Localization Node
│           │   ├── localization.py         ← Coral TPU FAISS tile matching + safety gating
│           │   ├── Dockerfile              ← Bookworm container with EdgeTPU drivers
│           │   └── requirements.txt        ← Python dependencies (FAISS, OpenCV)
│           │
│           ├── node_d/                     ← Digital Elevation Model (DEM) Server
│           │   ├── elevation_server.py     ← ZMQ REP server providing AGL altitude from DEM GeoTIFF
│           │   ├── test_elevation.py       ← Local elevation lookup unit test
│           │   ├── Dockerfile              ← Container definition for Node D
│           │   └── requirements.txt        ← Python dependencies (Rasterio, PyZMQ)
│           │
│           ├── node_cam/                   ← Camera Broker Node
│           │   ├── camera_broker.py        ← Frame capture broker publishing camera stream via ZMQ
│           │   ├── Dockerfile              ← Container definition for camera node
│           │   └── requirements.txt        ← OpenCV camera dependencies
│           │
│           ├── geo_matching/               ← Absolute Visual Matching Library
│           │   ├── pipeline.py             ← Master visual matching pipeline orchestrator
│           │   ├── matcher.py              ← ORB feature matching implementation
│           │   ├── feature_extractor.py    ← Deep feature extraction interface
│           │   ├── geometric_verifier.py   ← RANSAC homography & inlier ratio safety gate
│           │   ├── pose_estimator.py       ← Camera pose estimation solver
│           │   ├── tile_manager.py         ← GeoTIFF tile slicing & caching engine
│           │   ├── camera_calibration.py   ← Intrinsics & distortion correction matrix
│           │   ├── geo_converter.py        ← Pixel coordinate → Lat/Lon conversion math
│           │   ├── temporal_filter.py      ← Kalman / Exponential smoothing filter for fixes
│           │   ├── config.py               ← Matching thresholds & operational parameters
│           │   └── run_tests.py            ← Offline verification test suite for matching
│           │
│           ├── mavlink-router/             ← Onboard MAVLink Routing Infrastructure
│           │   ├── Dockerfile              ← Custom ARM64 build for mavlink-router
│           │   └── main.conf               ← MAVLink endpoints config (UART, UDP, Node A)
│           │
│           ├── mediamtx/                   ← Video Streaming Server
│           │   └── mediamtx.yml            ← RTSP / WebRTC pipeline config for forward camera
│           │
│           └── scripts/                    ← Onboard Deployment & Setup Scripts
│               ├── setup_pi_uart.sh        ← Configures Raspberry Pi GPIO UART serial console
│               ├── setup_tailscale.sh      ← Tailscale VPN automated installer and setup
│               ├── deploy_to_pi.sh         ← Rsync deployment script to Pi 5
│               ├── download_dem.py         ← NASA DEM GeoTIFF downloader script
│               ├── build_satellite_db.py   ← Satellite orthoimage → FAISS index compiler
│               └── test_zmq_listener.py    ← Test utility to inspect ZMQ streams
│
└── Model/                                  ← Edge AI Aerial Object Detection Subsystem
    ├── README.md                           ← Master training and EdgeTPU export guide
    │
    ├── configs/                            ← Dataset & Training Hyperparameter YAMLs
    │   ├── aerial_det.yaml                 ← VisDrone dataset paths & class labels (person, vehicle, motorcycle)
    │   ├── train_phase1.yaml               ← Base training configuration (80 epochs, 416x416)
    │   └── train_phase2.yaml               ← Fine-tuning phase configuration (25 epochs)
    │
    ├── experiments/                        ← Architecture Search & Model Sweeps
    │   └── model_sweep.yaml                ← Multi-model comparison config (yolov8n, yolov8s, yolov8m)
    │
    ├── scripts/                            ← Dataset & Model Pipeline Tools
    │   ├── prepare_visdrone.py             ← Converts VisDrone CSV annotations → YOLO TXT format
    │   ├── download_datasets.sh            ← Automated raw dataset downloader
    │   ├── filter_dataset.py               ← Filters low-quality or out-of-scope aerial images
    │   ├── remap_labels.py                 ← Remaps dataset classes to standardized tactical schema
    │   ├── check_distribution.py           ← Class imbalance and bounding-box size analyzer
    │   ├── train.py                        ← PyTorch YOLO training script with crash auto-resume
    │   ├── export_edgetpu.py               ← Exports PyTorch .pt → TFLite INT8 → Coral EdgeTPU
    │   ├── run_model_sweep.py              ← Executes automated hyperparameter & architecture sweep
    │   └── summarize_experiments.py        ← Generates markdown & CSV experiment leaderboard
    │
    └── deploy/                             ← Raspberry Pi 5 Onboard Deployment Package
        ├── infer_rp5.py                    ← Onboard real-time inference engine (RTSP/Webcam/File)
        ├── requirements_rp5.txt            ← Installation instructions for Raspberry Pi 5 runtime
        ├── README_deploy.md                ← Deployment walkthrough for EdgeTPU USB accelerator
        ├── best_int8.tflite                ← Quantized CPU fallback model (3.1 MB)
        └── best_int8_edgetpu.tflite        ← EdgeTPU compiled hardware model (4.3 MB)
```

---

## 2. Comprehensive Inventory of Key Files

| Relative File Path | Language | Lines / Size | Primary Responsibility |
|---|---|---|---|
| `gcs/gcs/main.py` | Python | 1939 lines | FastAPI server, WebSocket telemetry broadcasting (20Hz), REST API command handlers (`arm`, `takeoff`, `land`, `rtl`, `mission`), video proxy. |
| `gcs/gcs/chatgen.py` | Python | 488 lines | Custom `UAVParser` class parsing 20+ MAVLink packet types, decoding telemetry fields into clean state dictionaries. |
| `gcs/gcs/core/vehicle_manager.py` | Python | 377 lines | Multi-vehicle registry (`VehicleManager`), managing active links across UDP, TCP, and serial ports, ADS-B traffic tracking, and broadcast payloads. |
| `gcs/gcs/security/auth.py` | Python | 61 lines | Authentication security engine providing OAuth2 schemes, JWT token encoding/decoding, and user password verification. |
| `gcs/gcs/relay/server.py` | Python | 537 lines | Fly.io cloud relay proxy server managing secure WebSocket channels and forwarding telemetry between remote GCS instances. |
| `gcs/gcs/sim/run_sim.py` | Python | 246 lines | Simulation orchestrator running synthetic camera, mock localization, and mock elevation nodes for hardware-free testing. |
| `gcs/gcs/static/index.html` | HTML5 | 820 lines | Main user interface HTML layout incorporating HUD panels, CesiumJS map container, telemetry bars, and modal dialogues. |
| `gcs/gcs/static/css/gcs.css` | CSS3 | 2533 lines | Glassmorphism tactical dark theme stylesheet powering all UI widgets, HUD gauges, responsive grids, and map controls. |
| `gcs/gcs/static/js/app.js` | JS | 488 lines | Master frontend application bootstrap script initializing WebSocket listeners, map controllers, state store, and UI panels. |
| `gcs/gcs/static/js/map.js` | JS | 818 lines | CesiumJS 3D globe manager rendering vehicle 3D models, flight paths, waypoints, geofences, and VPS position markers. |
| `gcs/gcs/vps/node_a/src/main.rs` | Rust | 358 lines | High-speed Rust node subscribing to ZeroMQ velocity/position fixes and generating `VISION_POSITION_ESTIMATE` MAVLink packets for ArduPilot EKF3. |
| `gcs/gcs/vps/node_b/optical_flow.py` | Python | 218 lines | Computes Farneback optical flow velocity vectors from down-facing camera frames scaled by DEM altitude. |
| `gcs/gcs/vps/node_c/localization.py` | Python | 473 lines | FAISS embedding matcher on Coral EdgeTPU, featuring RANSAC inlier safety gating, reprojection checks, and dynamic tile fallback. |
| `gcs/gcs/vps/node_d/elevation_server.py` | Python | 120 lines | ZMQ REP elevation server querying DEM GeoTIFF files to return ground elevation and Above Ground Level (AGL) altitude. |
| `gcs/gcs/vps/geo_matching/pipeline.py` | Python | 251 lines | End-to-end visual terrain matching pipeline integrating feature extraction, match filtering, and pose estimation. |
| `Model/scripts/train.py` | Python | 185 lines | PyTorch training runner for YOLOv8n on VisDrone aerial dataset with automatic crash recovery and checkpointing. |
| `Model/scripts/export_edgetpu.py` | Python | 214 lines | Exports trained PyTorch weights (`best.pt`) to INT8 quantized TFLite format and compiles for Coral Edge TPU. |
| `Model/deploy/infer_rp5.py` | Python | 270 lines | Raspberry Pi 5 onboard real-time inference engine running EdgeTPU model on video feeds with bounding-box rendering. |
