#!/usr/bin/env python3
"""
Test script to run vectorized backtester on 30 days of BTCUSDT data using 1m interval.
"""

import sys
import argparse
sys.path.insert(0, '.')

from trading_bot.config import Config
from trading_bot.vectorized_backtester import run_backtest
from collections import Counter


def run_30day_backtest():
    """Run backtest on 30 days of BTCUSDT data."""
    print("=" * 60)
    print("Vectorized Backtester Test - 30 Days")
    print("=" * 60)

    # Load config
    config = Config()
    print(f"\nConfig loaded from: {config.config_path}")
    print(f"Initial Balance: ${config.INITIAL_BALANCE:,.2f}")
    print(f"Fee Rate: {config.FEE_RATE}")
    print(f"Max Position Value: ${config.MAX_POSITION_VALUE_USDT:,.2f}")

    # Run backtest on 30 days with 1m interval
    print("\n" + "=" * 60)
    print("Running backtest on 30 days of BTCUSDT data (1m candles)...")
    print("=" * 60)

    results = run_backtest(
        config=config,
        symbol="BTCUSDT",
        days=30,
        interval="1m",
    )

    if 'error' in results:
        print(f"\nERROR: {results['error']}")
        return None

    print("\n" + "=" * 60)
    print("BACKTEST RESULTS")
    print("=" * 60)

    # Print summary statistics
    perf = results['performance']
    print(f"\nTotal Trades: {perf['num_trades']}")
    print(f"Final Capital: ${perf['final_capital']:,.2f}")
    print(f"Total Return: ${perf['total_return']:,.2f}")
    print(f"Total Return %: {perf['total_return_pct']:.2f}%")
    print(f"Win Rate: {perf['win_rate']:.2f}%")

    # Count exit reasons
    exit_reasons = [t['exit_reason'] for t in results['trades']]
    reasons = Counter(exit_reasons)

    print("\n" + "=" * 60)
    print("EXIT REASON BREAKDOWN")
    print("=" * 60)
    for reason, count in reasons.most_common():
        pct = (count / len(results['trades'])) * 100
        print(f"  {reason}: {count} ({pct:.1f}%)")

    # Calculate win/loss
    wins = [t for t in results['trades'] if t['pnl'] > 0]
    losses = [t for t in results['trades'] if t['pnl'] < 0]
    break_even = [t for t in results['trades'] if t['pnl'] == 0]

    print("\n" + "=" * 60)
    print("WIN/LOSS BREAKDOWN")
    print("=" * 60)
    print(f"  Winning Trades: {len(wins)} ({len(wins)/len(results['trades'])*100:.1f}%)")
    print(f"  Losing Trades: {len(losses)} ({len(losses)/len(results['trades'])*100:.1f}%)")
    print(f"  Break Even: {len(break_even)} ({len(break_even)/len(results['trades'])*100:.1f}%)")

    # Show PnL stats
    pnl_values = [t['pnl'] for t in results['trades']]
    print("\n" + "=" * 60)
    print("PnL STATISTICS")
    print("=" * 60)
    print(f"  Total PnL: ${sum(pnl_values):,.2f}")
    print(f"  Average PnL: ${sum(pnl_values)/len(pnl_values):,.2f}")
    print(f"  Max Win: ${max(pnl_values):,.2f}")
    print(f"  Max Loss: ${min(pnl_values):,.2f}")

    # Show first 5 trades
    print("\n" + "=" * 60)
    print("FIRST 5 TRADES")
    print("=" * 60)
    for i, trade in enumerate(results['trades'][:5]):
        print(f"\n  Trade {i+1}:")
        print(f"    Entry: ${trade['entry_price']:.2f}")
        print(f"    Exit: ${trade['exit_price']:.2f}")
        print(f"    PnL: ${trade['pnl']:.2f}")
        print(f"    Exit Reason: {trade['exit_reason']}")

    print("\n" + "=" * 60)
    print("BACKTEST COMPLETE")
    print("=" * 60)

    return results


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Run 30-day backtest")
    args = parser.parse_args()

    run_30day_backtest()
