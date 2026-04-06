"""
prepare_visdrone.py
───────────────────
Converts VisDrone DET annotations (CSV absolute coords) to YOLO format,
remaps to unified 3-class scheme, copies images, and builds train/val split.

VisDrone CSV format per line:
    x_topleft, y_topleft, width, height, score, category_id, truncation, occlusion

Category IDs:
    0=ignored  1=pedestrian  2=people  3=bicycle  4=car  5=van
    6=truck    7=tricycle    8=awning-tricycle  9=bus  10=motor  11=others

Unified 3-class output:
    0=person  1=vehicle  2=motorcycle

Usage:
    python scripts/prepare_visdrone.py
"""

import shutil
import random
import sys
from pathlib import Path

# ── Paths ──────────────────────────────────────────────────────────────────────
ROOT        = Path(__file__).resolve().parent.parent
VISDRONE_DIR = ROOT / "data/raw/visdrone/VisDrone2019-DET-train"
OUT_DIR      = ROOT / "data/processed"
VAL_SPLIT    = 0.15          # 15% for validation
RANDOM_SEED  = 42

# ── Class mapping: VisDrone category_id → unified class ──────────────────────
#  None = discard (ignore / bicycle / tricycle / others)
VISDRONE_MAP = {
    0:  None,   # ignored region
    1:  0,      # pedestrian → person
    2:  0,      # people     → person
    3:  None,   # bicycle    → discard (rare, ambiguous)
    4:  1,      # car        → vehicle
    5:  1,      # van        → vehicle
    6:  1,      # truck      → vehicle
    7:  None,   # tricycle   → discard
    8:  None,   # awning-tricycle → discard
    9:  1,      # bus        → vehicle
    10: 2,      # motor      → motorcycle
    11: None,   # others     → discard
}


def convert_annotations(ann_dir: Path, img_dir: Path,
                         out_img_dir: Path, out_lbl_dir: Path) -> list:
    """
    Convert all VisDrone annotations.
    Returns list of stem names that have at least 1 kept annotation.
    """
    out_img_dir.mkdir(parents=True, exist_ok=True)
    out_lbl_dir.mkdir(parents=True, exist_ok=True)

    valid_stems = []
    total_kept = 0
    total_disc = 0

    ann_files = sorted(ann_dir.glob("*.txt"))
    print(f"  Found {len(ann_files)} annotation files")

    for ann_file in ann_files:
        stem = ann_file.stem

        # Find matching image
        img_file = None
        for ext in (".jpg", ".jpeg", ".png"):
            candidate = img_dir / (stem + ext)
            if candidate.exists():
                img_file = candidate
                break

        if img_file is None:
            continue

        # Read image dims
        try:
            import cv2
            img = cv2.imread(str(img_file))
            if img is None:
                continue
            H, W = img.shape[:2]
        except Exception:
            continue

        yolo_lines = []
        kept = 0
        disc = 0

        with open(ann_file) as f:
            for line in f:
                line = line.strip()
                if not line:
                    continue
                parts = line.split(",")
                if len(parts) < 6:
                    continue

                try:
                    x1, y1, w, h = int(parts[0]), int(parts[1]), int(parts[2]), int(parts[3])
                    cat_id = int(parts[5])
                except ValueError:
                    continue

                new_cls = VISDRONE_MAP.get(cat_id, None)
                if new_cls is None or w <= 0 or h <= 0:
                    disc += 1
                    continue

                # Convert to YOLO normalized xywh
                cx = (x1 + w / 2) / W
                cy = (y1 + h / 2) / H
                nw =  w / W
                nh =  h / H

                # Clamp to [0, 1]
                cx = max(0.0, min(1.0, cx))
                cy = max(0.0, min(1.0, cy))
                nw = max(0.0, min(1.0, nw))
                nh = max(0.0, min(1.0, nh))

                yolo_lines.append(f"{new_cls} {cx:.6f} {cy:.6f} {nw:.6f} {nh:.6f}")
                kept += 1

        total_kept += kept
        total_disc += disc

        if kept == 0:
            continue  # skip images with no usable objects

        # Write label file
        lbl_out = out_lbl_dir / (stem + ".txt")
        lbl_out.write_text("\n".join(yolo_lines) + "\n")

        # Copy image
        img_out = out_img_dir / img_file.name
        shutil.copy2(img_file, img_out)

        valid_stems.append(stem)

    print(f"  Annotations kept     : {total_kept}")
    print(f"  Annotations discarded: {total_disc}")
    print(f"  Valid images         : {len(valid_stems)}")
    return valid_stems


def build_split(stems: list, all_img_dir: Path, all_lbl_dir: Path,
                train_img: Path, train_lbl: Path,
                val_img: Path,   val_lbl: Path):
    """Shuffle stems and split into train / val sets."""
    random.seed(RANDOM_SEED)
    random.shuffle(stems)

    n_val   = max(1, int(len(stems) * VAL_SPLIT))
    val_set = stems[:n_val]
    trn_set = stems[n_val:]

    for dest_img, dest_lbl, split_stems in [
        (train_img, train_lbl, trn_set),
        (val_img,   val_lbl,   val_set),
    ]:
        dest_img.mkdir(parents=True, exist_ok=True)
        dest_lbl.mkdir(parents=True, exist_ok=True)
        for stem in split_stems:
            # image
            for ext in (".jpg", ".jpeg", ".png"):
                src_img = all_img_dir / (stem + ext)
                if src_img.exists():
                    shutil.copy2(src_img, dest_img / src_img.name)
                    break
            # label
            src_lbl = all_lbl_dir / (stem + ".txt")
            if src_lbl.exists():
                shutil.copy2(src_lbl, dest_lbl / (stem + ".txt"))

    print(f"\n  Train images: {len(trn_set)}")
    print(f"  Val   images: {len(val_set)}")


def main():
    print("=" * 60)
    print("  VisDrone DET → YOLO Preparation")
    print("=" * 60)

    ann_dir = VISDRONE_DIR / "annotations"
    img_dir = VISDRONE_DIR / "images"

    if not ann_dir.exists():
        print(f"[ERROR] Not found: {ann_dir}")
        print("        Make sure VisDrone2019-DET-train.zip is extracted to:")
        print(f"        {VISDRONE_DIR}")
        sys.exit(1)

    # Stage 1: convert all to a staging area
    stage_img = OUT_DIR / "_stage" / "images"
    stage_lbl = OUT_DIR / "_stage" / "labels"

    print("\n[1/2] Converting annotations ...")
    valid_stems = convert_annotations(ann_dir, img_dir, stage_img, stage_lbl)

    if not valid_stems:
        print("[ERROR] No valid annotations found. Check VISDRONE_DIR path.")
        sys.exit(1)

    # Stage 2: split into train / val
    print("\n[2/2] Building train/val split ...")
    build_split(
        stems     = valid_stems,
        all_img_dir = stage_img,
        all_lbl_dir = stage_lbl,
        train_img = OUT_DIR / "images/train",
        train_lbl = OUT_DIR / "labels/train",
        val_img   = OUT_DIR / "images/val",
        val_lbl   = OUT_DIR / "labels/val",
    )

    # Cleanup staging dir
    shutil.rmtree(OUT_DIR / "_stage", ignore_errors=True)

    print("\n" + "=" * 60)
    print("  Dataset preparation complete!")
    print(f"  Output: {OUT_DIR}")
    print("=" * 60)


if __name__ == "__main__":
    main()
