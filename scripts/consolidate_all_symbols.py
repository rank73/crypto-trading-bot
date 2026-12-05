#!/usr/bin/env python3
"""
Consolidate all available symbols' 1-minute historical data.

This script reads all monthly CSV files for each symbol and interval from the
futures data directory and concatenates them into single {SYMBOL}_1m.csv files
in the historical directory.

Usage:
    python scripts/consolidate_all_symbols.py

Output:
    data/historical/{SYMBOL}_1m.csv for each available symbol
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

    Handles nested structure (SYMBOL/INTERVAL/SYMBOL-INTERVAL-*.csv).

    Args:
        symbol: Trading pair symbol (e.g., 'BTCUSDT')
        interval: Candle interval (e.g., '1m')
        monthly_dir: Path to monthly klines directory

    Returns:
        List of sorted file paths
    """
    pattern = f"{symbol}-{interval}-*.csv"

    # Try nested structure (SYMBOL/INTERVAL subdirectories)
    symbol_dir = monthly_dir / symbol
    if symbol_dir.exists():
        interval_dir = symbol_dir / interval
        if interval_dir.exists():
            files = sorted(interval_dir.glob(pattern))
            if files:
                logger.info(f"Found {len(files)} files in nested structure: {[f.name for f in files]}")
                return files

    return []


def consolidate_symbol(symbol: str, interval: str, monthly_dir: Path, output_dir: Path) -> bool:
    """
    Consolidate monthly files for a single symbol into a single CSV file.

    Args:
        symbol: Trading pair symbol (e.g., 'BTCUSDT')
        interval: Candle interval (e.g., '1m')
        monthly_dir: Path to monthly klines directory
        output_dir: Path to output directory

    Returns:
        True if successful, False otherwise
    """
    files = find_monthly_files(symbol, interval, monthly_dir)
    if not files:
        logger.warning(f"No files found for {symbol}-{interval}")
        return False

    logger.info(f"Concatenating {len(files)} files ({sum(f.stat().st_size for f in files) / 1e6:.1f} MB total)...")

    # Read and concatenate all files
    dfs = []
    for file in files:
        logger.info(f"Loading {file.name}...")
        df = pd.read_csv(file)
        dfs.append(df)

    # Concatenate all dataframes
    consolidated = pd.concat(dfs, ignore_index=True)

    # Sort by timestamp
    consolidated = consolidated.sort_values('open_time').reset_index(drop=True)

    # Select only 6 required columns
    required_cols = ['open_time', 'open', 'high', 'low', 'close', 'volume']
    available_cols = [col for col in required_cols if col in consolidated.columns]
    consolidated = consolidated[available_cols]

    # Save to output directory
    output_file = output_dir / f"{symbol}_{interval}.csv"
    logger.info(f"Saving consolidated data to {output_file}...")
    consolidated.to_csv(output_file, index=False)

    logger.info(f"Saved {len(consolidated)} rows to {output_file}")
    logger.info(f"Date range: {consolidated['open_time'].min()} to {consolidated['open_time'].max()}")

    return True


def main():
    """Main entry point."""
    parser = argparse.ArgumentParser(description="Consolidate all symbols' 1-minute historical data")
    parser.add_argument(
        "--symbol",
        type=str,
        default=None,
        help="Specific symbol to consolidate (e.g., BTCUSDT). If not provided, all available symbols are processed."
    )
    args = parser.parse_args()

    # Paths
    base_dir = Path("data/historical")
    futures_dir = base_dir / "futures" / "um" / "monthly" / "klines"
    output_dir = base_dir

    if not futures_dir.exists():
        logger.error(f"Futures directory not found: {futures_dir}")
        return

    # Find all available symbols
    if args.symbol:
        symbols = [args.symbol]
    else:
        symbols = [d.name for d in futures_dir.iterdir() if d.is_dir()]

    logger.info(f"Found {len(symbols)} symbols to process: {symbols}")

    # Process each symbol
    for symbol in symbols:
        logger.info(f"\n{'='*60}")
        logger.info(f"Processing {symbol}")
        logger.info(f"{'='*60}")

        try:
            success = consolidate_symbol(symbol, "1m", futures_dir, output_dir)
            if success:
                logger.info(f"Successfully consolidated {symbol}")
            else:
                logger.warning(f"No data found for {symbol}")
        except Exception as e:
            logger.error(f"Error processing {symbol}: {e}")
            logger.exception(e)

    logger.info(f"\n{'='*60}")
    logger.info("CONSOLIDATION COMPLETE")
    logger.info(f"{'='*60}")


if __name__ == "__main__":
    main()
