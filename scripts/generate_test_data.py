"""
Generate test data for trading bot tests.

Creates recent BTC/USDT and ETH/USDT data for tests that require
current/recent market data.

Usage:
    python scripts/generate_test_data.py [--days N] [--symbols BTCUSDT ETHUSDT]
"""

import argparse
import os
from datetime import datetime, timedelta
from pathlib import Path

import numpy as np
import pandas as pd


def generate_ohlcv_data(
    symbol: str,
    days: int = 14,
    interval: str = "1m",
    seed: int = 42
) -> pd.DataFrame:
    """
    Generate realistic OHLCV test data.

    Args:
        symbol: Trading symbol (e.g., 'BTCUSDT')
        days: Number of days of data to generate
        interval: Time interval ('1m', '5m', '15m', '1h')
        seed: Random seed for reproducibility

    Returns:
        DataFrame with OHLCV data
    """
    np.random.seed(seed)

    # Parse interval
    interval_minutes = {
        '1m': 1,
        '5m': 5,
        '15m': 15,
        '30m': 30,
        '1h': 60,
        '4h': 240,
        '1d': 1440
    }
    minutes = interval_minutes.get(interval, 1)

    # Calculate number of rows
    total_minutes = days * 24 * 60
    num_rows = total_minutes // minutes

    # Base prices
    base_prices = {
        'BTCUSDT': 50000,
        'ETHUSDT': 3000,
        'SOLUSDT': 100
    }
    base_price = base_prices.get(symbol, 50000)

    # Generate price series with realistic volatility
    # Use geometric Brownian motion for realistic price movements
    dt = minutes / (24 * 60)  # fraction of day
    mu = 0.0001  # small positive drift
    sigma = 0.02  # 2% daily volatility

    # Generate returns
    returns = np.random.normal(mu * dt, sigma * np.sqrt(dt), num_rows)

    # Convert returns to prices
    prices = base_price * np.exp(np.cumsum(returns))

    # Generate OHLCV data
    timestamps = pd.date_range(
        end=datetime.now(),
        periods=num_rows,
        freq=f'{minutes}min'
    )

    # Create DataFrame
    df = pd.DataFrame({
        'timestamp': timestamps.astype(np.int64) // 10**6,  # milliseconds
        'open': prices[:-1],
        'high': [max(prices[i], prices[i+1]) + np.random.uniform(5, 20) for i in range(num_rows-1)],
        'low': [min(prices[i], prices[i+1]) - np.random.uniform(5, 20) for i in range(num_rows-1)],
        'close': prices[1:],
        'volume': np.random.uniform(100, 10000, num_rows-1) * np.random.choice([0.5, 1, 2], num_rows-1)
    })

    return df


def save_data(df: pd.DataFrame, symbol: str, data_dir: Path) -> None:
    """Save DataFrame to CSV file."""
    filename = f"{symbol}.csv"
    filepath = data_dir / filename

    # Ensure directory exists
    data_dir.mkdir(parents=True, exist_ok=True)

    # Save to CSV
    df.to_csv(filepath, index=False)
    print(f"Generated {len(df)} rows to {filepath}")


def main():
    parser = argparse.ArgumentParser(
        description="Generate test data for trading bot tests"
    )
    parser.add_argument(
        "--days",
        type=int,
        default=14,
        help="Number of days of data to generate (default: 14)"
    )
    parser.add_argument(
        "--interval",
        type=str,
        default="1m",
        choices=["1m", "5m", "15m", "1h"],
        help="Time interval for data (default: 1m)"
    )
    parser.add_argument(
        "--symbols",
        type=str,
        nargs="+",
        default=["BTCUSDT", "ETHUSDT"],
        help="Symbols to generate data for (default: BTCUSDT ETHUSDT)"
    )
    parser.add_argument(
        "--output-dir",
        type=str,
        default="data",
        help="Output directory for data files (default: data)"
    )

    args = parser.parse_args()

    print(f"Generating test data...")
    print(f"  Days: {args.days}")
    print(f"  Interval: {args.interval}")
    print(f"  Symbols: {args.symbols}")
    print(f"  Output: {args.output_dir}")
    print()

    data_dir = Path(args.output_dir)

    for symbol in args.symbols:
        df = generate_ohlcv_data(symbol, args.days, args.interval)
        save_data(df, symbol, data_dir)
        print()

    print("Done!")


if __name__ == "__main__":
    main()
