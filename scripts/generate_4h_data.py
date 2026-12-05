#!/usr/bin/env python3
"""
Generate 4h OHLCV dataset from 1m historical data for HMM training.

Usage:
    python scripts/generate_4h_data.py
"""

import pandas as pd
import numpy as np
from pathlib import Path
from datetime import datetime


def main():
    """Generate 4h dataset from 1m data."""
    # Paths
    project_root = Path(__file__).parent.parent
    data_dir = project_root / "data" / "historical"

    # Load consolidated 1m data
    print("Loading 1m data...")
    df_1m_path = data_dir / "BTCUSDT_1m.csv"

    if not df_1m_path.exists():
        # Try to load from yearly files
        print("Consolidated file not found, loading from yearly files...")
        dfs = []
        for year_file in sorted(data_dir.glob("BTCUSDT_1m_*.csv")):
            print(f"  Loading {year_file.name}...")
            df = pd.read_csv(year_file)
            dfs.append(df)
        df_1m = pd.concat(dfs, ignore_index=True)
    else:
        df_1m = pd.read_csv(df_1m_path)

    print(f"Loaded {len(df_1m):,} 1m candles")
    print(f"Date range: {df_1m['timestamp'].min()} to {df_1m['timestamp'].max()}")

    # Convert timestamp if needed
    if df_1m['timestamp'].dtype in ['int64', 'int32', 'float64']:
        df_1m['timestamp'] = pd.to_datetime(df_1m['timestamp'], unit='ms')
    elif df_1m['timestamp'].dtype in ['object', 'str']:
        df_1m['timestamp'] = pd.to_datetime(df_1m['timestamp'])

    # Set timestamp as index
    df_1m = df_1m.set_index('timestamp')

    # Resample to 4h
    print("\nResampling to 4h...")
    df_4h = df_1m.resample('4h').agg({
        'open': 'first',
        'high': 'max',
        'low': 'min',
        'close': 'last',
        'volume': 'sum'
    }).dropna()

    # Reset index
    df_4h = df_4h.reset_index()
    df_4h = df_4h.rename(columns={'index': 'timestamp'})

    # Save to file
    output_path = data_dir / "BTCUSDT_4h.csv"
    df_4h.to_csv(output_path, index=False)

    print(f"\nSaved {len(df_4h):,} 4h candles to {output_path}")
    print(f"Date range: {df_4h['timestamp'].min()} to {df_4h['timestamp'].max()}")
    print(f"Total trading days: {(df_4h['timestamp'].max() - df_4h['timestamp'].min()).days / 365:.1f} years")

    # Show sample
    print("\nSample data:")
    print(df_4h.head())
    print(df_4h.tail())

    # Statistics
    print("\nStatistics:")
    print(f"  Min close: ${df_4h['close'].min():,.2f}")
    print(f"  Max close: ${df_4h['close'].max():,.2f}")
    print(f"  Avg volume: {df_4h['volume'].mean():,.0f} USDT")


if __name__ == '__main__':
    main()
