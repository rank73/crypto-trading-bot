#!/usr/bin/env python3
"""Append recent daily data to BTCUSDT_1m.csv."""

import pandas as pd
from pathlib import Path

# Paths
DATA_DIR = Path("./data/historical")
DAILY_DIR = DATA_DIR / "futures" / "um" / "daily" / "klines" / "BTCUSDT" / "1m"
MAIN_FILE = DATA_DIR / "BTCUSDT_1m.csv"

# Columns for daily files (Binance 1m klines)
DAILY_COLUMNS = ["open_time", "open", "high", "low", "close", "volume", "close_time",
                   "quote_volume", "trades", "taker_base_volume", "taker_quote_volume", "ignore"]

# Columns for main file
MAIN_COLUMNS = ["timestamp", "open", "high", "low", "close", "volume"]

def append_recent_data():
    """Load daily files and append to main CSV."""
    # Get all daily files for May 2026
    daily_files = sorted(DAILY_DIR.glob("BTCUSDT-1m-2026-05*.csv"))
    print(f"Found {len(daily_files)} daily files for May 2026")

    # Load and concatenate all daily files
    dfs = []
    for file_path in daily_files:
        # header=0 to skip the header row in daily files
        df = pd.read_csv(file_path, header=0, names=DAILY_COLUMNS)
        # Select columns and rename to match main file format
        df = df[["open_time", "open", "high", "low", "close", "volume"]].copy()
        df.columns = MAIN_COLUMNS
        dfs.append(df)
        print(f"  Loaded {file_path.name}: {len(df)} candles")

    # Concatenate all daily data
    recent_data = pd.concat(dfs, ignore_index=True)
    recent_data = recent_data.sort_values("timestamp").reset_index(drop=True)

    print(f"\nTotal recent candles: {len(recent_data):,}")

    # Load existing main file
    print(f"Loading existing {MAIN_FILE.name}...")
    existing = pd.read_csv(MAIN_FILE)
    print(f"Existing candles: {len(existing):,}")
    print(f"Existing end: {existing['timestamp'].max()}")

    # Ensure consistent types - convert to float for consistency
    existing["timestamp"] = existing["timestamp"].astype(float)
    recent_data["timestamp"] = recent_data["timestamp"].astype(float)

    # Append recent data
    combined = pd.concat([existing, recent_data], ignore_index=True)
    combined = combined.sort_values("timestamp").reset_index(drop=True)

    # Save updated file
    combined.to_csv(MAIN_FILE, index=False)
    print(f"\nUpdated {MAIN_FILE.name}:")
    print(f"  Total candles: {len(combined):,}")
    print(f"  End timestamp: {combined['timestamp'].max()}")
    from datetime import datetime
    print(f"  End date: {datetime.utcfromtimestamp(combined['timestamp'].max()/1000).strftime('%Y-%m-%d %H:%M:%S UTC')}")

if __name__ == "__main__":
    append_recent_data()
