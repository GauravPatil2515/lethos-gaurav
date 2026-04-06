# Aerial Object Detection — YOLOv8n on Raspberry Pi 5 + Coral EdgeTPU

This project trains a YOLOv8n model for aerial object detection (person, vehicle, motorcycle) using the VisDrone DET-2019 dataset, then exports it for inference on Raspberry Pi 5 with Coral EdgeTPU acceleration.

## Project Structure

```
├── artifacts/               # Non-runtime artifacts (clean root)
│   ├── calibration/         # Calibration helper arrays
│   ├── packages/            # Generated tar/zip deployment bundles
│   └── weights/             # Local starter/reference .pt weights
├── configs/                 # Training and dataset configs
│   ├── aerial_det.yaml      # Dataset config (paths, classes)
│   ├── train_phase1.yaml    # Phase 1 training config (80 epochs)
│   └── train_phase2.yaml    # Phase 2 finetuning config (25 epochs)
├── data/                    # Dataset directory
│   ├── raw/                 # Downloaded raw datasets (VisDrone/UAVDT/AU-AIR/...)
│   ├── calibration/         # Calibration images used for INT8 export
│   └── processed/           # Prepared YOLO data (train/val splits)
├── deploy/                  # Deployment package for RP5
│   ├── best_int8_edgetpu.tflite    # EdgeTPU model (4.3 MB)
│   ├── best_int8.tflite            # CPU INT8 fallback (3.1 MB)
│   ├── infer_rp5.py                # Inference script
│   ├── requirements_rp5.txt        # RP5 installation guide
│   └── README_deploy.md            # Deployment instructions
├── runs/                    # Training outputs
│   └── detect/              # YOLO training runs
│       ├── phase1/          # Phase 1 results (best.pt: mAP50=0.401)
│       └── phase2/          # Phase 2 results (mAP50=0.398)
├── scripts/                 # Utility scripts
│   ├── prepare_visdrone.py  # Convert VisDrone CSV → YOLO format
│   ├── train.py             # Training script with auto-resume
│   └── export_edgetpu.py    # Export to TFLite/EdgeTPU
└── README.md                # This file
```

## Model Performance

| Phase | Epochs | mAP50 | mAP50-95 | Person R | Vehicle R | Motorcycle R |
|-------|--------|-------|----------|----------|-----------|--------------|
| Phase 1 | 80 | 0.401 | 0.192 | 0.297 | 0.649 | 0.215 |
| Phase 2 | 25 | 0.398 | 0.192 | 0.297 | 0.649 | 0.200 |

- **Best model:** `runs/detect/phase1/weights/best.pt` (18 MB YOLOv8n)
- **EdgeTPU ops:** 237/255 (93%) on Coral TPU, 18 ops on RP5 CPU

## Quick Start

### 1. Environment Setup

```bash
# Clone or download this repo
cd "/home/gaurav/Desktop/gaurav code /Project/lethos-ai/Model"

# Create virtual environment
python -m venv .venv
source .venv/bin/activate

# Install dependencies
pip install ultralytics tensorflow numpy opencv-python
```

### 2. Data Preparation

```bash
# Download VisDrone DET-2019 dataset to data/raw/
# Extract and place in data/raw/visdrone-det-2019/

# Prepare data (convert CSV → YOLO format)
python scripts/prepare_visdrone.py
```

### 3. Training

```bash
# Phase 1: Base training
python scripts/train.py --phase 1

# Phase 2: Finetuning (optional)
python scripts/train.py --phase 2
```

### 4. Export for EdgeTPU

```bash
python scripts/export_edgetpu.py
```

### 5. Deploy to Raspberry Pi 5

See [deploy/README_deploy.md](deploy/README_deploy.md) for full deployment instructions.

## Multi-Model Comparison (Recommended Next Step)

Train multiple model variants and auto-generate a leaderboard.

### 1) Configure sweep

Edit [experiments/model_sweep.yaml](experiments/model_sweep.yaml):
- baseline: `yolov8n`
- higher capacity: `yolov8s`, `yolov8m`
- resolution variant: `yolov8n` with larger `imgsz`

### 2) Run sweep

```bash
python scripts/run_model_sweep.py --config experiments/model_sweep.yaml
```

Run only selected variants:

```bash
python scripts/run_model_sweep.py --config experiments/model_sweep.yaml \
	--only yolo8n_baseline yolo8s_capacity
```

### 3) Build comparison report

```bash
python scripts/summarize_experiments.py --project runs/experiments
```

Generated outputs:
- `artifacts/reports/experiment_leaderboard.csv`
- `artifacts/reports/experiment_leaderboard.md`

## Requirements

- **Training:** Python 3.8+, PyTorch 2.0+, CUDA GPU (6GB+ VRAM)
- **Export:** TensorFlow 2.13+, Coral EdgeTPU compiler v16
- **Inference:** Raspberry Pi 5 + Coral USB Accelerator

## Key Scripts

| Script | Purpose |
|--------|---------|
| `scripts/prepare_visdrone.py` | Converts VisDrone annotations to YOLO format |
| `scripts/train.py` | Runs training with auto-resume on crashes |
| `scripts/export_edgetpu.py` | Exports best.pt → TFLite → EdgeTPU |
| `deploy/infer_rp5.py` | Runs inference on RP5 (webcam/video/RTSP) |

## Dataset

- **Source:** VisDrone DET-2019 (UAV/drone footage)
- **Classes:** person, vehicle, motorcycle (3 classes)
- **Images:** 6471 total → 5501 train, 970 val
- **Annotations:** 324,666 bounding boxes

## Training Details

- **Model:** YOLOv8n (nano, fastest variant)
- **Input size:** 416×416 (balanced speed/accuracy)
- **Batch size:** 8 (RTX 3050 6GB limit)
- **Optimizer:** SGD with momentum
- **Augmentation:** Mosaic, mixup, HSV shifts
- **Hardware:** RTX 3050 Laptop GPU (6GB VRAM)

## Export & Quantization

- **Format:** TFLite INT8 + EdgeTPU compiled
- **Calibration:** Representative dataset from VisDrone val set
- **EdgeTPU coverage:** 93% ops (backbone/neck on TPU, head on CPU)
- **Performance:** ~30-60 FPS on Coral USB (depending on scene complexity)

## Troubleshooting

### Training Issues
- **CUDA OOM:** Reduce batch size in config YAMLs
- **Resume failed:** Check `runs/detect/phase*/weights/last.pt` exists

### Export Issues
- **INT8 not working:** Ensure `data` arg points to valid YAML with val images
- **EdgeTPU 0 ops:** YOLOv8 architecture limitation; use EfficientDet-Lite0 for 100% TPU coverage

### Deployment Issues
- **Coral not detected:** `lsusb` should show "Global Unichip Corp."
- **Import errors:** Install `pycoral` via apt, not pip
- **Slow inference:** Check if EdgeTPU is being used (vs CPU fallback)

## License

This project uses the VisDrone dataset (CC BY-NC-SA 4.0) and YOLOv8 (AGPL-3.0).

## References

- [VisDrone Dataset](https://github.com/VisDrone/VisDrone-Dataset)
- [Ultralytics YOLOv8](https://github.com/ultralytics/ultralytics)
- [Coral EdgeTPU](https://coral.ai/docs/edgetpu/)
- [Raspberry Pi 5](https://www.raspberrypi.com/products/raspberry-pi-5/)