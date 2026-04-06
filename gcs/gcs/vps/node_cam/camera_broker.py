#!/usr/bin/env python3
"""
Node CAM — Camera Broker

Owns /dev/videoX exclusively and distributes compressed frames to
node_b and node_c over ZMQ PUB sockets, eliminating the camera
device conflict that would occur if both nodes opened the device
directly.

PUB tcp://*:5560  topic b"flow"
    Payload: [b"flow", timestamp_us_bytes (8, little-endian), jpeg_bytes]
    Resolution: 640×480, 30 Hz — for optical flow (node_b)

PUB tcp://*:5561  topic b"loc"
    Payload: [b"loc", timestamp_us_bytes (8, little-endian), jpeg_bytes]
    Resolution: 320×320 letterboxed, 5 Hz — for localization (node_c)
    Lower rate because Coral TPU inference bottlenecks at ~5 FPS.

The timestamp embedded in each frame allows node_b to compute
accurate dt between frames instead of approximating 1/TARGET_FPS.
"""

import logging
import os
import struct
import sys
import time

import cv2
import numpy as np
import zmq

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [NodeCAM] %(levelname)s %(message)s",
)
log = logging.getLogger("node_cam")

# ── Config via env ────────────────────────────────────────────────────────────
CAMERA_INDEX    = int(os.getenv("CAMERA_INDEX", "0"))
CAPTURE_WIDTH   = int(os.getenv("CAPTURE_WIDTH", "640"))
CAPTURE_HEIGHT  = int(os.getenv("CAPTURE_HEIGHT", "480"))
FLOW_FPS        = int(os.getenv("FLOW_FPS", "30"))      # rate to node_b
LOC_FPS         = int(os.getenv("LOC_FPS", "5"))        # rate to node_c
LOC_SIZE        = int(os.getenv("LOC_SIZE", "320"))      # localization frame size
JPEG_QUALITY    = int(os.getenv("JPEG_QUALITY", "85"))   # 85 is a good speed/quality balance
FLOW_PUB_PORT   = int(os.getenv("FLOW_PUB_PORT", "5560"))
LOC_PUB_PORT    = int(os.getenv("LOC_PUB_PORT", "5561"))
# ──────────────────────────────────────────────────────────────────────────────

JPEG_ENCODE_PARAMS = [cv2.IMWRITE_JPEG_QUALITY, JPEG_QUALITY]


def open_camera() -> cv2.VideoCapture:
    """Open camera with retries. Exits if all attempts fail."""
    for attempt in range(15):
        cap = cv2.VideoCapture(CAMERA_INDEX)
        if cap.isOpened():
            cap.set(cv2.CAP_PROP_FRAME_WIDTH, CAPTURE_WIDTH)
            cap.set(cv2.CAP_PROP_FRAME_HEIGHT, CAPTURE_HEIGHT)
            cap.set(cv2.CAP_PROP_FPS, FLOW_FPS)
            # Reduce internal buffer to 1 frame — prevents reading stale frames
            cap.set(cv2.CAP_PROP_BUFFERSIZE, 1)
            actual_w = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH))
            actual_h = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
            log.info(
                "Camera %d opened at %dx%d (attempt %d)",
                CAMERA_INDEX, actual_w, actual_h, attempt + 1,
            )
            return cap
        cap.release()
        log.warning("Camera not ready, retrying in 2s (attempt %d)", attempt + 1)
        time.sleep(2)

    log.error("Failed to open camera %d after 15 attempts — exiting", CAMERA_INDEX)
    sys.exit(1)


def letterbox(frame: np.ndarray, target_size: int) -> np.ndarray:
    """Letterbox resize to square while preserving aspect ratio."""
    h, w = frame.shape[:2]
    scale = target_size / max(h, w)
    new_w, new_h = int(w * scale), int(h * scale)
    resized = cv2.resize(frame, (new_w, new_h), interpolation=cv2.INTER_AREA)
    canvas = np.full((target_size, target_size, 3), 114, dtype=np.uint8)
    pad_top  = (target_size - new_h) // 2
    pad_left = (target_size - new_w) // 2
    canvas[pad_top:pad_top + new_h, pad_left:pad_left + new_w] = resized
    return canvas


def encode_jpeg(frame: np.ndarray) -> bytes:
    ok, buf = cv2.imencode(".jpg", frame, JPEG_ENCODE_PARAMS)
    if not ok:
        return b""
    return buf.tobytes()


def ts_bytes(ts_us: int) -> bytes:
    """Pack microsecond timestamp as 8-byte little-endian uint64."""
    return struct.pack("<Q", ts_us)


def main():
    # ── ZMQ setup ────────────────────────────────────────────────────────────
    ctx = zmq.Context()

    flow_pub = ctx.socket(zmq.PUB)
    flow_pub.setsockopt(zmq.SNDHWM, 4)   # drop old frames if slow subscriber
    flow_pub.bind(f"tcp://*:{FLOW_PUB_PORT}")
    log.info("FLOW PUB bound on tcp://*:%d (%d Hz)", FLOW_PUB_PORT, FLOW_FPS)

    loc_pub = ctx.socket(zmq.PUB)
    loc_pub.setsockopt(zmq.SNDHWM, 2)    # localization doesn't need deep queue
    loc_pub.bind(f"tcp://*:{LOC_PUB_PORT}")
    log.info("LOC  PUB bound on tcp://*:%d (%d Hz)", LOC_PUB_PORT, LOC_FPS)

    # ── Camera ───────────────────────────────────────────────────────────────
    cap = open_camera()

    flow_interval = 1.0 / FLOW_FPS
    loc_interval  = 1.0 / LOC_FPS

    frame_count = 0
    last_loc_send = 0.0
    t0 = time.time()

    log.info(
        "Broker running — flow=%d Hz loc=%d Hz jpeg_q=%d",
        FLOW_FPS, LOC_FPS, JPEG_QUALITY,
    )

    while True:
        loop_start = time.perf_counter()

        ret, frame = cap.read()
        if not ret:
            log.warning("Camera read failed — reopening in 2s")
            cap.release()
            time.sleep(2)
            cap = open_camera()
            continue

        ts_us = int(time.time() * 1_000_000)
        ts_b  = ts_bytes(ts_us)

        # ── Flow frame (full resolution, high rate) ───────────────────────
        flow_jpeg = encode_jpeg(frame)
        if flow_jpeg:
            flow_pub.send_multipart([b"flow", ts_b, flow_jpeg], zmq.NOBLOCK)

        # ── Localization frame (downscaled square, low rate) ──────────────
        now = time.perf_counter()
        if (now - last_loc_send) >= loc_interval:
            loc_frame = letterbox(frame, LOC_SIZE)
            loc_jpeg  = encode_jpeg(loc_frame)
            if loc_jpeg:
                loc_pub.send_multipart([b"loc", ts_b, loc_jpeg], zmq.NOBLOCK)
            last_loc_send = now

        frame_count += 1
        if frame_count % (FLOW_FPS * 10) == 0:   # every 10 seconds
            elapsed = time.time() - t0
            fps = frame_count / elapsed
            log.info(
                "Frames: %d | FPS: %.1f | ts=%d",
                frame_count, fps, ts_us,
            )

        # ── Rate limit to FLOW_FPS ────────────────────────────────────────
        elapsed_frame = time.perf_counter() - loop_start
        sleep_time = flow_interval - elapsed_frame
        if sleep_time > 0:
            time.sleep(sleep_time)


if __name__ == "__main__":
    main()
