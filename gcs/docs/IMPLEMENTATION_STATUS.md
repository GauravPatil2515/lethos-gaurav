# Implementation Status (17 Mar 2026)

This file is the practical progress log for the current GCS + VPS integration.

## Completed

- Baseline repository cleanup and first push to GitHub completed.
- VPS simulation harness added under `sim/`.
- Camera contract fixed to 3-part ZMQ payload (`topic`, `timestamp`, `jpeg`).
- MAVLink `VISION_POSITION_ESTIMATE` parsing integrated into backend state.
- VPS marker rendering integrated in map UI.
- Node C safety gating added:
  - minimum inliers
  - minimum inlier ratio
  - maximum reprojection error
- Node A safety fallback logic added:
  - stale VPS timeout
  - dead-reckoning max time
  - dead-reckoning max distance
  - explicit source mode transitions
- Dynamic tile fallback added in Node C with runtime FAISS incremental updates.
- VPS observability added in UI:
  - VPS health in Environment panel
  - VPS age and XY/Yaw display
  - preflight checks for recent VPS + EKF fusion
  - alerts for VPS lost/recovered and EKF fusion transition

## Current Runtime Behavior

- `python main.py` now starts the backend server directly.
- Vision-only simulation mode supported via `ALLOW_NO_HEARTBEAT=1`.
- `python serve.py 8001` serves the static UI.
- `python sim/run_sim.py --duration 12` generates live VPS MAVLink packets for UI testing.

## Known Risks / Gaps

- Dynamic fallback currently uses OSM-style tiles by default; satellite imagery providers are better for visual matching.
- Dynamic FAISS updates are in-memory; persistence to disk is not yet implemented.
- Simulation validates message flow well, but full field robustness still needs real camera flight logs.

## Next Practical Steps

1. Persist dynamic tile embeddings + metadata safely to disk.
2. Add small quality telemetry channel for Node C internal match metrics (inliers/reprojection) to UI.
3. Run a 30–60 min soak test and capture drop/recovery stats.
4. Validate on real camera feed before flight.
