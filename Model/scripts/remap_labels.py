"""
remap_labels.py
───────────────
Converts dataset-specific class IDs to the unified 3-class scheme:
    0 = person
    1 = vehicle
    2 = motorcycle

Supports: VisDrone, UAVDT, AU-AIR, Stanford Drone Dataset

Usage:
    python scripts/remap_labels.py --source visdrone --input data/raw/visdrone --output data/processed
    python scripts/remap_labels.py --source uavdt    --input data/raw/uavdt    --output data/processed
    python scripts/remap_labels.py --source au-air   --input data/raw/au-air   --output data/processed
    python scripts/remap_labels.py --source stanford  --input data/raw/stanford  --output data/processed
"""

import argparse
import os
import shutil
from pathlib import Path

# ── Class mapping tables ───────────────────────────────────────────────────────
# Value = target class (0=person, 1=vehicle, 2=motorcycle), None = discard

VISDRONE_MAP = {
    # VisDrone original class IDs (0-indexed after ignoring class 0 = ignored region)
    # VisDrone annotations: 0=ignored, 1=pedestrian, 2=people, 3=bicycle,
    #                       4=car, 5=van, 6=truck, 7=tricycle, 8=awning-tricycle,
    #                       9=bus, 10=motor, 11=others
    0:  None,   # ignored region
    1:  0,      # pedestrian      → person
    2:  0,      # people          → person
    3:  None,   # bicycle         → discard (not in our classes)
    4:  1,      # car             → vehicle
    5:  1,      # van             → vehicle
    6:  1,      # truck           → vehicle
    7:  2,      # tricycle        → motorcycle (motorized 3-wheel)
    8:  None,   # awning-tricycle → discard (stationary vendor stall)
    9:  1,      # bus             → vehicle
    10: 2,      # motor           → motorcycle
    11: None,   # others          → discard
}

UAVDT_MAP = {
    # UAVDT original: 1=car, 2=truck, 3=bus (1-indexed in their format)
    # We convert to 0-indexed here
    0: 1,   # car   → vehicle
    1: 1,   # truck → vehicle
    2: 1,   # bus   → vehicle
}

AUAIR_MAP = {
    # AU-AIR original: 0=human, 1=car, 2=truck, 3=van,
    #                  4=motorbike, 5=bicycle, 6=bus
    0: 0,   # human     → person
    1: 1,   # car       → vehicle
    2: 1,   # truck     → vehicle
    3: 1,   # van       → vehicle
    4: 2,   # motorbike → motorcycle
    5: None,# bicycle   → discard
    6: 1,   # bus       → vehicle
}

STANFORD_MAP = {
    # Stanford Drone: 0=pedestrian, 1=biker, 2=skater, 3=cart, 4=car, 5=bus
    0: 0,   # pedestrian → person
    1: 2,   # biker      → motorcycle (bicycle rider, use carefully)
    2: None,# skater     → discard
    3: None,# cart       → discard
    4: 1,   # car        → vehicle
    5: 1,   # bus        → vehicle
}

SOURCE_MAPS = {
    "visdrone": VISDRONE_MAP,
    "uavdt":    UAVDT_MAP,
    "au-air":   AUAIR_MAP,
    "stanford": STANFORD_MAP,
}


def remap_label_file(src_path: Path, dst_path: Path, class_map: dict) -> tuple:
    """
    Reads a YOLO-format .txt label file, remaps class IDs, discards None-mapped
    classes, and writes the result to dst_path.

    Returns (kept, discarded) annotation counts.
    """
    kept = 0
    discarded = 0
    lines_out = []

    with open(src_path, "r") as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            parts = line.split()
            if len(parts) < 5:
                continue

            orig_cls = int(parts[0])
            new_cls = class_map.get(orig_cls, None)

            if new_cls is None:
                discarded += 1
                continue

            # Rebuild line with new class ID
            bbox = " ".join(parts[1:])
            lines_out.append(f"{new_cls} {bbox}")
            kept += 1

    # Only write file if there are remaining annotations
    if lines_out:
        dst_path.parent.mkdir(parents=True, exist_ok=True)
        with open(dst_path, "w") as f:
            f.write("\n".join(lines_out) + "\n")

    return kept, discarded


def process_dataset(source: str, input_dir: Path, output_dir: Path):
    class_map = SOURCE_MAPS[source]

    label_dirs = list(input_dir.rglob("labels"))
    if not label_dirs:
        # Flat structure — try input_dir directly
        label_dirs = [input_dir]

    total_kept = 0
    total_discarded = 0
    total_files = 0
    empty_files = 0

    for label_dir in label_dirs:
        # Mirror the directory structure under output
        rel = label_dir.relative_to(input_dir) if label_dir != input_dir else Path("labels")
        out_label_dir = output_dir / rel

        txt_files = list(label_dir.glob("*.txt"))
        for txt_file in txt_files:
            out_file = out_label_dir / txt_file.name
            kept, discarded = remap_label_file(txt_file, out_file, class_map)
            total_kept += kept
            total_discarded += discarded
            total_files += 1
            if kept == 0:
                empty_files += 1

    print(f"\n[{source.upper()}] Remapping complete")
    print(f"  Label files processed : {total_files}")
    print(f"  Annotations kept      : {total_kept}")
    print(f"  Annotations discarded : {total_discarded}")
    print(f"  Files with 0 kept ann : {empty_files}  ← these images should be removed")


def copy_images(source_name: str, input_dir: Path, output_dir: Path):
    """Copy images from raw source to processed, mirroring structure."""
    image_exts = {".jpg", ".jpeg", ".png", ".bmp"}
    copied = 0
    for img_file in input_dir.rglob("*"):
        if img_file.suffix.lower() in image_exts:
            rel = img_file.relative_to(input_dir)
            dst = output_dir / rel
            dst.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(img_file, dst)
            copied += 1
    print(f"  Images copied         : {copied}")


def main():
    parser = argparse.ArgumentParser(description="Remap dataset labels to unified 3-class scheme")
    parser.add_argument("--source",   required=True, choices=SOURCE_MAPS.keys(),
                        help="Dataset source name")
    parser.add_argument("--input",    required=True, type=Path,
                        help="Path to raw dataset directory")
    parser.add_argument("--output",   required=True, type=Path,
                        help="Path to processed output directory")
    parser.add_argument("--no-copy-images", action="store_true",
                        help="Skip copying images (labels only)")
    args = parser.parse_args()

    if not args.input.exists():
        print(f"[ERROR] Input directory not found: {args.input}")
        return

    print(f"Source  : {args.source}")
    print(f"Input   : {args.input}")
    print(f"Output  : {args.output}")

    process_dataset(args.source, args.input, args.output)

    if not args.no_copy_images:
        copy_images(args.source, args.input, args.output)

    print("\nDone. Run filter_dataset.py next to remove empty-annotation images.")


if __name__ == "__main__":
    main()
