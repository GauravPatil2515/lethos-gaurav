#!/usr/bin/env python3
"""
download_dem.py — Download NASA DEM 3m tiles from OpenTopography.

Usage:
    python download_dem.py --bbox 33.0 -117.5 33.5 -117.0
    python download_dem.py --bbox 33.0 -117.5 33.5 -117.0 --output-dir ../data/dem/
"""

import argparse
import os
import sys
from pathlib import Path

try:
    import requests
except ImportError:
    print("ERROR: pip install requests")
    sys.exit(1)


OPENTOPO_API = "https://portal.opentopography.org/API/globaldem"
# NASA DEM (NASADEM) — ~30m global, free, no API key needed
# For 3m SRTM GL1, use demtype=SRTMGL1 (requires API key for large areas)
DEFAULT_DEMTYPE = "NASADEM"


def download_dem(bbox: tuple, output_dir: str, demtype: str = DEFAULT_DEMTYPE, api_key: str = ""):
    """Download a DEM tile from OpenTopography."""
    south, west, north, east = bbox

    params = {
        "demtype": demtype,
        "south": south,
        "west": west,
        "north": north,
        "east": east,
        "outputFormat": "GTiff",
    }
    if api_key:
        params["API_Key"] = api_key

    print(f"Requesting DEM: {demtype}")
    print(f"  Bounding box: S={south}, W={west}, N={north}, E={east}")
    print(f"  API: {OPENTOPO_API}")

    resp = requests.get(OPENTOPO_API, params=params, stream=True, timeout=120)
    if resp.status_code != 200:
        print(f"ERROR: HTTP {resp.status_code}")
        print(resp.text[:500])
        sys.exit(1)

    os.makedirs(output_dir, exist_ok=True)
    filename = f"{demtype}_{south}_{west}_{north}_{east}.tif"
    filepath = Path(output_dir) / filename

    total = int(resp.headers.get("content-length", 0))
    downloaded = 0
    with open(filepath, "wb") as f:
        for chunk in resp.iter_content(chunk_size=1024 * 256):
            f.write(chunk)
            downloaded += len(chunk)
            if total:
                pct = downloaded / total * 100
                print(f"\r  Downloading: {pct:.1f}% ({downloaded // 1024} KB)", end="", flush=True)

    print(f"\n✓ Saved: {filepath} ({filepath.stat().st_size // 1024} KB)")

    # Print info if rasterio is available
    try:
        import rasterio
        with rasterio.open(filepath) as ds:
            print(f"  CRS: {ds.crs}")
            print(f"  Resolution: {ds.res}")
            print(f"  Bounds: {ds.bounds}")
            print(f"  Size: {ds.width}×{ds.height} pixels")
    except ImportError:
        print("  (install rasterio to see DEM metadata)")

    return filepath


def main():
    parser = argparse.ArgumentParser(description="Download DEM tiles from OpenTopography")
    parser.add_argument("--bbox", nargs=4, type=float, required=True,
                        metavar=("SOUTH", "WEST", "NORTH", "EAST"),
                        help="Bounding box: south west north east (decimal degrees)")
    parser.add_argument("--output-dir", default="../data/dem/",
                        help="Output directory for GeoTIFF (default: ../data/dem/)")
    parser.add_argument("--demtype", default=DEFAULT_DEMTYPE,
                        help=f"DEM type (default: {DEFAULT_DEMTYPE}). Options: NASADEM, SRTMGL1, SRTMGL3, COP30")
    parser.add_argument("--api-key", default=os.getenv("OPENTOPO_API_KEY", ""),
                        help="OpenTopography API key (or set OPENTOPO_API_KEY env var)")
    args = parser.parse_args()

    download_dem(tuple(args.bbox), args.output_dir, args.demtype, args.api_key)


if __name__ == "__main__":
    main()
