"""
export_edgetpu.py
─────────────────
Exports a trained YOLOv8 model to TFLite INT8, then compiles it for Coral EdgeTPU.

Steps performed:
  1. Export best.pt → TFLite INT8 with representative calibration dataset
  2. Run edgetpu_compiler on the exported model
  3. Print EdgeTPU op coverage report
  4. Warn if coverage < 85%

Requirements:
    pip install ultralytics
    Install edgetpu_compiler: https://coral.ai/docs/edgetpu/compiler/

Usage:
    python scripts/export_edgetpu.py \
        --weights  runs/detect/phase2/weights/best.pt \
        --data     configs/aerial_det.yaml \
        --imgsz    416 \
        --output   deploy/
"""

import argparse
import subprocess
import shutil
import sys
from pathlib import Path


def export_tflite_int8(weights: Path, data_yaml: Path, imgsz: int, output_dir: Path):
    """Export YOLOv8 model to TFLite INT8 using calibration data from data_yaml."""
    try:
        from ultralytics import YOLO
    except ImportError:
        print("[ERROR] ultralytics not installed. Run: pip install ultralytics")
        sys.exit(1)

    print(f"\n[1/3] Loading model: {weights}")
    model = YOLO(str(weights))

    print(f"[2/3] Exporting to TFLite INT8 at {imgsz}x{imgsz}...")
    print(f"      Calibration data: {data_yaml}")
    print("      This may take 5–15 minutes depending on calibration dataset size.\n")

    exported = model.export(
        format="tflite",
        int8=True,
        data=str(data_yaml),
        imgsz=imgsz,
        nms=False,          # NMS must be off — Coral does not support it on-chip
    )

    exported_path = Path(exported) if exported else None
    if exported_path is None or not exported_path.exists():
        # Ultralytics may return the path or save alongside the weights
        # Search for generated tflite file
        candidates = list(weights.parent.glob("*full_integer_quant*.tflite"))
        if not candidates:
            candidates = list(weights.parent.glob("*.tflite"))
        if not candidates:
            print("[ERROR] Could not find exported TFLite file.")
            sys.exit(1)
        exported_path = candidates[0]

    print(f"\n  TFLite INT8 model saved: {exported_path}")

    # Copy to output dir
    output_dir.mkdir(parents=True, exist_ok=True)
    dest = output_dir / exported_path.name
    shutil.copy2(exported_path, dest)
    print(f"  Copied to: {dest}")
    return dest


def compile_edgetpu(tflite_path: Path, output_dir: Path) -> Path:
    """Run edgetpu_compiler on the TFLite model."""
    print(f"\n[3/3] Compiling for EdgeTPU...")

    # Check edgetpu_compiler is available
    if not shutil.which("edgetpu_compiler"):
        print("[ERROR] edgetpu_compiler not found.")
        print("  Install from: https://coral.ai/docs/edgetpu/compiler/")
        print("  Ubuntu: sudo apt install edgetpu-compiler")
        sys.exit(1)

    cmd = [
        "edgetpu_compiler",
        "-s",                           # show per-op stats
        "-o", str(output_dir),
        str(tflite_path)
    ]

    print(f"  Running: {' '.join(cmd)}\n")
    result = subprocess.run(cmd, capture_output=True, text=True)

    print(result.stdout)
    if result.returncode != 0:
        print("[ERROR] edgetpu_compiler failed:")
        print(result.stderr)
        sys.exit(1)

    # Parse op coverage from output
    lines = result.stdout.splitlines()
    coverage_line = [l for l in lines if "on Edge TPU" in l]
    total_ops_line = [l for l in lines if "Number of operations" in l]

    if coverage_line:
        print("\n" + "─" * 60)
        for l in total_ops_line:
            print(f"  {l.strip()}")
        for l in coverage_line:
            print(f"  {l.strip()}")
        print("─" * 60)

    # Try to extract percentage
    mapped_ops = sum(1 for l in lines if "Mapped to Edge TPU" in l)
    total_ops  = sum(1 for l in lines if "CONV_2D" in l or "DEPTHWISE" in l or
                                          "ADD" in l or "Mapped" in l or "CPU" in l)

    if result.stdout.count("Mapped to Edge TPU") > 0:
        tpu_ops  = result.stdout.count("Mapped to Edge TPU")
        cpu_ops  = result.stdout.count("Delegated to CPU")
        total    = tpu_ops + cpu_ops
        if total > 0:
            coverage = tpu_ops / total * 100
            print(f"\n  EdgeTPU op coverage: {coverage:.1f}%  ({tpu_ops}/{total} ops)")
            if coverage < 85:
                print(f"  [WARNING] Coverage below 85%. Performance will be degraded.")
                print(f"            Check which ops failed and consider model adjustments.")
            else:
                print(f"  [OK] Coverage is acceptable (>=85%).")

    # Find output compiled model
    compiled = list(output_dir.glob("*edgetpu.tflite"))
    if compiled:
        print(f"\n  Compiled model: {compiled[0]}")
        return compiled[0]
    else:
        print("[ERROR] Compiled model not found in output dir.")
        sys.exit(1)


def verify_model(compiled_path: Path):
    """Quick sanity check — load with pycoral and verify input/output tensors."""
    try:
        from pycoral.utils.edgetpu import make_interpreter  # type: ignore[import]
    except ImportError:
        print("\n[SKIP] pycoral not installed — skipping runtime verification.")
        print("       Install on RP5: pip install pycoral")
        return

    print(f"\nVerifying on EdgeTPU runtime...")
    try:
        interpreter = make_interpreter(str(compiled_path))
        interpreter.allocate_tensors()
        input_details  = interpreter.get_input_details()
        output_details = interpreter.get_output_details()

        print(f"  Input  : {input_details[0]['shape']}  dtype={input_details[0]['dtype']}")
        print(f"  Outputs: {len(output_details)} tensors")
        for i, o in enumerate(output_details):
            print(f"    [{i}] shape={o['shape']}  dtype={o['dtype']}")
        print("  [OK] Model loaded successfully on EdgeTPU.")
    except Exception as e:
        print(f"  [ERROR] Runtime verification failed: {e}")


def main():
    parser = argparse.ArgumentParser(description="Export YOLOv8 to EdgeTPU TFLite INT8")
    parser.add_argument("--weights", required=True, type=Path,
                        help="Path to trained .pt weights (e.g. runs/detect/phase2/weights/best.pt)")
    parser.add_argument("--data",    required=True, type=Path,
                        help="Path to data YAML for INT8 calibration")
    parser.add_argument("--imgsz",   type=int, default=416,
                        help="Input image size (default: 416)")
    parser.add_argument("--output",  type=Path, default=Path("deploy"),
                        help="Output directory for compiled model (default: deploy/)")
    parser.add_argument("--skip-export",  action="store_true",
                        help="Skip TFLite export (use existing .tflite in --output)")
    parser.add_argument("--skip-verify",  action="store_true",
                        help="Skip EdgeTPU runtime verification")
    args = parser.parse_args()

    print("=" * 60)
    print("  YOLOv8 → TFLite INT8 → EdgeTPU Export Pipeline")
    print("=" * 60)

    if args.skip_export:
        # Use existing tflite file
        tflite_candidates = list(args.output.glob("*full_integer_quant*.tflite"))
        if not tflite_candidates:
            tflite_candidates = list(args.output.glob("*.tflite"))
        if not tflite_candidates:
            print(f"[ERROR] No .tflite file found in {args.output}")
            sys.exit(1)
        tflite_path = tflite_candidates[0]
        print(f"  Using existing: {tflite_path}")
    else:
        tflite_path = export_tflite_int8(args.weights, args.data, args.imgsz, args.output)

    compiled_path = compile_edgetpu(tflite_path, args.output)

    if not args.skip_verify:
        verify_model(compiled_path)

    print("\n" + "=" * 60)
    print("  Export complete.")
    print(f"  Deploy this file to RP5: {compiled_path}")
    print("=" * 60)


if __name__ == "__main__":
    main()
