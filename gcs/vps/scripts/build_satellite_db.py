#!/usr/bin/env python3
"""
build_satellite_db.py — Build FAISS index from satellite imagery.

Slices a geo-referenced satellite orthoimage into tiles, extracts
MobileNetV2 feature embeddings, and builds a FAISS index for
real-time localization (Node C).

Usage:
    python build_satellite_db.py --ortho satellite.tif
    python build_satellite_db.py --ortho satellite.tif --tile-size 256 --output-dir ../data/satellite_db/
"""

import argparse
import json
import os
import sys
import time
from pathlib import Path

import numpy as np

try:
    import rasterio
    from rasterio.windows import Window
except ImportError:
    print("ERROR: pip install rasterio"); sys.exit(1)

try:
    import faiss
except ImportError:
    print("ERROR: pip install faiss-cpu"); sys.exit(1)

try:
    from PIL import Image
except ImportError:
    print("ERROR: pip install Pillow"); sys.exit(1)

try:
    from tqdm import tqdm
except ImportError:
    tqdm = lambda x, **kw: x  # noqa: E731 — fallback no-op


def load_mobilenet():
    """Load MobileNetV2 as a feature extractor (no classification head)."""
    try:
        import tensorflow as tf
        base = tf.keras.applications.MobileNetV2(
            weights="imagenet", include_top=False, pooling="avg",
            input_shape=(224, 224, 3),
        )
        base.trainable = False
        print(f"✓ Loaded MobileNetV2 (TensorFlow) — output dim: {base.output_shape[-1]}")
        return base, "tf"
    except ImportError:
        pass

    try:
        import tflite_runtime.interpreter as tflite
        # Fallback: use a pre-downloaded tflite model
        model_path = os.getenv("MOBILENET_TFLITE", "mobilenet_v2_1.0_224_quant.tflite")
        if not os.path.exists(model_path):
            print(f"ERROR: TFLite model not found at {model_path}")
            print("  Download from: https://tfhub.dev/tensorflow/lite-model/mobilenet_v2_1.0_224_quantized/1/default/1")
            sys.exit(1)
        interp = tflite.Interpreter(model_path=model_path)
        interp.allocate_tensors()
        print(f"✓ Loaded MobileNetV2 (TFLite) from {model_path}")
        return interp, "tflite"
    except ImportError:
        print("ERROR: pip install tensorflow or tflite-runtime")
        sys.exit(1)


def extract_embedding(model, model_type: str, tile_rgb: np.ndarray) -> np.ndarray:
    """Extract a feature embedding from a 224x224 RGB tile."""
    img = Image.fromarray(tile_rgb).resize((224, 224))
    arr = np.array(img, dtype=np.float32)

    if model_type == "tf":
        import tensorflow as tf
        arr = tf.keras.applications.mobilenet_v2.preprocess_input(arr)
        arr = np.expand_dims(arr, 0)
        emb = model.predict(arr, verbose=0)[0]
    else:
        # TFLite
        input_details = model.get_input_details()
        output_details = model.get_output_details()
        # Quantized model expects uint8
        if input_details[0]["dtype"] == np.uint8:
            arr = np.array(img, dtype=np.uint8)
        arr = np.expand_dims(arr, 0)
        model.set_tensor(input_details[0]["index"], arr)
        model.invoke()
        emb = model.get_tensor(output_details[0]["index"])[0].astype(np.float32)

    # L2 normalize for cosine similarity via inner product
    norm = np.linalg.norm(emb)
    if norm > 0:
        emb /= norm
    return emb


def build_database(ortho_path: str, output_dir: str, tile_size: int = 256):
    """Slice orthoimage into tiles and build FAISS index."""
    os.makedirs(output_dir, exist_ok=True)

    print(f"Opening orthoimage: {ortho_path}")
    with rasterio.open(ortho_path) as src:
        print(f"  CRS: {src.crs}")
        print(f"  Size: {src.width}×{src.height}")
        print(f"  Bounds: {src.bounds}")
        print(f"  Tile size: {tile_size}×{tile_size} px")

        # Calculate number of tiles
        n_cols = src.width // tile_size
        n_rows = src.height // tile_size
        total_tiles = n_cols * n_rows
        print(f"  Tiles: {n_cols}×{n_rows} = {total_tiles}")

        if total_tiles == 0:
            print("ERROR: Image too small for tile size")
            sys.exit(1)

        # Load model
        model, model_type = load_mobilenet()

        embeddings = []
        metadata = []

        t0 = time.time()
        idx = 0
        for row in tqdm(range(n_rows), desc="Rows"):
            for col in range(n_cols):
                # Read tile
                window = Window(col * tile_size, row * tile_size, tile_size, tile_size)
                tile = src.read([1, 2, 3], window=window)  # RGB bands
                tile = np.moveaxis(tile, 0, -1)  # CHW → HWC

                # Skip mostly-black tiles (water, no-data)
                if tile.mean() < 10:
                    continue

                # Get geo-coordinates of tile center
                cx = col * tile_size + tile_size / 2
                cy = row * tile_size + tile_size / 2
                lon, lat = src.xy(cy, cx)  # rasterio uses (row, col) for xy

                # Extract embedding
                emb = extract_embedding(model, model_type, tile)
                embeddings.append(emb)
                metadata.append({
                    "idx": idx,
                    "lat": float(lat),
                    "lon": float(lon),
                    "row": row,
                    "col": col,
                })
                idx += 1

        elapsed = time.time() - t0
        print(f"\n✓ Extracted {len(embeddings)} embeddings in {elapsed:.1f}s")
        print(f"  ({elapsed / max(len(embeddings), 1) * 1000:.1f} ms per tile)")

    if len(embeddings) == 0:
        print("ERROR: No valid tiles found")
        sys.exit(1)

    # Build FAISS index
    emb_matrix = np.array(embeddings, dtype=np.float32)
    dim = emb_matrix.shape[1]
    print(f"Building FAISS index: {len(embeddings)} vectors × {dim} dims")

    if len(embeddings) < 10000:
        # Exact search — fine for small/medium areas
        index = faiss.IndexFlatIP(dim)
    else:
        # IVF for larger databases
        nlist = min(256, len(embeddings) // 10)
        quantizer = faiss.IndexFlatIP(dim)
        index = faiss.IndexIVFFlat(quantizer, dim, nlist, faiss.METRIC_INNER_PRODUCT)
        index.train(emb_matrix)
        print(f"  Using IVF index with {nlist} clusters")

    index.add(emb_matrix)

    # Save
    index_path = Path(output_dir) / "index.faiss"
    meta_path = Path(output_dir) / "metadata.json"

    faiss.write_index(index, str(index_path))
    with open(meta_path, "w") as f:
        json.dump(metadata, f)

    print(f"✓ Saved FAISS index: {index_path} ({index_path.stat().st_size // 1024} KB)")
    print(f"✓ Saved metadata:    {meta_path} ({len(metadata)} tiles)")
    print(f"\nReady for Node C. Copy to data/satellite_db/ on the Pi.")


def main():
    parser = argparse.ArgumentParser(description="Build FAISS satellite image database")
    parser.add_argument("--ortho", required=True, help="Path to geo-referenced satellite GeoTIFF (RGB)")
    parser.add_argument("--output-dir", default="../data/satellite_db/",
                        help="Output directory (default: ../data/satellite_db/)")
    parser.add_argument("--tile-size", type=int, default=256,
                        help="Tile size in pixels (default: 256)")
    args = parser.parse_args()

    build_database(args.ortho, args.output_dir, args.tile_size)


if __name__ == "__main__":
    main()
