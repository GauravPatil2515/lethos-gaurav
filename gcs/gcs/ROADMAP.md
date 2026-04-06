# GCS Roadmap — Phases 2–6

Phase 1 (mission planner, geofence/rally editor, flight mode switcher, guided goto, right-click map menu) is **complete and merged**.

---

## How to resume

Each phase is designed to be built by **4 parallel subagents** + 1 sequential wiring pass (same pattern as Phase 1).  
Spawn subagents with the exact "Assignment" text below.

---

## Phase 2 — Situational Awareness & Pre-flight

### Subagent 1 — Parameter Manager (new file)
**Assignment:** Create `static/js/param_manager.js`. It must:
- `GET /params` → render a searchable table of all vehicle params (name, value, description).
- Inline-edit cell → `POST /cmd/set_param {name, value}` on blur/Enter.
- Export `getPramsanelHTML()`, `initParamManager(apiBase)`.
- Backend endpoints needed in `main.py`: `GET /params` (iterate `conn.param_fetch_all()`), `POST /cmd/set_param`.

### Subagent 2 — Pre-flight Checklist (new file)
**Assignment:** Create `static/js/preflight.js`. Checklist items (arm state, GPS fix, battery %, EKF status, RC link). Each item auto-checks from live telemetry state in `store.js`. Export `getPreflightHTML()`, `initPreflight(store)`. Add a prominent "READY / NOT READY" badge. No backend changes needed.

### Subagent 3 — Alert & Audio System (new file)
**Assignment:** Create `static/js/alerts.js`. Subscribe to `store.js` state changes. Trigger visual toast + Web Audio API beep for: low battery (<20 %), GPS lost, EKF bad, arming state change, geofence breach. Export `initAlerts(store)`. No backend changes needed.

### Subagent 4 — Calibration Wizard (new file)
**Assignment:** Create `static/js/calibration.js`. Multi-step wizard UI (Accelerometer → Compass → RC → ESC). Each step sends `POST /cmd/calibrate {type}` and streams progress via the existing WebSocket `calibration_progress` message type. Export `getCalibrationHTML()`, `initCalibration(apiBase)`.  
Backend: add `POST /cmd/calibrate` in `main.py` dispatching `MAV_CMD_PREFLIGHT_CALIBRATION`.

### Wiring pass (sequential, after all 4 subagents done)
- Import all 4 modules in `app.js`, inject panels into `#right-sidebar`.
- Add `.cal-step`, `.alert-toast`, `.param-row` CSS to `gcs.css`.

---

## Phase 3 — Telemetry & Logging

### Subagent 1 — Real-time Charts (new file)
**Assignment:** Create `static/js/charts.js` using **Chart.js CDN**. Rolling 60-second line charts for: altitude, airspeed, groundspeed, battery voltage, vertical speed. Subscribe to `onTelemetry` hook in `app.js`. Export `getChartsHTML()`, `initCharts()`, `onTelemetryCharts(state)`.

### Subagent 2 — Flight Log Manager (new file)
**Assignment:** Create `static/js/log_manager.js`. `GET /logs` lists `.tlog` / `.bin` files in `logs/` dir. Download button per file. `DELETE /logs/{name}`. Export `getLogPanelHTML()`, `initLogManager(apiBase)`.  
Backend: `GET /logs`, `GET /logs/{name}` (file download), `DELETE /logs/{name}` in `main.py`. Auto-save `.tlog` on connection start.

### Subagent 3 — Video Streaming Panel (new file)
**Assignment:** Create `static/js/video.js`. Embed an `<img>` MJPEG stream from `GET /video/feed` (configurable URL). Overlay HUD crosshair SVG. Export `getVideoHTML()`, `initVideo(apiBase)`.  
Backend: `GET /video/feed` proxy to a configurable RTSP/HTTP source using OpenCV or `httpx` streaming response.

### Subagent 4 — Joystick / Gamepad Support (new file)
**Assignment:** Create `static/js/joystick.js`. Use Gamepad API. Map axes to roll/pitch/throttle/yaw. Send `POST /cmd/rc_override {channels: [...]}` at 10 Hz while gamepad connected. Dead-zone configurable. Export `initJoystick(apiBase)`, `getJoystickStatus()`.  
Backend: `POST /cmd/rc_override` → `mav.rc_channels_override_send()`.

### Wiring pass
- Add CDN link for Chart.js to `index.html`.
- Import + init all 4 in `app.js`.

---

## Phase 4 — Multi-vehicle & Swarm

### Subagent 1 — Vehicle Manager UI (new file)
**Assignment:** Create `static/js/vehicle_list.js`. Sidebar list of all connected vehicles (sysid, mode, battery, GPS). Click to select active vehicle. `GET /vehicles` returns list; `POST /vehicles/select {sysid}` sets active.  
Backend: extend `VehicleManager` to hold a dict of `sysid → state`; add both endpoints.

### Subagent 2 — Swarm Mission Sender (new file)
**Assignment:** Create `static/js/swarm.js`. Upload same mission or offset missions to multiple vehicles simultaneously. `POST /swarm/mission` accepts `{missions: [{sysid, waypoints}]}`.  
Backend: `POST /swarm/mission` iterates vehicles, calls `_upload_mission_blocking` per vehicle in thread pool.

### Subagent 3 — Formation Planner (new file)
**Assignment:** Create `static/js/formation.js`. Preset formation shapes (line, V, grid). Set leader vehicle + spacing. Computes per-vehicle offset waypoints. Reuses swarm mission sender.

### Subagent 4 — Collision Avoidance Display (new file)
**Assignment:** Create `static/js/adsb.js`. Parse `ADSB_VEHICLE` MAVLink messages forwarded via WebSocket. Render nearby aircraft as red icons on CesiumJS globe. Show closest-approach warning badge. No new backend needed (add `ADSB_VEHICLE` to the WebSocket state push in `main.py`).

### Wiring pass
- All 4 modules imported + init'd in `app.js`.

---

## Phase 5 — Advanced Map Tools

### Subagent 1 — Terrain Following (new file)
**Assignment:** Create `static/js/terrain.js`. For each waypoint in the mission, query `GET /terrain/elevation?lat=&lon=` and auto-adjust waypoint altitude to maintain AGL height. Export `applyTerrainFollow(waypoints, aglMeters)`.  
Backend: `GET /terrain/elevation` using `srtm` Python package or Cesium terrain tiles.

### Subagent 2 — Survey Grid Generator (new file)
**Assignment:** Create `static/js/survey.js`. Draw a polygon on the map → auto-generate lawnmower survey waypoints at configurable altitude, speed, overlap. Push generated waypoints into `mission_planner.js`. Export `initSurvey(viewer, missionPlanner)`.

### Subagent 3 — No-fly Zone Overlay (new file)
**Assignment:** Create `static/js/nfz.js`. Fetch OpenAIP or AirMap GeoJSON for the current map view. Render NFZ polygons as red translucent overlays on CesiumJS. Show altitude ceiling label. Export `initNFZ(viewer)`.

### Subagent 4 — Measurement Tools (new file)
**Assignment:** Create `static/js/measure.js`. Click-to-measure distance polyline + area polygon on CesiumJS globe. Show distance (m/km) and area (m²) HUD. Export `initMeasure(viewer)`.

### Wiring pass
- All 4 modules imported + init'd in `app.js`.

---

## Phase 6 — UX Polish & Production Hardening

### Subagent 1 — Dark/Light Theme Toggle
**Assignment:** Add a theme toggle button to `index.html`. In `gcs.css`, define `[data-theme=light]` overrides for all colour variables. In `app.js`, persist preference to `localStorage`.

### Subagent 2 — Responsive / Mobile Layout
**Assignment:** Add CSS breakpoints in `gcs.css` for tablet (768 px) and mobile (480 px). Panels collapse into a bottom drawer on mobile. Map fills full screen. Test with Chrome DevTools device emulation.

### Subagent 3 — Auth & Token Refresh
**Assignment:** Fix `relay/server.py` token expiry handling. Auto-refresh JWT before expiry using a `setInterval` in `static/js/websocket.js`. Add `POST /auth/refresh` endpoint in `relay/server.py`.

### Subagent 4 — Packaging & One-command Deploy
**Assignment:** Write a `Makefile` with targets: `make dev` (local), `make docker` (docker-compose up), `make deploy` (fly.io push via relay). Update `README.md` with setup instructions, environment variable table, and architecture diagram (ASCII).

### Wiring pass
- Ensure all Phase 6 changes are backward-compatible; run a full smoke test checklist.

---

## Quick-start command for each phase

```bash
# Phase N subagents can be spawned simultaneously; run wiring pass after all 4 complete
# Always verify syntax before committing:
python -c "import main; print('OK')"
# Then push:
git add -A && git commit -m "Phase N: <description>" && git push
```
