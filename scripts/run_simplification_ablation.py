#!/usr/bin/env python3
"""Run simplification ablation ladder + produce comparison summary.

Requires tabulate (see requirements.txt) for markdown summary export.
"""

from __future__ import annotations

import json
import subprocess
import sys
from datetime import datetime
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
LOG_DIR = ROOT / "logs" / "simplification"
RICH_STATE = ROOT / "logs/rich_historical_large_fixed/rich_state_2026_2025-01-01_2026-06-06_every2.parquet"
DATA_FILE = ROOT / "data/historical/BTCUSDT_1m_2026.csv"
WINDOW = ("2026-01-01", "2026-06-06")

STEPS = [
    ("s0", "experiments/configs/paper_richer_iter1.yaml"),
    ("s1", "experiments/configs/simplification_s1_no_il.yaml"),
    ("s2", "experiments/configs/simplification_s2_no_upstream.yaml"),
    ("s3", "experiments/configs/simplification_s3_base_stoch.yaml"),
    ("s4", "experiments/configs/simplification_s4_stoch_only.yaml"),
    ("s5", "experiments/configs/simplification_s5_lowvol_stoch.yaml"),
    ("s6", "experiments/configs/simplification_s6_pure_stoch.yaml"),
]


def run_backtest(step: str, config_rel: str) -> Path:
    log_json = LOG_DIR / f"{step}_variant.json"
    cmd = [
        sys.executable,
        str(ROOT / "tests/test_180day_backtest.py"),
        "--start-date", WINDOW[0],
        "--end-date", WINDOW[1],
        "--data-file", str(DATA_FILE),
        "--config", str(ROOT / config_rel),
        "--export-csv",
        "--log-file", str(log_json),
    ]
    print(f"\n>>> Running {step}: {config_rel}")
    subprocess.run(cmd, cwd=ROOT, check=True)
    return log_json


def find_latest_csv(after_ts: float) -> Path:
    search_dirs = [LOG_DIR, ROOT / "logs", ROOT / "tests" / "logs"]
    candidates = []
    for d in search_dirs:
        if d.exists():
            candidates.extend(d.glob("backtest_trades_*.csv"))
    csvs = sorted(candidates, key=lambda p: p.stat().st_mtime, reverse=True)
    for c in csvs:
        if c.stat().st_mtime >= after_ts - 2:
            return c
    raise FileNotFoundError("No CSV produced")


def enrich(csv_path: Path, step: str) -> Path:
    out = LOG_DIR / f"enriched_{step}.parquet"
    cmd = [
        sys.executable,
        str(ROOT / "scripts/enrich_volume_baseline_with_rich_state.py"),
        "--trades", str(csv_path),
        "--rich-state", str(RICH_STATE),
        "--output", str(out),
    ]
    subprocess.run(cmd, cwd=ROOT, check=True)
    return out


def summarize_step(step: str, df: pd.DataFrame) -> dict:
    has_ref = False
    if "refinement_reasons" in df.columns:
        has_ref = df["refinement_reasons"].astype(str).apply(
            lambda x: bool(x) and x not in ("", "[]", "nan")
        ).mean()
    return {
        "step": step,
        "trades": len(df),
        "wr": float((df["pnl"] > 0).mean()),
        "sl_pct": float((df["exit_reason"] == "stop_loss").mean()) if "exit_reason" in df.columns else None,
        "pnl": float(df["pnl"].sum()),
        "has_ref_rate": float(has_ref) if has_ref is not False else 0.0,
        "low_vol_pnl": float(df.loc[df["regime"] == "low_vol_ranging", "pnl"].sum()) if "regime" in df.columns else None,
        "stoch_pnl": float(df.loc[df["strategy"] == "stochastic", "pnl"].sum()) if "strategy" in df.columns else None,
        "stoch_trades": int((df["strategy"] == "stochastic").sum()) if "strategy" in df.columns else 0,
    }


def main():
    LOG_DIR.mkdir(parents=True, exist_ok=True)
    rows = []
    for step, config_rel in STEPS:
        t0 = datetime.now().timestamp()
        run_backtest(step, config_rel)
        csv = find_latest_csv(t0)
        # rename csv to step-specific
        step_csv = LOG_DIR / f"trades_{step}.csv"
        csv.rename(step_csv)
        enrich(step_csv, step)
        df = pd.read_parquet(LOG_DIR / f"enriched_{step}.parquet")
        rows.append(summarize_step(step, df))

    summary = pd.DataFrame(rows)
    md_path = LOG_DIR / "ablation_summary.md"
    with open(md_path, "w") as f:
        f.write("# Simplification Ablation Summary\n\n")
        f.write(f"Window: {WINDOW[0]} .. {WINDOW[1]}\n\n")
        f.write(summary.to_markdown(index=False, floatfmt=".2f"))
        f.write("\n")
    summary.to_csv(LOG_DIR / "ablation_summary.csv", index=False)
    print(f"\nWrote {md_path}")
    print(summary.to_string(index=False))


if __name__ == "__main__":
    main()