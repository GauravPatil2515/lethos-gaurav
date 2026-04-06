#!/usr/bin/env python3
"""
VPS Test Suite — Mock all external dependencies and run the full pipeline.

This script simulates:
- Camera frames (node_cam)
- FAISS database (node_c)
- DEM data (node_d)
- MAVLink router (node_a UDP sink)

Run with: python test_vps.py
"""

import asyncio
import logging
import os
import struct
import subprocess
import uuid
import sys
import tempfile
import threading
import time
from pathlib import Path

# Add the GCS root to sys.path so we can import 'vps'
sys.path.insert(0, str(Path(__file__).resolve().parent.parent.parent))

import cv2
import msgpack
import numpy as np
import zmq

logging.basicConfig(level=logging.INFO, format="%(asctime)s [TEST] %(levelname)s %(message)s")
log = logging.getLogger("test")

# ── Mock Data ────────────────────────────────────────────────────────────────
MOCK_FRAME = np.random.randint(0, 255, (480, 640, 3), dtype=np.uint8)  # Fake camera frame
MOCK_DEM_DATA = np.full((1000, 1000), 100.0, dtype=np.float32)         # Flat DEM at 100m
MOCK_FAISS_INDEX = b"mock_faiss_data"                                  # Fake index
MOCK_METADATA = [{"lat": 37.7749, "lon": -122.4194}]                  # SF coords

# ── Test Configuration ────────────────────────────────────────────────────────
TEST_HOME_LAT = 37.7749
TEST_HOME_LON = -122.4194
TEST_FOCAL_PX = 800.0

# ── Mock Services ─────────────────────────────────────────────────────────────

def mock_dem_server():
    """Mock Node D — Elevation Server"""
    # Simply stub this server out since we are not testing Node D here and don't have rasterio installed.
    ctx = zmq.Context()
    rep_sock = ctx.socket(zmq.REP)
    rep_sock.bind("tcp://*:5555")

    log.info("Mock DEM server started on tcp://*:5555")
    while True:
        req = msgpack.unpackb(rep_sock.recv(), raw=False)
        lat, lon, baro_alt = req["lat"], req["lon"], req["baro_alt_m"]
        agl = baro_alt - 100.0  # Mock AGL
        resp = {"agl_m": agl, "ground_elev_m": 100.0}
        rep_sock.send(msgpack.packb(resp))

def mock_faiss_db():
    """Create mock FAISS index and metadata files"""
    db_dir = Path(tempfile.mkdtemp())
    index_path = db_dir / "index.faiss"
    meta_path = db_dir / "metadata.json"

    # Write fake index
    with open(index_path, "wb") as f:
        f.write(MOCK_FAISS_INDEX)

    # Write metadata
    import json
    with open(meta_path, "w") as f:
        json.dump(MOCK_METADATA, f)

    return str(db_dir)

def mock_camera_broker():
    """Mock Node CAM — Camera Broker"""
    ctx = zmq.Context()

    flow_pub = ctx.socket(zmq.PUB)
    flow_pub.bind("tcp://*:5560")

    loc_pub = ctx.socket(zmq.PUB)
    loc_pub.bind("tcp://*:5561")

    log.info("Mock camera broker started (flow:5560, loc:5561)")

    frame_count = 0
    while True:
        ts_us = int(time.time() * 1_000_000)
        ts_bytes = struct.pack("<Q", ts_us)

        # Flow frame (full res, 30 Hz)
        ok, flow_jpeg = cv2.imencode(".jpg", MOCK_FRAME, [cv2.IMWRITE_JPEG_QUALITY, 85])
        if ok:
            flow_pub.send_multipart([b"flow", ts_bytes, flow_jpeg.tobytes()])

        # Loc frame (downscaled, 5 Hz)
        if frame_count % 6 == 0:  # ~5 Hz
            loc_frame = cv2.resize(MOCK_FRAME, (320, 320))
            ok, loc_jpeg = cv2.imencode(".jpg", loc_frame, [cv2.IMWRITE_JPEG_QUALITY, 85])
            if ok:
                loc_pub.send_multipart([b"loc", ts_bytes, loc_jpeg.tobytes()])

        frame_count += 1
        time.sleep(1/30)  # 30 Hz

def mock_faiss_search():
    """Mock FAISS search that always returns a match"""
    import faiss
    import numpy as np

    # Create real tiny FAISS index
    dim = 1280
    index = faiss.IndexFlatL2(dim)
    vectors = np.random.randn(1, dim).astype(np.float32)
    index.add(vectors)

    return index, MOCK_METADATA

def mock_mavlink_sink():
    """Mock MAVLink router — receive and log VISION_POSITION_ESTIMATE packets"""
    import socket

    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    sock.bind(("127.0.0.1", 14551))

    log.info("Mock MAVLink sink listening on UDP 127.0.0.1:14551")

    packet_count = 0
    while True:
        data, addr = sock.recvfrom(1024)
        packet_count += 1
        log.info(f"Received MAVLink packet #{packet_count} ({len(data)} bytes) from {addr}")

        # Basic MAVLink v2 header check
        if len(data) >= 10 and data[0] == 0xFD:
            msg_id = data[7] | (data[8] << 8) | (data[9] << 16)
            if msg_id == 102:  # VISION_POSITION_ESTIMATE
                log.info("✓ Valid VISION_POSITION_ESTIMATE packet received!")
            else:
                log.warning(f"Unexpected message ID: {msg_id}")

# ── Test Runner ──────────────────────────────────────────────────────────────

def run_node(node_name, cmd, env_vars=None):
    """Run a node in background thread"""
    def runner():
        env = os.environ.copy()
        if env_vars:
            env.update(env_vars)
        log.info(f"Starting {node_name}: {' '.join(cmd)}")
        try:
            subprocess.run(cmd, env=env, check=True, capture_output=True, text=True)
        except subprocess.CalledProcessError as e:
            log.error(f"{node_name} failed: {e.stderr}")

    thread = threading.Thread(target=runner, daemon=True)
    thread.start()
    return thread

async def run_test():
    """Run the full VPS test"""
    log.info("Starting VPS test suite...")

    # Setup mock DB
    mock_db_path = mock_faiss_db()

    # Start mock services in threads
    services = [
        ("DEM Server", mock_dem_server),
        ("Camera Broker", mock_camera_broker),
        ("MAVLink Sink", mock_mavlink_sink),
    ]

    threads = []
    for name, func in services:
        t = threading.Thread(target=func, daemon=True, name=name)
        t.start()
        threads.append(t)
        time.sleep(0.5)  # Stagger startup

    # Give services time to bind
    await asyncio.sleep(2)

    # Start real nodes
    node_threads = []

    # Node B (optical flow)
    node_threads.append(run_node(
        "Node B",
        [sys.executable, "vps/node_b/optical_flow.py"],
        {
            "NODE_CAM_ADDR": "tcp://127.0.0.1:5560",
            "NODE_D_ADDR": "tcp://127.0.0.1:5555",
            "ZMQ_PUB_PORT": "5556",
            "FOCAL_LENGTH_PX": str(TEST_FOCAL_PX),
            "FRAME_RECV_TIMEOUT_MS": "2000",
        }
    ))

    # Node C (localization) — mock FAISS
    import vps.node_c.localization as loc
    loc.load_faiss_index = mock_faiss_search  # Monkey patch
    node_threads.append(run_node(
        "Node C",
        [sys.executable, "vps/node_c/localization.py"],
        {
            "SATELLITE_DB_PATH": mock_db_path,
            "MAX_L2_DIST": "0.5",
            "ZMQ_PUB_PORT": "5557",
            "NODE_CAM_ADDR": "tcp://127.0.0.1:5561",
            "FRAME_RECV_TIMEOUT_MS": "5000",
            "MODEL_PATH": "/dev/null",  # Force CPU fallback
        }
    ))

    # Node A (Rust bridge)
    node_threads.append(run_node(
        "Node A",
        ["./vps/node_a/target/release/vps-node-a"],
        {
            "NODE_B_ADDR": "tcp://127.0.0.1:5556",
            "NODE_C_ADDR": "tcp://127.0.0.1:5557",
            "MAVLINK_OUT_ADDR": "127.0.0.1:14551",
            "PUBLISH_HZ": "10",
            "HOME_LAT": str(TEST_HOME_LAT),
            "HOME_LON": str(TEST_HOME_LON),
            "STALE_MS": "1000",
            "RUST_LOG": "info",
        }
    ))

    # Wait for test duration
    log.info("Test running for 30 seconds...")
    await asyncio.sleep(30)

    log.info("Test completed. Shutting down...")

if __name__ == "__main__":
    asyncio.run(run_test())
