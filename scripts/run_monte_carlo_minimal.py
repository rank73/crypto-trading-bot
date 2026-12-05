#!/usr/bin/env python3
"""Phase 4: Monte Carlo bootstrap on walk-forward minimal trades."""

from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
LOG = ROOT / "logs" / "simplification"
N_BOOT = 2000
SEED = 42


def main():
    trade_files = sorted(LOG.glob("wf_trades_*_minimal.csv"))
    if not trade_files:
        print("No walk-forward minimal trade files found", file=sys.stderr)
        sys.exit(1)
    pnls = []
    for f in trade_files:
        df = pd.read_csv(f)
        pnls.extend(df["pnl"].tolist())
    pnls = np.array(pnls)
    n = len(pnls)
    rng = np.random.default_rng(SEED)
    boot_totals = []
    boot_wr = []
    for _ in range(N_BOOT):
        sample = rng.choice(pnls, size=n, replace=True)
        boot_totals.append(sample.sum())
        boot_wr.append((sample > 0).mean())
    boot_totals = np.array(boot_totals)
    boot_wr = np.array(boot_wr)
    lines = [
        "# Monte Carlo Summary — paper_stoch_minimal_v0",
        f"",
        f"Pooled trades: {n} (from {len(trade_files)} walk-forward folds)",
        f"Bootstrap iterations: {N_BOOT}",
        f"",
        f"## PnL distribution",
        f"- Actual pooled PnL: ${pnls.sum():.2f}",
        f"- Median bootstrap PnL: ${np.median(boot_totals):.2f}",
        f"- 5th percentile: ${np.percentile(boot_totals, 5):.2f}",
        f"- 95th percentile: ${np.percentile(boot_totals, 95):.2f}",
        f"- P(PnL < 0): {(boot_totals < 0).mean():.1%}",
        f"- P(PnL < -100): {(boot_totals < -100).mean():.1%}",
        f"",
        f"## WR distribution",
        f"- Actual WR: {(pnls>0).mean():.1%}",
        f"- Median bootstrap WR: {np.median(boot_wr):.1%}",
        f"- 5th percentile WR: {np.percentile(boot_wr, 5):.1%}",
        f"",
        f"## Paper gate",
        f"- 5th pct PnL > -$100: {'PASS' if np.percentile(boot_totals, 5) > -100 else 'FAIL'}",
        f"- Median PnL > 0: {'PASS' if np.median(boot_totals) > 0 else 'FAIL'}",
    ]
    out = LOG / "monte_carlo_summary.md"
    out.write_text("\n".join(lines))
    print("\n".join(lines))
    print(f"\nWrote {out}")


if __name__ == "__main__":
    main()