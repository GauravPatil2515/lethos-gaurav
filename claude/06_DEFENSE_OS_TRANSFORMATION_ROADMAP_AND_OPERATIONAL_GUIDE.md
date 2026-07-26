# Lethos-AI: Defense OS Transformation Roadmap & Operational Guide

## 1. Transformation Roadmap: Evolving Lethos-AI into a Defense-Grade AI Operating System

To elevate Lethos-AI from a Ground Control Station into a enterprise defense-grade **Autonomous Drone Operating System (DOS)**, development is structured into four strategic engineering phases:

```
┌─────────────────────────────────────────────────────────────────────────────────────────┐
│                          DEFENSE OS TRANSFORMATION ROADMAP                              │
├────────────────────┬────────────────────┬────────────────────┬──────────────────────────┤
│      PHASE 1       │      PHASE 2       │      PHASE 3       │         PHASE 4          │
│ SECURITY HARDENING │ AI/ML TELEMETRY    │ AUTONOMOUS FLIGHT  │ SWARM MESH & DECENTRALIZED│
│   & CRYPTOGRAPHY   │  AUDITING ENGINE   │ ENVELOPE SAFETY    │      TACTICAL CONTROL    │
│ - MAVLink 2 Sign   │ - Real-Time Anomaly│ - Hard Geofence    │ - P2P Mesh Communication │
│ - RBAC Access      │ - Spoofing Detect  │ - Auto RTL Trigger │ - Distributed Consensus  │
│ - Encrypted WebRTC │ - Sensor Drift Aud │ - EKF Health Gate  │ - Dynamic Formations     │
└────────────────────┴────────────────────┴────────────────────┴──────────────────────────┘
```

---

### Phase 1: Cyber-Physical Security Hardening

#### 1.1 MAVLink 2 Cryptographic Message Signing
Standard MAVLink packets are unauthenticated. Implementing MAVLink 2 packet signing ensures that every uplink command and downlink telemetry packet is signed using HMAC-SHA256:

```python
# Proposed Module: security/mavlink_security.py
import hmac
import hashlib
import time
from pymavlink import mavutil

class SecureMAVLink:
    def __init__(self, connection, key_id=1, secret_key=None):
        self.conn = connection
        self.key_id = key_id
        self.secret_key = secret_key or b'DefenseGradeSecretKey32BytesLength!'
        self.sequence = 0

    def send_signed(self, msg):
        """Wraps MAVLink message in HMAC-SHA256 signed structure."""
        buf = msg.get_msgbuf()
        timestamp = int(time.time())
        sig_data = bytes([self.key_id]) + timestamp.to_bytes(4, 'little') + buf
        signature = hmac.new(self.secret_key, sig_data, hashlib.sha256).digest()[:8]
        # Transmit signed payload over physical connection
        return self.conn.write(buf + signature)
```

#### 1.2 Role-Based Access Control (RBAC)
Restricts command privileges based on verified JWT role scopes:

```python
# Proposed Module: security/rbac.py
ROLES = {
    'PILOT': ['arm', 'disarm', 'takeoff', 'land', 'rtl', 'guided_goto'],
    'MISSION_PLANNER': ['upload_mission', 'download_mission', 'set_fence'],
    'OBSERVER': ['get_telemetry', 'get_state'],
    'COMMANDER': ['*']  # Full override privileges
}

def require_role(required_role: str):
    def decorator(func):
        async def wrapper(*args, current_user=Depends(get_current_user), **kwargs):
            user_role = current_user.get("role", "OBSERVER")
            if required_role not in ROLES.get(user_role, []) and "*" not in ROLES.get(user_role, []):
                raise HTTPException(status_code=403, detail="Insufficient tactical clearance")
            return await func(*args, **kwargs)
        return wrapper
    return decorator
```

---

### Phase 2: AI/ML Telemetry Auditing & Anomaly Detection

Deploy an onboard light-weight ML model (Isolation Forest / LSTM Autoencoder) monitoring telemetry parameters in real time to audit system health and detect cyber-physical attacks:

1. **GPS Spoofing & Jamming Detection:** Audits velocity discrepancies between GPS groundspeed, barometric altitude rate, and optical flow vectors.
2. **IMU Sensor Drift Audit:** Detects abnormal accelerometer/gyroscope noise before flight stability is compromised.
3. **Malicious Command Injection Audit:** Validates incoming flight commands against current vehicle state, fuel/battery level, and physical envelope constraints.

---

### Phase 3: Autonomous Flight Envelope Protection

Enforces strict fail-safe mechanisms directly within **Node A (Rust Bridge)** and **ArduPilot EKF3**:
* **Dynamic Geofence Breach Guard:** Instantly overrides guided commands if vehicle trajectory approaches prohibited airspace.
* **VPS Lost / EKF Fallback Protocol:** If VPS visual tracking confidence drops below 35% for $> 2.0$ seconds, Node A automatically switches to dead-reckoning mode and initiates a graceful Return-To-Launch (RTL) if fix is not restored within 5.0 seconds.

---

## 2. Operational Run & Deployment Guide

### A. Local Development Environment (Ground Control Station)

#### Prerequisites:
* Python 3.11 / 3.12 / 3.13
* `pip` and `virtualenv`

#### Quick Start Commands:
```bash
# Navigate to GCS root
cd "/home/gaurav/Desktop/gaurav code /Project/lethos-ai/gcs/gcs"

# Create virtual environment
python -m venv gcsenv
source gcsenv/bin/activate

# Install dependencies
pip install -r requirements.txt

# Start Backend Server (runs on http://localhost:8000)
SERIAL_DEVICE=udpin:0.0.0.0:14550 python main.py

# In a separate terminal, start Static Frontend Server (runs on http://localhost:8001)
python serve.py 8001
```

* Open browser at **`http://localhost:8001`** to view the GCS Web Interface.

---

### B. Docker Deployment (Cross-Platform)

#### 1. SITL Simulation Mode (No physical hardware):
```bash
cd gcs/gcs

# Start ArduPilot SITL simulator on host (if available)
sim_vehicle.py -v ArduCopter --out=127.0.0.1:14550

# Launch GCS Docker container
docker compose up --build
```

#### 2. Physical Hardware Mode (Linux USB Serial):
```bash
cd gcs/gcs

# Set serial device in environment
echo "SERIAL_DEVICE=/dev/ttyACM0" > .env

# Launch GCS with hardware pass-through
docker compose -f docker-compose.yml -f docker-compose.hardware.yml up --build
```

---

### C. Hardware-Free Simulation Validation

To test the GCS UI and VPS pipeline without physical drones or SITL:

```bash
cd gcs/gcs

# Activate virtual environment
source gcsenv/bin/activate

# Run end-to-end simulation harness (12-second test run)
python sim/run_sim.py --duration 12
```

This script spins up synthetic camera publishers, mock elevation servers, and MAVLink packet generators. Open `http://localhost:8001` to observe live simulated vehicle motion on the 3D globe.

---

### D. Visual Positioning System (VPS) Pi 5 Deployment

#### 1. Deploy code to Raspberry Pi 5 over SSH:
```bash
cd gcs/gcs/vps

# Deploy stack via rsync and build containers on Pi
bash scripts/deploy_to_pi.sh pi@192.168.1.50
```

#### 2. Inspect VPS Container Health on Pi 5:
```bash
ssh pi@192.168.1.50 "cd /opt/vps && docker compose logs -f"
```

---

### E. Edge AI Vision Model Training & Deployment Workflow

#### 1. Prepare VisDrone Dataset:
```bash
cd "/home/gaurav/Desktop/gaurav code /Project/lethos-ai/Model"
source .venv/bin/activate

# Convert annotations to YOLO format
python scripts/prepare_visdrone.py
```

#### 2. Train YOLOv8 Aerial Detection Model:
```bash
# Phase 1: Base training
python scripts/train.py --phase 1
```

#### 3. Export to INT8 TFLite & Coral EdgeTPU:
```bash
python scripts/export_edgetpu.py
```

#### 4. Run Live Onboard Inference on Raspberry Pi 5:
```bash
cd Model/deploy
python infer_rp5.py --model best_int8_edgetpu.tflite --source /dev/video0
```

---

## 3. Operational Troubleshooting Matrix

| Issue / Error | Potential Cause | Solution |
|---|---|---|
| `ModuleNotFoundError: No module named 'pymavlink'` | Dependencies not installed in active environment | Run `pip install -r requirements.txt` inside active virtual environment. |
| `/video/feed` returns 503 Service Unavailable | `VIDEO_URL` environment variable not set | Configure camera stream URL or POST config payload to `/video/config`. |
| VPS `VISION_POSITION_ESTIMATE` not appearing in EKF3 | MAVLink message not routed or CRC mismatch | Ensure `mavlink-router` is running and UDP port `14551` is listening. |
| Coral TPU not detected on Pi 5 | Missing Coral USB drivers or permissions | Run `lsusb` (expect "Global Unichip Corp.") and verify `pycoral` installation. |
| WebSocket connection fails (`WS /ws/telemetry`) | Firewall blocking port 8000 or host mismatch | Verify `GCS_PORT` setting and browser console logs. |
