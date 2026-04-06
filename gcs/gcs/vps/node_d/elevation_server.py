#!/usr/bin/env python3
"""
Node D — Elevation Server

Loads a GeoTIFF DEM into memory and responds to ZMQ REQ/REP
queries with Above Ground Level (AGL) altitude.

ZMQ REP on tcp://*:5555
  Request:  msgpack {"lat": f64, "lon": f64, "baro_alt_m": f64}
  Response: msgpack {"agl_m": f64, "ground_elev_m": f64}
           or      {"error": "out_of_bounds"}
"""

import glob
import logging
import os
import sys
import time

import msgpack
import numpy as np
import rasterio
import zmq

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [NodeD] %(levelname)s %(message)s",
)
log = logging.getLogger("node_d")

DEM_PATH = os.getenv("DEM_PATH", "/data/dem/")
ZMQ_PORT = int(os.getenv("ZMQ_PORT", "5555"))


class ElevationServer:
    """Serves ground elevation lookups from a GeoTIFF DEM."""

    def __init__(self, dem_dir: str):
        tif_files = sorted(glob.glob(os.path.join(dem_dir, "*.tif")))
        if not tif_files:
            log.error("No .tif files found in %s", dem_dir)
            sys.exit(1)

        # Load the first DEM (extend to multi-file mosaic if needed)
        self.path = tif_files[0]
        log.info("Loading DEM: %s", self.path)
        self.ds = rasterio.open(self.path)
        self.band = self.ds.read(1)  # elevation band into RAM
        self.transform = self.ds.transform
        self.bounds = self.ds.bounds

        log.info("  CRS: %s", self.ds.crs)
        log.info("  Bounds: %s", self.bounds)
        log.info("  Size: %d×%d", self.ds.width, self.ds.height)
        log.info("  Resolution: %s", self.ds.res)
        log.info("  Elevation range: %.1f – %.1f m",
                 float(np.nanmin(self.band)), float(np.nanmax(self.band)))

    def query(self, lat: float, lon: float, baro_alt_m: float) -> dict:
        """Return AGL altitude for a given coordinate and barometric altitude."""
        # Check bounds
        if not (self.bounds.left <= lon <= self.bounds.right and
                self.bounds.bottom <= lat <= self.bounds.top):
            return {"error": "out_of_bounds"}

        # Convert lat/lon to pixel row/col
        row, col = self.ds.index(lon, lat)

        # Clamp to valid range
        row = max(0, min(row, self.ds.height - 1))
        col = max(0, min(col, self.ds.width - 1))

        ground_elev = float(self.band[row, col])

        # Handle nodata
        if np.isnan(ground_elev) or ground_elev < -500:
            return {"error": "nodata"}

        agl = baro_alt_m - ground_elev
        return {"agl_m": round(agl, 2), "ground_elev_m": round(ground_elev, 2)}


def main():
    server = ElevationServer(DEM_PATH)

    ctx = zmq.Context()
    sock = ctx.socket(zmq.REP)
    sock.bind(f"tcp://*:{ZMQ_PORT}")
    log.info("Listening on tcp://*:%d (REP)", ZMQ_PORT)

    query_count = 0
    t0 = time.time()

    while True:
        try:
            raw = sock.recv()
            req = msgpack.unpackb(raw, raw=False)

            lat = float(req["lat"])
            lon = float(req["lon"])
            baro = float(req.get("baro_alt_m", 0.0))

            result = server.query(lat, lon, baro)
            sock.send(msgpack.packb(result))

            query_count += 1
            if query_count % 100 == 0:
                elapsed = time.time() - t0
                log.info("Served %d queries (%.1f q/s)", query_count, query_count / elapsed)

        except Exception as e:
            log.error("Error processing request: %s", e)
            try:
                sock.send(msgpack.packb({"error": str(e)}))
            except Exception:
                pass


if __name__ == "__main__":
    main()
