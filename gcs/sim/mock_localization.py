#!/usr/bin/env python3
"""
sim/mock_localization.py  —  Mock Node C (GPS place recognition) for simulation.

Publishes slowly drifting lat/lon positions on ZMQ PUB topic "pos".
This replaces node_c/localization.py so the full pipeline can run
without FAISS, TFLite, or a Coral TPU.

Usage:
    python sim/mock_localization.py [--port 5557] [--lat 37.7749] [--lon -122.4194]
"""

import argparse
import sys
import time

import msgpack
import zmq

HZ = 5  # publish rate


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--port", type=int,   default=5557)
    parser.add_argument("--lat",  type=float, default=37.7749)
    parser.add_argument("--lon",  type=float, default=-122.4194)
    parser.add_argument("--hz",   type=float, default=HZ)
    args = parser.parse_args()

    ctx = zmq.Context()
    pub = ctx.socket(zmq.PUB)
    pub.bind(f"tcp://0.0.0.0:{args.port}")
    print(f"[mock_loc] PUB on tcp://0.0.0.0:{args.port} @ {args.hz:.0f} Hz")

    interval = 1.0 / args.hz
    count = 0
    lat, lon = args.lat, args.lon

    try:
        while True:
            t0 = time.monotonic()
            # Simulate slow autonomous drift (as if plane is flying)
            lat += 0.00002
            lon += 0.00001
            msg = {
                "lat": lat,
                "lon": lon,
                "confidence": 0.75,
                "ts": int(time.time() * 1_000_000),
            }
            pub.send_multipart([b"pos", msgpack.packb(msg)])
            count += 1
            if count % int(args.hz * 10) == 1:
                print(f"[mock_loc] {count}: lat={lat:.6f} lon={lon:.6f}")
            elapsed = time.monotonic() - t0
            if elapsed < interval:
                time.sleep(interval - elapsed)
    except KeyboardInterrupt:
        print(f"[mock_loc] stopped after {count} msgs")
    finally:
        pub.close()
        ctx.term()


if __name__ == "__main__":
    main()
