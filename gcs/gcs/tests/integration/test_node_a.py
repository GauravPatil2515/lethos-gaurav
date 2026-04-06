#!/usr/bin/env python3
"""
test_node_a.py  —  Hardware-free integration test for VPS Node A

What this does:
  1. Binds ZMQ PUB sockets on 5556 (vel) and 5557 (pos).
  2. Starts the compiled vps-node-a binary as a subprocess.
  3. Sends msgpack-encoded velocity + position msgs at 10 Hz for 8 seconds.
  4. Listens on UDP 14551 for MAVLink VISION_POSITION_ESTIMATE packets.
  5. Prints PASS / FAIL.

Root-cause of previous test failures
--------------------------------------
* asyncio + blocking sock.recv blocked the whole event loop.
* ZMQ SUB "slow joiner" — publisher must bind BEFORE Node A (SUB) connects.
* Node A stdout was only read after the process exited.

Fix: everything runs in daemon threads; main thread just joins and reports.
"""

import os
import socket
import subprocess
import sys
import threading
import time

import msgpack
import zmq

BINARY    = "./vps/node_a/target/release/vps-node-a"
VEL_PORT  = 5556
POS_PORT  = 5557
MAV_PORT  = 14551
SEND_HZ   = 10
SEND_SECS = 8
PASS_THRESHOLD = 5  # need at least this many MAVLink packets to pass

# shared state
packets_received: list = []
node_a_logs:      list = []
stop_event = threading.Event()


def drain_node_a(proc):
    for line in proc.stdout:
        node_a_logs.append(line.rstrip())
        print("[node_a]", line.rstrip())   # real-time output


def velocity_publisher():
    ctx = zmq.Context()
    pub = ctx.socket(zmq.PUB)
    pub.bind(f"tcp://127.0.0.1:{VEL_PORT}")
    time.sleep(0.1)
    # wait for Node A to connect (slow-joiner fix)
    time.sleep(3.0)
    print(f"[vel] sending at {SEND_HZ} Hz for {SEND_SECS}s")
    interval = 1.0 / SEND_HZ
    for i in range(SEND_HZ * SEND_SECS):
        msg = {
            "vx": 1.5 + 0.05 * (i % 20),
            "vy": 0.3,
            "confidence": 0.85,
            "ts": int(time.time() * 1_000_000),
        }
        pub.send_multipart([b"vel", msgpack.packb(msg)])
        time.sleep(interval)
    pub.close(); ctx.term()
    print("[vel] done")


def position_publisher():
    ctx = zmq.Context()
    pub = ctx.socket(zmq.PUB)
    pub.bind(f"tcp://127.0.0.1:{POS_PORT}")
    time.sleep(0.1)
    time.sleep(3.0)
    print(f"[pos] sending at {SEND_HZ} Hz for {SEND_SECS}s")
    interval = 1.0 / SEND_HZ
    for i in range(SEND_HZ * SEND_SECS):
        msg = {
            "lat": 37.7749 + 0.0001 * (i % 50),
            "lon": -122.4194,
            "confidence": 0.90,
            "ts": int(time.time() * 1_000_000),
        }
        pub.send_multipart([b"pos", msgpack.packb(msg)])
        time.sleep(interval)
    pub.close(); ctx.term()
    print("[pos] done")


def mavlink_listener():
    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    sock.bind(("127.0.0.1", MAV_PORT))
    sock.settimeout(0.5)
    print(f"[mav] listening on UDP 127.0.0.1:{MAV_PORT}")
    while not stop_event.is_set():
        try:
            data, _ = sock.recvfrom(512)
            packets_received.append(data)
            if len(data) >= 10 and data[0] == 0xFD:
                msg_id = data[7] | (data[8] << 8) | (data[9] << 16)
                print(f"[mav] pkt #{len(packets_received):3d}  msg_id={msg_id}  len={len(data)}")
            else:
                print(f"[mav] non-mavlink data: {data[:8].hex()}")
        except socket.timeout:
            continue
    sock.close()


def main():
    if not os.path.isfile(BINARY):
        print(f"ERROR: binary not found: {BINARY}")
        print("Run:  cd vps/node_a && cargo build --release")
        return 1

    # start publishers first — they bind immediately, then wait 3s before
    # sending so Node A has time to connect (defeats ZMQ slow-joiner)
    threading.Thread(target=velocity_publisher, daemon=True).start()
    threading.Thread(target=position_publisher, daemon=True).start()
    threading.Thread(target=mavlink_listener,   daemon=True).start()
    time.sleep(0.3)

    # launch Node A
    env = os.environ.copy()
    env.update({
        "NODE_B_ADDR":      f"tcp://127.0.0.1:{VEL_PORT}",
        "NODE_C_ADDR":      f"tcp://127.0.0.1:{POS_PORT}",
        "MAVLINK_OUT_ADDR": f"127.0.0.1:{MAV_PORT}",
        "PUBLISH_HZ":       str(SEND_HZ),
        "HOME_LAT":         "37.7749",
        "HOME_LON":         "-122.4194",
        "STALE_MS":         "800",
        "RUST_LOG":         "info",
    })
    print("[main] starting Node A …")
    proc = subprocess.Popen(
        [BINARY], env=env,
        stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
        text=True, bufsize=1,
    )
    threading.Thread(target=drain_node_a, args=(proc,), daemon=True).start()

    # wait: 3s gate + 8s sending + 2s grace
    total = 3 + SEND_SECS + 2
    print(f"[main] waiting {total}s …")
    time.sleep(total)

    stop_event.set()
    proc.terminate()
    proc.wait(timeout=3)
    time.sleep(0.5)

    print("\n" + "="*60)
    print(f"MAVLink packets received: {len(packets_received)}")
    passed = len(packets_received) >= PASS_THRESHOLD
    print(f"RESULT: {'PASS ✓' if passed else 'FAIL ✗'}")
    if not passed:
        print(f"  Expected ≥{PASS_THRESHOLD} packets, got {len(packets_received)}")
        if not any("vel:" in l or "pos:" in l for l in node_a_logs):
            print("  → Node A never logged a received message — ZMQ not delivering")
        if not any("MAVLink" in l for l in node_a_logs):
            print("  → Node A never sent a MAVLink packet")
    print("="*60)
    return 0 if passed else 1


if __name__ == "__main__":
    sys.exit(main())
