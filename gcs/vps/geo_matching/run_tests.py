#!/usr/bin/env python3
"""
Standalone test runner for geo_matching — no pytest needed.
Run: python3 run_tests.py
"""

import sys
import os
import traceback

# Add vps/ dir (parent of geo_matching/) so `from geo_matching.X` works
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

passed = 0
failed = 0
errors = []


def test(name, func):
    global passed, failed
    try:
        func()
        passed += 1
        print(f"  ✓ {name}")
    except Exception as e:
        failed += 1
        errors.append((name, e))
        print(f"  ✗ {name}: {e}")


# ── Import tests ─────────────────────────────────────────────────────────────
print("\n=== Import Tests ===")

def test_import_config():
    from geo_matching.config import GeoMatchConfig
    cfg = GeoMatchConfig()
    assert cfg.detector_type == "ORB"
    assert cfg.max_keypoints == 2000
    assert cfg.run_interval_s == 0.5

def test_import_all():
    from geo_matching import GeoMatchConfig, GeoMatchingPipeline
    assert GeoMatchConfig is not None
    assert GeoMatchingPipeline is not None

test("import config", test_import_config)
test("import all", test_import_all)


# ── Feature Extractor ────────────────────────────────────────────────────────
print("\n=== Feature Extractor ===")
import cv2
import numpy as np

def test_orb_extract():
    from geo_matching.feature_extractor import FeatureExtractor
    ext = FeatureExtractor("ORB", 2000)
    # Create textured image
    rng = np.random.RandomState(42)
    img = np.zeros((480, 640), dtype=np.uint8)
    for _ in range(200):
        x, y = rng.randint(0, 600), rng.randint(0, 440)
        w, h = rng.randint(5, 40), rng.randint(5, 40)
        cv2.rectangle(img, (x, y), (x+w, y+h), int(rng.randint(50, 255)), -1)
    kp, desc = ext.extract(img)
    assert len(kp) > 50, f"Expected >50 keypoints, got {len(kp)}"
    assert desc is not None
    assert desc.shape[1] == 32

def test_orb_norm_type():
    from geo_matching.feature_extractor import FeatureExtractor
    assert FeatureExtractor("ORB").norm_type == cv2.NORM_HAMMING

def test_empty_image():
    from geo_matching.feature_extractor import FeatureExtractor
    ext = FeatureExtractor("ORB", 100)
    kp, desc = ext.extract(np.zeros((10, 10), dtype=np.uint8))
    assert isinstance(kp, list)

def test_none_image():
    from geo_matching.feature_extractor import FeatureExtractor
    ext = FeatureExtractor("ORB", 100)
    kp, desc = ext.extract(None)
    assert kp == []
    assert desc is None

test("ORB extraction on textured image", test_orb_extract)
test("ORB norm type", test_orb_norm_type)
test("empty image", test_empty_image)
test("None image", test_none_image)


# ── Matcher ───────────────────────────────────────────────────────────────────
print("\n=== Matcher ===")

def test_match_shifted():
    from geo_matching.feature_extractor import FeatureExtractor
    from geo_matching.matcher import KeypointMatcher
    rng = np.random.RandomState(42)
    img = np.zeros((480, 640), dtype=np.uint8)
    for _ in range(200):
        x, y = rng.randint(0, 600), rng.randint(0, 440)
        w, h = rng.randint(5, 40), rng.randint(5, 40)
        cv2.rectangle(img, (x, y), (x+w, y+h), int(rng.randint(50, 255)), -1)
    M = np.float32([[1, 0, 20], [0, 1, 15]])
    img2 = cv2.warpAffine(img, M, (640, 480))

    ext = FeatureExtractor("ORB", 2000)
    matcher = KeypointMatcher(cv2.NORM_HAMMING, 0.75)
    kp1, d1 = ext.extract(img)
    kp2, d2 = ext.extract(img2)
    matches = matcher.match(d1, d2)
    assert len(matches) > 10, f"Expected >10 matches, got {len(matches)}"

def test_match_none():
    from geo_matching.matcher import KeypointMatcher
    m = KeypointMatcher(cv2.NORM_HAMMING, 0.75)
    assert m.match(None, None) == []

test("match shifted images", test_match_shifted)
test("match None descriptors", test_match_none)


# ── Geometric Verifier ────────────────────────────────────────────────────────
print("\n=== Geometric Verifier ===")

def test_verify_shifted():
    from geo_matching.feature_extractor import FeatureExtractor
    from geo_matching.matcher import KeypointMatcher
    from geo_matching.geometric_verifier import GeometricVerifier
    rng = np.random.RandomState(42)
    img = np.zeros((480, 640), dtype=np.uint8)
    for _ in range(200):
        x, y = rng.randint(0, 600), rng.randint(0, 440)
        w, h = rng.randint(5, 40), rng.randint(5, 40)
        cv2.rectangle(img, (x, y), (x+w, y+h), int(rng.randint(50, 255)), -1)
    for _ in range(50):
        x1, y1 = rng.randint(0, 640), rng.randint(0, 480)
        x2, y2 = rng.randint(0, 640), rng.randint(0, 480)
        cv2.line(img, (x1, y1), (x2, y2), int(rng.randint(100, 255)), 2)
    M = np.float32([[1, 0, 20], [0, 1, 15]])
    img2 = cv2.warpAffine(img, M, (640, 480))

    ext = FeatureExtractor("ORB", 2000)
    matcher = KeypointMatcher(cv2.NORM_HAMMING, 0.75)
    verifier = GeometricVerifier(reproj_threshold=5.0, min_inliers=10)

    kp1, d1 = ext.extract(img)
    kp2, d2 = ext.extract(img2)
    matches = matcher.match(d1, d2)
    result = verifier.verify(kp1, kp2, matches)
    assert result.success, f"RANSAC should verify shifted images (got {result.inlier_count} inliers)"
    assert result.method == "homography"
    assert result.inlier_count >= 10

def test_verify_empty():
    from geo_matching.geometric_verifier import GeometricVerifier
    v = GeometricVerifier(min_inliers=20)
    r = v.verify([], [], [])
    assert not r.success

test("RANSAC verify shifted images", test_verify_shifted)
test("reject empty matches", test_verify_empty)


# ── Temporal Filter ───────────────────────────────────────────────────────────
print("\n=== Temporal Filter ===")

def test_temporal_consistent():
    from geo_matching.temporal_filter import TemporalFilter
    tf = TemporalFilter(window_size=5, max_jump_m=30.0, min_agreement=3)
    r1 = tf.update(19.0760, 72.8777, 0.8)
    r2 = tf.update(19.0761, 72.8778, 0.8)
    r3 = tf.update(19.0760, 72.8777, 0.8)
    assert r1 is None, "Not enough data yet"
    assert r2 is None, "Not enough data yet"
    assert r3 is not None, "3 consistent fixes should be accepted"
    assert abs(r3.lat - 19.076) < 0.001

def test_temporal_teleport():
    from geo_matching.temporal_filter import TemporalFilter
    tf = TemporalFilter(window_size=5, max_jump_m=30.0, min_agreement=3)
    tf.update(19.0760, 72.8777, 0.8)
    tf.update(19.0761, 72.8778, 0.8)
    accepted = tf.update(19.0760, 72.8777, 0.8)
    assert accepted is not None
    r = tf.update(19.0960, 72.8977, 0.8)
    assert r is None, "Teleportation should be rejected"

def test_temporal_reset():
    from geo_matching.temporal_filter import TemporalFilter
    tf = TemporalFilter(window_size=3, min_agreement=2)
    tf.update(10.0, 20.0, 0.9)
    tf.update(10.0, 20.0, 0.9)
    tf.reset()
    r = tf.update(50.0, 60.0, 0.9)
    assert r is None

test("consistent fixes accepted", test_temporal_consistent)
test("teleportation rejected", test_temporal_teleport)
test("reset clears history", test_temporal_reset)


# ── Geo Converter ─────────────────────────────────────────────────────────────
print("\n=== Geo Converter ===")

def test_pixel_center():
    from geo_matching.geo_converter import pixel_to_geo
    lat, lon = pixel_to_geo(128, 128, 19.076, 72.877, 256, 0.597)
    assert abs(lat - 19.076) < 1e-6, f"Center pixel lat wrong: {lat}"
    assert abs(lon - 72.877) < 1e-6, f"Center pixel lon wrong: {lon}"

def test_pixel_offset():
    from geo_matching.geo_converter import pixel_to_geo
    lat, lon = pixel_to_geo(256, 128, 19.076, 72.877, 256, 0.597)
    assert lon > 72.877, "128px east should increase lon"

def test_geo_to_ned():
    from geo_matching.geo_converter import geo_to_ned
    dn, de = geo_to_ned(19.077, 72.878, 19.076, 72.877)
    assert dn > 0 and de > 0
    assert 100 < dn < 120, f"Expected ~111m, got {dn}"

def test_haversine():
    from geo_matching.geo_converter import haversine_m
    d = haversine_m(19.076, 72.877, 19.077, 72.878)
    assert 100 < d < 200, f"Expected ~150m, got {d}"

test("pixel center → tile center", test_pixel_center)
test("pixel east offset → lon increase", test_pixel_offset)
test("geo to NED conversion", test_geo_to_ned)
test("haversine distance", test_haversine)


# ── Pose Estimator ────────────────────────────────────────────────────────────
print("\n=== Pose Estimator ===")

def test_pnp_few_points():
    from geo_matching.pose_estimator import PoseEstimator
    K = np.array([[800, 0, 320], [0, 800, 240], [0, 0, 1]], dtype=np.float64)
    pe = PoseEstimator(K)
    r = pe.estimate(np.zeros((2, 2)), np.zeros((2, 3)))
    assert not r.success

def test_pnp_synthetic():
    from geo_matching.pose_estimator import PoseEstimator
    K = np.array([[800, 0, 320], [0, 800, 240], [0, 0, 1]], dtype=np.float64)
    pe = PoseEstimator(K)
    pts_3d = np.array([
        [0, 0, 0], [10, 0, 0], [10, 10, 0], [0, 10, 0],
        [5, 5, 0], [3, 7, 0],
    ], dtype=np.float64)
    rvec = np.array([0.0, 0.0, 0.0])
    tvec = np.array([0.0, 0.0, 50.0])
    pts_2d, _ = cv2.projectPoints(pts_3d, rvec, tvec, K, np.zeros(5))
    pts_2d = pts_2d.reshape(-1, 2)
    r = pe.estimate(pts_2d, pts_3d)
    assert r.success, "PnP should succeed with valid synthetic data"
    assert r.z < -40, f"Camera should be ~50m above ground, got z={r.z}"

test("PnP too few points", test_pnp_few_points)
test("PnP synthetic pose", test_pnp_synthetic)


# ── Tile Manager ──────────────────────────────────────────────────────────────
print("\n=== Tile Manager ===")
import tempfile
import json

def test_tile_load():
    from geo_matching.tile_manager import TileManager
    with tempfile.TemporaryDirectory() as tmp:
        meta = [{"idx": 0, "lat": 19.076, "lon": 72.877,
                 "zoom": 18, "tile_size_px": 256, "resolution_m_per_px": 0.597}]
        with open(os.path.join(tmp, "metadata.json"), "w") as f:
            json.dump(meta, f)
        kp = np.array([[10, 20, 5.0, 45.0], [30, 40, 5.0, 90.0]], dtype=np.float32)
        desc = np.random.randint(0, 255, (2, 32), dtype=np.uint8)
        np.savez_compressed(os.path.join(tmp, "tile_0000_desc.npz"),
                            keypoints=kp, descriptors=desc)
        mgr = TileManager(tmp)
        tile = mgr.get_tile(0)
        assert tile is not None
        assert len(tile.keypoints) == 2
        assert tile.descriptors.shape == (2, 32)
        assert abs(tile.lat - 19.076) < 1e-6

def test_tile_invalid():
    from geo_matching.tile_manager import TileManager
    with tempfile.TemporaryDirectory() as tmp:
        with open(os.path.join(tmp, "metadata.json"), "w") as f:
            json.dump([], f)
        mgr = TileManager(tmp)
        assert mgr.get_tile(999) is None

test("load tile with features", test_tile_load)
test("invalid tile index", test_tile_invalid)


# ── Camera Calibration ────────────────────────────────────────────────────────
print("\n=== Camera Calibration ===")

def test_calib_default():
    from geo_matching.camera_calibration import CameraCalibration
    K = np.array([[800, 0, 320], [0, 800, 240], [0, 0, 1]], dtype=np.float64)
    calib = CameraCalibration(K, np.zeros(5))
    assert not calib.is_calibrated
    img = np.random.randint(0, 255, (480, 640, 3), dtype=np.uint8)
    out = calib.undistort(img)
    assert out.shape == img.shape  # no-op since dist_coeffs are zero

test("default calibration (no undistort)", test_calib_default)


# ── Pipeline ──────────────────────────────────────────────────────────────────
print("\n=== Pipeline ===")

def test_pipeline_init():
    from geo_matching.config import GeoMatchConfig
    from geo_matching.pipeline import GeoMatchingPipeline
    os.environ["GEO_TILE_FEATURE_DB"] = "/tmp/nonexistent"
    cfg = GeoMatchConfig()
    pipeline = GeoMatchingPipeline(cfg)
    assert pipeline is not None
    assert pipeline.should_run()

def test_pipeline_no_tiles():
    from geo_matching.config import GeoMatchConfig
    from geo_matching.pipeline import GeoMatchingPipeline
    os.environ["GEO_TILE_FEATURE_DB"] = "/tmp/nonexistent"
    cfg = GeoMatchConfig()
    pipeline = GeoMatchingPipeline(cfg)
    img = np.random.randint(0, 255, (480, 640, 3), dtype=np.uint8)
    result = pipeline.refine(img, [0, 1, 2])
    assert result is None  # no tile features loaded

def test_pipeline_none_image():
    from geo_matching.config import GeoMatchConfig
    from geo_matching.pipeline import GeoMatchingPipeline
    os.environ["GEO_TILE_FEATURE_DB"] = "/tmp/nonexistent"
    cfg = GeoMatchConfig()
    pipeline = GeoMatchingPipeline(cfg)
    result = pipeline.refine(None, [0])
    assert result is None

test("pipeline init", test_pipeline_init)
test("pipeline no tiles returns None", test_pipeline_no_tiles)
test("pipeline None image returns None", test_pipeline_none_image)


# ── Summary ───────────────────────────────────────────────────────────────────
print(f"\n{'='*50}")
print(f"RESULTS: {passed} passed, {failed} failed")
if errors:
    print("\nFailed tests:")
    for name, err in errors:
        print(f"  ✗ {name}")
        traceback.print_exception(type(err), err, err.__traceback__)
print(f"{'='*50}")
sys.exit(0 if failed == 0 else 1)
