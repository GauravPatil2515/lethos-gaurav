# Lethos-AI: Project Overview, Problem Statement & Solution Architecture

## 1. Executive Summary

**Lethos-AI** (also known as **GCS — Ground Control Station**) is an advanced, high-performance, multi-vehicle Ground Control Station (GCS) and onboard autonomy framework engineered for Unmanned Aerial Vehicles (UAVs), tactical drones, and swarms. 

Inspired by next-generation defense platforms like **Palantir Gotham** and **Anduril Lattice**, Lethos-AI bridges the gap between traditional ground control software (like QGroundControl or Mission Planner) and defense-grade autonomous flight operating systems. It combines real-time MAVLink telemetry aggregation, a rich 3D CesiumJS visual interface, an onboard Visual Positioning System (VPS) for GPS-denied navigation, an Edge AI vision pipeline for real-time aerial object detection, and a hardware-free simulation environment for continuous integration and rapid testing.

---

## 2. Problem Statement & Tactical Challenges

Modern tactical UAV operations face critical operational bottlenecks and vulnerabilities:

### A. GPS-Denied & Jammed Environments
* **Vulnerability:** Standard drones rely heavily on GNSS/GPS signals for position estimation. In contested battlefield environments or urban canyons, GPS jamming and spoofing render standard navigation useless, leading to mission failure or loss of assets.
* **Challenge:** Inertial Navigation Systems (INS) suffer from sensor drift over time. Drones require real-time visual-inertial odometry (VIO) and absolute visual positioning without reliance on external RF signals.

### B. Legacy, Fragile GCS Architectures
* **Vulnerability:** Traditional Ground Control Stations are often single-vehicle, monolith applications tied to specific serial connections or operating systems. They lack modularity, multi-vehicle concurrency, and web-native remote operations.
* **Challenge:** Operating tactical swarms requires a GCS that can automatically discover, maintain, and broadcast telemetry for multiple UAVs simultaneously across diverse physical links (UDP, TCP, USB Serial, cellular VPNs).

### C. Bandwidth & Processing Constraints for Aerial Vision
* **Vulnerability:** Streaming raw high-definition video feeds from drones to ground stations for manual human analysis requires high RF bandwidth, introduces latency, and creates cognitive overload for operators.
* **Challenge:** Drones must perform real-time, zero-latency object detection (detecting personnel, vehicles, and threats) directly **on the edge** using low-power onboard hardware (e.g., Raspberry Pi 5 + Google Coral EdgeTPU) while streaming only key metadata and targeted video streams.

### D. Complex Hardware Dependencies for Testing
* **Vulnerability:** Developing and testing onboard vision, localization, and flight algorithms typically requires live flight testing or physical hardware setups, which are slow, expensive, and risk hardware crashes.
* **Challenge:** Developers need an end-to-end, hardware-free simulation environment capable of mocking camera frames, elevation data, optical flow, and MAVLink telemetry stream injection.

### E. Cybersecurity & Message Authenticity
* **Vulnerability:** Standard MAVLink 1/2 telemetry traffic is unencrypted and unauthenticated over open RF links, making UAVs susceptible to command injection, telemetry spoofing, and man-in-the-middle attacks.
* **Challenge:** Tactical systems require authenticated command endpoints, role-based access control (RBAC), JWT security layers, and MAVLink payload signing.

---

## 3. Comprehensive Solution Architecture

Lethos-AI resolves these challenges through a unified, multi-tiered software architecture split into five core subsystems:

```
                               ┌────────────────────────────────────────────────────────┐
                               │                    LETHOS-AI GCS                       │
                               │                (Ground Control Station)                │
                               └───────────────────────────┬────────────────────────────┘
                                                           │
              ┌────────────────────────────────────────────┼───────────────────────────────────────────┐
              │                                            │                                           │
┌─────────────▼─────────────┐                ┌─────────────▼─────────────┐               ┌─────────────▼─────────────┐
│    GCS BACKEND ENGINE     │                │   WEB TACTICAL FRONTEND   │               │   VISUAL POSITIONING (VPS)│
│  FastAPI / pymavlink / WS │                │ CesiumJS 3D / HTML5 / JS  │               │   Rust / ZeroMQ / OpenCV  │
│  - Multi-Link Auto-Discovery│               │ - 3D Globe Telemetry      │               │ - Optical Flow (Node B)   │
│  - 20Hz Telemetry Stream  │                │ - Swarm & Fence Planner   │               │ - AI Tile Match (Node C)  │
│  - REST Command Uplink    │                │ - Attitude Horizon Gauge  │               │ - DEM Elevation (Node D)  │
│  - JWT & Security Layer   │                │ - ADS-B Traffic Overlay   │               │ - MAVLink Bridge (Node A) │
└─────────────┬─────────────┘                └───────────────────────────┘               └─────────────┬─────────────┘
              │                                                                                        │
              ├────────────────────────────────────────────┬───────────────────────────────────────────┤
              │                                            │                                           │
┌─────────────▼─────────────┐                ┌─────────────▼─────────────┐               ┌─────────────▼─────────────┐
│  EDGE AI VISION PIPELINE  │                │ HARDWARE SIMULATION STACK │               │ RELAY & TELEMETRY TUNNEL  │
│ PyTorch / YOLOv8 / EdgeTPU│                │  (sim/ Hardware-Free)     │               │  Fly.io / Fast-Forwarding │
│ - VisDrone Aerial Dataset │                │ - Synthetic Cam Publisher │               │ - Secure Token Bridge     │
│ - INT8 Quantized Weights  │                │ - Mock Elevation & Pos    │               │ - Cellular VPN Operations │
│ - Pi 5 + Coral Hardware   │                │ - MAVLink Packet Injector │               │ - Remote Browser Control  │
└───────────────────────────┘                └───────────────────────────┘               └───────────────────────────┘
```

### Subsystem 1: GCS Core Backend (`gcs/gcs/`)
* **Technology:** Built on **FastAPI** (Python 3.12/3.13) and **pymavlink**.
* **Auto-Discovery Link Engine:** `VehicleManager` automatically scans UDP (14550, 14551), TCP (5760, 5761), and system serial ports (`/dev/ttyACM*`, `/dev/ttyUSB*`) to detect active MAVLink heartbeats.
* **Telemetry Streaming:** Features a high-frequency **20 Hz WebSocket broadcaster** that pushes sanitized JSON state snapshots for all active vehicles to connected web clients.
* **Command Uplink:** Full REST API supporting flight commands (`arm`, `disarm`, `takeoff`, `land`, `rtl`, `loiter`, `guided_goto`, mission upload/download).

### Subsystem 2: Modern Tactical Web Interface (`gcs/gcs/static/`)
* **Technology:** Framework-less, high-performance HTML5, CSS3 (tactical dark theme), and ES6+ modular JavaScript.
* **3D Mapping:** Powered by **CesiumJS** for high-resolution 3D terrain rendering, vehicle spatial trailing, geofencing, and waypoint visualization.
* **Modular HUD Panels:** Includes real-time Canvas attitude horizon indicator, telemetry gauges, flight mode selectors, parameter management, log viewer, ADS-B traffic map overlays, and swarm formation controls.

### Subsystem 3: Visual Positioning System — VPS (`gcs/gcs/vps/`)
* **Purpose:** Provides **GPS-denied navigation** directly on the onboard computer (Raspberry Pi 5).
* **Architecture:** A microservice container mesh communicating over **ZeroMQ**:
  * **Node Cam:** Camera frame broker publishing raw frames.
  * **Node B (Python/OpenCV):** Calculates optical flow velocity vectors ($v_x, v_y$).
  * **Node C (Python/FAISS/Coral TPU):** Performs visual terrain matching against satellite imagery tiles to compute absolute global position (lat, lon). Features safety gating (inlier ratio, reprojection error) and dynamic tile fallback.
  * **Node D (Python/Rasterio):** Elevation DEM server providing Above Ground Level (AGL) altitude.
  * **Node A (Rust):** High-performance Rust bridge that converts ZMQ position/velocity fixes into `VISION_POSITION_ESTIMATE` MAVLink messages and injects them into ArduPilot EKF3 via `mavlink-router`.

### Subsystem 4: Edge AI Aerial Object Detection Pipeline (`Model/`)
* **Purpose:** Real-time aerial detection of personnel, vehicles, and motorcycles from drone cameras.
* **Pipeline:** 
  * Trained on the **VisDrone DET-2019** dataset using **YOLOv8n / YOLOv11**.
  * Optimized via 2-phase training and exported to **TFLite INT8**.
  * Compiled with Google **Edge TPU Compiler** (achieving 93%+ EdgeTPU op coverage).
  * Deployed on Raspberry Pi 5 with Coral USB Accelerator running live inference at 30–60 FPS.

### Subsystem 5: Hardware-Free Simulation Harness (`gcs/gcs/sim/`)
* **Purpose:** Enables complete end-to-end testing of the GCS and VPS pipeline without requiring physical drones or flight controllers.
* **Components:** `synthetic_cam.py`, `mock_localization.py`, `mock_elevation.py`, and `run_sim.py` simulate synthetic flight trajectories, camera motion, and MAVLink telemetry output.

---

## 4. Strategic Objectives & Defense OS Vision

The ultimate evolution of Lethos-AI is transitioning from a traditional Ground Control Station into a **Defense Operating System (DOS)** for autonomous unmanned systems. Key strategic goals include:

1. **Cyber-Physical Hardening:** Implementing MAVLink 2 payload signing with HMAC-SHA256, strict Role-Based Access Control (RBAC), and encrypted WebRTC video streaming.
2. **AI/ML Auditing Engine:** Autonomous anomaly detection running on the telemetry stream to catch IMU sensor degradation, GPS spoofing attacks, and erratic control commands before catastrophic failure.
3. **Autonomous Flight Envelope Protection:** Dynamic geofencing and automated return-to-launch (RTL) trigger mechanisms enforced at the onboard microservice level.
4. **Swarm Intelligence & Multi-Agent Coordination:** Peer-to-peer mesh networking between VPS nodes enabling collaborative search-and-rescue and tactical reconnaissance.
