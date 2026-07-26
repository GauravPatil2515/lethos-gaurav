#!/usr/bin/env python3
"""
test_elevation.py — Quick test for Node D elevation server.

Sends a sample query to the ZMQ REP socket and prints the response.

Usage:
    python test_elevation.py
    python test_elevation.py --addr tcp://localhost:5555 --lat 33.2 --lon -117.3 --baro 150
"""

import argparse
import msgpack
import zmq


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--addr", default="tcp://localhost:5555")
    parser.add_argument("--lat", type=float, default=33.2)
    parser.add_argument("--lon", type=float, default=-117.3)
    parser.add_argument("--baro", type=float, default=150.0)
    args = parser.parse_args()

    ctx = zmq.Context()
    sock = ctx.socket(zmq.REQ)
    sock.setsockopt(zmq.RCVTIMEO, 3000)
    sock.connect(args.addr)

    req = {"lat": args.lat, "lon": args.lon, "baro_alt_m": args.baro}
    print(f"REQ → {req}")
    sock.send(msgpack.packb(req))

    try:
        resp = msgpack.unpackb(sock.recv(), raw=False)
        print(f"REP ← {resp}")
    except zmq.Again:
        print("ERROR: No response (timeout)")


if __name__ == "__main__":
    main()
