#!/usr/bin/env python3
"""
sim/synthetic_cam.py  —  Synthetic camera broker for hardware-free VPS testing

Generates realistic synthetic aerial-view frames:
  • Checkerboard terrain pattern with per-frame jitter
  • Slow translational drift  (→ optical flow will see real vx/vy)
  • 20 Hz JPEG output on ZMQ PUB socket, topic "flow"

Replaces vps/node_cam/camera_broker.py in simulation mode.

Usage:
    python sim/synthetic_cam.py [--port 5561] [--fps 20] [--move-px 2]
"""

import argparse
import sys
import time
import struct

import cv2
import numpy as np
import zmq


FRAME_W = 640
FRAME_H = 480


def make_terrain_texture(seed: int = 42) -> np.ndarray:
    """
    Build a large synthetic aerial texture: checkerboard + random noise + blobs
    to give optical flow enough features to track.
    """
    rng = np.random.default_rng(seed)
    size = 1200

    # Checkerboard base
    tile = 40
    xs = np.arange(size) // tile
    ys = np.arange(size) // tile
    board = ((xs[None, :] + ys[:, None]) % 2).astype(np.float32)
    board = (board * 180 + 40).clip(0, 255)

    # Add low-frequency noise blobs (simulate fields / buildings)
    noise = rng.random((size // 8, size // 8)).astype(np.float32)
    noise = cv2.resize(noise, (size, size), interpolation=cv2.INTER_CUBIC)
    noise = (noise * 60 - 30).clip(-40, 40)

    # Random high-freq noise
    grain = rng.normal(0, 8, (size, size)).astype(np.float32)

    texture = (board + noise + grain).clip(0, 255).astype(np.uint8)
    texture_bgr = cv2.cvtColor(texture, cv2.COLOR_GRAY2BGR)
    return texture_bgr


def crop_with_offset(texture: np.ndarray, ox: int, oy: int) -> np.ndarray:
    ox = ox % (texture.shape[1] - FRAME_W)
    oy = oy % (texture.shape[0] - FRAME_H)
    return texture[oy:oy + FRAME_H, ox:ox + FRAME_W].copy()


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--port",     type=int, default=5561,  help="ZMQ PUB port")
    parser.add_argument("--fps",      type=float, default=20.0, help="Frame rate")
    parser.add_argument("--move-px",  type=float, default=2.0,
                        help="Pixels to shift per frame (simulates forward flight)")
    parser.add_argument("--jpeg-q",   type=int, default=80,   help="JPEG quality 1-100")
    args = parser.parse_args()

    ctx = zmq.Context()
    pub = ctx.socket(zmq.PUB)
    pub.setsockopt(zmq.SNDHWM, 4)
    pub.bind(f"tcp://0.0.0.0:{args.port}")

    print(f"[synthetic_cam] ZMQ PUB on tcp://0.0.0.0:{args.port}")
    print(f"[synthetic_cam] {args.fps:.0f} fps, {args.move_px:.1f} px/frame movement")
    print("[synthetic_cam] generating terrain texture …")

    texture = make_terrain_texture()
    print(f"[synthetic_cam] texture {texture.shape} ready")

    encode_params = [cv2.IMWRITE_JPEG_QUALITY, args.jpeg_q]
    interval = 1.0 / args.fps
    ox, oy = 0.0, 0.0
    rng = np.random.default_rng(0)
    frame_count = 0

    try:
        while True:
            t0 = time.monotonic()

            # Advance offset (simulate forward + slight lateral drift)
            ox += args.move_px + rng.uniform(-0.2, 0.2)
            oy += args.move_px * 0.3 + rng.uniform(-0.1, 0.1)

            frame = crop_with_offset(texture, int(ox), int(oy))

            # Add per-frame sensor noise
            frame = frame.astype(np.float32)
            frame += rng.normal(0, 3, frame.shape).astype(np.float32)
            frame = frame.clip(0, 255).astype(np.uint8)

            ok, jpeg = cv2.imencode(".jpg", frame, encode_params)
            if not ok:
                continue

            # Node B (flow) and Node C (loc) expect a 3-part message: [topic, timestamp, jpeg]
            ts_bytes = struct.pack("<Q", int(time.time() * 1000000))
            jpeg_bytes = jpeg.tobytes()
            pub.send_multipart([b"flow", ts_bytes, jpeg_bytes])
            pub.send_multipart([b"loc", ts_bytes, jpeg_bytes])
            frame_count += 1

            if frame_count % (int(args.fps) * 5) == 0:
                print(f"[synthetic_cam] {frame_count} frames sent "
                      f"(offset {int(ox)}, {int(oy)})")

            elapsed = time.monotonic() - t0
            sleep_for = interval - elapsed
            if sleep_for > 0:
                time.sleep(sleep_for)

    except KeyboardInterrupt:
        print(f"\n[synthetic_cam] stopped after {frame_count} frames")
    finally:
        pub.close()
        ctx.term()


if __name__ == "__main__":
    main()
