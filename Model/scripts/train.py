"""
train.py
────────
Runs Phase 1 and/or Phase 2 training with clean logging output.
Features:
  - Saves checkpoints every 5 epochs  (save_period in config)
  - Auto-resume: if training crashes / is paused it restarts from
    the last saved checkpoint automatically (--auto-resume flag)
  - Manual resume:  python scripts/train.py --phase 1 --resume

Usage:
    python scripts/train.py --phase 1
    python scripts/train.py --phase 2
    python scripts/train.py --phase 1 --resume          # manual resume
    python scripts/train.py --phase 1 --auto-resume     # keep retrying on crash
"""

import argparse
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

MAX_RETRIES = 10          # max crash-restart attempts
RETRY_DELAY  = 10         # seconds to wait before retrying after crash


def find_last_checkpoint(phase: int) -> Path | None:
    """Return path to latest .pt checkpoint from a previous run, or None."""
    phase_name = f"phase{phase}"
    # Check absolute project dir (as set in train_phase*.yaml)
    abs_detect = ROOT / "runs" / "detect"
    for detect_dir in [abs_detect]:
        if detect_dir.exists():
            last_pt = detect_dir / phase_name / "weights" / "last.pt"
            if last_pt.exists():
                return last_pt
            # Also check numbered runs (phase1, phase12, phase13 …)
            candidates = sorted(detect_dir.glob(f"{phase_name}*/weights/last.pt"),
                                key=lambda p: p.stat().st_mtime, reverse=True)
            if candidates:
                return candidates[0]
    return None


def run_phase(phase: int, resume: bool, auto_resume: bool):
    try:
        import yaml
        from ultralytics import YOLO
    except ImportError:
        print("[ERROR] ultralytics not installed.")
        print("        Run: pip install ultralytics")
        sys.exit(1)

    config_map = {
        1: ROOT / "configs" / "train_phase1.yaml",
        2: ROOT / "configs" / "train_phase2.yaml",
    }

    if phase not in config_map:
        print(f"[ERROR] Unknown phase: {phase}. Choose 1 or 2.")
        sys.exit(1)

    config_path = config_map[phase]
    if not config_path.exists():
        print(f"[ERROR] Config not found: {config_path}")
        sys.exit(1)

    with open(config_path) as f:
        cfg = yaml.safe_load(f)

    model_path = cfg.get("model", "yolov8n.pt")

    if phase == 2:
        weights = ROOT / model_path
        if not weights.exists():
            candidates = list((ROOT / "runs" / "detect" / "phase1" / "weights").glob("best.pt"))
            if not candidates:
                print(f"[ERROR] Phase 1 weights not found at: {model_path}")
                print("        Complete Phase 1 training first.")
                sys.exit(1)
            model_path = str(candidates[0])
            print(f"  Using Phase 1 weights: {model_path}")

    # Override data path to absolute
    data_yaml = ROOT / cfg.get("data", "configs/aerial_det.yaml")
    if not data_yaml.exists():
        print(f"[ERROR] Data config not found: {data_yaml}")
        sys.exit(1)

    train_args = {k: v for k, v in cfg.items() if k not in ("model", "data")}
    train_args["data"]    = str(data_yaml)
    train_args["device"]  = 0          # always use GPU 0 if available

    attempt = 0
    while True:
        attempt += 1
        # Decide whether to resume from checkpoint
        ckpt = find_last_checkpoint(phase)
        doing_resume = (resume or auto_resume) and ckpt is not None

        print(f"\n{'='*60}")
        print(f"  Training Phase {phase}  (attempt {attempt})")
        print(f"  Config : {config_path}")
        print(f"  GPU    : device=0")
        if doing_resume:
            print(f"  Resume : {ckpt}")
        else:
            print(f"  Model  : {model_path}")
        print(f"  Checkpoints every 5 epochs  (save_period=5)")
        print(f"{'='*60}\n")

        try:
            if doing_resume:
                # ultralytics resume: pass last.pt as model + resume=True
                model = YOLO(str(ckpt))
                results = model.train(resume=True, device=0)
            else:
                model = YOLO(model_path)
                results = model.train(**train_args)

            # ── Training completed successfully ──────────────────────────
            print(f"\n{'='*60}")
            print(f"  Phase {phase} Training Complete")
            print(f"  Best weights: runs/detect/phase{phase}/weights/best.pt")

            if phase == 1:
                print(f"\n  Next steps:")
                print(f"  1. Check validation metrics in: runs/detect/phase1/")
                print(f"  2. Identify hard examples (motorcycle recall < 0.4)")
                print(f"  3. Run: python scripts/train.py --phase 2 --auto-resume")

            elif phase == 2:
                print(f"\n  Next steps:")
                print(f"  1. Verify final mAP meets targets")
                print(f"  2. Export to EdgeTPU:")
                print(f"     python scripts/export_edgetpu.py \\")
                print(f"       --weights runs/detect/phase2/weights/best.pt \\")
                print(f"       --data configs/aerial_det.yaml \\")
                print(f"       --imgsz 416 --output deploy/")

            print(f"{'='*60}\n")
            return results

        except KeyboardInterrupt:
            print("\n[INFO] Training interrupted by user (Ctrl+C).")
            print(f"       Checkpoint saved at: {find_last_checkpoint(phase)}")
            print(f"       Resume with: python scripts/train.py --phase {phase} --resume")
            sys.exit(0)

        except Exception as e:
            if not auto_resume:
                raise

            if attempt >= MAX_RETRIES:
                print(f"\n[ERROR] Training failed {MAX_RETRIES} times. Giving up.")
                print(f"        Last error: {e}")
                sys.exit(1)

            print(f"\n[WARN] Training crashed (attempt {attempt}/{MAX_RETRIES}): {e}")
            ckpt_new = find_last_checkpoint(phase)
            if ckpt_new:
                print(f"       Last checkpoint: {ckpt_new}")
                print(f"       Retrying in {RETRY_DELAY}s with resume=True ...")
            else:
                print(f"       No checkpoint found; restarting from scratch in {RETRY_DELAY}s ...")
            time.sleep(RETRY_DELAY)


def main():
    parser = argparse.ArgumentParser(description="Run YOLOv8 training pipeline")
    parser.add_argument("--phase",  type=int, required=True, choices=[1, 2],
                        help="Training phase: 1 = full pretrain, 2 = finetune")
    parser.add_argument("--resume", action="store_true",
                        help="Resume training from last checkpoint (manual, one attempt)")
    parser.add_argument("--auto-resume", action="store_true",
                        help="Auto-resume from checkpoint on crash, retry up to 10x")
    args = parser.parse_args()

    run_phase(args.phase, args.resume, args.auto_resume)


if __name__ == "__main__":
    main()
