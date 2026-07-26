#!/usr/bin/env python3
"""
precompute_tile_features.py — Extract ORB features for all satellite tiles.

Reads the existing FAISS satellite database (built by build_satellite_db.py),
extracts ORB keypoints/descriptors from each tile image, and saves them
as .npz files for fast loading by tile_manager.py at runtime.

Must be run offline before flight.

Usage:
    python precompute_tile_features.py \\
        --ortho satellite.tif \\
        --metadata ../data/satellite_db/metadata.json \\
        --output-dir ../data/tile_features/ \\
        --tile-size 256
"""

import argparse
import json
import sys
import time
from pathlib import Path

import cv2
import numpy as np

try:
    import rasterio
    from rasterio.windows import Window
except ImportError:
    print("ERROR: pip install rasterio")
    sys.exit(1)


def main():
    parser = argparse.ArgumentParser(
        description="Pre-compute ORB features for satellite tiles"
    )
    parser.add_argument(
        "--ortho", required=True, help="Path to satellite GeoTIFF (same one used for FAISS)"
    )
    parser.add_argument(
        "--metadata", required=True, help="Path to metadata.json from build_satellite_db.py"
    )
    parser.add_argument(
        "--output-dir", default="../data/tile_features/",
        help="Output directory for .npz feature files"
    )
    parser.add_argument("--tile-size", type=int, default=256)
    parser.add_argument("--max-keypoints", type=int, default=2000)
    parser.add_argument("--detector", default="ORB", choices=["ORB", "SIFT"])
    args = parser.parse_args()

    out_dir = Path(args.output_dir)
    out_dir.mkdir(parents=True, exist_ok=True)

    # Load metadata
    with open(args.metadata) as f:
        metadata = json.load(f)
    print(f"Loaded metadata: {len(metadata)} tiles")

    # Setup detector
    if args.detector == "ORB":
        detector = cv2.ORB_create(nfeatures=args.max_keypoints)
    else:
        detector = cv2.SIFT_create(nfeatures=args.max_keypoints)

    # Open orthoimage
    src = rasterio.open(args.ortho)
    print(f"Orthoimage: {src.width}×{src.height}, CRS={src.crs}")

    n_cols = src.width // args.tile_size
    tile_size = args.tile_size
    processed = 0
    skipped = 0
    t0 = time.time()

    # Augment metadata with extra fields for tile_manager
    enhanced_metadata = []

    for entry in metadata:
        idx = entry.get("idx", processed)
        row = entry.get("row", 0)
        col = entry.get("col", 0)

        # Read tile from orthoimage
        window = Window(col * tile_size, row * tile_size, tile_size, tile_size)
        try:
            tile = src.read([1, 2, 3], window=window)
        except Exception as e:
            print(f"  Skip tile {idx}: read error: {e}")
            skipped += 1
            continue

        tile_bgr = np.moveaxis(tile, 0, -1)  # CHW → HWC (RGB)
        gray = cv2.cvtColor(tile_bgr, cv2.COLOR_RGB2GRAY)

        # Extract features
        kp, desc = detector.detectAndCompute(gray, None)

        if kp is None or desc is None:
            skipped += 1
            continue
        if len(kp) == 0:
            skipped += 1
            continue

        # Save as .npz
        kp_list = list(kp)
        kp_array = np.array(
            [(p.pt[0], p.pt[1], p.size, p.angle) for p in kp_list],
            dtype=np.float32,
        )
        feat_path = out_dir / f"tile_{idx:04d}_desc.npz"
        np.savez_compressed(feat_path, keypoints=kp_array, descriptors=desc)

        # Compute resolution at tile center
        cx = col * tile_size + tile_size / 2
        cy = row * tile_size + tile_size / 2
        lon, lat = src.xy(cy, cx)
        res_x = abs(src.transform.a)  # degrees per pixel
        res_m = res_x * 111320 * np.cos(np.radians(lat))  # approx m/px

        enhanced_metadata.append({
            "idx": idx,
            "lat": float(lat),
            "lon": float(lon),
            "row": row,
            "col": col,
            "zoom": 18,  # default, override if known
            "tile_size_px": tile_size,
            "resolution_m_per_px": round(float(res_m), 4),
            "keypoint_count": len(kp),
        })

        processed += 1
        if processed % 100 == 0:
            elapsed = time.time() - t0
            print(f"  {processed} tiles processed ({elapsed:.1f}s)")

    src.close()

    # Save enhanced metadata
    meta_out = out_dir / "metadata.json"
    with open(meta_out, "w") as f:
        json.dump(enhanced_metadata, f, indent=2)

    elapsed = time.time() - t0
    print(f"\nDone: {processed} tiles, {skipped} skipped, {elapsed:.1f}s")
    print(f"Features: {out_dir}")
    print(f"Metadata: {meta_out}")


if __name__ == "__main__":
    main()
