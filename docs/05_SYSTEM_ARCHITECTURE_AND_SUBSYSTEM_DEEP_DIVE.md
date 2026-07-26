# Lethos-AI: System Architecture & Subsystem Deep Dive

## 1. MAVLink Telemetry Engine & Connection Architecture

The GCS backend is engineered around an asynchronous, thread-safe link discovery and message distribution system capable of managing multiple physical connections and unmanned vehicles concurrently.

```
                  ┌─────────────────────────────────────────────────────────┐
                  │                 PHYSICAL INTERFACES                     │
                  │   UDP (14550/14551) │ TCP (5760) │ Serial (/dev/tty*)  │
                  └────────────────────────────┬────────────────────────────┘
                                               │
                                               ▼
                  ┌─────────────────────────────────────────────────────────┐
                  │            VehicleManager Link Registry                 │
                  │       - Auto-Probing Loop (UDP/TCP/Serial)              │
                  │       - Concurrent Reader Threads per Link              │
                  └────────────────────────────┬────────────────────────────┘
                                               │
                                               ▼
                  ┌─────────────────────────────────────────────────────────┐
                  │               MAVLink Message Routing                   │
                  │       - Filters non-vehicle system IDs (6, 18, 26, 27)  │
                  │       - Dispatches to per-sysid UAVParser instance      │
                  │       - Handles ADS-B traffic updates                   │
                  └────────────────────────────┬────────────────────────────┘
                                               │
                                               ▼
                  ┌─────────────────────────────────────────────────────────┐
                  │           FastAPI WebSocket Telemetry Server            │
                  │       - 20 Hz Broadcast Loop (asyncio.sleep(0.05))      │
                  │       - Sanitized JSON Telemetry Snapshots              │
                  │       - Active Vehicle Selection & Multi-Vehicle State  │
                  └────────────────────────────┬────────────────────────────┘
                                               │
                                               ▼
                  ┌─────────────────────────────────────────────────────────┐
                  │                Web Tactical Client (JS)                 │
                  │       - CesiumJS 3D Track Updates                       │
                  │       - HUD Panels, Artificial Horizon & Audio Alerts   │
                  └─────────────────────────────────────────────────────────┘
```

### Key Components:
1. **`VehicleManager` (`core/vehicle_manager.py`):** Acts as the central thread-safe registry. It runs a background scanner probing candidate interfaces (`UDP_CANDIDATES`, `TCP_CANDIDATES`, `list_ports`). Once a MAVLink heartbeat is detected, a persistent connection `_Link` is registered and assigned a reader thread (`mavlink_reader`).
2. **`UAVParser` (`chatgen.py`):** Maintains state for each vehicle identified by `sysid`. Decodes raw MAVLink packets into clean structured dictionary values for state fields:
   * `heartbeat`: Mode name, armed status, vehicle type, system status.
   * `position`: Latitude, longitude, MSL altitude, relative altitude, groundspeed, heading.
   * `attitude`: Roll, pitch, yaw angles (in degrees and radians), roll/pitch rates.
   * `battery`: Voltage, current, remaining percentage.
   * `gps`: Fix type (3D fix, DGPS, RTK), satellites visible, HDOP.
   * `vfr_hud`: Airspeed, groundspeed, climb rate, throttle percentage.
   * `vps`: Visual Position Estimate timestamp, XY position, yaw, variance, and fusion health.
3. **WebSocket Broadcaster:** Pushes state updates to connected browsers at 20 Hz (50 ms interval), delivering a butter-smooth 60 FPS visual rendering experience on the CesiumJS 3D globe.

---

## 2. Visual Positioning System (VPS) Onboard Subsystem

The VPS enables **GPS-denied navigation** by computing visual odometry and absolute ground localization onboard the drone (Raspberry Pi 5) and feeding position updates directly into ArduPilot EKF3.

```
       ┌───────────────────────────────┐
       │   Down-Facing Camera          │
       │   (/dev/video0)               │
       └──────────────┬────────────────┘
                      │ Raw JPEG (ZMQ PUB :5558)
                      │
     ┌────────────────┴────────────────┐
     │                                 │
     ▼                                 ▼
┌───────────────────────────┐     ┌───────────────────────────┐
│ Node B: Optical Flow      │     │ Node C: Visual Localization│
│ - Farneback Optical Flow  │     │ - Coral TPU Feature Extract│
│ - AGL Scaling via Node D  │     │ - FAISS Tile Embedding    │
│ - Velocity Fix (ZMQ :5556)│     │ - RANSAC Homography Gate  │
└─────────────┬─────────────┘     │ - Position Fix (ZMQ :5557)│
              │                   └─────────────┬─────────────┘
              │ Velocity Payload                │ Position Payload
              └────────────────┬────────────────┘
                               │
                               ▼
┌─────────────────────────────────────────────────────────────┐
│ Node A: Rust MAVLink Bridge                                 │
│ - Subscribes to ZMQ :5556 (vel) & :5557 (pos)               │
│ - Transforms Coordinates to Local NED Frame                 │
│ - Generates MAVLink `VISION_POSITION_ESTIMATE` (Msg #102)   │
└──────────────────────────────┬──────────────────────────────┘
                               │ UDP :14551
                               ▼
┌─────────────────────────────────────────────────────────────┐
│ mavlink-router Hub                                          │
│ - Routers packet to ArduPilot Flight Controller (Serial)     │
│ - Forwards telemetry to GCS over RF / Cellular VPN           │
└──────────────────────────────┬──────────────────────────────┘
                               │
                               ▼
┌─────────────────────────────────────────────────────────────┐
│ ArduPilot EKF3 Flight Controller                            │
│ - Blends Vision Position Estimate with Baro & IMU           │
│ - Enables Stable Autonomous Flight in GPS-Denied Zones      │
└─────────────────────────────────────────────────────────────┘
```

### VPS Component Breakdown:

#### 1. Node B — Optical Flow (`vps/node_b/optical_flow.py`)
* Computes real-time 2D velocity vectors using the **Farneback Optical Flow algorithm**.
* Queries Node D over ZMQ REP `:5555` to fetch the current Above Ground Level (AGL) altitude.
* Scales optical pixel displacement ($\Delta u, \Delta v$) to physical velocity ($v_x, v_y$ in meters/sec) using camera focal length $f_px$:
  $$\mathbf{v}_{m/s} = \frac{\Delta \mathbf{p}_{px} \cdot Z_{AGL}}{f_{px}} \cdot \text{FPS}$$

#### 2. Node C — Visual Terrain Matching (`vps/node_c/localization.py`)
* Extracts feature embeddings from down-camera frames using MobileNetV2 on Google **Coral EdgeTPU**.
* Executes vector similarity search against a **FAISS** spatial database built from satellite orthoimages.
* **Safety Gating Pipeline:**
  1. Minimum Inliers: Requires $\ge 15$ matching feature pairs.
  2. Inlier Ratio: Requires $\ge 35\%$ valid match ratio.
  3. Reprojection Error: Rejects fixes exceeding 3.0 pixel error.
* **Dynamic Fallback:** If spatial tiles are missing from the FAISS database, Node C dynamically fetches OpenStreetMap / Satellite tiles and updates the in-memory index in real time.

#### 3. Node D — DEM Elevation Server (`vps/node_d/elevation_server.py`)
* Loads NASA Digital Elevation Model (DEM) GeoTIFF files into memory via **Rasterio**.
* Responds to ZMQ REP queries with ground elevation and calculates drone AGL altitude ($AGL = Alt_{baro} - Elev_{ground}$).

#### 4. Node A — Rust MAVLink Bridge (`vps/node_a/src/main.rs`)
* Built in **Rust** for maximum execution speed and zero memory overhead.
* Subscribes to ZMQ velocity and position topics, performs flat-Earth NED spatial coordinate conversion, constructs `VISION_POSITION_ESTIMATE` packets, and transmits them over UDP `:14551`.

---

## 3. Edge AI Vision Subsystem

The Edge AI vision pipeline delivers real-time aerial object detection onboard the drone, minimizing latency and eliminating dependence on ground processing.

```
┌───────────────────────────┐     ┌───────────────────────────┐     ┌───────────────────────────┐
│ Raw VisDrone DET-2019     │ ──► │ YOLOv8n 2-Phase Training  │ ──► │ INT8 Quantization         │
│ - 6,471 Aerial Images     │     │ - Phase 1: 80 Epochs      │     │ - Representative Dataset  │
│ - 324,666 Bounding Boxes  │     │ - Phase 2: 25 Epochs      │     │ - TFLite Export           │
└───────────────────────────┘     └───────────────────────────┘     └─────────────┬─────────────┘
                                                                                  │
                                                                                  ▼
┌───────────────────────────┐     ┌───────────────────────────┐     ┌───────────────────────────┐
│ Real-Time Edge Inference  │ ◄── │ Raspberry Pi 5 + Coral TPU│ ◄── │ Edge TPU Compiler         │
│ - 30-60 FPS Video Processing│   │ - USB Coral Accelerator   │     │ - 93% Ops on TPU (237/255)│
│ - Person, Vehicle, Motor  │     │ - infer_rp5.py Script     │     │ - 4.3 MB Model Weight     │
└───────────────────────────┘     └───────────────────────────┘     └───────────────────────────┘
```

### Model Pipeline Performance Summary:
* **Dataset:** VisDrone DET-2019 (UAV/drone aerial imagery).
* **Target Classes:** `person`, `vehicle`, `motorcycle` (3 primary tactical classes).
* **Training Architecture:** YOLOv8n (nano architecture, 416×416 input resolution).
* **Quantization:** TFLite Full INT8 quantization using representative calibration images.
* **Edge TPU Compilation:** 237 of 255 operations (93%) run directly on Coral TPU hardware, with remaining ops falling back to Pi 5 CPU.
* **Model Size:** 4.3 MB (`best_int8_edgetpu.tflite`).
* **Inference Speed:** ~30–60 FPS on Coral USB Accelerator.

---

## 4. Hardware-Free Simulation Harness (`gcs/gcs/sim/`)

To validate GCS telemetry rendering and VPS vision algorithms without live flights, Lethos-AI includes a complete software simulation harness:

```
┌────────────────────────────────────────────────────────────────────────┐
│                        SIMULATION HARNESS                              │
│                         (run_sim.py)                                   │
└──────────────┬─────────────────────────┬──────────────────────┬────────┘
               │                         │                      │
               ▼                         ▼                      ▼
┌─────────────────────────────┐ ┌──────────────────┐ ┌──────────────────┐
│ synthetic_cam.py            │ │mock_localization.py│mock_elevation.py │
│ - Generates moving camera   │ │- Generates mock  │ │- Generates mock  │
│   frames                    │ │  lat/lon fixes   │ │  ground elevation│
│ - Publishes ZMQ :5558       │ │- Publishes :5557 │ │- ZMQ REP :5555   │
└──────────────┬──────────────┘ └────────┬─────────┘ └────────┬─────────┘
               │                         │                    │
               └─────────────────────────┼────────────────────┘
                                         │
                                         ▼
┌────────────────────────────────────────────────────────────────────────┐
│ Node A / MAVLink Packet Injector                                       │
│ Generates MAVLink `VISION_POSITION_ESTIMATE` packets → GCS WebSocket    │
└────────────────────────────────────────────────────────────────────────┘
```

By launching `python sim/run_sim.py --duration 60`, developers can test the entire pipeline end-to-end (ZMQ messaging, MAVLink generation, FastAPI ingestion, and CesiumJS 3D rendering) on any development laptop without hardware.
