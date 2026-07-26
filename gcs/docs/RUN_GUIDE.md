# Run Guide (Local + UI Verification)

## 1) Backend

From repository root:

```bash
/home/gaurav/miniconda3/bin/python main.py
```

For VPS simulation where only `VISION_POSITION_ESTIMATE` is present
(no autopilot heartbeat), run with:

```bash
ALLOW_NO_HEARTBEAT=1 /home/gaurav/miniconda3/bin/python main.py
```

Backend default URL: `http://127.0.0.1:8000`

Health check:

```bash
curl -s http://127.0.0.1:8000/health
```

## 2) Frontend

From repository root:

```bash
/home/gaurav/miniconda3/bin/python serve.py 8001
```

UI URL: `http://127.0.0.1:8001/`

## 3) Feed Telemetry (Hardware-free)

In another terminal:

```bash
/home/gaurav/miniconda3/bin/python sim/run_sim.py --duration 30
```

This should drive live MAVLink `VISION_POSITION_ESTIMATE` packets to the backend.

## 4) What to Check in UI

- Map shows VPS marker updates.
- Environment panel shows:
  - VPS Status (`ACTIVE` / `WEAK` / `LOST`)
  - VPS Age (ms)
  - VPS XY and VPS Yaw
  - EKF fusion label (`EKF FUSE` / `NO FUSE`)
- Preflight tab includes:
  - VPS Fix Recent
  - EKF Fusing Vision
- Alerts show VPS lost/recovered transitions.

## 5) If UI is static

- Confirm backend is actually listening on port 8000.
- Confirm simulation is running and not exiting early.
- Check browser devtools WebSocket to `/ws/telemetry`.
- Check backend logs for incoming MAVLink messages.
- If using vision-only simulation, ensure `ALLOW_NO_HEARTBEAT=1` is set.
