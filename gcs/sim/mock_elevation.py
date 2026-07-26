#!/usr/bin/env python3
"""
sim/mock_elevation.py  —  Mock Node D (elevation server) for simulation.

Responds to REQ with a fixed AGL altitude (default 100 m).
This lets node_b (optical_flow.py) call query_agl() without a real DEM file.

Usage:
    python sim/mock_elevation.py [--port 5558] [--agl 100.0]
"""

import argparse
import sys

import msgpack
import zmq


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--port", type=int,   default=5558,  help="ZMQ REP port")
    parser.add_argument("--agl",  type=float, default=100.0, help="Simulated AGL (m)")
    args = parser.parse_args()

    ctx = zmq.Context()
    rep = ctx.socket(zmq.REP)
    rep.bind(f"tcp://0.0.0.0:{args.port}")
    print(f"[mock_elevation] REP on tcp://0.0.0.0:{args.port}, AGL={args.agl}m")

    try:
        while True:
            try:
                data = rep.recv()
                req = msgpack.unpackb(data, raw=False)
                lat = req.get("lat", 0.0)
                lon = req.get("lon", 0.0)
                resp = {"agl": args.agl, "lat": lat, "lon": lon, "status": "ok"}
                rep.send(msgpack.packb(resp))
            except zmq.ZMQError as e:
                print(f"[mock_elevation] ZMQ error: {e}")
            except Exception as e:
                print(f"[mock_elevation] error: {e}")
                try:
                    rep.send(msgpack.packb({"agl": args.agl, "status": "error"}))
                except Exception:
                    pass
    except KeyboardInterrupt:
        print("[mock_elevation] stopped")
    finally:
        rep.close()
        ctx.term()


if __name__ == "__main__":
    main()
