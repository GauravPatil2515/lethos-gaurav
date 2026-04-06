#!/usr/bin/env python3
"""
sim/run_sim.py  —  Full hardware-free VPS pipeline simulation
====================================================================

Simulated topology
------------------
                ┌─────────────────┐
                │ synthetic_cam   │  (ZMQ PUB  :5561, topic "flow")
                └────────┬────────┘
                         │ JPEG frames
          ┌──────────────┴──────────────┐
          │ node_b (optical_flow.py)    │  ← SUB :5561 / PUB vel :5556
          │ (reads real optical flow)   │
          └──────────────┬──────────────┘
                         │ vel msgpack               ┌───────────────┐
                         │                           │ mock_loc      │
                         │                           │ (PUB pos:5557)│
                         │       ┌───────────────────┴───┐           │
                         └──────►│  node_a  (Rust)       │◄──────────┘
                                 │  vps-node-a binary    │
                                 └───────────┬───────────┘
                                             │ MAVLink UDP :14551
                                             ▼
                                    mavlink_listener
                                    (validates packets)

Mock services that run alongside:
  • mock_elevation  (ZMQ REP :5558)  — node_b calls query_agl()
  • mock_localization (ZMQ PUB :5557) — position feed to node_a

Run:
    python sim/run_sim.py

Options:
    --duration  Total sim seconds  (default 30)
    --no-nodeb  Skip node_b, use mock velocity directly (faster smoke-test)
"""

import argparse
import os
import socket
import subprocess
import sys
import threading
import time
from collections.abc import Sequence
from typing import IO

import msgpack
import zmq

# ── paths ─────────────────────────────────────────────────────────────────────
ROOT     = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
NODE_A   = os.path.join(ROOT, "vps", "node_a", "target", "release", "vps-node-a")
NODE_B   = os.path.join(ROOT, "vps", "node_b", "optical_flow.py")
SIM_DIR  = os.path.join(ROOT, "sim")
PYTHON   = sys.executable

# ── ports ─────────────────────────────────────────────────────────────────────
CAM_PORT  = 5561   # synthetic camera → node_b
VEL_PORT  = 5556   # node_b vel output → node_a
POS_PORT  = 5557   # mock_loc position → node_a
ELEV_PORT = 5558   # mock elevation server
MAV_PORT  = 14551  # node_a MAVLink output

PASS_THRESHOLD = 10  # need ≥ this many packets for PASS

# ── shared ────────────────────────────────────────────────────────────────────
packets: list[bytes] = []
processes: list[subprocess.Popen[str]] = []
stop_event  = threading.Event()
all_logs: dict[str, list[str]] = {}  # name → list[str]


def log_reader(name: str, proc: subprocess.Popen[str]) -> None:
    all_logs[name] = []
    stdout = proc.stdout
    if stdout is None:
        return
    for line in stdout:
        s = line.rstrip()
        all_logs[name].append(s)
        print(f"  [{name}] {s}")


def start_proc(
    name: str,
    cmd: Sequence[str],
    env: dict[str, str] | None = None,
) -> subprocess.Popen[str]:
    e: dict[str, str] = dict(os.environ)
    if env is not None:
        e.update(env)
    proc = subprocess.Popen(
        cmd, env=e,
        stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
        text=True, bufsize=1,
    )
    processes.append(proc)
    t = threading.Thread(target=log_reader, args=(name, proc), daemon=True)
    t.start()
    print(f"[sim] started {name} (pid={proc.pid})")
    return proc


def mavlink_listener() -> None:
    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    sock.bind(("127.0.0.1", MAV_PORT))
    sock.settimeout(0.5)
    print(f"[sim] MAVLink listener on UDP 127.0.0.1:{MAV_PORT}")
    while not stop_event.is_set():
        try:
            data, _ = sock.recvfrom(512)
            packets.append(data)
            if len(data) >= 10 and data[0] == 0xFD:
                msg_id = data[7] | (data[8] << 8) | (data[9] << 16)
                if len(packets) <= 5 or len(packets) % 20 == 0:
                    print(f"[sim] ✓ pkt #{len(packets):3d}  msg_id={msg_id}  len={len(data)}")
        except socket.timeout:
            continue
    sock.close()


def mock_vel_publisher() -> None:
    """Used with --no-nodeb to bypass optical flow."""
    ctx = zmq.Context()
    pub = ctx.socket(zmq.PUB)
    pub.bind(f"tcp://127.0.0.1:{VEL_PORT}")
    time.sleep(3.0)  # slow-joiner gap
    print("[sim] mock_vel publishing …")
    i = 0
    while not stop_event.is_set():
        msg = {"vx": 1.5, "vy": 0.2, "confidence": 0.85, "ts": int(time.time() * 1e6)}
        pub.send_multipart([b"vel", msgpack.packb(msg)])
        i += 1
        time.sleep(0.1)
    pub.close(); ctx.term()


# ── main ──────────────────────────────────────────────────────────────────────
def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--duration", type=int, default=30, help="Simulation duration (s)")
    parser.add_argument("--no-nodeb", action="store_true",
                        help="Skip node_b, use mock velocity publisher instead")
    args = parser.parse_args()

    # Pre-flight checks
    if not os.path.isfile(NODE_A):
        print(f"ERROR: {NODE_A} not found. Run: cd vps/node_a && cargo build --release")
        return 1
    if not args.no_nodeb and not os.path.isfile(NODE_B):
        print(f"ERROR: {NODE_B} not found")
        return 1

    print("\n" + "="*60)
    print("  VPS Full-Stack Simulation  (hardware-free)")
    print(f"  Duration: {args.duration}s | node_b: {'real' if not args.no_nodeb else 'mock'}")
    print("="*60 + "\n")

    # Start MAVLink listener (thread, not subprocess — needs to run first)
    threading.Thread(target=mavlink_listener, daemon=True).start()

    # 1 — Mock elevation server (node_d substitute)
    start_proc("mock_elevation", [PYTHON, os.path.join(SIM_DIR, "mock_elevation.py"),
                                  "--port", str(ELEV_PORT)])
    time.sleep(0.3)

    # 2 — Mock localization (node_c substitute)
    start_proc("mock_loc", [PYTHON, os.path.join(SIM_DIR, "mock_localization.py"),
                             "--port", str(POS_PORT)])
    time.sleep(0.3)

    # 3 — Synthetic camera broker
    start_proc("synth_cam", [PYTHON, os.path.join(SIM_DIR, "synthetic_cam.py"),
                              "--port", str(CAM_PORT), "--fps", "20"])
    time.sleep(0.5)

    # 4a — Node B (real optical flow) OR mock velocity
    if not args.no_nodeb:
        start_proc("node_b", [PYTHON, NODE_B], env={
            "NODE_CAM_ADDR": f"tcp://127.0.0.1:{CAM_PORT}",
            "NODE_D_ADDR":   f"tcp://127.0.0.1:{ELEV_PORT}",
            "ZMQ_PUB_PORT":  str(VEL_PORT),
        })
    else:
        threading.Thread(target=mock_vel_publisher, daemon=True).start()

    time.sleep(1.0)

    # 4b — Node A (Rust MAVLink bridge) — start AFTER others so it connects
    start_proc("node_a", [NODE_A], env={
        "NODE_B_ADDR":      f"tcp://127.0.0.1:{VEL_PORT}",
        "NODE_C_ADDR":      f"tcp://127.0.0.1:{POS_PORT}",
        "MAVLINK_OUT_ADDR": f"127.0.0.1:{MAV_PORT}",
        "PUBLISH_HZ":       "10",
        "HOME_LAT":         "37.7749",
        "HOME_LON":         "-122.4194",
        "STALE_MS":         "1000",
        "RUST_LOG":         "info",
    })

    print(f"\n[sim] running for {args.duration}s … (Ctrl-C to stop early)\n")
    try:
        time.sleep(args.duration)
    except KeyboardInterrupt:
        print("\n[sim] interrupted")

    # Teardown
    stop_event.set()
    for proc in processes:
        proc.terminate()
    for proc in processes:
        try:
            proc.wait(timeout=3)
        except subprocess.TimeoutExpired:
            proc.kill()

    # Report
    print("\n" + "="*60)
    print(f"MAVLink packets received : {len(packets)}")
    passed = len(packets) >= PASS_THRESHOLD
    print(f"RESULT: {'PASS ✓' if passed else 'FAIL ✗'}")
    if not passed:
        print(f"  Expected ≥{PASS_THRESHOLD} packets")

        # Diagnostic hints
        node_b_logs = all_logs.get("node_b", [])
        node_a_logs = all_logs.get("node_a", [])

        if not any("vel:" in l for l in node_a_logs):
            print("  ✗ Node A never received a velocity message from node_b")
            if not args.no_nodeb and not any("flow" in l.lower() for l in node_b_logs):
                print("  ✗ Node B never received camera frames — check synthetic_cam port")
        if not any("pos:" in l for l in node_a_logs):
            print("  ✗ Node A never received a position message from mock_loc")
        if not any("Sent" in l for l in node_a_logs):
            print("  ✗ Node A never logged a sent packet")
    print("="*60 + "\n")
    return 0 if passed else 1


if __name__ == "__main__":
    sys.exit(main())
