#!/usr/bin/env python3
"""Phase 3: walk-forward validation for paper_stoch_minimal_v0."""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
LOG = ROOT / "logs" / "simplification"

FOLDS = [
    ("wf1_2025h2", "2025-07-01", "2025-12-31", "data/historical/BTCUSDT_1m_2025.csv"),
    ("wf2_2026h1", "2026-01-01", "2026-06-06", "data/historical/BTCUSDT_1m_2026.csv"),
    ("wf3_heldout", "2026-04-01", "2026-06-06", "data/historical/BTCUSDT_1m_2026.csv"),
]

CONFIGS = [
    ("minimal", "experiments/configs/paper_stoch_minimal_v0.yaml"),
    ("sacred", "experiments/configs/max_volume.yaml"),
]


def run_fold(name: str, start: str, end: str, data_file: str, cfg_label: str, cfg_path: str) -> dict:
    log = LOG / f"wf_{name}_{cfg_label}.json"
    cmd = [
        sys.executable, str(ROOT / "tests/test_180day_backtest.py"),
        "--start-date", start, "--end-date", end,
        "--data-file", data_file,
        "--config", str(ROOT / cfg_path),
        "--export-csv",
        "--log-file", str(log),
    ]
    subprocess.run(cmd, cwd=ROOT, check=True)
    # find csv near log
    csvs = sorted(LOG.glob("backtest_trades_*.csv"), key=lambda p: p.stat().st_mtime, reverse=True)
    csv = csvs[0]
    dest = LOG / f"wf_trades_{name}_{cfg_label}.csv"
    csv.rename(dest)
    df = pd.read_csv(dest)
    return {
        "fold": name, "config": cfg_label, "start": start, "end": end,
        "trades": len(df), "wr": (df["pnl"] > 0).mean(), "pnl": df["pnl"].sum(),
    }


def main():
    LOG.mkdir(parents=True, exist_ok=True)
    rows = []
    for name, start, end, data in FOLDS:
        for cfg_label, cfg_path in CONFIGS:
            print(f"WF {name} {cfg_label}...")
            rows.append(run_fold(name, start, end, data, cfg_label, cfg_path))
    df = pd.DataFrame(rows)
    out = LOG / "walkforward_summary.md"
    with open(out, "w") as f:
        f.write("# Walk-forward Summary — paper_stoch_minimal_v0\n\n")
        f.write(df.to_string(index=False))
    df.to_csv(LOG / "walkforward_summary.csv", index=False)
    print(df.to_string(index=False))
    print(f"Wrote {out}")


if __name__ == "__main__":
    main()