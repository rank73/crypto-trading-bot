#!/usr/bin/env python3
"""
Quick adapter to generate rich per-candle state from the yearly CSV files.

This lets us leverage the full 2020-2026 1m history for building
high-quality, cross-regime empirical tables for the Intelligence Layer.

Key improvement: passes the FULL year CSV (as context) to the per-candle
generator so HMM can use intra-year history for stable 4h regime features,
while still emitting only the requested window's records. Output dir
created early before the long generation step.

Example:
    python scripts/generate_rich_state_from_yearly_csv.py \
        --year 2025 --start 2025-01-01 --end 2025-06-30 \
        --sample-every 5 --output-dir logs/rich_historical/2025_h1

For 5-year expansion: always produces real Batch2 (canonical_2026-06_unified), full-year HMM context,
and injects source_period/source_year for traceability in merged rich + enriched labels + quality tables.
"""

import argparse
import sys
from pathlib import Path
from datetime import datetime
import pandas as pd

PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT))

from scripts.generate_per_candle_state import generate_per_candle_records


def load_yearly_csv(year: int, data_dir: Path = Path("data/historical")) -> pd.DataFrame:
    csv_path = data_dir / f"BTCUSDT_1m_{year}.csv"
    if not csv_path.exists():
        raise FileNotFoundError(f"No CSV for year {year} at {csv_path}")

    print(f"Loading {csv_path} ...")
    df = pd.read_csv(csv_path)
    # Handle timestamp as ms numeric (common in our yearly CSVs) or parseable
    if pd.api.types.is_numeric_dtype(df['timestamp']):
        df['timestamp'] = pd.to_datetime(df['timestamp'], unit='ms')
    else:
        df['timestamp'] = pd.to_datetime(df['timestamp'], errors='coerce')
    df = df.set_index("timestamp").sort_index()
    print(f"  Loaded {len(df)} rows for {year}")
    return df


def generate_from_csv(
    year: int,
    start: str,
    end: str,
    sample_every: int = 5,
    output_dir: Path = Path("logs/rich_historical"),
):
    df = load_yearly_csv(year)

    # Filter to requested window (for reporting + record selection only)
    mask = (df.index >= start) & (df.index <= end)
    window_len = int(mask.sum())
    print(f"Window {start} → {end}: {window_len} bars")

    if window_len == 0:
        print("No data in window. Exiting.")
        return

    # Ensure datetime index on the full year df (for HMM precompute context)
    df_for_gen = df.copy()
    if not isinstance(df_for_gen.index, pd.DatetimeIndex):
        df_for_gen = df_for_gen.reset_index().set_index("timestamp")
    df_for_gen.index = pd.to_datetime(df_for_gen.index)

    # Create output dir EARLY (before long-running generation)
    output_dir = Path(output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)

    print(f"Generating rich per-candle state (this may take a while)...")
    print(f"  [Improvement] Passing FULL year df ({len(df_for_gen)} bars) to generator for stable HMM 4h features;")
    print(f"              only emitting records for requested window (prior context within year improves regime labels).")
    records = generate_per_candle_records(
        df=df_for_gen,  # full-year context for HMM pre-compute (critical for 4h stability)
        start_time=pd.Timestamp(start),
        end_time=pd.Timestamp(end),
        sample_every=sample_every,
        use_hmm=True,
    )

    out_parquet = output_dir / f"rich_state_{year}_{start}_{end}_every{sample_every}.parquet"
    rich_df = pd.DataFrame(records)
    # Add source traceability for 5-year expansion (consistent with enriched volume labels and tables)
    rich_df["source_period"] = f"{year}_{start}_{end}"
    rich_df["source_year"] = year
    # Also ensure a human-friendly source tag if not present from generator
    if "source" not in rich_df.columns or rich_df["source"].iloc[0] == "historical_per_candle_v0":
        rich_df["source"] = f"historical_per_candle_v0_{year}"
    rich_df.to_parquet(out_parquet, index=False)

    print(f"\nSaved {len(rich_df)} rich records to {out_parquet}")
    print(f"  Attached source_period={rich_df['source_period'].iloc[0]}, source_year={year} for traceability in merged/tables.")
    print("You can now enrich historical volume simulations or build longer-horizon empirical tables.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--year", type=int, required=True)
    parser.add_argument("--start", required=True)
    parser.add_argument("--end", required=True)
    parser.add_argument("--sample-every", type=int, default=5)
    parser.add_argument("--output-dir", default="logs/rich_historical")
    args = parser.parse_args()

    generate_from_csv(
        year=args.year,
        start=args.start,
        end=args.end,
        sample_every=args.sample_every,
        output_dir=Path(args.output_dir),
    )