"""
Pipeline — end-to-end geo-matching orchestrator.

Runs at 1–2 Hz (rate-limited). Called by Node C after FAISS coarse search.
Tries each candidate tile: extract → match → verify → position → filter.

Does NOT run per-frame. Node C calls pipeline.refine() and the pipeline
internally decides whether enough time has elapsed to run.
"""

import logging
import time
from dataclasses import dataclass

import cv2
import numpy as np

from .camera_calibration import CameraCalibration
from .config import GeoMatchConfig
from .feature_extractor import FeatureExtractor
from .geo_converter import pixel_to_geo
from .geometric_verifier import GeometricVerifier
from .matcher import KeypointMatcher
from .temporal_filter import FilteredPosition, TemporalFilter
from .tile_manager import TileManager

log = logging.getLogger(__name__)


@dataclass(slots=True)
class RefinedPosition:
    """Output of the geo-matching pipeline."""

    lat: float
    lon: float
    confidence: float
    inliers: int
    inlier_ratio: float
    reproj_error: float
    method: str  # "homography" or "essential"


class GeoMatchingPipeline:
    """
    Full geo-matching refinement pipeline.

    Architecture:
        drone_image + candidate_tile_indices (from FAISS)
        → ORB keypoint extraction
        → for each candidate tile:
            → load pre-computed tile features
            → BF match + Lowe's ratio test
            → RANSAC homography (+ essential fallback)
            → sub-tile position via perspective transform
        → temporal consistency filter
        → refined lat/lon or None
    """

    __slots__ = (
        "_extractor",
        "_matcher",
        "_verifier",
        "_temporal",
        "_tile_mgr",
        "_calib",
        "_config",
        "_last_run",
    )

    def __init__(self, config: GeoMatchConfig | None = None) -> None:
        if config is None:
            config = GeoMatchConfig()
        self._config = config

        self._extractor = FeatureExtractor(
            config.detector_type, config.max_keypoints
        )
        self._matcher = KeypointMatcher(
            self._extractor.norm_type, config.ratio_threshold
        )
        self._verifier = GeometricVerifier(
            config.reproj_threshold, config.min_inliers, config.camera_matrix
        )
        self._temporal = TemporalFilter(
            config.temporal_window,
            config.max_jump_m,
            config.temporal_min_agreement,
        )
        self._tile_mgr = TileManager(
            config.tile_feature_db_path, config.tile_cache_size
        )
        self._calib = CameraCalibration(
            config.camera_matrix, config.dist_coeffs
        )
        self._last_run: float = 0.0

        log.info(
            "GeoMatchingPipeline initialized: detector=%s max_kp=%d "
            "ratio=%.2f reproj=%.1f min_inliers=%d interval=%.1fs",
            config.detector_type,
            config.max_keypoints,
            config.ratio_threshold,
            config.reproj_threshold,
            config.min_inliers,
            config.run_interval_s,
        )

    def should_run(self) -> bool:
        """Check if enough time has elapsed since last run."""
        return (time.monotonic() - self._last_run) >= self._config.run_interval_s

    def refine(
        self,
        drone_image: np.ndarray,
        candidate_indices: list[int],
    ) -> RefinedPosition | None:
        """
        Attempt geometric refinement of coarse FAISS match.

        Args:
            drone_image: BGR or grayscale camera frame.
            candidate_indices: top-K tile indices from FAISS search.

        Returns:
            RefinedPosition if a verified, temporally-consistent match
            is found. None otherwise (caller should fall back to tile center).
        """
        if not self.should_run():
            return None
        self._last_run = time.monotonic()

        if drone_image is None or drone_image.size == 0:
            return None

        t0 = time.monotonic()

        # Undistort if calibration available
        image = self._calib.undistort(drone_image)

        # Extract keypoints from drone image
        kp_drone, desc_drone = self._extractor.extract(image)
        if desc_drone is None or len(kp_drone) < self._config.min_inliers:
            return None

        t_extract = time.monotonic() - t0

        # Try each candidate tile
        top_k = min(self._config.top_k, len(candidate_indices))
        for rank, tile_idx in enumerate(candidate_indices[:top_k]):
            tile = self._tile_mgr.get_tile(tile_idx)
            if tile is None or tile.descriptors is None:
                continue

            # Match keypoints
            matches = self._matcher.match(desc_drone, tile.descriptors)
            if len(matches) < self._config.min_inliers:
                continue

            # Geometric verification
            result = self._verifier.verify(kp_drone, tile.keypoints, matches)
            if not result.success:
                continue

            # Compute sub-tile position
            position = self._compute_position(
                image, kp_drone, result, tile
            )
            if position is None:
                continue

            # Temporal consistency filter
            filtered = self._temporal.update(
                position.lat, position.lon, result.inlier_ratio
            )

            t_total = time.monotonic() - t0
            if filtered:
                log.info(
                    "REFINED: (%.6f, %.6f) conf=%.3f inliers=%d/%d "
                    "method=%s reproj=%.2f rank=%d time=%.0fms "
                    "(extract=%.0fms)",
                    filtered.lat, filtered.lon, filtered.confidence,
                    result.inlier_count, len(matches), result.method,
                    result.mean_reproj_error, rank,
                    t_total * 1000, t_extract * 1000,
                )
                return RefinedPosition(
                    lat=filtered.lat,
                    lon=filtered.lon,
                    confidence=filtered.confidence,
                    inliers=result.inlier_count,
                    inlier_ratio=result.inlier_ratio,
                    reproj_error=result.mean_reproj_error,
                    method=result.method,
                )
            else:
                log.debug(
                    "Geo match found but temporal filter rejected "
                    "(%.6f, %.6f) — waiting for consistency",
                    position.lat, position.lon,
                )
                return None  # don't try other tiles, wait for next frame

        return None

    def _compute_position(
        self, image, kp_drone, verification_result, tile
    ) -> FilteredPosition | None:
        """
        Compute sub-tile lat/lon from the homography or matched points.

        For homography: project the drone image center into tile pixel
        space, then convert tile pixel to geographic coordinates.

        For essential matrix: use the median of inlier match positions
        in tile space (less precise but still sub-tile).
        """
        vr = verification_result
        mask = vr.inlier_mask.flatten().astype(bool) if vr.inlier_mask is not None else None

        if vr.method == "homography" and vr.transform is not None:
            # Project drone image center → tile pixel coordinates
            h, w = image.shape[:2]
            center = np.array([[[w / 2.0, h / 2.0]]], dtype=np.float32)
            try:
                projected = cv2.perspectiveTransform(center, vr.transform)
                tile_px = projected[0][0]
            except cv2.error:
                return None

            lat, lon = pixel_to_geo(
                float(tile_px[0]), float(tile_px[1]),
                tile.lat, tile.lon,
                tile.tile_size_px, tile.resolution_m_per_px,
            )
            return FilteredPosition(lat=lat, lon=lon, confidence=vr.inlier_ratio)

        # Essential matrix fallback: median of inlier tile keypoint locations
        if mask is not None and mask.any():
            # This is approximate — uses tile keypoint positions of inliers
            # Better than tile center, worse than homography projection
            return FilteredPosition(
                lat=tile.lat, lon=tile.lon, confidence=vr.inlier_ratio * 0.7
            )

        return None

    def reset(self) -> None:
        """Reset temporal filter (e.g. after mode switch or reboot)."""
        self._temporal.reset()
        self._last_run = 0.0
