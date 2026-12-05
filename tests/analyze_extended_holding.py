#!/usr/bin/env python3
"""
Extended Holding Analysis Script

This script analyzes what would have happened if we held positions longer
before closing them. It simulates holding stop-loss trades for X additional
candles to see recovery rates.

Key Insight: BTC is mean-reverting. Many stop-loss trades would have recovered
if given more time.
"""

import sys
import pandas as pd
import numpy as np
from datetime import datetime, timedelta
from typing import Dict, List, Tuple, Any

sys.path.insert(0, '.')

from trading_bot.config import Config
from trading_bot.vectorized_backtester import run_backtest
from trading_bot.data_loader import DataLoader


def load_backtest_data(symbol: str = "BTCUSDT", days: int = 90, interval: str = "15m") -> pd.DataFrame:
    """Load OHLCV data for analysis."""
    data_loader = DataLoader()
    df = data_loader.load(
        symbol=symbol,
        interval=interval,
        start_days_ago=days,
        start_date=None,
        end_date=None,
        data_file="BTCUSDT_1m.csv"
    )
    return df


def analyze_extended_holding(
    trades: List[Dict[str, Any]],
    df: pd.DataFrame,
    holding_periods: List[int] = [7, 14, 30, 60, 120]
) -> Dict[str, Any]:
    """
    Analyze what would have happened if we held stop-loss trades longer.

    Args:
        trades: List of trade dicts from backtest
        df: OHLCV DataFrame
        holding_periods: List of additional candles to hold (at 15m interval)

    Returns:
        Analysis results with recovery rates for each holding period
    """
    results = {
        'holding_periods': {},
        'summary': {}
    }

    # Filter stop-loss trades
    sl_trades = [t for t in trades if t.get('exit_reason') == 'stop_loss']

    print(f"\n{'='*60}")
    print(f"STOP-LOSS TRADES: {len(sl_trades)}")
    print(f"{'='*60}\n")

    if not sl_trades:
        print("No stop-loss trades to analyze.")
        return results

    # Get the entry timestamps from trades to understand the data range
    print("Sample stop-loss trades:")
    for i, trade in enumerate(sl_trades[:3]):
        entry_time = trade.get('entry_timestamp')
        entry_price = trade.get('entry_price', 0)
        exit_price = trade.get('exit_price', 0)
        side = trade.get('side', 'long')
        print(f"  Trade {i+1}: Entry=${entry_price:.2f}, Exit=${exit_price:.2f}, Side={side}")
        if entry_time:
            print(f"    Entry time: {entry_time}")
    print()

    # Analyze each holding period
    for candles in holding_periods:
        recovered = 0
        still_lost = 0
        break_even = 0
        pnl_changes = []
        skipped = 0

        for trade in sl_trades:
            entry_time = trade.get('entry_timestamp')
            entry_price = trade.get('entry_price', 0)
            exit_price = trade.get('exit_price', 0)
            side = trade.get('side', 'long')

            if not entry_time or entry_price == 0:
                skipped += 1
                continue

            # Calculate target time (entry + candles * 15 minutes)
            timedelta_diff = timedelta(minutes=15 * candles)
            target_time = entry_time + timedelta_diff

            # Find the closest candle at or before target_time
            # Use vectorized search for efficiency
            timestamps = df['timestamp'].values
            target_ts = target_time.value if hasattr(target_time, 'value') else target_time

            # Find index where timestamp <= target_time
            mask = timestamps <= target_ts
            if not mask.any():
                skipped += 1
                continue

            # Get the last candle before target_time
            valid_indices = np.where(mask)[0]
            last_valid_idx = valid_indices[-1]
            price_at_target = df.iloc[last_valid_idx]['close']

            # Calculate PnL at target time
            if side == 'long':
                pnl_pct = (price_at_target - entry_price) / entry_price
            else:  # short
                pnl_pct = (entry_price - price_at_target) / entry_price

            # Determine outcome
            if pnl_pct > 0.0001:  # Use small threshold to avoid floating point issues
                recovered += 1
                pnl_changes.append(pnl_pct * 100)
            elif pnl_pct < -0.0001:
                still_lost += 1
                pnl_changes.append(pnl_pct * 100)
            else:
                break_even += 1
                pnl_changes.append(0)

        # Calculate statistics
        total = recovered + still_lost + break_even
        recovery_rate = (recovered / total * 100) if total > 0 else 0
        avg_pnl_change = (sum(pnl_changes) / len(pnl_changes)) if pnl_changes else 0

        results['holding_periods'][candles] = {
            'recovered': recovered,
            'still_lost': still_lost,
            'break_even': break_even,
            'total': total,
            'recovery_rate': recovery_rate,
            'avg_pnl_change': avg_pnl_change,
            'skipped': skipped
        }

        print(f"  Hold +{candles} candles (15m = {candles*15} min):")
        print(f"    Recovered: {recovered} ({recovery_rate:.1f}%)")
        print(f"    Still Lost: {still_lost}")
        print(f"    Break Even: {break_even}")
        print(f"    Avg PnL Change: {avg_pnl_change:.2f}%")
        print()

    # Summary analysis
    print(f"{'='*60}")
    print(f"SUMMARY: Extended Holding Analysis")
    print(f"{'='*60}\n")

    # Find the best holding period
    best_period = None
    best_recovery = 0

    for candles, data in results['holding_periods'].items():
        if data['recovery_rate'] > best_recovery:
            best_recovery = data['recovery_rate']
            best_period = candles

    if best_period:
        print(f"  Best holding period: +{best_period} candles ({best_recovery:.1f}% recovery)")
        print(f"\n  Recommendation:")
        print(f"    - Consider holding stop-loss trades for at least {best_period} candles")
        print(f"    - This would have improved recovery rate by {best_recovery:.1f}%")
        print(f"    - Consider using trailing stops instead of hard SL")
        print(f"    - Or widen SL levels to give trades more room")

    return results


def main():
    """Run the extended holding analysis."""
    print("="*60)
    print("EXTENDED HOLDING ANALYSIS")
    print("="*60)

    # Load config and run backtest
    config = Config()

    print("\nRunning backtest to get trade data...")
    results = run_backtest(
        config=config,
        symbol="BTCUSDT",
        days=90,
        interval="15m",
        data_file="BTCUSDT_1m.csv",
    )

    trades = results.get('trades', [])

    # Load OHLCV data
    print("\nLoading OHLCV data for analysis...")
    df = load_backtest_data(symbol="BTCUSDT", days=90, interval="15m")

    # Analyze extended holding
    print("\nAnalyzing extended holding periods...")
    holding_periods = [7, 14, 30, 60, 120]  # 1.75h, 3.5h, 7.5h, 15h, 30h at 15m
    analysis_results = analyze_extended_holding(trades, df, holding_periods)

    print("\n" + "="*60)
    print("ANALYSIS COMPLETE")
    print("="*60)

    return analysis_results


if __name__ == "__main__":
    main()
