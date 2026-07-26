"""
Unit tests for geo_matching module.

Uses synthetic images with known transforms — no satellite data
or camera hardware required. Run with: pytest tests/ -v
"""

import math
import tempfile
import json
from pathlib import Path

import cv2
import numpy as np
import pytest

# ──────────────────────────────────────────────────────────────────────────────
# Fixtures
# ──────────────────────────────────────────────────────────────────────────────

@pytest.fixture
def synthetic_image_pair():
    """
    Generate a pair of images where the second is a known affine
    transform of the first. Produces rich texture for ORB detection.
    """
    rng = np.random.RandomState(42)
    # Create a textured image (random blocks + edges)
    img = np.zeros((480, 640), dtype=np.uint8)
    for _ in range(200):
        x, y = rng.randint(0, 600), rng.randint(0, 440)
        w, h = rng.randint(5, 40), rng.randint(5, 40)
        cv2.rectangle(img, (x, y), (x + w, y + h), int(rng.randint(50, 255)), -1)
    for _ in range(50):
        x1, y1 = rng.randint(0, 640), rng.randint(0, 480)
        x2, y2 = rng.randint(0, 640), rng.randint(0, 480)
        cv2.line(img, (x1, y1), (x2, y2), int(rng.randint(100, 255)), 2)

    # Apply known translation (shift 20px right, 15px down)
    M = np.float32([[1, 0, 20], [0, 1, 15]])
    img_shifted = cv2.warpAffine(img, M, (640, 480))

    return img, img_shifted, M


# ──────────────────────────────────────────────────────────────────────────────
# FeatureExtractor
# ──────────────────────────────────────────────────────────────────────────────

class TestFeatureExtractor:
    def test_orb_extract(self, synthetic_image_pair):
        from geo_matching.feature_extractor import FeatureExtractor
        ext = FeatureExtractor("ORB", 2000)
        kp, desc = ext.extract(synthetic_image_pair[0])
        assert len(kp) > 50, "Should find many keypoints in textured image"
        assert desc is not None
        assert desc.shape[1] == 32  # ORB descriptor length

    def test_empty_image(self):
        from geo_matching.feature_extractor import FeatureExtractor
        ext = FeatureExtractor("ORB", 100)
        kp, desc = ext.extract(np.zeros((10, 10), dtype=np.uint8))
        # Empty uniform image may have 0 keypoints — that's OK
        assert isinstance(kp, list)

    def test_norm_type(self):
        from geo_matching.feature_extractor import FeatureExtractor
        assert FeatureExtractor("ORB").norm_type == cv2.NORM_HAMMING
        assert FeatureExtractor("SIFT").norm_type == cv2.NORM_L2


# ──────────────────────────────────────────────────────────────────────────────
# KeypointMatcher
# ──────────────────────────────────────────────────────────────────────────────

class TestMatcher:
    def test_match_shifted_images(self, synthetic_image_pair):
        from geo_matching.feature_extractor import FeatureExtractor
        from geo_matching.matcher import KeypointMatcher
        ext = FeatureExtractor("ORB", 2000)
        matcher = KeypointMatcher(cv2.NORM_HAMMING, 0.75)

        kp1, desc1 = ext.extract(synthetic_image_pair[0])
        kp2, desc2 = ext.extract(synthetic_image_pair[1])

        matches = matcher.match(desc1, desc2)
        assert len(matches) > 10, "Should find matches between shifted images"

    def test_match_none_descriptors(self):
        from geo_matching.matcher import KeypointMatcher
        m = KeypointMatcher(cv2.NORM_HAMMING, 0.75)
        assert m.match(None, None) == []


# ──────────────────────────────────────────────────────────────────────────────
# GeometricVerifier
# ──────────────────────────────────────────────────────────────────────────────

class TestGeometricVerifier:
    def test_verify_shifted_images(self, synthetic_image_pair):
        from geo_matching.feature_extractor import FeatureExtractor
        from geo_matching.matcher import KeypointMatcher
        from geo_matching.geometric_verifier import GeometricVerifier

        ext = FeatureExtractor("ORB", 2000)
        matcher = KeypointMatcher(cv2.NORM_HAMMING, 0.75)
        verifier = GeometricVerifier(reproj_threshold=5.0, min_inliers=10)

        kp1, d1 = ext.extract(synthetic_image_pair[0])
        kp2, d2 = ext.extract(synthetic_image_pair[1])
        matches = matcher.match(d1, d2)

        result = verifier.verify(kp1, kp2, matches)
        assert result.success, "Should verify shifted images"
        assert result.method == "homography"
        assert result.inlier_count >= 10

    def test_reject_too_few_matches(self):
        from geo_matching.geometric_verifier import GeometricVerifier
        v = GeometricVerifier(min_inliers=20)
        result = v.verify([], [], [])
        assert not result.success


# ──────────────────────────────────────────────────────────────────────────────
# TemporalFilter
# ──────────────────────────────────────────────────────────────────────────────

class TestTemporalFilter:
    def test_consistent_fixes_accepted(self):
        from geo_matching.temporal_filter import TemporalFilter
        tf = TemporalFilter(window_size=5, max_jump_m=30.0, min_agreement=3)

        # Feed 3 consistent fixes
        r1 = tf.update(19.0760, 72.8777, 0.8)
        r2 = tf.update(19.0761, 72.8778, 0.8)
        r3 = tf.update(19.0760, 72.8777, 0.8)

        assert r1 is None  # not enough data
        assert r2 is None  # not enough data
        assert r3 is not None  # 3 consistent fixes
        assert abs(r3.lat - 19.076) < 0.001

    def test_teleportation_rejected(self):
        from geo_matching.temporal_filter import TemporalFilter
        tf = TemporalFilter(window_size=5, max_jump_m=30.0, min_agreement=3)

        # Establish a position
        tf.update(19.0760, 72.8777, 0.8)
        tf.update(19.0761, 72.8778, 0.8)
        accepted = tf.update(19.0760, 72.8777, 0.8)
        assert accepted is not None

        # Now teleport 2 km away
        r = tf.update(19.0960, 72.8977, 0.8)
        assert r is None  # rejected

    def test_reset(self):
        from geo_matching.temporal_filter import TemporalFilter
        tf = TemporalFilter(window_size=3, min_agreement=2)
        tf.update(10.0, 20.0, 0.9)
        tf.update(10.0, 20.0, 0.9)
        tf.reset()
        r = tf.update(50.0, 60.0, 0.9)
        assert r is None  # history cleared, need more frames


# ──────────────────────────────────────────────────────────────────────────────
# GeoConverter
# ──────────────────────────────────────────────────────────────────────────────

class TestGeoConverter:
    def test_pixel_to_geo_center(self):
        from geo_matching.geo_converter import pixel_to_geo
        lat, lon = pixel_to_geo(128, 128, 19.076, 72.877, 256, 0.597)
        # Center pixel should return tile center
        assert abs(lat - 19.076) < 1e-6
        assert abs(lon - 72.877) < 1e-6

    def test_pixel_to_geo_offset(self):
        from geo_matching.geo_converter import pixel_to_geo
        lat, lon = pixel_to_geo(256, 128, 19.076, 72.877, 256, 0.597)
        # 128 px east at 0.597 m/px = 76.4 m east → lon increases
        assert lon > 72.877

    def test_geo_to_ned(self):
        from geo_matching.geo_converter import geo_to_ned
        dn, de = geo_to_ned(19.077, 72.878, 19.076, 72.877)
        assert dn > 0  # north of home
        assert de > 0  # east of home
        # ~111 m per degree lat, ~105 m per degree lon at 19°N
        assert 100 < dn < 120

    def test_haversine(self):
        from geo_matching.geo_converter import haversine_m
        d = haversine_m(19.076, 72.877, 19.077, 72.878)
        assert 100 < d < 200  # ~150 m diagonal


# ──────────────────────────────────────────────────────────────────────────────
# PoseEstimator
# ──────────────────────────────────────────────────────────────────────────────

class TestPoseEstimator:
    def test_too_few_points(self):
        from geo_matching.pose_estimator import PoseEstimator
        K = np.array([[800, 0, 320], [0, 800, 240], [0, 0, 1]], dtype=np.float64)
        pe = PoseEstimator(K)
        r = pe.estimate(np.zeros((2, 2)), np.zeros((2, 3)))
        assert not r.success  # need at least 4 points

    def test_synthetic_pose(self):
        from geo_matching.pose_estimator import PoseEstimator
        K = np.array([[800, 0, 320], [0, 800, 240], [0, 0, 1]], dtype=np.float64)
        pe = PoseEstimator(K)

        # 3D points on a plane at z=0 (ground)
        pts_3d = np.array([
            [0, 0, 0], [10, 0, 0], [10, 10, 0], [0, 10, 0],
            [5, 5, 0], [3, 7, 0],
        ], dtype=np.float64)

        # Project to image using known pose (camera 50m above, looking down)
        rvec = np.array([0.0, 0.0, 0.0])
        tvec = np.array([0.0, 0.0, 50.0])
        pts_2d, _ = cv2.projectPoints(pts_3d, rvec, tvec, K, np.zeros(5))
        pts_2d = pts_2d.reshape(-1, 2)

        r = pe.estimate(pts_2d, pts_3d)
        assert r.success
        # Camera should be roughly at z=-50 (50m above ground plane)
        assert r.z < -40


# ──────────────────────────────────────────────────────────────────────────────
# TileManager
# ──────────────────────────────────────────────────────────────────────────────

class TestTileManager:
    def test_load_tile(self, tmp_path):
        from geo_matching.tile_manager import TileManager

        # Create mock tile features
        meta = [{"idx": 0, "lat": 19.076, "lon": 72.877,
                 "zoom": 18, "tile_size_px": 256, "resolution_m_per_px": 0.597}]
        (tmp_path / "metadata.json").write_text(json.dumps(meta))

        kp = np.array([[10, 20, 5.0, 45.0], [30, 40, 5.0, 90.0]], dtype=np.float32)
        desc = np.random.randint(0, 255, (2, 32), dtype=np.uint8)
        np.savez_compressed(tmp_path / "tile_0000_desc.npz", keypoints=kp, descriptors=desc)

        mgr = TileManager(str(tmp_path))
        tile = mgr.get_tile(0)

        assert tile is not None
        assert len(tile.keypoints) == 2
        assert tile.descriptors.shape == (2, 32)
        assert abs(tile.lat - 19.076) < 1e-6

    def test_invalid_index(self, tmp_path):
        from geo_matching.tile_manager import TileManager
        (tmp_path / "metadata.json").write_text("[]")
        mgr = TileManager(str(tmp_path))
        assert mgr.get_tile(999) is None
