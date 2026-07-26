#!/usr/bin/env python3
"""
Node B — Optical Flow

Receives compressed frames from the camera broker (node_cam) over
ZMQ and computes dense optical flow (Farneback). Scales pixel
displacement into metric body-frame velocity (m/s) using AGL
altitude from Node D.

ZMQ SUB from tcp://node_cam:5560 (topic: b"flow")
  Frame format: [b"flow", timestamp_us_bytes (8), jpeg_bytes]

ZMQ PUB on tcp://*:5556  (topic: b"vel")
  Payload: msgpack {"vx": f64, "vy": f64, "confidence": f64, "ts": u64}

ZMQ REQ to Node D (tcp://node_d:5555)
  Request:  msgpack {"lat": 0, "lon": 0, "baro_alt_m": f64}
  Response: msgpack {"agl_m": f64, "ground_elev_m": f64}
"""

import logging
import os
import struct
import time

import cv2
import msgpack
import numpy as np
import zmq

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [NodeB] %(levelname)s %(message)s",
)
log = logging.getLogger("node_b")

# ── Config ────────────────────────────────────────────────────────────────────
FOCAL_LENGTH_PX     = float(os.getenv("FOCAL_LENGTH_PX", "800"))
NODE_CAM_ADDR       = os.getenv("NODE_CAM_ADDR", "tcp://node_cam:5560")
NODE_D_ADDR         = os.getenv("NODE_D_ADDR",   "tcp://node_d:5555")
ZMQ_PUB_PORT        = int(os.getenv("ZMQ_PUB_PORT", "5556"))
FRAME_RECV_TIMEOUT  = int(os.getenv("FRAME_RECV_TIMEOUT_MS", "2000"))  # ms
# ──────────────────────────────────────────────────────────────────────────────

# Farneback parameters (tuned for 640×480 downward-facing camera)
FARNEBACK_PARAMS = dict(
    pyr_scale=0.5,
    levels=3,
    winsize=15,
    iterations=3,
    poly_n=5,
    poly_sigma=1.2,
    flags=0,
)


class OpticalFlowNode:
    def __init__(self):
        self.prev_gray: np.ndarray | None = None
        self.prev_ts_us: int | None = None
        self.last_agl: float = 10.0             # safe default until Node D responds
        self.last_agl_time: float = 0.0
        self.agl_query_interval: float = 0.5    # seconds between AGL queries

    def query_agl(self, req_sock: zmq.Socket, baro_alt: float = 100.0) -> float:
        """Query Node D for AGL altitude. Non-blocking with 200 ms timeout."""
        now = time.monotonic()
        if now - self.last_agl_time < self.agl_query_interval:
            return self.last_agl

        try:
            req = {"lat": 0.0, "lon": 0.0, "baro_alt_m": baro_alt}
            req_sock.send(msgpack.packb(req), zmq.NOBLOCK)
            if req_sock.poll(200):
                resp = msgpack.unpackb(req_sock.recv(), raw=False)
                if "agl_m" in resp:
                    self.last_agl = max(0.5, float(resp["agl_m"]))
                    self.last_agl_time = now
        except zmq.ZMQError as e:
            log.debug("Node D query failed: %s (using cached AGL=%.1f m)", e, self.last_agl)

        return self.last_agl

    def decode_frame(self, jpeg_bytes: bytes) -> np.ndarray | None:
        """Decode JPEG bytes directly to grayscale — avoids BGR intermediate copy."""
        arr = np.frombuffer(jpeg_bytes, np.uint8)
        return cv2.imdecode(arr, cv2.IMREAD_GRAYSCALE)

    def compute_flow(
        self, gray: np.ndarray, ts_us: int
    ) -> tuple[float, float, float, float]:
        """
        Compute optical flow. Returns (vx_px, vy_px, confidence, dt_seconds).

        Uses the actual inter-frame timestamp from node_cam for dt
        instead of a fixed 1/TARGET_FPS approximation.
        """
        if self.prev_gray is None or self.prev_ts_us is None:
            self.prev_gray  = gray
            self.prev_ts_us = ts_us
            return 0.0, 0.0, 0.0, 0.0

        dt = (ts_us - self.prev_ts_us) / 1_000_000.0   # microseconds → seconds
        if dt <= 0 or dt > 1.0:
            # Timestamp jump (e.g. broker restart) — reset and skip
            log.debug("dt=%.4f out of range, resetting reference frame", dt)
            self.prev_gray  = gray
            self.prev_ts_us = ts_us
            return 0.0, 0.0, 0.0, 0.0

        flow = cv2.calcOpticalFlowFarneback(
            self.prev_gray, gray, None, **FARNEBACK_PARAMS
        )
        self.prev_gray  = gray
        self.prev_ts_us = ts_us

        dx = float(np.mean(flow[..., 0]))
        dy = float(np.mean(flow[..., 1]))

        # Confidence: inverse of normalised flow variance
        mag        = np.sqrt(flow[..., 0] ** 2 + flow[..., 1] ** 2)
        mean_mag   = float(np.mean(mag))
        std_mag    = float(np.std(mag))
        confidence = max(0.0, min(1.0, 1.0 - std_mag / (mean_mag + 1e-6)))

        return dx, dy, confidence, dt


def main():
    node = OpticalFlowNode()

    # ── ZMQ setup ─────────────────────────────────────────────────────────────
    ctx = zmq.Context()

    # Subscriber: frames from camera broker
    sub_sock = ctx.socket(zmq.SUB)
    sub_sock.setsockopt(zmq.RCVHWM, 4)
    sub_sock.setsockopt(zmq.RCVTIMEO, FRAME_RECV_TIMEOUT)
    sub_sock.connect(NODE_CAM_ADDR)
    sub_sock.setsockopt(zmq.SUBSCRIBE, b"flow")
    log.info("SUB socket connected to camera broker at %s", NODE_CAM_ADDR)

    # Publisher: velocity to Node A
    pub_sock = ctx.socket(zmq.PUB)
    pub_sock.bind(f"tcp://*:{ZMQ_PUB_PORT}")
    log.info("PUB socket bound on tcp://*:%d", ZMQ_PUB_PORT)

    # Requester: AGL from Node D
    req_sock = ctx.socket(zmq.REQ)
    req_sock.setsockopt(zmq.RCVTIMEO, 500)
    req_sock.setsockopt(zmq.LINGER, 0)
    req_sock.connect(NODE_D_ADDR)
    log.info("REQ socket connected to Node D at %s", NODE_D_ADDR)

    frame_count = 0
    t0 = time.monotonic()
    log.info(
        "Optical flow loop started (focal=%.0f px, broker=%s)",
        FOCAL_LENGTH_PX, NODE_CAM_ADDR,
    )

    while True:
        # ── Receive frame from camera broker ──────────────────────────────
        try:
            parts = sub_sock.recv_multipart()
        except zmq.Again:
            log.warning(
                "No frame received from broker in %d ms — is node_cam running?",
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

        gray = node.decode_frame(jpeg_bytes)
        if gray is None:
            log.warning("JPEG decode failed, skipping frame")
            continue

        # ── Optical flow ──────────────────────────────────────────────────
        dx_px, dy_px, confidence, dt = node.compute_flow(gray, ts_us)
        if dt <= 0:
            continue   # first frame or reset, no velocity yet

        agl = node.query_agl(req_sock)

        # v = (pixel_shift / focal_length) * agl / dt  [m/s]
        vx = (dx_px / FOCAL_LENGTH_PX) * agl / dt
        vy = (dy_px / FOCAL_LENGTH_PX) * agl / dt

        msg = {
            "vx":         round(vx, 4),
            "vy":         round(vy, 4),
            "confidence": round(confidence, 3),
            "ts":         ts_us,
        }
        pub_sock.send_multipart([b"vel", msgpack.packb(msg)])

        frame_count += 1
        if frame_count % 100 == 0:
            elapsed = time.monotonic() - t0
            log.info(
                "Frames: %d | FPS: %.1f | AGL: %.1f m | vel=(%.2f, %.2f) conf=%.2f dt=%.3fs",
                frame_count, frame_count / elapsed, agl, vx, vy, confidence, dt,
            )


if __name__ == "__main__":
    main()
