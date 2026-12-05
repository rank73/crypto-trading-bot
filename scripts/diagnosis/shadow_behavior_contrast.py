#!/usr/bin/env python3
"""
Quick contrast of Batch 2 shadow outputs (expected moves, conviction, exit quality)
in low-vol vs higher-vol regimes.

Run this to generate data for Task 3.
"""

import pandas as pd
import numpy as np
from pathlib import Path
import sys
sys.path.insert(0, str(Path(__file__).parents[2]))

from trading_bot.execution_helpers import (
    compute_batch2_exit_context,
    compute_batch2_market_context,
    compute_batch2_composite_conviction,
)

def compute_shadow_metrics_on_slice(df: pd.DataFrame, regime_name: str = "unknown") -> pd.DataFrame:
    """Compute the key Batch 2 shadow fields on a price DataFrame slice."""
    records = []
    for i in range(50, len(df), 50):  # Sample every 50 bars for speed
        window = df.iloc[max(0, i-300):i+1].copy()  # ~300 bar lookback
        if len(window) < 50:
            continue

        try:
            exit_ctx = compute_batch2_exit_context(window, regime_name, None, "LONG")
            market_ctx = compute_batch2_market_context(window, regime_name)
            conv = compute_batch2_composite_conviction(exit_ctx, market_ctx, {}, regime_name)

            rec = {
                "timestamp": window["timestamp"].iloc[-1],
                "regime": regime_name,
                "composite_conviction": conv.get("composite_conviction"),
                "exit_expected_move_1x_atr": exit_ctx.get("expected_move_1x_atr"),
                "exit_expected_move_2x_atr": exit_ctx.get("expected_move_2x_atr"),
                "exit_risk_reward_ratio": exit_ctx.get("risk_reward_ratio"),
                "market_liquidation_risk_proxy": market_ctx.get("liquidation_risk_proxy"),
                "market_atr_vol_state": market_ctx.get("atr_vol_state"),
            }
            records.append(rec)
        except Exception:
            continue

    return pd.DataFrame(records)


def main():
    print("=== Shadow Behavior Low-Vol vs Higher-Vol Contrast ===\n")

    # Low-vol slice (late April 2026 - representative of current regime)
    low_vol_path = "data/historical/BTCUSDT_1m_2026.csv"
    df = pd.read_csv(low_vol_path)
    df["timestamp"] = pd.to_datetime(df["timestamp"])
    df = df.set_index("timestamp").sort_index()

    low_vol_slice = df["2026-04-20":"2026-04-30"].reset_index()
    print(f"Low-vol slice: {len(low_vol_slice)} bars (Apr 20-30)")

    low_vol_metrics = compute_shadow_metrics_on_slice(low_vol_slice, "low_vol_ranging")
    print(f"Computed {len(low_vol_metrics)} shadow samples for low-vol")

    # Higher-vol slice (early Feb 2026 - known high range days)
    high_vol_slice = df["2026-02-01":"2026-02-10"].reset_index()
    print(f"High-vol slice: {len(high_vol_slice)} bars (Feb 1-10)")

    high_vol_metrics = compute_shadow_metrics_on_slice(high_vol_slice, "high_vol_chaos")
    print(f"Computed {len(high_vol_metrics)} shadow samples for high-vol")

    # Summary stats
    print("\n=== Comparison ===")
    for name, metrics in [("Low-Vol (current regime)", low_vol_metrics), ("Higher-Vol (Feb)", high_vol_metrics)]:
        if len(metrics) == 0:
            continue
        print(f"\n{name}:")
        for col in ["composite_conviction", "exit_expected_move_1x_atr", "exit_expected_move_2x_atr",
                    "exit_risk_reward_ratio", "market_liquidation_risk_proxy"]:
            if col in metrics.columns:
                s = metrics[col].dropna()
                print(f"  {col:30s} mean={s.mean():.2f}  median={s.median():.2f}  p90={s.quantile(0.9):.2f}")

    # Save for the report
    out_dir = Path("data/analysis")
    out_dir.mkdir(exist_ok=True)
    low_vol_metrics.to_parquet(out_dir / "shadow_low_vol_sample.parquet")
    high_vol_metrics.to_parquet(out_dir / "shadow_high_vol_sample.parquet")
    print("\nSaved samples to data/analysis/")


if __name__ == "__main__":
    main()