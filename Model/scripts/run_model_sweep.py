"""
Train multiple YOLO variants from a single YAML config and keep runs organized.

Usage:
  python scripts/run_model_sweep.py --config experiments/model_sweep.yaml
  python scripts/run_model_sweep.py --config experiments/model_sweep.yaml --only yolo8n_baseline yolo8s_capacity
"""

from __future__ import annotations

import argparse
import copy
from pathlib import Path

import yaml
from ultralytics import YOLO

ROOT = Path(__file__).resolve().parent.parent


def load_yaml(path: Path) -> dict:
    with path.open("r", encoding="utf-8") as handle:
        return yaml.safe_load(handle)


def resolve_data_path(raw_path: str) -> str:
    data_path = (ROOT / raw_path).resolve() if not Path(raw_path).is_absolute() else Path(raw_path)
    if not data_path.exists():
        raise FileNotFoundError(f"Data config not found: {data_path}")
    return str(data_path)


def main() -> None:
    parser = argparse.ArgumentParser(description="Run multi-model YOLO experiment sweep")
    parser.add_argument("--config", required=True, help="Sweep YAML path")
    parser.add_argument("--only", nargs="*", default=None, help="Run only selected variant names")
    args = parser.parse_args()

    cfg_path = (ROOT / args.config).resolve() if not Path(args.config).is_absolute() else Path(args.config)
    cfg = load_yaml(cfg_path)

    project = cfg.get("project", "runs/experiments")
    project_path = (ROOT / project).resolve() if not Path(project).is_absolute() else Path(project)
    project_path.mkdir(parents=True, exist_ok=True)

    defaults = cfg.get("defaults", {})
    data_yaml = resolve_data_path(cfg.get("data", "configs/aerial_det.yaml"))
    variants = cfg.get("variants", [])

    if not variants:
        raise ValueError("No variants found in sweep config.")

    print("=" * 80)
    print("MODEL SWEEP START")
    print(f"Config  : {cfg_path}")
    print(f"Project : {project_path}")
    print(f"Data    : {data_yaml}")
    print("=" * 80)

    for variant in variants:
        name = variant["name"]
        if args.only and name not in args.only:
            continue

        model_name = variant["model"]
        run_args = copy.deepcopy(defaults)
        run_args.update({k: v for k, v in variant.items() if k not in {"name", "model"}})
        run_args["data"] = data_yaml
        run_args["project"] = str(project_path)
        run_args["name"] = name

        print("\n" + "-" * 80)
        print(f"Training variant: {name}")
        print(f"Model          : {model_name}")
        print(f"Args           : {run_args}")
        print("-" * 80)

        # Check for existing checkpoint to resume
        run_dir = project_path / name
        last_checkpoint = run_dir / "weights" / "last.pt"
        if last_checkpoint.exists():
            print(f"Resuming from checkpoint: {last_checkpoint}")
            model = YOLO(last_checkpoint)
            run_args["resume"] = True  # Enable resume mode
        else:
            model = YOLO(model_name)
        
        model.train(**run_args)

    print("\nSweep complete.")


if __name__ == "__main__":
    main()
