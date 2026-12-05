#!/usr/bin/env python3
"""
Instance 2: Historical Reference Dataset Generation

Generates "shadow ground truth" Batch 2 context data on recent historical windows
using the canonical functions in execution_helpers.py (now unified in batch2_rich.py as of 2026-06).

This produces reference data for later comparison against live paper experiment logs.
"""

import sys
from pathlib import Path
from datetime import datetime, timedelta
import pandas as pd
import numpy as np
from typing import List, Dict, Any

# Ensure project root is on path
PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT))

from trading_bot.data_loader import DataLoader
from trading_bot.execution_helpers import (
    compute_batch2_exit_context,
    compute_batch2_market_context,
    compute_batch2_composite_conviction,
)

# Try to import regime detection used by the system
try:
    from trading_bot.regime import detect_regime
except ImportError:
    detect_regime = None

try:
    from trading_bot.strategies.helpers.regime_utils import normalize_regime_key_for_sizing
except ImportError:
    normalize_regime_key_for_sizing = None


def get_regime_for_window(df_window: pd.DataFrame) -> str:
    """Best-effort regime label for the end of the window."""
    if detect_regime is None:
        return "unknown"

    try:
        # Use the last portion of the window for regime detection
        regime_input = df_window.tail(100) if len(df_window) > 100 else df_window
        regime = detect_regime(regime_input)
        if isinstance(regime, dict):
            regime_name = regime.get("regime", "unknown")
        else:
            regime_name = str(regime)

        if normalize_regime_key_for_sizing:
            regime_name = normalize_regime_key_for_sizing(regime_name)
        return regime_name
    except Exception:
        return "unknown"


def generate_batch2_contexts_for_period(
    df: pd.DataFrame,
    start_time: pd.Timestamp,
    end_time: pd.Timestamp,
    lookback_bars: int = 250,
    sample_every: int = 15,   # compute every N bars for efficiency
) -> List[Dict[str, Any]]:
    """
    Generate Batch 2 context for bars in [start_time, end_time].
    Returns list of records with timestamp + all Batch 2 fields.
    """
    records = []

    # Work on the relevant slice
    period_df = df[(df.index >= start_time) & (df.index <= end_time)].copy()
    if len(period_df) == 0:
        return records

    print(f"  Processing {len(period_df)} bars from {start_time} to {end_time}...")

    for i in range(0, len(period_df), sample_every):
        window_end_idx = i
        window_start_idx = max(0, window_end_idx - lookback_bars + 1)
        df_window = period_df.iloc[window_start_idx : window_end_idx + 1]

        if len(df_window) < 20:
            continue

        ts = period_df.index[window_end_idx]
        regime_name = get_regime_for_window(df_window)

        try:
            exit_ctx = compute_batch2_exit_context(df_window, regime_name)
            market_ctx = compute_batch2_market_context(df_window, regime_name)
            sizing_ctx = {}  # not critical for reference
            conv = compute_batch2_composite_conviction(exit_ctx, market_ctx, sizing_ctx, regime_name)

            record = {
                "timestamp": ts,
                "regime": regime_name,
                **{f"exit_{k}": v for k, v in exit_ctx.items()},
                **{f"market_{k}": v for k, v in market_ctx.items()},
                "composite_conviction": conv.get("composite_conviction"),
                "conviction_components": conv.get("conviction_components"),
                "conviction_source": conv.get("conviction_source"),
            }
            records.append(record)

        except Exception as e:
            print(f"    Warning: failed at {ts}: {e}")
            continue

    return records


def main():
    print("=== Instance 2: Historical Batch 2 Reference Dataset Generation ===\n")

    # Load recent data (last ~60 days)
    dl = DataLoader()
    print("Loading historical 1m data (last ~60 days)...")
    df = dl.load("BTCUSDT", "1m", start_days_ago=60)
    df = df.reset_index().rename(columns={"index": "timestamp"})
    df = df.set_index("timestamp").sort_index()

    print(f"Loaded {len(df)} bars from {df.index.min()} to {df.index.max()}\n")

    # Define several recent, regime-diverse windows (last 30-45 days)
    # These are representative slices. Adjust as primary instance shares exact paper windows.
    end_date = df.index.max()
    windows = [
        ("2026-04-20", "2026-04-23"),   # ~3 days
        ("2026-04-28", "2026-05-01"),   # ~3 days
        ("2026-05-05", "2026-05-08"),   # ~3 days
        ("2026-05-10", "2026-05-13"),   # ~3 days
        ("2026-05-14", "2026-05-17"),   # most recent ~3 days
    ]

    all_records = []
    output_dir = PROJECT_ROOT / "data" / "shadow_reference"
    output_dir.mkdir(parents=True, exist_ok=True)

    for start_str, end_str in windows:
        start_ts = pd.Timestamp(start_str)
        end_ts = pd.Timestamp(end_str)

        print(f"Generating data for {start_str} to {end_str}...")
        records = generate_batch2_contexts_for_period(df, start_ts, end_ts, sample_every=15)
        all_records.extend(records)
        print(f"  → {len(records)} records generated\n")

    if not all_records:
        print("No records generated. Exiting.")
        return

    # Create DataFrame
    ref_df = pd.DataFrame(all_records)
    ref_df = ref_df.sort_values("timestamp").reset_index(drop=True)

    # Save as Parquet (best for analysis)
    parquet_path = output_dir / "batch2_historical_reference_2026-04-20_to_2026-05-17.parquet"
    ref_df.to_parquet(parquet_path, index=False)
    print(f"Saved Parquet: {parquet_path}")

    # Also save a lightweight JSONL version for easy inspection
    jsonl_path = output_dir / "batch2_historical_reference_2026-04-20_to_2026-05-17.jsonl"
    ref_df.to_json(jsonl_path, orient="records", lines=True, date_format="iso")
    print(f"Saved JSONL:  {jsonl_path}")

    # Create notes
    notes = f"""# Batch 2 Historical Reference Dataset

**Generated**: {datetime.now().isoformat()}
**Source Data**: BTCUSDT 1m, {df.index.min()} to {df.index.max()}
**Windows Covered**: {', '.join([f"{s}–{e}" for s, e in windows])}
**Total Records**: {len(ref_df)}
**Sampling**: Every 15 bars (~15–60 minutes depending on resampling)

## How This Data Was Generated
- Direct calls to the canonical functions in `trading_bot/execution_helpers.py` (delegating to the unified `batch2_rich.py`):
  - `compute_batch2_exit_context`
  - `compute_batch2_market_context`
  - `compute_batch2_composite_conviction`
- Regime labels obtained via the project's standard regime detection (best effort).
- Each record represents the Batch 2 context the shadow logic would have produced at that moment in history.

## Columns
- timestamp
- regime
- All fields from exit_context (prefixed exit_)
- All fields from market_context (prefixed market_)
- composite_conviction
- conviction_components (dict)
- conviction_source

## Usage for Analysis
Join on timestamp (or nearest timestamp) with `experiment_ab_*.jsonl` events from paper runs on the same periods.
Compare:
- shadow exit recommendations vs actual paper exits
- composite_conviction at signal time vs whether the paper system took the trade
- market context evolution vs realized volatility / outcomes

## Notes
- This is "shadow ground truth" using the logic as of 2026-05-30.
- If the Batch 2 functions are updated later, regenerate this dataset for apples-to-apples comparison.
"""

    notes_path = output_dir / "README.md"
    notes_path.write_text(notes)
    print(f"Saved README: {notes_path}")

    print("\n=== Instance 2 Complete ===")
    print(f"Output directory: {output_dir}")


if __name__ == "__main__":
    main()
