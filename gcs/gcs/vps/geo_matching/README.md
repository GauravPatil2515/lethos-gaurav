# Geo Matching — Geometric Verification for VPS

Sub-tile position refinement module for Node C. Takes coarse FAISS tile matches (±75 m) and refines to ±5–30 m via keypoint matching, RANSAC verification, and temporal consistency filtering.

## Architecture

```
Node C FAISS output (tile_idx, tile_lat, tile_lon)
                    ↓
         ┌── geo_matching pipeline ──┐
         │                           │
         │  ORB keypoint extraction  │   ← 60 ms
         │  BF matching + ratio test │   ← 40 ms
         │  RANSAC homography        │   ← 30 ms
         │  Essential matrix fallback│
         │  Sub-tile position calc   │
         │  Temporal consistency     │   ← reject jumps
         │                           │
         └───────────────────────────┘
                    ↓
         Refined (lat, lon, confidence) or fallback to tile center
```

Runs at **1–2 Hz** (not per-frame). Node C calls `pipeline.refine()` periodically.

## Modules

| Module | Purpose |
|---|---|
| `config.py` | All env-var tunables |
| `feature_extractor.py` | ORB/SIFT keypoint extraction |
| `matcher.py` | BF matching + Lowe's ratio test |
| `geometric_verifier.py` | RANSAC homography + essential matrix fallback |
| `temporal_filter.py` | Multi-frame consistency (3/5 agreement) |
| `tile_manager.py` | Load pre-computed tile features (LRU cached) |
| `geo_converter.py` | Pixel ↔ geographic coordinate transforms |
| `pose_estimator.py` | PnP 6-DoF recovery (Phase 2) |
| `camera_calibration.py` | Intrinsic calibration loader |
| `pipeline.py` | Rate-limited orchestrator |

## Setup

```bash
# 1. Pre-compute tile features (offline, before flight)
python scripts/precompute_tile_features.py \
    --ortho /path/to/satellite.tif \
    --metadata /data/satellite_db/metadata.json \
    --output-dir /data/tile_features/

# 2. Set env vars (or add to vps/.env)
export GEO_TILE_FEATURE_DB=/data/tile_features/
export GEO_RUN_INTERVAL=0.5

# 3. Run tests
pytest tests/ -v
```

## Env Vars

| Variable | Default | Purpose |
|---|---|---|
| `GEO_DETECTOR` | `ORB` | Feature detector type |
| `GEO_MAX_KEYPOINTS` | `2000` | Max keypoints per image |
| `GEO_RATIO_THRESH` | `0.75` | Lowe's ratio threshold |
| `GEO_TOP_K` | `10` | FAISS candidates to try |
| `GEO_REPROJ_THRESH` | `5.0` | RANSAC reprojection error (px) |
| `GEO_MIN_INLIERS` | `20` | Min inliers to accept match |
| `GEO_RUN_INTERVAL` | `0.5` | Seconds between runs |
| `GEO_TEMPORAL_WINDOW` | `5` | Temporal filter window size |
| `GEO_TEMPORAL_MIN_AGREE` | `3` | Min consistent fixes needed |
| `GEO_MAX_JUMP_M` | `30.0` | Max accepted position jump (m) |
| `GEO_TILE_FEATURE_DB` | `/data/tile_features/` | Pre-computed features path |
| `GEO_TILE_CACHE` | `100` | LRU cache size |
