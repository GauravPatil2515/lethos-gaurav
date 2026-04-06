# Aerial Detection — Deployment Guide (Raspberry Pi 5 + Coral EdgeTPU)

## Files

| File | Description |
|------|-------------|
| `best_int8_edgetpu.tflite` | EdgeTPU-compiled INT8 model (runs on Coral TPU) |
| `best_int8.tflite` | INT8 TFLite fallback (CPU inference on RP5) |
| `infer_rp5.py` | Inference script (auto-selects EdgeTPU or CPU) |
| `requirements_rp5.txt` | Installation instructions |

## Model Info

| Attribute | Value |
|-----------|-------|
| Architecture | YOLOv8n |
| Input size | 416 × 416 |
| Classes | person, vehicle, motorcycle |
| Training data | VisDrone DET-2019 |
| mAP50 | 0.401 |
| mAP50-95 | 0.192 |

---

## Setup on Raspberry Pi 5

### 1. Install Coral EdgeTPU runtime

```bash
echo "deb https://packages.cloud.google.com/apt coral-edgetpu-stable main" \
  | sudo tee /etc/apt/sources.list.d/coral-edgetpu.list
curl https://packages.cloud.google.com/apt/doc/apt-key.gpg | sudo apt-key add -
sudo apt-get update
sudo apt-get install -y libedgetpu1-std python3-pycoral
```

> Use `libedgetpu1-max` instead for maximum performance (more heat/power).

### 2. Install Python dependencies

```bash
pip install tflite-runtime numpy "opencv-python-headless>=4.8"
```

### 3. Copy deploy folder to RP5

```bash
scp -r deploy/ pi@<PI_IP>:~/lethos-ai/
```

---

## Running Inference

```bash
cd ~/lethos-ai/deploy

# Webcam (default)
python infer_rp5.py --source 0

# Video file
python infer_rp5.py --source flight.mp4

# RTSP stream
python infer_rp5.py --source rtsp://192.168.1.100:8554/stream

# Force CPU-only (no EdgeTPU)
python infer_rp5.py --source 0 --no-edgetpu

# Headless / SSH session
python infer_rp5.py --source video.mp4 --no-display
```

### Options

| Flag | Default | Description |
|------|---------|-------------|
| `--source` | `0` | Input: webcam index, file path, or RTSP URL |
| `--conf` | `0.30` | Confidence threshold |
| `--iou` | `0.45` | NMS IOU threshold |
| `--no-edgetpu` | off | Disable EdgeTPU, run on CPU TFLite |
| `--no-display` | off | Headless mode (print stats, no window) |
| `--model-dir` | `.` | Directory containing the `.tflite` files |

---

## Expected Performance

| Backend | Device | ~FPS (416×416) | Notes |
|---------|--------|----------------|-------|
| Coral EdgeTPU (93% ops quantized) | USB Accelerator | 30–60 fps | Backbone/neck on TPU, head on CPU |
| Coral EdgeTPU (partial — ops on CPU) | USB Accelerator | 5–15 fps | If quantization failed |
| CPU TFLite (INT8) | RP5 (4-core A76) | 8–15 fps | Good fallback performance |
| CPU TFLite (FP32) | RP5 (4-core A76) | 3–8 fps | Slower, higher precision |

> **Note:** This model achieves 93% EdgeTPU op coverage. If `best_int8_edgetpu.log` shows "unsupported data type" for all ops, the model is running fully on RP5 CPU via TFLite delegate — still functional, but without EdgeTPU acceleration. See *Troubleshooting* below.

---

## Troubleshooting

### EdgeTPU showing 0 ops (all ops on CPU)

This happens when YOLOv8's MUL/SIGMOID ops aren't supported in INT8 by the EdgeTPU compiler.

**Option A — Accept CPU TFLite.** RP5's Cortex-A76 runs INT8 TFLite at 8–15 FPS.  
That's sufficient for many drone/aerial use cases.

**Option B — Retrain with EfficientDet-Lite0.**  
EfficientDet-Lite0 is designed for EdgeTPU and achieves 60+ FPS on Coral:
```bash
# Use TF Model Garden or AutoML for EfficientDet-Lite0 training
```

**Option C — Use NCNN on RP5 CPU** (no EdgeTPU needed, ~15–20 FPS):
```bash
pip install ultralytics
yolo export model=best.pt format=ncnn imgsz=416
```

### pycoral ImportError

```bash
# If pip version needed:
pip install pycoral  # requires libedgetpu to be installed first
```

### cv2 display not working over SSH

```bash
python infer_rp5.py --source video.mp4 --no-display
```
