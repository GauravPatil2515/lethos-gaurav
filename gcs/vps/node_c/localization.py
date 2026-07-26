#!/usr/bin/env python3
"""
Node C — Absolute Localization

Receives compressed frames from the camera broker (node_cam) over
ZMQ and matches visual features against a pre-built FAISS index
of satellite imagery embeddings using a MobileNetV2 Edge TPU model.

ZMQ SUB from tcp://node_cam:5561 (topic: b"loc")
  Frame format: [b"loc", timestamp_us_bytes (8), jpeg_bytes]

ZMQ PUB on tcp://*:5557  (topic: b"pos")
  Payload: msgpack {"lat": f64, "lon": f64, "confidence": f64, "ts": u64}

FAISS index type: IndexFlatL2 — scores are L2 distances (lower = better match).
MAX_L2_DIST env var controls the acceptance threshold.

Operational safety gates (all must pass before publish):
    - inliers >= MIN_INLIERS
    - inlier_ratio >= MIN_INLIER_RATIO
    - reprojection_error <= MAX_REPROJ_ERROR

If geometric refinement fails or any gate fails, no position is published.

Requires:
  - FAISS index + metadata in SATELLITE_DB_PATH
  - Edge TPU .tflite model (MobileNetV2 feature extractor)
  - At least one Google Coral USB Accelerator
"""

import json
import logging
import math
import os
import struct
import sys
import time
from pathlib import Path

import cv2
import msgpack
import numpy as np
import requests
import zmq

from geo_matching.pipeline import GeoMatchingPipeline

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [NodeC] %(levelname)s %(message)s",
)
log = logging.getLogger("node_c")

SATELLITE_DB_PATH   = os.getenv("SATELLITE_DB_PATH", "/data/satellite_db/")
# MAX_L2_DIST: FAISS IndexFlatL2 returns squared L2 distances.
# Lower value = better match. L2-normalised 1280-dim vectors have range [0, 2].
# 0.5 is a tight match; raise to 0.8 if false-negatives are common.
MAX_L2_DIST         = float(os.getenv("MAX_L2_DIST", "0.5"))
MATCH_THRESHOLD     = MAX_L2_DIST   # kept as alias for backward compat
TOP_K_CANDIDATES    = int(os.getenv("TOP_K_CANDIDATES", "5"))
MIN_INLIERS         = int(os.getenv("MIN_INLIERS", "100"))
MIN_INLIER_RATIO    = float(os.getenv("MIN_INLIER_RATIO", "0.2"))
MAX_REPROJ_ERROR    = float(os.getenv("MAX_REPROJ_ERROR", "6.0"))
DYNAMIC_TILE_ENABLE = os.getenv("DYNAMIC_TILE_ENABLE", "0") == "1"
DYNAMIC_TILE_URL    = os.getenv("DYNAMIC_TILE_URL", "https://tile.openstreetmap.org/{z}/{x}/{y}.png")
DYNAMIC_TILE_ZOOM   = int(os.getenv("DYNAMIC_TILE_ZOOM", "17"))
DYNAMIC_GRID_RADIUS = int(os.getenv("DYNAMIC_GRID_RADIUS", "1"))
DYNAMIC_TIMEOUT_S   = float(os.getenv("DYNAMIC_TIMEOUT_S", "1.5"))
ZMQ_PUB_PORT        = int(os.getenv("ZMQ_PUB_PORT", "5557"))
NODE_CAM_ADDR       = os.getenv("NODE_CAM_ADDR", "tcp://node_cam:5561")
FRAME_RECV_TIMEOUT  = int(os.getenv("FRAME_RECV_TIMEOUT_MS", "5000"))   # ms; 5s for 5 FPS
MODEL_PATH          = os.getenv("MODEL_PATH",     "/models/mobilenet_v2_feature_quant_edgetpu.tflite")
MODEL_PATH_CPU      = os.getenv("MODEL_PATH_CPU", "/models/mobilenet_v2_feature_quant.tflite")


def load_faiss_index(db_path: str):
    """Load FAISS index and tile metadata."""
    import faiss

    index_path = Path(db_path) / "index.faiss"
    meta_path = Path(db_path) / "metadata.json"

    if not index_path.exists():
        log.error("FAISS index not found: %s", index_path)
        sys.exit(1)
    if not meta_path.exists():
        log.error("Metadata not found: %s", meta_path)
        sys.exit(1)

    index = faiss.read_index(str(index_path))
    with open(meta_path) as f:
        metadata = json.load(f)

    log.info("Loaded FAISS index: %d vectors, dim=%d", index.ntotal, index.d)
    log.info("Loaded metadata: %d tiles", len(metadata))
    return index, metadata


def load_tpu_interpreters():
    """Load Edge TPU interpreter(s). Falls back to CPU if TPU unavailable."""
    interpreters = []
    try:
        from pycoral.utils.edgetpu import make_interpreter, list_edge_tpus  # pyright: ignore[reportMissingImports]

        tpus = list_edge_tpus()
        log.info("Detected %d Coral TPU(s)", len(tpus))

        if not os.path.exists(MODEL_PATH):
            log.error("Edge TPU model not found: %s", MODEL_PATH)
            log.error("Compile with: edgetpu_compiler mobilenet_v2_feature_quant.tflite")
            sys.exit(1)

        for i, tpu in enumerate(tpus):
            interp = make_interpreter(MODEL_PATH, device=tpu)
            interp.allocate_tensors()
            interpreters.append(interp)
            log.info("  TPU %d: %s — loaded", i, tpu)

        if interpreters:
            return interpreters, "tpu"

    except (ImportError, Exception) as e:
        log.warning("PyCoral not available or TPU init failed: %s", e)

    # Fallback to CPU TFLite
    log.warning("Falling back to CPU inference (slower)")
    try:
        import tflite_runtime.interpreter as tflite  # pyright: ignore[reportMissingImports]
        model = MODEL_PATH_CPU if os.path.exists(MODEL_PATH_CPU) else MODEL_PATH
        interp = tflite.Interpreter(model_path=model)
        interp.allocate_tensors()
        interpreters.append(interp)
        return interpreters, "cpu"
    except ImportError:
        log.error("Neither pycoral nor tflite_runtime found")
        sys.exit(1)


def extract_embedding(interpreter, frame_rgb: np.ndarray) -> np.ndarray:
    """Run inference and extract feature embedding."""
    from PIL import Image

    input_details = interpreter.get_input_details()
    output_details = interpreter.get_output_details()

    # Resize to model input size
    h, w = input_details[0]["shape"][1:3]
    img = Image.fromarray(frame_rgb).resize((w, h))
    arr = np.array(img)

    # Match expected dtype
    if input_details[0]["dtype"] == np.uint8:
        arr = arr.astype(np.uint8)
    else:
        arr = arr.astype(np.float32) / 127.5 - 1.0

    arr = np.expand_dims(arr, 0)
    interpreter.set_tensor(input_details[0]["index"], arr)
    interpreter.invoke()
    emb = interpreter.get_tensor(output_details[0]["index"])[0].astype(np.float32)

    # L2 normalize
    norm = np.linalg.norm(emb)
    if norm > 0:
        emb /= norm
    return emb


def decode_jpeg_bgr(jpeg_bytes: bytes) -> np.ndarray | None:
    """Decode JPEG bytes to a BGR numpy array. Returns None on failure."""
    arr = np.frombuffer(jpeg_bytes, np.uint8)
    return cv2.imdecode(arr, cv2.IMREAD_COLOR)


def latlon_to_tile(lat_deg: float, lon_deg: float, zoom: int) -> tuple[int, int]:
    lat_rad = math.radians(max(min(lat_deg, 85.05112878), -85.05112878))
    n = 1 << zoom
    xtile = int((lon_deg + 180.0) / 360.0 * n)
    ytile = int((1.0 - math.log(math.tan(lat_rad) + (1.0 / math.cos(lat_rad))) / math.pi) / 2.0 * n)
    return xtile, ytile


def tile_center_latlon(x: int, y: int, zoom: int) -> tuple[float, float]:
    n = 1 << zoom
    lon_deg = ((x + 0.5) / n) * 360.0 - 180.0
    lat_rad = math.atan(math.sinh(math.pi * (1.0 - 2.0 * ((y + 0.5) / n))))
    lat_deg = math.degrees(lat_rad)
    return lat_deg, lon_deg


def fetch_tile_bgr(x: int, y: int, zoom: int) -> np.ndarray | None:
    url = DYNAMIC_TILE_URL.format(z=zoom, x=x, y=y)
    try:
        resp = requests.get(url, timeout=DYNAMIC_TIMEOUT_S)
        if resp.status_code != 200:
            return None
        arr = np.frombuffer(resp.content, np.uint8)
        return cv2.imdecode(arr, cv2.IMREAD_COLOR)
    except requests.RequestException:
        return None


def geometric_gate(frame_bgr: np.ndarray, tile_bgr: np.ndarray) -> tuple[int, float, float]:
    orb = cv2.ORB_create(nfeatures=2000)  # pyright: ignore[reportAttributeAccessIssue]
    kp1, des1 = orb.detectAndCompute(frame_bgr, None)
    kp2, des2 = orb.detectAndCompute(tile_bgr, None)
    if des1 is None or des2 is None or len(kp1) < 8 or len(kp2) < 8:
        return 0, 0.0, float("inf")

    matcher = cv2.BFMatcher(cv2.NORM_HAMMING, crossCheck=False)
    knn = matcher.knnMatch(des1, des2, k=2)
    good: list[cv2.DMatch] = []
    for pair in knn:
        if len(pair) != 2:
            continue
        m, n = pair
        if m.distance < 0.75 * n.distance:
            good.append(m)

    if len(good) < 8:
        return len(good), 0.0, float("inf")

    src_pts = np.array([kp1[m.queryIdx].pt for m in good], dtype=np.float32).reshape(-1, 1, 2)
    dst_pts = np.array([kp2[m.trainIdx].pt for m in good], dtype=np.float32).reshape(-1, 1, 2)
    h_mat, mask = cv2.findHomography(src_pts, dst_pts, cv2.RANSAC, 5.0)
    if h_mat is None or mask is None:
        return len(good), 0.0, float("inf")

    inliers = int(mask.ravel().sum())
    inlier_ratio = inliers / max(1, len(good))

    proj = cv2.perspectiveTransform(src_pts, h_mat)
    residual = dst_pts - proj
    reproj_err = float(np.sqrt(np.mean(np.sum(residual * residual, axis=2))))
    return inliers, inlier_ratio, reproj_err


def open_camera(cam_index: int):  # kept for fallback testing — not used in production
    """Open camera directly (testing only — use node_cam broker in production)."""
    for attempt in range(10):
        cap = cv2.VideoCapture(cam_index)
        if cap.isOpened():
            cap.set(cv2.CAP_PROP_FRAME_WIDTH, 640)
            cap.set(cv2.CAP_PROP_FRAME_HEIGHT, 480)
            log.info("Camera %d opened (attempt %d)", cam_index, attempt + 1)
            return cap
        cap.release()
        log.warning("Camera not ready, retrying in 2s (attempt %d)", attempt + 1)
        time.sleep(2)
    log.error("Failed to open camera %d", cam_index)
    sys.exit(1)


def main():
    # Load resources
    index, metadata = load_faiss_index(SATELLITE_DB_PATH)
    interpreters, mode = load_tpu_interpreters()
    log.info("Inference mode: %s (%d interpreter(s))", mode, len(interpreters))
    geo_pipeline = GeoMatchingPipeline()

    # ── ZMQ setup ─────────────────────────────────────────────────────────────
    ctx = zmq.Context()

    # Publisher: GPS position to Node A
    pub_sock = ctx.socket(zmq.PUB)
    pub_sock.bind(f"tcp://*:{ZMQ_PUB_PORT}")
    log.info("PUB socket bound on tcp://*:%d", ZMQ_PUB_PORT)

    # Subscriber: localization frames from camera broker
    sub_sock = ctx.socket(zmq.SUB)
    sub_sock.setsockopt(zmq.RCVHWM, 2)          # small HWM — only latest frame matters
    sub_sock.setsockopt(zmq.RCVTIMEO, FRAME_RECV_TIMEOUT)
    sub_sock.connect(NODE_CAM_ADDR)
    sub_sock.setsockopt(zmq.SUBSCRIBE, b"loc")
    log.info("SUB socket connected to camera broker at %s", NODE_CAM_ADDR)

    frame_count = 0
    match_count = 0
    tpu_idx = 0      # round-robin across TPUs
    t0 = time.time()
    last_fix_latlon: tuple[float, float] | None = None
    dynamic_seen: set[tuple[int, int, int]] = set()

    log.info(
        "Localization loop started (max_l2_dist=%.2f, broker=%s)",
        MAX_L2_DIST, NODE_CAM_ADDR,
    )

    while True:
        # ── Receive frame from camera broker ──────────────────────────────
        try:
            parts = sub_sock.recv_multipart()
        except zmq.Again:
            log.warning(
                "No frame from broker in %d ms — is node_cam running?",
                FRAME_RECV_TIMEOUT,
            )
            continue

        if len(parts) != 3:
            log.warning("Unexpected multipart from broker (%d parts)", len(parts))
            continue

        _topic, ts_raw, jpeg_bytes = parts
        try:
            ts_us = struct.unpack("<Q", ts_raw)[0]
        except struct.error:
            log.warning("Bad timestamp bytes, skipping frame")
            continue

        frame_bgr = decode_jpeg_bgr(jpeg_bytes)
        if frame_bgr is None:
            log.warning("JPEG decode failed, skipping frame")
            continue

        frame_rgb = cv2.cvtColor(frame_bgr, cv2.COLOR_BGR2RGB)

        # ── Embedding + FAISS search ───────────────────────────────────────
        interp = interpreters[tpu_idx % len(interpreters)]
        tpu_idx += 1

        emb = extract_embedding(interp, frame_rgb)
        emb_query = np.expand_dims(emb, 0)

        # IndexFlatL2: scores are L2 distances — LOWER = BETTER match
        scores, indices = index.search(emb_query, TOP_K_CANDIDATES)
        l2_dist = float(scores[0][0])
        candidate_indices = [
            int(i) for i in indices[0]
            if 0 <= int(i) < len(metadata)
        ]

        frame_count += 1

        # Coarse FAISS acceptance + strict geometric gating
        if l2_dist <= MAX_L2_DIST and candidate_indices:
            refined = geo_pipeline.refine(frame_bgr, candidate_indices)
            if refined is not None and (
                refined.inliers >= MIN_INLIERS
                and refined.inlier_ratio >= MIN_INLIER_RATIO
                and refined.reproj_error <= MAX_REPROJ_ERROR
            ):
                msg = {
                    "lat":          refined.lat,
                    "lon":          refined.lon,
                    "confidence":   round(refined.confidence, 4),
                    "inliers":      int(refined.inliers),
                    "inlier_ratio": round(refined.inlier_ratio, 4),
                    "reproj_error": round(refined.reproj_error, 4),
                    "method":       refined.method,
                    "ts":           ts_us,
                }
                pub_sock.send_multipart([b"pos", msgpack.packb(msg)])
                match_count += 1
                last_fix_latlon = (refined.lat, refined.lon)

                if match_count % 10 == 1:
                    log.info(
                        "MATCH #%d: (%.6f, %.6f) l2=%.3f conf=%.3f inliers=%d ratio=%.3f reproj=%.2f [frame %d]",
                        match_count,
                        refined.lat,
                        refined.lon,
                        l2_dist,
                        refined.confidence,
                        refined.inliers,
                        refined.inlier_ratio,
                        refined.reproj_error,
                        frame_count,
                    )
            else:
                if frame_count % 25 == 0:
                    if refined is None:
                        log.debug("Rejected: geometric refinement unavailable [frame %d]", frame_count)
                    else:
                        log.debug(
                            "Rejected: inliers=%d ratio=%.3f reproj=%.2f (thresholds: >=%d, >=%.2f, <=%.2f)",
                            refined.inliers,
                            refined.inlier_ratio,
                            refined.reproj_error,
                            MIN_INLIERS,
                            MIN_INLIER_RATIO,
                            MAX_REPROJ_ERROR,
                        )
        else:
            if frame_count % 50 == 0:
                log.debug(
                    "No coarse match: l2=%.3f > max_l2=%.2f [frame %d]",
                    l2_dist,
                    MAX_L2_DIST,
                    frame_count,
                )

            # Dynamic fallback: fetch nearby live tiles, gate geometrically,
            # and add unseen tiles into the live FAISS index.
            if DYNAMIC_TILE_ENABLE and last_fix_latlon is not None:
                lat0, lon0 = last_fix_latlon
                tx0, ty0 = latlon_to_tile(lat0, lon0, DYNAMIC_TILE_ZOOM)

                best_score = -1.0
                best_msg: dict | None = None
                for dy in range(-DYNAMIC_GRID_RADIUS, DYNAMIC_GRID_RADIUS + 1):
                    for dx in range(-DYNAMIC_GRID_RADIUS, DYNAMIC_GRID_RADIUS + 1):
                        tx, ty = tx0 + dx, ty0 + dy
                        tile_key = (DYNAMIC_TILE_ZOOM, tx, ty)

                        tile_bgr = fetch_tile_bgr(tx, ty, DYNAMIC_TILE_ZOOM)
                        if tile_bgr is None:
                            continue

                        tile_rgb = cv2.cvtColor(tile_bgr, cv2.COLOR_BGR2RGB)
                        tile_emb = extract_embedding(interp, tile_rgb)
                        sim = float(np.dot(emb, tile_emb))

                        if tile_key not in dynamic_seen:
                            index.add(np.expand_dims(tile_emb, 0))
                            lat_c, lon_c = tile_center_latlon(tx, ty, DYNAMIC_TILE_ZOOM)
                            metadata.append({
                                "lat": lat_c,
                                "lon": lon_c,
                                "zoom": DYNAMIC_TILE_ZOOM,
                                "x": tx,
                                "y": ty,
                                "source": "dynamic",
                            })
                            dynamic_seen.add(tile_key)

                        inliers, inlier_ratio, reproj_err = geometric_gate(frame_bgr, tile_bgr)
                        if (
                            inliers >= MIN_INLIERS
                            and inlier_ratio >= MIN_INLIER_RATIO
                            and reproj_err <= MAX_REPROJ_ERROR
                            and sim > best_score
                        ):
                            lat_c, lon_c = tile_center_latlon(tx, ty, DYNAMIC_TILE_ZOOM)
                            confidence = max(0.0, min(1.0, sim))
                            best_score = sim
                            best_msg = {
                                "lat": lat_c,
                                "lon": lon_c,
                                "confidence": round(confidence, 4),
                                "inliers": int(inliers),
                                "inlier_ratio": round(inlier_ratio, 4),
                                "reproj_error": round(reproj_err, 4),
                                "method": "dynamic_tile_homography",
                                "ts": ts_us,
                            }

                if best_msg is not None:
                    pub_sock.send_multipart([b"pos", msgpack.packb(best_msg)])
                    match_count += 1
                    last_fix_latlon = (best_msg["lat"], best_msg["lon"])
                    if match_count % 10 == 1:
                        log.info(
                            "DYNAMIC MATCH #%d: (%.6f, %.6f) conf=%.3f inliers=%d ratio=%.3f reproj=%.2f",
                            match_count,
                            best_msg["lat"],
                            best_msg["lon"],
                            best_msg["confidence"],
                            best_msg["inliers"],
                            best_msg["inlier_ratio"],
                            best_msg["reproj_error"],
                        )

        if frame_count % 100 == 0:
            elapsed = time.time() - t0
            log.info(
                "Frames: %d | Matches: %d | FPS: %.1f | Mode: %s",
                frame_count, match_count, frame_count / elapsed, mode,
            )


if __name__ == "__main__":
    main()
