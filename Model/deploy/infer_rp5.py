#!/usr/bin/env python3
"""
Aerial detection inference script for Raspberry Pi 5 + Coral EdgeTPU.
Supports: webcam, RTSP/HTTP streams, image files, video files.

Usage:
  python infer_rp5.py --source 0              # webcam
  python infer_rp5.py --source video.mp4
  python infer_rp5.py --source image.jpg
  python infer_rp5.py --source rtsp://...
  python infer_rp5.py --source 0 --no-edgetpu  # force CPU TFLite
"""

import argparse
import time
from pathlib import Path

import cv2
import numpy as np

# ─── Model settings ────────────────────────────────────────────────────────────
CLASS_NAMES   = ["person", "vehicle", "motorcycle"]
CLASS_COLORS  = [(0, 255, 0), (255, 128, 0), (0, 128, 255)]   # BGR
INPUT_SIZE    = 416          # must match training imgsz
CONF_THRESH   = 0.30
IOU_THRESH    = 0.45
# ───────────────────────────────────────────────────────────────────────────────


def load_interpreter(model_dir: Path, use_edgetpu: bool = True):
    """Load TFLite interpreter, preferring EdgeTPU if available."""
    edgetpu_model = model_dir / "best_int8_edgetpu.tflite"
    cpu_model     = model_dir / "best_int8.tflite"

    if use_edgetpu and edgetpu_model.exists():
        try:
            from pycoral.utils.edgetpu import make_interpreter
            interp = make_interpreter(str(edgetpu_model))
            interp.allocate_tensors()
            print(f"[INFO] EdgeTPU model loaded: {edgetpu_model}")
            return interp, True
        except Exception as e:
            print(f"[WARN] EdgeTPU load failed ({e}), falling back to CPU TFLite.")

    # CPU TFLite fallback
    try:
        import tflite_runtime.interpreter as tflite
    except ImportError:
        import tensorflow.lite as tflite  # type: ignore

    model_path = cpu_model if cpu_model.exists() else edgetpu_model
    if not model_path.exists():
        raise FileNotFoundError(f"No TFLite model found in {model_dir}")

    interp = tflite.Interpreter(model_path=str(model_path))
    interp.allocate_tensors()
    print(f"[INFO] CPU TFLite model loaded: {model_path}")
    return interp, False


def preprocess(frame: np.ndarray, input_size: int, input_dtype):
    """Letterbox resize + normalise to match training preprocessing."""
    h, w = frame.shape[:2]
    scale = input_size / max(h, w)
    new_w, new_h = int(w * scale), int(h * scale)
    resized = cv2.resize(frame, (new_w, new_h), interpolation=cv2.INTER_LINEAR)

    # Pad to square
    canvas = np.full((input_size, input_size, 3), 114, dtype=np.uint8)
    pad_top  = (input_size - new_h) // 2
    pad_left = (input_size - new_w) // 2
    canvas[pad_top:pad_top + new_h, pad_left:pad_left + new_w] = resized

    # Normalise
    img = canvas.astype(np.float32) / 255.0

    if input_dtype == np.int8:
        img = (img * 255 - 128).clip(-128, 127).astype(np.int8)
    elif input_dtype == np.uint8:
        img = (img * 255).clip(0, 255).astype(np.uint8)

    img = np.expand_dims(img, axis=0)  # (1, H, W, 3)
    return img, scale, pad_top, pad_left


def postprocess(output: np.ndarray, scale: float, pad_top: int, pad_left: int,
                orig_h: int, orig_w: int,
                conf_thresh: float, iou_thresh: float,
                output_scale: float = 1.0, output_zero_point: int = 0):
    """
    Decode YOLOv8 TFLite output tensor.

    YOLOv8 TFLite output shape: (1, 7, 3549)  →  transpose to (3549, 7)
      Columns 0-3 : cx, cy, w, h  (normalised 0-1)
      Columns 4+  : class scores (raw logits or probabilities)
    """
    pred = output[0]                       # (7, 3549) or (3549, 7)
    if pred.shape[0] < pred.shape[1]:
        pred = pred.T                      # → (3549, 7)

    # Dequantise if INT8
    if pred.dtype in (np.int8, np.uint8):
        pred = (pred.astype(np.float32) - output_zero_point) * output_scale

    boxes_nxywh = pred[:, :4]
    class_scores = pred[:, 4:]

    # Class with max confidence per anchor
    class_ids = np.argmax(class_scores, axis=1)
    confidences = class_scores[np.arange(len(class_scores)), class_ids]

    # Filter by confidence
    mask = confidences >= conf_thresh
    if not mask.any():
        return [], [], []

    boxes_nxywh = boxes_nxywh[mask]
    confidences  = confidences[mask]
    class_ids    = class_ids[mask]

    # Convert normalised cx,cy,w,h → pixel x1,y1,x2,y2 in padded space
    cx, cy, bw, bh = boxes_nxywh[:, 0], boxes_nxywh[:, 1], \
                     boxes_nxywh[:, 2], boxes_nxywh[:, 3]
    size = INPUT_SIZE
    x1 = (cx - bw / 2) * size
    y1 = (cy - bh / 2) * size
    x2 = (cx + bw / 2) * size
    y2 = (cy + bh / 2) * size

    # Unpad
    x1 = (x1 - pad_left) / scale
    y1 = (y1 - pad_top)  / scale
    x2 = (x2 - pad_left) / scale
    y2 = (y2 - pad_top)  / scale

    # Clip to frame
    x1 = np.clip(x1, 0, orig_w)
    y1 = np.clip(y1, 0, orig_h)
    x2 = np.clip(x2, 0, orig_w)
    y2 = np.clip(y2, 0, orig_h)

    # NMS per class
    boxes_xyxy = np.stack([x1, y1, x2, y2], axis=1)
    boxes_xywh = np.stack([x1, y1, x2 - x1, y2 - y1], axis=1)

    indices = cv2.dnn.NMSBoxes(
        boxes_xywh.tolist(), confidences.tolist(), conf_thresh, iou_thresh
    )
    if len(indices) == 0:
        return [], [], []

    indices = indices.flatten()
    return (boxes_xyxy[indices].tolist(),
            confidences[indices].tolist(),
            class_ids[indices].tolist())


def draw_detections(frame, boxes, scores, class_ids):
    for box, score, cid in zip(boxes, scores, class_ids):
        x1, y1, x2, y2 = map(int, box)
        color = CLASS_COLORS[cid % len(CLASS_COLORS)]
        label = f"{CLASS_NAMES[cid]} {score:.2f}"
        cv2.rectangle(frame, (x1, y1), (x2, y2), color, 2)
        (lw, lh), _ = cv2.getTextSize(label, cv2.FONT_HERSHEY_SIMPLEX, 0.5, 1)
        cv2.rectangle(frame, (x1, y1 - lh - 4), (x1 + lw, y1), color, -1)
        cv2.putText(frame, label, (x1, y1 - 2),
                    cv2.FONT_HERSHEY_SIMPLEX, 0.5, (255, 255, 255), 1)
    return frame


def run(args):
    model_dir = Path(args.model_dir)
    interp, on_edgetpu = load_interpreter(model_dir, not args.no_edgetpu)

    in_details  = interp.get_input_details()[0]
    out_details = interp.get_output_details()[0]

    input_dtype = in_details["dtype"]
    out_quant   = out_details.get("quantization", (1.0, 0))
    out_scale, out_zp = (out_quant[0], out_quant[1]) if out_quant[0] != 0 else (1.0, 0)

    backend = "EdgeTPU" if on_edgetpu else "CPU TFLite"
    print(f"[INFO] Running on: {backend}")
    print(f"[INFO] Input dtype: {input_dtype}  |  Output quant: scale={out_scale:.6f} zp={out_zp}")

    # Open source
    src = args.source
    if src.isdigit():
        src = int(src)
    cap = cv2.VideoCapture(src)
    if not cap.isOpened():
        raise IOError(f"Cannot open source: {args.source}")

    fps_timer = time.time()
    frame_count = 0

    while True:
        ret, frame = cap.read()
        if not ret:
            break

        h, w = frame.shape[:2]
        t0 = time.perf_counter()

        # Pre-process
        blob, scale, pad_top, pad_left = preprocess(frame, INPUT_SIZE, input_dtype)

        # Inference
        interp.set_tensor(in_details["index"], blob)
        interp.invoke()
        output = interp.get_tensor(out_details["index"])

        # Post-process
        boxes, scores, class_ids = postprocess(
            output, scale, pad_top, pad_left, h, w,
            CONF_THRESH, IOU_THRESH, out_scale, out_zp
        )

        t1 = time.perf_counter()
        inf_ms = (t1 - t0) * 1000

        # FPS
        frame_count += 1
        elapsed = time.time() - fps_timer
        fps = frame_count / elapsed if elapsed > 0 else 0

        # Draw
        frame = draw_detections(frame, boxes, scores, class_ids)
        cv2.putText(frame, f"{backend} | {inf_ms:.1f}ms | {fps:.1f}fps",
                    (8, 22), cv2.FONT_HERSHEY_SIMPLEX, 0.6, (0, 255, 255), 2)
        cv2.putText(frame, f"Dets: {len(boxes)}",
                    (8, 46), cv2.FONT_HERSHEY_SIMPLEX, 0.6, (0, 255, 255), 2)

        if not args.no_display:
            cv2.imshow("Aerial Detection", frame)
            if cv2.waitKey(1) & 0xFF == ord("q"):
                break
        else:
            print(f"[{frame_count:05d}] inf={inf_ms:.1f}ms  fps={fps:.1f}  dets={len(boxes)}")

    cap.release()
    cv2.destroyAllWindows()
    print(f"[INFO] Done. Total frames={frame_count}, avg fps={frame_count/(time.time()-fps_timer):.1f}")


def main():
    global CONF_THRESH, IOU_THRESH
    
    ap = argparse.ArgumentParser(description="Aerial detection on RP5 + Coral EdgeTPU")
    ap.add_argument("--source",     default="0",
                    help="Webcam index (0), video path, image path, or RTSP URL")
    ap.add_argument("--model-dir",  default=str(Path(__file__).parent),
                    help="Directory containing the TFLite model files")
    ap.add_argument("--conf",       type=float, default=CONF_THRESH,
                    help="Confidence threshold")
    ap.add_argument("--iou",        type=float, default=IOU_THRESH,
                    help="NMS IOU threshold")
    ap.add_argument("--no-edgetpu", action="store_true",
                    help="Disable EdgeTPU, run on CPU TFLite only")
    ap.add_argument("--no-display", action="store_true",
                    help="Headless mode (no cv2.imshow)")
    args = ap.parse_args()

    CONF_THRESH = args.conf
    IOU_THRESH  = args.iou

    run(args)


if __name__ == "__main__":
    main()
