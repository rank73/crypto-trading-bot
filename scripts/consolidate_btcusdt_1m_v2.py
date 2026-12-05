#!/usr/bin/env python3
"""Consolidate Binance 1m BTCUSDT monthly files into single CSV."""

import pandas as pd
from pathlib import Path
from datetime import datetime

# Paths
DATA_DIR = Path("./data/historical")
MONTHLY_DIR = DATA_DIR / "futures" / "um" / "monthly" / "klines" / "BTCUSDT" / "1m"
OUTPUT_FILE = DATA_DIR / "BTCUSDT_1m.csv"

# Binance 1m klines columns (no header in raw files)
# open_time, open, high, low, close, volume, close_time, quote_volume, trades, taker_base_volume, taker_quote_volume, ignore
COLUMNS = ["open_time", "open", "high", "low", "close", "volume", "close_time",
           "quote_volume", "trades", "taker_base_volume", "taker_quote_volume", "ignore"]

def consolidate():
    """Load all monthly files and consolidate into single CSV."""
    print(f"Found {len(list(MONTHLY_DIR.glob('*.csv')))} monthly files")

    dfs = []
    for i, file_path in enumerate(sorted(MONTHLY_DIR.glob("*.csv"))):
        print(f"[{i+1}/{len(list(MONTHLY_DIR.glob('*.csv')))}] Loading {file_path.name}...")
        df = pd.read_csv(file_path, header=None, names=COLUMNS)
        dfs.append(df)

    # Concatenate all dataframes
    consolidated = pd.concat(dfs, ignore_index=True)

    # Sort by timestamp
    consolidated = consolidated.sort_values("open_time").reset_index(drop=True)

    # Save to historical directory
    output_path = DATA_DIR / "BTCUSDT_1m.csv"
    consolidated.to_csv(output_path, index=False)

    print(f"\nConsolidated {len(consolidated):,} candles")
    print(f"Date range: {consolidated['open_time'].min()} to {consolidated['open_time'].max()}")
    print(f"Saved to: {output_path}")
    print(f"File size: {output_path.stat().st_size / 1024 / 1024:.2f} MB")

if __name__ == "__main__":
    consolidate()
