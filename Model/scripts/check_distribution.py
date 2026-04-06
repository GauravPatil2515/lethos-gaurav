"""
check_distribution.py
─────────────────────
Analyzes the processed dataset and prints a full quality report:
  - Class distribution and instance counts
  - Object size distribution (tiny / small / medium / large)
  - Class imbalance ratio
  - Per-class size distribution
  - Warnings if targets are not met

Usage:
    python scripts/check_distribution.py --labels data/processed/labels/train
    python scripts/check_distribution.py --labels data/processed/labels/val
"""

import argparse
import glob
import numpy as np
from pathlib import Path
from collections import defaultdict


CLASS_NAMES = {0: "person", 1: "vehicle", 2: "motorcycle"}

# Target distributions
TARGET_SIZE_DIST = {
    "tiny   (<16px at 640)":   (0.00, 0.25),   # (min%, max%)
    "small  (16–32px at 640)": (0.25, 0.45),
    "medium (32–64px at 640)": (0.20, 0.40),
    "large  (>64px at 640)":   (0.05, 0.20),
}

TARGET_INSTANCE_MIN = {
    0: 10000,   # person
    1: 25000,   # vehicle
    2: 5000,    # motorcycle
}

IMGSZ = 640.0   # reference image size for pixel height calculation


def analyze(label_dir: Path):
    txt_files = list(label_dir.rglob("*.txt"))
    if not txt_files:
        print(f"[ERROR] No .txt files found in {label_dir}")
        return

    print(f"\nAnalyzing {len(txt_files)} label files in: {label_dir}")
    print("─" * 60)

    class_counts   = defaultdict(int)
    sizes_all      = []
    sizes_per_class = defaultdict(list)
    empty_files    = 0
    total_anns     = 0

    for f in txt_files:
        file_anns = 0
        with open(f, "r") as fh:
            for line in fh:
                parts = line.strip().split()
                if len(parts) < 5:
                    continue
                cls = int(parts[0])
                h   = float(parts[4])       # normalized height
                h_px = h * IMGSZ            # pixel height at 640

                class_counts[cls] += 1
                sizes_all.append(h_px)
                sizes_per_class[cls].append(h_px)
                file_anns += 1
                total_anns += 1

        if file_anns == 0:
            empty_files += 1

    sizes_all = np.array(sizes_all)

    # ── 1. Summary ─────────────────────────────────────────────────────────────
    print(f"\n{'CLASS INSTANCE COUNTS':─<60}")
    for cls_id, name in CLASS_NAMES.items():
        count  = class_counts[cls_id]
        target = TARGET_INSTANCE_MIN[cls_id]
        status = "✓" if count >= target else f"✗ (need {target - count:,} more)"
        print(f"  {name:<12} : {count:>8,}   target={target:>8,}   {status}")

    print(f"\n  Total annotations : {total_anns:,}")
    print(f"  Empty label files : {empty_files}  ← should be 0 after filtering")

    # ── 2. Object size distribution ────────────────────────────────────────────
    print(f"\n{'OBJECT SIZE DISTRIBUTION (all classes)':─<60}")
    n = len(sizes_all)
    if n == 0:
        print("  No annotations found.")
        return

    bins = [
        ("tiny   (<16px)",   sizes_all < 16),
        ("small  (16–32px)", (sizes_all >= 16) & (sizes_all < 32)),
        ("medium (32–64px)", (sizes_all >= 32) & (sizes_all < 64)),
        ("large  (>64px)",   sizes_all >= 64),
    ]
    for label, mask in bins:
        count = mask.sum()
        pct   = count / n * 100
        print(f"  {label:<22} : {count:>8,}  ({pct:5.1f}%)")

    # ── 3. Per-class size breakdown ────────────────────────────────────────────
    print(f"\n{'PER-CLASS SIZE BREAKDOWN':─<60}")
    for cls_id, name in CLASS_NAMES.items():
        arr = np.array(sizes_per_class[cls_id])
        if len(arr) == 0:
            print(f"  {name}: NO DATA")
            continue
        nc = len(arr)
        tiny   = (arr < 16).sum()
        small  = ((arr >= 16) & (arr < 32)).sum()
        medium = ((arr >= 32) & (arr < 64)).sum()
        large  = (arr >= 64).sum()
        print(f"  {name:<12} tiny={tiny/nc*100:5.1f}%  small={small/nc*100:5.1f}%  "
              f"medium={medium/nc*100:5.1f}%  large={large/nc*100:5.1f}%  "
              f"median_px={np.median(arr):.1f}")

    # ── 4. Class imbalance ─────────────────────────────────────────────────────
    print(f"\n{'CLASS IMBALANCE RATIO':─<60}")
    moto  = class_counts[2] if class_counts[2] > 0 else 1
    for cls_id, name in CLASS_NAMES.items():
        ratio = class_counts[cls_id] / moto
        print(f"  {name:<12} : {ratio:.1f}x motorcycle")

    vehicle_ratio = class_counts[1] / moto
    if vehicle_ratio > 5:
        print(f"\n  [WARNING] Vehicle:Motorcycle ratio = {vehicle_ratio:.1f}x")
        print(f"            Recommended cap: vehicle instances <= {moto * 3:,}")
        print(f"            Or set cls_weights: [1.0, 0.6, 2.5] in training config")

    # ── 5. Overall quality verdict ─────────────────────────────────────────────
    print(f"\n{'QUALITY VERDICT':─<60}")
    issues = 0

    if empty_files > 0:
        print(f"  [FAIL] {empty_files} empty label files — run filter_dataset.py")
        issues += 1

    for cls_id, name in CLASS_NAMES.items():
        if class_counts[cls_id] < TARGET_INSTANCE_MIN[cls_id]:
            print(f"  [FAIL] {name} instances below target "
                  f"({class_counts[cls_id]:,} / {TARGET_INSTANCE_MIN[cls_id]:,})")
            issues += 1

    tiny_pct = (sizes_all < 16).sum() / n
    if tiny_pct < 0.10:
        print(f"  [WARN] Only {tiny_pct*100:.1f}% tiny objects — model may miss high-altitude detections")
        issues += 1

    if issues == 0:
        print("  [PASS] Dataset looks good. Proceed to training.")
    else:
        print(f"\n  {issues} issue(s) found. Fix before training.")


def main():
    parser = argparse.ArgumentParser(description="Check dataset quality and distribution")
    parser.add_argument("--labels", required=True, type=Path,
                        help="Path to labels directory (e.g. data/processed/labels/train)")
    args = parser.parse_args()

    analyze(args.labels)


if __name__ == "__main__":
    main()
