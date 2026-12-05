#!/usr/bin/env python3
"""
Merge multiple rich per-candle state periods and build aggregated empirical Intelligence tables.

This is the next step after data expansion: combine 2024 + 2025 + 2026 rich data
to create robust cross-regime tables for the Intelligence Layer.
"""

import argparse
from pathlib import Path
import pandas as pd
import json

from scripts.build_empirical_intelligence_tables import build_tables  # reuse the existing builder logic

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--periods", nargs="+", required=True, help="Paths to rich per_candle_state.parquet files from different periods")
    parser.add_argument("--output-dir", default="logs/empirical_intelligence_tables/multi_year", help="Where to write merged data and tables")
    args = parser.parse_args()

    output_dir = Path(args.output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)

    print(f"Merging {len(args.periods)} rich periods...")

    dfs = []
    for p in args.periods:
        path = Path(p)
        if not path.exists():
            print(f"  WARNING: {path} not found, skipping")
            continue
        df = pd.read_parquet(path)
        # Add period tag for traceability
        period_name = path.parent.name
        df["source_period"] = period_name
        dfs.append(df)
        print(f"  Loaded {len(df):,} records from {period_name}")

    if not dfs:
        print("No data loaded. Exiting.")
        return

    merged = pd.concat(dfs, ignore_index=True)
    merged_path = output_dir / "merged_rich_state.parquet"
    merged.to_parquet(merged_path, index=False)
    print(f"\nMerged dataset: {len(merged):,} total records -> {merged_path}")

    # Now build empirical tables on the merged data
    # Note: The existing builder expects a "trades + rich" enriched format.
    # For now we build HMM + regime level tables from pure rich state (as a starting point).
    # A more advanced version would join with actual trade outcomes.

    print("\nBuilding initial multi-period empirical tables (HMM + regime focused)...")

    # Simple aggregation for now: HMM label + (inferred) strategy proxies aren't here,
    # so we build regime-level statistics as a foundation.
    regime_stats = merged.groupby(["source_period", "regime"]).agg(
        n_records=("timestamp", "count"),
        hmm_label_dist=("hmm_label", lambda x: x.value_counts().to_dict()),
    ).reset_index()

    stats_path = output_dir / "multi_period_regime_stats.csv"
    regime_stats.to_csv(stats_path, index=False)
    print(f"  Saved regime coverage stats to {stats_path}")

    print("\nNext recommended step: Use these + actual trade outcomes (via enrichment) to build full (hmm_label, strategy) tables.")

    print("\nDone. Artifacts in:", output_dir)

if __name__ == "__main__":
    main()