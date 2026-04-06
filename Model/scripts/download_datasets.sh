#!/usr/bin/env bash
# download_datasets.sh
# ─────────────────────
# Downloads all required aerial datasets to data/raw/
#
# Usage:
#   chmod +x scripts/download_datasets.sh
#   ./scripts/download_datasets.sh
#
# Datasets:
#   1. VisDrone2019-DET  (~2GB)   — primary aerial dataset
#   2. AU-AIR            (~1.5GB) — person + motorbike
#   3. Stanford Drone    (~2.5GB) — pedestrian + vehicle
#   (UAVDT requires manual download — see note below)

set -e

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
ROOT_DIR="$(dirname "$SCRIPT_DIR")"
RAW_DIR="$ROOT_DIR/data/raw"

echo "========================================"
echo "  Aerial Dataset Downloader"
echo "  Target: $RAW_DIR"
echo "========================================"

# ── Helper ───────────────────────────────────────────────────────────────────
check_tool() {
    if ! command -v "$1" &>/dev/null; then
        echo "[ERROR] '$1' is required but not installed."
        echo "        Install: sudo apt install $1"
        exit 1
    fi
}

check_tool wget
check_tool unzip

# ── 1. VisDrone 2019 Detection ────────────────────────────────────────────────
echo ""
echo "[1/3] VisDrone2019-DET"
echo "----------------------------------------"
VISDRONE_DIR="$RAW_DIR/visdrone"
mkdir -p "$VISDRONE_DIR"

# VisDrone is hosted on Google Drive — use gdown
if ! python3 -c "import gdown" 2>/dev/null; then
    echo "  Installing gdown for Google Drive downloads..."
    pip install gdown -q
fi

cd "$VISDRONE_DIR"

if [ ! -f "VisDrone2019-DET-train.zip" ]; then
    echo "  Downloading VisDrone train split..."
    # Official VisDrone 2019 DET train set
    gdown --fuzzy "https://drive.google.com/file/d/1a2oHjcEcwXP3oUPut9yAZSMErBzOQ0ia/view" \
          -O VisDrone2019-DET-train.zip || \
    echo "  [WARN] Google Drive link may have changed."
    echo "         Manual download: https://github.com/VisDrone/VisDrone-Dataset"
else
    echo "  VisDrone train zip already exists, skipping download."
fi

if [ ! -f "VisDrone2019-DET-val.zip" ]; then
    echo "  Downloading VisDrone val split..."
    gdown --fuzzy "https://drive.google.com/file/d/1bxK5zgLn0_L8x276eKkuYA_FzwCIjb59/view" \
          -O VisDrone2019-DET-val.zip || \
    echo "  [WARN] Manual download: https://github.com/VisDrone/VisDrone-Dataset"
else
    echo "  VisDrone val zip already exists, skipping download."
fi

# Extract if zips exist
for zip_file in VisDrone2019-DET-train.zip VisDrone2019-DET-val.zip; do
    if [ -f "$zip_file" ]; then
        echo "  Extracting $zip_file..."
        unzip -q "$zip_file" -d "$(basename $zip_file .zip)" && rm "$zip_file"
    fi
done

cd "$ROOT_DIR"

# ── 2. AU-AIR ─────────────────────────────────────────────────────────────────
echo ""
echo "[2/3] AU-AIR Dataset"
echo "----------------------------------------"
AUAIR_DIR="$RAW_DIR/au-air"
mkdir -p "$AUAIR_DIR"
cd "$AUAIR_DIR"

if [ ! -d "auair_dataset" ]; then
    echo "  Downloading AU-AIR..."
    # AU-AIR official release
    wget -q --show-progress \
         "https://github.com/bozcani/auairdataset/releases/download/v1.0/auair_dataset.zip" \
         -O auair_dataset.zip || \
    echo "  [WARN] AU-AIR download failed."
    echo "         Manual: https://github.com/bozcani/auairdataset"

    if [ -f "auair_dataset.zip" ]; then
        echo "  Extracting..."
        unzip -q auair_dataset.zip && rm auair_dataset.zip
    fi
else
    echo "  AU-AIR already downloaded."
fi

cd "$ROOT_DIR"

# ── 3. Stanford Drone Dataset ─────────────────────────────────────────────────
echo ""
echo "[3/3] Stanford Drone Dataset"
echo "----------------------------------------"
STANFORD_DIR="$RAW_DIR/stanford"
mkdir -p "$STANFORD_DIR"
cd "$STANFORD_DIR"

if [ ! -d "annotations" ]; then
    echo "  Downloading Stanford Drone annotations..."
    wget -q --show-progress \
         "https://web.stanford.edu/~alahi/downloads/annotations.zip" \
         -O annotations.zip || \
    echo "  [WARN] Stanford annotations download failed."

    if [ -f "annotations.zip" ]; then
        unzip -q annotations.zip && rm annotations.zip
    fi
else
    echo "  Stanford annotations already downloaded."
fi

if [ ! -d "videos" ]; then
    echo "  Downloading Stanford Drone videos (~2GB)..."
    wget -q --show-progress \
         "https://web.stanford.edu/~alahi/downloads/videos.zip" \
         -O videos.zip || \
    echo "  [WARN] Stanford video download failed."
    echo "         Manual: https://cvgl.stanford.edu/projects/uav_data/"

    if [ -f "videos.zip" ]; then
        unzip -q videos.zip && rm videos.zip
    fi
else
    echo "  Stanford videos already downloaded."
fi

cd "$ROOT_DIR"

# ── 4. UAVDT (manual) ─────────────────────────────────────────────────────────
echo ""
echo "========================================"
echo "  UAVDT — MANUAL DOWNLOAD REQUIRED"
echo "========================================"
echo ""
echo "  UAVDT requires manual registration at:"
echo "  https://sites.google.com/view/grli-uavdt/%E9%A6%96%E9%A1%B5"
echo ""
echo "  After downloading, extract to:"
echo "  $RAW_DIR/uavdt/"
echo ""
echo "  Expected structure:"
echo "  data/raw/uavdt/"
echo "  ├── UAV-benchmark-M/     (videos/frames)"
echo "  └── UAV-benchmark-MOTDT/ (annotations)"
echo ""

# ── Summary ───────────────────────────────────────────────────────────────────
echo "========================================"
echo "  Download complete."
echo ""
echo "  Next steps:"
echo "  1. Place UAVDT manually in data/raw/uavdt/"
echo "  2. Run label remapping:"
echo "     python scripts/remap_labels.py --source visdrone --input data/raw/visdrone --output data/processed"
echo "     python scripts/remap_labels.py --source au-air   --input data/raw/au-air   --output data/processed"
echo "     python scripts/remap_labels.py --source stanford --input data/raw/stanford --output data/processed"
echo "  3. Run filtering:"
echo "     python scripts/filter_dataset.py --processed data/processed --output data/processed"
echo "  4. Check distribution:"
echo "     python scripts/check_distribution.py --labels data/processed/labels/train"
echo "========================================"
