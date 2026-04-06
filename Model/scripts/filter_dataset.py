"""
filter_dataset.py
─────────────────
Filters the processed dataset and builds the final train/val split.

Filters OUT images that have:
  - Zero annotations after remapping
  - Only large objects (all boxes > max_px_height threshold)
  - Severe motion blur (Laplacian variance below threshold)

Keeps images that have:
  - At least 1 small object (< small_threshold px height)
  - Acceptable sharpness

Usage:
    python scripts/filter_dataset.py \
        --processed  data/processed \
        --output     data/processed \
        --imgsz      640 \
        --val-split  0.15

Output:
    data/processed/images/train/   cleaned training images
    data/processed/images/val/     cleaned validation images  (VisDrone val preferred)
    data/processed/labels/train/
    data/processed/labels/val/
"""

import argparse
import random
import shutil
import cv2
import numpy as np
from pathlib import Path


# ── Thresholds ─────────────────────────────────────────────────────────────────
BLUR_THRESHOLD    = 80.0    # Laplacian variance — below this = too blurry
LARGE_ONLY_FRAC   = 0.10    # normalized bbox height — above = "large"
SMALL_OBJ_FRAC    = 0.05    # normalized bbox height — below = "small" (at 640px)
MIN_SMALL_OBJECTS = 1       # must have at least this many small objects to keep
# ───────────────────────────────────────────────────────────────────────────────


def laplacian_variance(img_path: Path) -> float:
    """Returns focus measure of image (higher = sharper)."""
    img = cv2.imread(str(img_path), cv2.IMREAD_GRAYSCALE)
    if img is None:
        return 0.0
    return cv2.Laplacian(img, cv2.CV_64F).var()


def parse_label_file(label_path: Path):
    """
    Reads YOLO format label file.
    Returns list of (class_id, cx, cy, w, h) tuples.
    """
    annotations = []
    if not label_path.exists():
        return annotations
    with open(label_path, "r") as f:
        for line in f:
            parts = line.strip().split()
            if len(parts) < 5:
                continue
            cls = int(parts[0])
            cx, cy, w, h = map(float, parts[1:5])
            annotations.append((cls, cx, cy, w, h))
    return annotations


def should_keep(img_path: Path, label_path: Path, imgsz: int) -> tuple:
    """
    Returns (keep: bool, reason: str)
    """
    # 1. Label exists and has annotations
    annotations = parse_label_file(label_path)
    if not annotations:
        return False, "no_annotations"

    # 2. Check blur
    blur_score = laplacian_variance(img_path)
    if blur_score < BLUR_THRESHOLD:
        return False, f"blur({blur_score:.1f})"

    # 3. Check object size distribution
    heights_px = [h * imgsz for (_, _, _, _, h) in annotations]

    all_large = all(h > (LARGE_ONLY_FRAC * imgsz) for h in heights_px)
    if all_large and len(annotations) > 2:
        return False, "only_large_objects"

    # 4. Must have at least 1 small object
    small_count = sum(1 for h in heights_px if h < (SMALL_OBJ_FRAC * imgsz))
    if small_count < MIN_SMALL_OBJECTS:
        return False, "no_small_objects"

    return True, "ok"


def collect_image_label_pairs(processed_dir: Path):
    """Find all image files and their corresponding label files."""
    image_exts = {".jpg", ".jpeg", ".png", ".bmp"}
    pairs = []

    # Check flat structure and nested structures
    search_dirs = [processed_dir]
    for img_file in processed_dir.rglob("*"):
        if img_file.suffix.lower() not in image_exts:
            continue
        # Skip already sorted train/val
        if "train" in img_file.parts or "val" in img_file.parts:
            continue

        # Find corresponding label file
        label_file = img_file.parent.parent / "labels" / (img_file.stem + ".txt")
        if not label_file.exists():
            # Try same directory
            label_file = img_file.with_suffix(".txt")

        pairs.append((img_file, label_file))

    return pairs


def main():
    parser = argparse.ArgumentParser(description="Filter dataset and build train/val split")
    parser.add_argument("--processed",  required=True, type=Path,
                        help="Path to processed data directory (output of remap_labels.py)")
    parser.add_argument("--output",     required=True, type=Path,
                        help="Output directory for filtered train/val split")
    parser.add_argument("--imgsz",      type=int, default=640,
                        help="Image size used to compute pixel heights (default: 640)")
    parser.add_argument("--val-split",  type=float, default=0.15,
                        help="Fraction of data for validation (default: 0.15)")
    parser.add_argument("--seed",       type=int, default=42)
    parser.add_argument("--visdrone-val", type=Path, default=None,
                        help="Optional: path to VisDrone val set to use as fixed val split")
    args = parser.parse_args()

    random.seed(args.seed)

    print(f"Scanning {args.processed} for image/label pairs...")
    pairs = collect_image_label_pairs(args.processed)
    print(f"Found {len(pairs)} image/label pairs")

    # ── Filter ─────────────────────────────────────────────────────────────────
    kept = []
    reasons = {}

    for i, (img_path, lbl_path) in enumerate(pairs):
        keep, reason = should_keep(img_path, lbl_path, args.imgsz)
        if keep:
            kept.append((img_path, lbl_path))
        else:
            reasons[reason] = reasons.get(reason, 0) + 1

        if (i + 1) % 500 == 0:
            print(f"  Processed {i+1}/{len(pairs)} — kept {len(kept)} so far")

    print(f"\nFilter results:")
    print(f"  Total input : {len(pairs)}")
    print(f"  Kept        : {len(kept)}")
    print(f"  Rejected    : {len(pairs) - len(kept)}")
    for reason, count in sorted(reasons.items(), key=lambda x: -x[1]):
        print(f"    {reason:30s}: {count}")

    # ── Train / Val split ──────────────────────────────────────────────────────
    random.shuffle(kept)

    if args.visdrone_val:
        print(f"\nUsing VisDrone val set from: {args.visdrone_val}")
        # All kept go to train; VisDrone val set is separate
        train_pairs = kept
        val_pairs = []  # populated separately from visdrone-val dir
    else:
        split_idx = int(len(kept) * (1 - args.val_split))
        train_pairs = kept[:split_idx]
        val_pairs   = kept[split_idx:]

    print(f"\nSplit:")
    print(f"  Train : {len(train_pairs)}")
    print(f"  Val   : {len(val_pairs)}")

    # ── Copy to output structure ───────────────────────────────────────────────
    def copy_pairs(pairs, split_name):
        img_out = args.output / "images" / split_name
        lbl_out = args.output / "labels" / split_name
        img_out.mkdir(parents=True, exist_ok=True)
        lbl_out.mkdir(parents=True, exist_ok=True)

        for img_path, lbl_path in pairs:
            shutil.copy2(img_path, img_out / img_path.name)
            if lbl_path.exists():
                shutil.copy2(lbl_path, lbl_out / (lbl_path.stem + ".txt"))

        print(f"  Copied {len(pairs)} pairs → {split_name}/")

    copy_pairs(train_pairs, "train")
    copy_pairs(val_pairs,   "val")

    print("\nDone. Run check_distribution.py next to verify dataset quality.")


if __name__ == "__main__":
    main()
