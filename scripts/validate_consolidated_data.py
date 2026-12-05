#!/usr/bin/env python3
"""
Validate consolidated historical data for integrity and consistency.

Checks:
- Column count and names
- Timestamp ordering (strictly ascending)
- Duplicate timestamps
- Price range validity (high >= low, open/close within [low, high])
- NaN/inf values
- Date range coverage
- Reasonable price ranges
"""

import argparse
import logging
from pathlib import Path
from datetime import datetime

import pandas as pd

logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s | %(levelname)s | %(message)s'
)
logger = logging.getLogger(__name__)


def validate_data(filepath: Path) -> dict:
    """
    Validate consolidated data file.

    Returns:
        dict with validation results
    """
    results = {
        'valid': True,
        'errors': [],
        'warnings': [],
        'stats': {}
    }

    try:
        # Load data
        logger.info(f"Loading {filepath}...")
        df = pd.read_csv(filepath)
        logger.info(f"Loaded {len(df)} rows")

        # Check column count
        expected_cols = ['timestamp', 'open', 'high', 'low', 'close', 'volume']
        if list(df.columns) != expected_cols:
            results['errors'].append(
                f"Column mismatch. Expected {expected_cols}, got {list(df.columns)}"
            )
            results['valid'] = False
        else:
            results['stats']['columns'] = list(df.columns)

        # Check for NaN/inf values
        numeric_cols = ['open', 'high', 'low', 'close', 'volume']
        for col in numeric_cols:
            nan_count = df[col].isna().sum()
            if nan_count > 0:
                results['errors'].append(
                    f"Column '{col}' has {nan_count} NaN values"
                )
                results['valid'] = False

            inf_count = df[col].abs().sum() == float('inf')
            if inf_count:
                results['errors'].append(
                    f"Column '{col}' contains inf values"
                )
                results['valid'] = False

        # Check timestamp ordering
        timestamps = df['timestamp'].values
        is_sorted = all(timestamps[i] <= timestamps[i+1] for i in range(len(timestamps)-1))
        if not is_sorted:
            # Find first out-of-order
            for i in range(len(timestamps)-1):
                if timestamps[i] > timestamps[i+1]:
                    results['errors'].append(
                        f"Timestamps not sorted. First error at row {i}: "
                        f"{timestamps[i]} > {timestamps[i+1]}"
                    )
                    results['valid'] = False
                    break

        # Check for duplicate timestamps
        unique_ts = len(set(timestamps))
        if unique_ts != len(timestamps):
            dup_count = len(timestamps) - unique_ts
            results['errors'].append(
                f"Found {dup_count} duplicate timestamps"
            )
            results['valid'] = False

        # Check price ranges
        price_cols = ['open', 'high', 'low', 'close']
        for i, row in df.iterrows():
            # high >= low
            if row['high'] < row['low']:
                results['errors'].append(
                    f"Row {i}: high ({row['high']}) < low ({row['low']})"
                )
                results['valid'] = False

            # open and close within [low, high]
            if row['open'] < row['low'] or row['open'] > row['high']:
                results['errors'].append(
                    f"Row {i}: open ({row['open']}) outside [low, high]"
                )
                results['valid'] = False
            if row['close'] < row['low'] or row['close'] > row['high']:
                results['errors'].append(
                    f"Row {i}: close ({row['close']}) outside [low, high]"
                )
                results['valid'] = False

        # Check for negative volumes
        if (df['volume'] < 0).any():
            neg_vol_rows = df[df['volume'] < 0].shape[0]
            results['errors'].append(
                f"Found {neg_vol_rows} rows with negative volume"
            )
            results['valid'] = False

        # Date range
        min_ts = df['timestamp'].min()
        max_ts = df['timestamp'].max()
        min_dt = datetime.utcfromtimestamp(min_ts / 1000)
        max_dt = datetime.utcfromtimestamp(max_ts / 1000)
        results['stats']['date_range'] = f"{min_dt.strftime('%Y-%m-%d')} to {max_dt.strftime('%Y-%m-%d')}"

        # Expected range (Jan 2025 - Jul 2026)
        expected_start = datetime(2025, 1, 1)
        expected_end = datetime(2026, 7, 31, 23, 59, 59)
        if min_dt < expected_start:
            results['warnings'].append(
                f"Data starts before expected ({min_dt} < {expected_start})"
            )
        if max_dt > expected_end:
            results['warnings'].append(
                f"Data extends beyond expected ({max_dt} > {expected_end})"
            )

        # Price range sanity check (BTC should be in reasonable range)
        min_price = df['low'].min()
        max_price = df['high'].max()
        results['stats']['price_range'] = f"${min_price:,.2f} to ${max_price:,.2f}"

        if min_price < 10000 or max_price > 1000000:
            results['warnings'].append(
                f"Price range ({min_price:,.2f} to {max_price:,.2f}) seems unusual for BTC"
            )

        # Row count sanity check (60 seconds * 60 minutes * 24 hours * expected_days)
        # 15 monthly files * ~43200 rows/month = ~648000 expected
        expected_rows = 15 * 43200  # ~15 months
        if abs(len(df) - expected_rows) > expected_rows * 0.1:
            results['warnings'].append(
                f"Row count ({len(df)}) differs significantly from expected (~{expected_rows})"
            )

    except Exception as e:
        results['errors'].append(f"Error loading file: {e}")
        results['valid'] = False

    return results


def main():
    parser = argparse.ArgumentParser(description="Validate consolidated historical data")
    parser.add_argument(
        "filepath",
        nargs="?",
        default="data/historical/BTCUSDT_1m.csv",
        help="Path to consolidated CSV file"
    )

    args = parser.parse_args()
    filepath = Path(args.filepath)

    if not filepath.exists():
        print(f"Error: File not found: {filepath}")
        return 1

    results = validate_data(filepath)

    # Print summary
    print("\n" + "=" * 60)
    print("VALIDATION RESULTS")
    print("=" * 60)

    if results['valid']:
        print("Status: VALID")
    else:
        print("Status: INVALID")

    if results['stats']:
        print(f"\nStats:")
        for key, value in results['stats'].items():
            print(f"  {key}: {value}")

    if results['warnings']:
        print(f"\nWarnings ({len(results['warnings'])}):")
        for w in results['warnings']:
            print(f"  - {w}")

    if results['errors']:
        print(f"\nErrors ({len(results['errors'])}):")
        for e in results['errors']:
            print(f"  - {e}")

    return 0 if results['valid'] else 1


if __name__ == "__main__":
    exit(main())
