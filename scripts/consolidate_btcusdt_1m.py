#!/usr/bin/env python3
"""
Consolidate BTCUSDT 1-minute historical data.

This script reads all monthly BTCUSDT-1m-YYYY-MM.csv files from the
futures data directory and concatenates them into a single
BTCUSDT_1m.csv file in the historical directory.

Usage:
    python scripts/consolidate_btcusdt_1m.py

Output:
    data/historical/BTCUSDT_1m.csv (consolidated, 655200+ candles, 6 columns)
    data/historical/BTCUSDT_1m_old.csv (backup of original small file, if exists)

Fixes:
    - Handles nested directory structure (monthly/klines/SYMBOL/INTERVAL/)
    - Selects only 6 required columns (timestamp, open, high, low, close, volume)
    - Correct backup logic (doesn't overwrite consolidated file)
"""

import argparse
import logging
from pathlib import Path
from datetime import datetime

import pandas as pd

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s | %(levelname)s | %(message)s'
)
logger = logging.getLogger(__name__)


def find_monthly_files(symbol: str, interval: str, monthly_dir: Path) -> list[Path]:
    """
    Find all monthly CSV files for a symbol and interval.

    Handles both flat structure (monthly_dir/SYMBOL-INTERVAL-*.csv)
    and nested structure (monthly_dir/SYMBOL/INTERVAL/SYMBOL-INTERVAL-*.csv).

    Args:
        symbol: Trading pair symbol (e.g., 'BTCUSDT')
        interval: Candle interval (e.g., '1m')
        monthly_dir: Path to monthly klines directory

    Returns:
        List of sorted file paths
    """
    pattern = f"{symbol}-{interval}-*.csv"

    # First, try flat structure (files directly in monthly_dir)
    files = list(monthly_dir.glob(pattern))

    if files:
        logger.info(f"Found {len(files)} files in flat structure: {[f.name for f in files]}")
        return files

    # Try nested structure (SYMBOL/INTERVAL subdirectory)
    symbol_dir = monthly_dir / symbol
    interval_dir = symbol_dir / interval
    if interval_dir.exists():
        files = list(interval_dir.glob(pattern))
        if files:
            logger.info(f"Found {len(files)} files in nested structure: {[f.name for f in files]}")
            return files

    raise FileNotFoundError(
        f"No files found matching pattern '{pattern}'. "
        f"Checked: {monthly_dir} (flat) and {interval_dir} (nested)"
    )


def load_and_normalize_file(filepath: Path) -> pd.DataFrame:
    """
    Load a single CSV file and normalize column names.

    Binance futures data format (no header row):
    0: open_time, 1: open, 2: high, 3: low, 4: close, 5: volume,
    6: close_time, 7: quote_volume, 8: count, 9: taker_buy_volume,
    10: taker_buy_quote_volume, 11: ignore

    Returns:
        DataFrame with normalized columns (6 columns only)
    """
    # Read CSV without header (Binance format has no header row)
    df = pd.read_csv(filepath, header=None)

    # Select only required columns (indices 0-5) and normalize names
    # Binance CSV has 12 columns, we need only 6
    required_cols = [0, 1, 2, 3, 4, 5]
    df = df.iloc[:, required_cols]
    df.columns = ['timestamp', 'open', 'high', 'low', 'close', 'volume']

    return df


def consolidate_data(
    symbol: str,
    interval: str,
    monthly_dir: Path,
    output_dir: Path,
    output_file: str = "BTCUSDT_1m.csv",
    backup_file: str = "BTCUSDT_1m_old.csv"
) -> pd.DataFrame:
    """
    Consolidate all monthly files into a single CSV.

    Args:
        symbol: Trading pair symbol
        interval: Candle interval
        monthly_dir: Path to monthly klines directory
        output_dir: Directory for output file
        output_file: Name of output file
        backup_file: Name of backup file (original small file)

    Returns:
        Consolidated DataFrame
    """
    # Find all monthly files
    files = find_monthly_files(symbol, interval, monthly_dir)

    # Load and normalize each file
    dataframes = []
    total_rows = 0

    for filepath in files:
        logger.info(f"Loading {filepath.name}...")
        df = load_and_normalize_file(filepath)
        dataframes.append(df)
        total_rows += len(df)

    # Concatenate all DataFrames
    logger.info(f"Concatenating {len(dataframes)} files ({total_rows} total rows)...")
    combined = pd.concat(dataframes, ignore_index=True)

    # Ensure timestamp is numeric (convert from string if needed)
    combined['timestamp'] = pd.to_numeric(combined['timestamp'], errors='coerce')

    # Drop rows with missing timestamps (empty rows from CSV)
    combined = combined.dropna(subset=['timestamp'])

    # Sort by timestamp (just to be safe)
    combined = combined.sort_values('timestamp').reset_index(drop=True)

    # Remove trailing empty rows
    combined = combined.iloc[:-3] if len(combined) > 3 else combined

    # Save consolidated data
    output_path = output_dir / output_file
    logger.info(f"Saving consolidated data to {output_path}...")
    combined.to_csv(output_path, index=False)

    # Backup original small file from nested directory
    original_path = monthly_dir / symbol / interval / "BTCUSDT_1m.csv"
    backup_path = output_dir / backup_file
    if original_path.exists():
        logger.info(f"Backing up original file to {backup_path}...")
        original_path.rename(backup_path)

        # Verify backup
        backup_df = pd.read_csv(backup_path)
        logger.info(f"Backup created: {len(backup_df)} rows (original)")
    else:
        logger.info(f"No original file to backup at {original_path}")

    # Report summary
    logger.info("\n" + "=" * 60)
    logger.info("CONSOLIDATION COMPLETE")
    logger.info("=" * 60)
    logger.info(f"Symbol: {symbol}")
    logger.info(f"Interval: {interval}")
    logger.info(f"Files processed: {len(files)}")
    logger.info(f"Total rows: {len(combined)}")
    logger.info(f"Date range: {combined['timestamp'].min()} to {combined['timestamp'].max()}")
    logger.info(f"Output: {output_path}")
    logger.info(f"Backup: {backup_path if backup_path.exists() else 'N/A'}")
    logger.info("=" * 60)

    return combined


def main():
    parser = argparse.ArgumentParser(
        description="Consolidate BTCUSDT 1-minute historical data"
    )
    parser.add_argument(
        "--symbol",
        default="BTCUSDT",
        help="Trading pair symbol (default: BTCUSDT)"
    )
    parser.add_argument(
        "--interval",
        default="1m",
        help="Candle interval (default: 1m)"
    )
    parser.add_argument(
        "--monthly-dir",
        default=None,
        help="Path to monthly klines directory (auto-detected if not specified)"
    )
    parser.add_argument(
        "--output-dir",
        default=None,
        help="Path to output directory (auto-detected if not specified)"
    )
    parser.add_argument(
        "--output-file",
        default="BTCUSDT_1m.csv",
        help="Name of output file (default: BTCUSDT_1m.csv)"
    )
    parser.add_argument(
        "--backup-file",
        default="BTCUSDT_1m_old.csv",
        help="Name of backup file (default: BTCUSDT_1m_old.csv)"
    )

    args = parser.parse_args()

    # Auto-detect directories
    project_root = Path(__file__).parent.parent
    if args.monthly_dir is None:
        args.monthly_dir = project_root / "data" / "historical" / "futures" / "um" / "monthly" / "klines"
    if args.output_dir is None:
        args.output_dir = project_root / "data" / "historical"

    # Ensure output directory exists
    args.output_dir.mkdir(parents=True, exist_ok=True)

    try:
        consolidated = consolidate_data(
            symbol=args.symbol,
            interval=args.interval,
            monthly_dir=args.monthly_dir,
            output_dir=args.output_dir,
            output_file=args.output_file,
            backup_file=args.backup_file
        )
        logger.info("\nScript completed successfully!")
        return 0
    except Exception as e:
        logger.error(f"Error: {e}")
        import traceback
        traceback.print_exc()
        return 1


if __name__ == "__main__":
    exit(main())
