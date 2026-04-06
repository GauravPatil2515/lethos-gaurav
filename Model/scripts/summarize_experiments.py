"""
Aggregate experiment runs into a single CSV + Markdown leaderboard.

Usage:
  python scripts/summarize_experiments.py
  python scripts/summarize_experiments.py --project runs/experiments
"""

from __future__ import annotations

import argparse
from datetime import datetime
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parent.parent


METRIC_COLUMNS = {
    "precision": "metrics/precision(B)",
    "recall": "metrics/recall(B)",
    "map50": "metrics/mAP50(B)",
    "map50_95": "metrics/mAP50-95(B)",
}


def find_results(project_dir: Path) -> list[Path]:
    return sorted(project_dir.glob("*/results.csv"))


def summarize_one(results_csv: Path) -> dict:
    run_name = results_csv.parent.name
    df = pd.read_csv(results_csv)
    best_idx = df[METRIC_COLUMNS["map50_95"]].idxmax()
    best_row = df.loc[best_idx]

    summary = {
        "run": run_name,
        "best_epoch": int(best_row["epoch"]),
        "precision": float(best_row[METRIC_COLUMNS["precision"]]),
        "recall": float(best_row[METRIC_COLUMNS["recall"]]),
        "mAP50": float(best_row[METRIC_COLUMNS["map50"]]),
        "mAP50-95": float(best_row[METRIC_COLUMNS["map50_95"]]),
    }
    return summary


def to_markdown(df: pd.DataFrame) -> str:
    lines = [
        "# Experiment Leaderboard",
        "",
        f"Generated: {datetime.now().isoformat(timespec='seconds')}",
        "",
        "| Run | Best Epoch | Precision | Recall | mAP50 | mAP50-95 |",
        "|-----|------------|-----------|--------|-------|----------|",
    ]

    for _, row in df.iterrows():
        lines.append(
            f"| {row['run']} | {int(row['best_epoch'])} | {row['precision']:.4f} | {row['recall']:.4f} | {row['mAP50']:.4f} | {row['mAP50-95']:.4f} |"
        )
    lines.append("")
    return "\n".join(lines)


def main() -> None:
    parser = argparse.ArgumentParser(description="Summarize YOLO experiment runs")
    parser.add_argument("--project", default="runs/experiments", help="Experiment project directory")
    parser.add_argument("--outdir", default="artifacts/reports", help="Output report directory")
    args = parser.parse_args()

    project_dir = (ROOT / args.project).resolve() if not Path(args.project).is_absolute() else Path(args.project)
    out_dir = (ROOT / args.outdir).resolve() if not Path(args.outdir).is_absolute() else Path(args.outdir)
    out_dir.mkdir(parents=True, exist_ok=True)

    result_files = find_results(project_dir)
    if not result_files:
        print(f"No experiment results found in: {project_dir}")
        return

    summaries = [summarize_one(csv_path) for csv_path in result_files]
    leaderboard = pd.DataFrame(summaries).sort_values("mAP50-95", ascending=False)

    csv_out = out_dir / "experiment_leaderboard.csv"
    md_out = out_dir / "experiment_leaderboard.md"

    leaderboard.to_csv(csv_out, index=False)
    md_out.write_text(to_markdown(leaderboard), encoding="utf-8")

    print(f"Saved CSV report: {csv_out}")
    print(f"Saved MD report : {md_out}")
    print("\nTop runs:")
    print(leaderboard.head(5).to_string(index=False))


if __name__ == "__main__":
    main()
