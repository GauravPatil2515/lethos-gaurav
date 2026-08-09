# Lethos-AI GCS — Deployment Guide

Complete guide to deploying the Ground Control Station in production, development, and edge environments.

---

## Quick Start (Docker)

### Prerequisites
- Docker 24+ / Docker Compose 2+
- ArduPilot SITL (for simulation) or physical flight controller

### 1. Clone & Configure
```bash
cd gcs/gcs
cp .env.example .env
# Edit .env with your settings (see Configuration below)
```

### 2. Start SITL (Separate Terminal)
```bash
# From your ArduPilot directory
sim_vehicle.py -v ArduCopter --out=127.0.0.1:14550
```

### 3. Launch GCS
```bash
docker compose up --build
```

### 4. Access
- Landing page: http://localhost:8000
- GCS interface: http://localhost:8000/gcs
- API docs: http://localhost:8000/docs
- Health check: http://localhost:8000/health

---

## Configuration

All settings via environment variables (`.env` file or container env):

| Variable | Default | Description |
|----------|---------|-------------|
| `SERIAL_DEVICE` | `udpin:0.0.0.0:14550` | MAVLink connection string |
| `SERIAL_BAUD` | `57600` | Serial baud rate |
| `BROADCAST_HZ` | `20` | Telemetry WebSocket rate |
| `MAVLINK_SIGNING_KEY` | — | MAVLink 2 signing key (32-byte hex) |
| `GCS_JWT_SECRET` | random (dev) | JWT secret (required in production) |
| `VIDEO_URL` | — | MJPEG stream URL |
| `HOME_LAT` / `HOME_LON` | `0.0` / `0.0` | Home position for VPS |
| `ALLOWED_ORIGINS` | localhost:8000,8001 | CORS origins (comma-separated) |
| `ENV` | `development` | Environment: `development` / `production` |
| `MQTT_BROKER` | `localhost` | MQTT broker for armed state |

### Connection String Examples
| String | Use Case |
|--------|----------|
| `/dev/ttyACM0` | Linux USB serial (Pixhawk, Cube) |
| `/dev/cu.usbmodem14201` | macOS USB serial |
| `udpin:0.0.0.0:14550` | UDP from SITL/MAVProxy |
| `tcp:192.168.1.10:5760` | TCP MAVProxy endpoint |

---

## Production Deployment

### Docker Compose (Recommended)
```yaml
# docker-compose.yml (included)
services:
  gcs:
    build: .
    ports:
      - "8000:8000"
    environment:
      - ENV=production
      - GCS_JWT_SECRET=${GCS_JWT_SECRET}
      - MAVLINK_SIGNING_KEY=${MAVLINK_SIGNING_KEY}
      - ALLOWED_ORIGINS=https://yourdomain.com,https://gcs.yourdomain.com
    restart: unless-stopped
    healthcheck:
      test: ["CMD", "wget", "--no-verbose", "--tries=1", "--spider", "http://localhost:8000/ready"]
      interval: 30s
      timeout: 5s
      retries: 3
```

```bash
# Build and run
docker compose -f docker-compose.yml up -d --build
```

### With Nginx Reverse Proxy (Recommended)
```nginx
server {
    listen 80;
    server_name gcs.yourdomain.com;

    location / {
        proxy_pass http://localhost:8000;
        proxy_http_version 1.1;
        proxy_set_header Upgrade $http_upgrade;
        proxy_set_header Connection "upgrade";
        proxy_set_header Host $host;
        proxy_set_header X-Real-IP $remote_addr;
        proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
        proxy_set_header X-Forwarded-Proto $scheme;
        proxy_read_timeout 86400;
    }
}
```

### Hardware-Specific (Linux/macOS with Serial)
```bash
# docker-compose.hardware.yml
services:
  gcs:
    extends:
      file: docker-compose.yml
      service: gcs
    devices:
      - "/dev/ttyACM0:/dev/ttyACM0"
    environment:
      - SERIAL_DEVICE=/dev/ttyACM0
    privileged: true  # Required for serial access on some systems
```

```bash
docker compose -f docker-compose.yml -f docker-compose.hardware.yml up -d --build
```

---

## Local Development

```bash
cd gcs/gcs

# Create virtual environment
python -m venv .venv
source .venv/bin/activate  # Windows: .venv\Scripts\activate

# Install dependencies
pip install -r requirements.txt

# Configure
cp .env.example .env
# Edit .env as needed

# Run with SITL
SERIAL_DEVICE=udpin:0.0.0.0:14550 python main.py

# Or with hardware
SERIAL_DEVICE=/dev/ttyACM0 python main.py
```

### Auto-Reload (Development)
```bash
RELOAD=1 python main.py
# Or via uvicorn directly:
uvicorn main:app --reload --host 0.0.0.0 --port 8000
```

---

## Simulation & Testing

### Hardware-Free Full Stack Test
```bash
cd gcs/gcs
python run_full_sim.py
```
This starts:
- Synthetic camera (ZMQ publisher)
- Optical flow + VPS pipeline
- GCS backend with MAVLink ingestion
- End-to-end telemetry flow verification

### Unit Tests
```bash
cd gcs/gcs
python -m pytest tests/ -v
# 49 tests: 26 UAVParser + 23 API integration
```

### HIL Simulation (PX4 Gazebo)
```bash
# Terminal 1: PX4 SITL
docker run -it --rm px4io/px4-sitl:main gazebo-classic

# Terminal 2: GCS
python main.py
```

---

## Security Hardening (Production)

### Required Environment Variables
```bash
# Generate strong secrets
export GCS_JWT_SECRET=$(openssl rand -hex 32)
export MAVLINK_SIGNING_KEY=$(openssl rand -hex 32)
export RELAY_BRIDGE_TOKEN=$(openssl rand -hex 32)

# In .env or container env:
GCS_JWT_SECRET=<your-jwt-secret>
MAVLINK_SIGNING_KEY=<your-mavlink-signing-key>
RELAY_BRIDGE_TOKEN=<your-relay-token>
ALLOWED_ORIGINS=https://yourdomain.com,https://gcs.yourdomain.com
ENV=production
```

### MAVLink 2 Signing
```bash
# Enable on both GCS and flight controller
# Flight controller (ArduPilot):
#   BRD_SER2_RTSCTS = 2  (enable signing on telemetry port)
#   SIGNING_KEY = <same 32-byte key as MAVLINK_SIGNING_KEY>
```

### JWT Authentication
All command endpoints require `Authorization: Bearer <token>` header.

```bash
# Get token (via login endpoint or generate manually)
python -c "
from security.auth import create_access_token
from datetime import timedelta
print(create_access_token({'sub': 'pilot', 'role': 'pilot'}, timedelta(hours=8)))
"
```

### CORS
```bash
# Production: specific origins only
ALLOWED_ORIGINS=https://yourdomain.com,https://gcs.yourdomain.com
```

---

## Monitoring & Observability

### Health Endpoints
| Endpoint | Purpose |
|----------|---------|
| `GET /health` | Config summary + basic status (200 = healthy) |
| `GET /ready` | Returns 503 if no vehicles connected (K8s readiness) |

### Metrics (Structured Logging)
Enable structured JSON logs:
```bash
export PYTHONUNBUFFERED=1
export LOG_FORMAT=json
```

Log output includes:
- Request latency (p50/p95/p99)
- WebSocket connection count
- MAVLink message rates
- Command success/failure rates
- Inference latency (if AI enabled)

### Prometheus/Grafana (Optional)
```yaml
# Add to docker-compose.yml
services:
  gcs:
    # ...
    logging:
      driver: "json-file"
      options:
        max-size: "10m"
        max-file: "3"
```

---

## Edge Deployment (Jetson / Raspberry Pi)

### Jetson Orin NX (Recommended for AI)
```bash
# Use Jetson-specific Docker image
FROM nvcr.io/nvidia/l4t-base:r36.2.0

# Install dependencies
RUN apt-get update && apt-get install -y python3-pip tini
# ... rest same as Dockerfile

# Build for ARM64
docker buildx build --platform linux/arm64 -t gcs:arm64 .
```

### Raspberry Pi 5 (Companion Computer)
```bash
# Cross-compile or build on-device
docker build -t gcs:pi5 .

# Run with serial device
docker run -d \
  --device=/dev/ttyACM0 \
  --network=host \
  -v /home/pi/logs:/app/logs \
  gcs:pi5
```

### Resource Limits
```yaml
# docker-compose.yml
services:
  gcs:
    deploy:
      resources:
        limits:
          cpus: '2'
          memory: 2G
        reservations:
          cpus: '1'
          memory: 1G
```

---

## Troubleshooting

| Issue | Solution |
|-------|----------|
| No vehicle detected | Ensure HEARTBEAT messages sent (1 Hz min). Check `/ready`. |
| WebSocket fails | Verify CORS origins in `.env` (`ALLOWED_ORIGINS`). |
| Map doesn't load | Set `CESIUM_ION_TOKEN` in `static/js/config.js`. |
| MQTT not publishing | Check broker reachable, verify `MQTT_PUBLISH_ARMED=true`. |
| Serial permission denied | `sudo usermod -aG dialout $USER` then re-login. |
| MAVLink signing fails | Ensure key matches on both GCS and FC. |
| Container exits immediately | Check logs: `docker logs <container>` |
| Health check fails | Ensure `/ready` returns 200 (requires connected vehicle). |

---

## Upgrade Procedure

```bash
# 1. Pull latest
git pull origin main

# 2. Rebuild
docker compose build --no-cache

# 3. Rolling update (zero-downtime)
docker compose up -d --scale gcs=2
# Wait for health checks...
docker compose up -d --scale gcs=1

# 4. Verify
curl http://localhost:8000/health
```

---

## Backup & Recovery

### Flight Logs
```bash
# Backup logs directory
tar -czf gcs-logs-$(date +%Y%m%d).tar.gz logs/

# Restore
tar -xzf gcs-logs-20240115.tar.gz -C /path/to/gcs/
```

### Configuration
```bash
# Backup .env (exclude secrets in git!)
cp .env .env.backup
```

---

## Support

- **API Docs**: http://localhost:8000/docs (Swagger UI)
- **Health**: http://localhost:8000/health
- **Readiness**: http://localhost:8000/ready
- **Logs**: `docker compose logs -f gcs`