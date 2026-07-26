#!/usr/bin/env python3
"""
test_zmq_listener.py — Subscribe to Node B and Node C ZMQ sockets
and print messages for debugging.

Usage:
    python test_zmq_listener.py
    python test_zmq_listener.py --vel-addr tcp://localhost:5556 --pos-addr tcp://localhost:5557
"""

import argparse
import msgpack
import zmq


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--vel-addr", default="tcp://localhost:5556", help="Node B velocity address")
    parser.add_argument("--pos-addr", default="tcp://localhost:5557", help="Node C position address")
    args = parser.parse_args()

    ctx = zmq.Context()

    vel_sub = ctx.socket(zmq.SUB)
    vel_sub.connect(args.vel_addr)
    vel_sub.setsockopt(zmq.SUBSCRIBE, b"vel")
    print(f"Subscribed to velocity: {args.vel_addr}")

    pos_sub = ctx.socket(zmq.SUB)
    pos_sub.connect(args.pos_addr)
    pos_sub.setsockopt(zmq.SUBSCRIBE, b"pos")
    print(f"Subscribed to position: {args.pos_addr}")

    poller = zmq.Poller()
    poller.register(vel_sub, zmq.POLLIN)
    poller.register(pos_sub, zmq.POLLIN)

    print("Listening... (Ctrl+C to stop)\n")
    count = 0

    while True:
        events = dict(poller.poll(timeout=5000))

        if vel_sub in events:
            parts = vel_sub.recv_multipart()
            msg = msgpack.unpackb(parts[1], raw=False)
            count += 1
            print(f"[VEL #{count:>5}] vx={msg['vx']:>8.3f}  vy={msg['vy']:>8.3f}  "
                  f"conf={msg['confidence']:.2f}  ts={msg['ts']}")

        if pos_sub in events:
            parts = pos_sub.recv_multipart()
            msg = msgpack.unpackb(parts[1], raw=False)
            count += 1
            print(f"[POS #{count:>5}] lat={msg['lat']:>11.6f}  lon={msg['lon']:>12.6f}  "
                  f"conf={msg['confidence']:.3f}  ts={msg['ts']}")

        if not events:
            print("  (no messages in last 5s)")


if __name__ == "__main__":
    main()
