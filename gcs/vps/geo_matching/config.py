"""
Configuration for geo_matching module.

All tunables loaded from environment variables with sensible defaults.
Mirrors the pattern used by other VPS nodes (node_b, node_c, node_d).
"""

import json
import os

import numpy as np


class GeoMatchConfig:
    """All geo_matching configuration in one place."""

    __slots__ = (
        "detector_type",
        "max_keypoints",
        "ratio_threshold",
        "reproj_threshold",
        "min_inliers",
        "tile_feature_db_path",
        "tile_cache_size",
        "camera_matrix",
        "dist_coeffs",
        "run_interval_s",
        "temporal_window",
        "temporal_min_agreement",
        "max_jump_m",
        "top_k",
    )

    def __init__(self) -> None:
        # --- Feature extraction ---
        self.detector_type: str = os.getenv("GEO_DETECTOR", "ORB")
        self.max_keypoints: int = int(os.getenv("GEO_MAX_KEYPOINTS", "2000"))

        # --- Matching ---
        self.ratio_threshold: float = float(os.getenv("GEO_RATIO_THRESH", "0.75"))
        self.top_k: int = int(os.getenv("GEO_TOP_K", "10"))

        # --- Geometric verification ---
        self.reproj_threshold: float = float(os.getenv("GEO_REPROJ_THRESH", "5.0"))
        self.min_inliers: int = int(os.getenv("GEO_MIN_INLIERS", "20"))

        # --- Tile database ---
        self.tile_feature_db_path: str = os.getenv(
            "GEO_TILE_FEATURE_DB", "/data/tile_features/"
        )
        self.tile_cache_size: int = int(os.getenv("GEO_TILE_CACHE", "100"))

        # --- Camera intrinsics ---
        cam_json = os.getenv("GEO_CAMERA_MATRIX", "")
        if cam_json:
            self.camera_matrix = np.array(json.loads(cam_json), dtype=np.float64)
        else:
            fx = float(os.getenv("FOCAL_LENGTH_PX", "800"))
            cx, cy = 320.0, 240.0
            self.camera_matrix = np.array(
                [[fx, 0, cx], [0, fx, cy], [0, 0, 1]], dtype=np.float64
            )

        dist_json = os.getenv("GEO_DIST_COEFFS", "")
        if dist_json:
            self.dist_coeffs = np.array(json.loads(dist_json), dtype=np.float64)
        else:
            self.dist_coeffs = np.zeros(5, dtype=np.float64)

        # --- Rate limiting ---
        self.run_interval_s: float = float(os.getenv("GEO_RUN_INTERVAL", "0.5"))

        # --- Temporal filter ---
        self.temporal_window: int = int(os.getenv("GEO_TEMPORAL_WINDOW", "5"))
        self.temporal_min_agreement: int = int(
            os.getenv("GEO_TEMPORAL_MIN_AGREE", "3")
        )
        self.max_jump_m: float = float(os.getenv("GEO_MAX_JUMP_M", "30.0"))
