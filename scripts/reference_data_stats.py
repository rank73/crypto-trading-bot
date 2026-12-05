#!/usr/bin/env python3
"""
Instance 2 Utility: Generate baseline statistics from the Batch 2 historical reference dataset.

This script produces human-readable and machine-readable summaries of the reference data.
It is intended to give the primary analysis instance quick context on "normal" ranges
for Batch 2 fields in recent historical conditions.

Run this after regenerating reference data.
"""

import pandas as pd
from pathlib import Path
import json
from datetime import datetime


def main():
    ref_path = Path("data/shadow_reference/batch2_historical_reference_2026-04-20_to_2026-05-17.parquet")

    if not ref_path.exists():
        print(f"Reference dataset not found at {ref_path}")
        return

    df = pd.read_parquet(ref_path)
    print(f"Loaded reference dataset: {len(df)} records\n")

    # === Basic Info ===
    print("=" * 60)
    print("BATCH 2 HISTORICAL REFERENCE — BASELINE STATISTICS")
    print(f"Generated: {datetime.now().isoformat()}")
    print("=" * 60)
    print(f"Date range: {df['timestamp'].min()} → {df['timestamp'].max()}")
    print(f"Total records: {len(df)}")
    print()

    # === Regime Distribution ===
    print("Regime Distribution:")
    print(df['regime'].value_counts().to_string())
    print()

    # === Key Metric Summaries ===
    metrics = {
        "composite_conviction": df["composite_conviction"],
        "market_liquidation_risk_proxy": df["market_liquidation_risk_proxy"],
        "exit_expected_move_1x_atr": df["exit_expected_move_1x_atr"],
        "market_atr_percentile": df["market_atr_percentile"],
    }

    print("Key Metric Summaries (by regime where possible):")
    for metric_name, series in metrics.items():
        print(f"\n{metric_name}:")
        print(f"  Overall: mean={series.mean():.3f}, median={series.median():.3f}, std={series.std():.3f}")
        print(f"  Min: {series.min():.3f} | Max: {series.max():.3f}")

        # Per regime
        grouped = df.groupby("regime")[metric_name].agg(["mean", "median", "std", "count"])
        print("  By regime:")
        print(grouped.round(3).to_string())

    # === Conviction Component Frequency ===
    print("\n" + "=" * 60)
    print("Conviction Component Frequency (across all records)")
    print("=" * 60)

    component_counts = {}
    for comps in df["conviction_components"]:
        if isinstance(comps, dict):
            for k in comps.keys():
                component_counts[k] = component_counts.get(k, 0) + 1

    for comp, count in sorted(component_counts.items(), key=lambda x: -x[1]):
        pct = count / len(df) * 100
        print(f"  {comp:30}: {count:4} / {len(df)} ({pct:5.1f}%)")

    # === Save machine-readable summary ===
    summary = {
        "generated_at": datetime.now().isoformat(),
        "total_records": len(df),
        "date_range": [str(df['timestamp'].min()), str(df['timestamp'].max())],
        "regime_distribution": df['regime'].value_counts().to_dict(),
        "metrics": {
            name: {
                "mean": float(series.mean()),
                "median": float(series.median()),
                "std": float(series.std()),
                "min": float(series.min()),
                "max": float(series.max()),
            }
            for name, series in metrics.items()
        },
        "component_frequency": component_counts,
    }

    summary_path = Path("data/shadow_reference/reference_baselines.json")
    with open(summary_path, "w") as f:
        json.dump(summary, f, indent=2)

    print(f"\nMachine-readable baseline saved to: {summary_path}")
    print("\nInstance 2 reference stats generation complete.")


if __name__ == "__main__":
    main()
