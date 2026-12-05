#!/usr/bin/env python3
"""
Task 1: MA + RSI Internal Filter Kill Report

Produces precise per-filter breakdown of where potential signals die
inside the MA Crossover and RSI runners on recent data.

This is for determining the smallest useful temporary relaxations
for the next focused paper collection window.
"""

import pandas as pd
import numpy as np
from pathlib import Path
from typing import Dict, Any, List

from trading_bot.data_loader import DataLoader
from trading_bot.strategies.helpers.strategy_runners import (
    run_ma_strategy_vectorized,
    run_rsi_strategy_vectorized,
)


def analyze_ma_kill_rates(
    df: pd.DataFrame,
    short_period: int = 10,
    long_period: int = 50,
    thresholds: List[float] = None,
) -> Dict[str, Any]:
    """
    For a range of min_crossover_pct values, count how many actual crossovers
    are killed by the threshold.
    """
    if thresholds is None:
        thresholds = [0.05, 0.03, 0.01, 0.005, 0.003, 0.001]

    # First, run with extremely lenient threshold to capture all crossovers
    ma_all = run_ma_strategy_vectorized(
        df, "BTCUSDT",
        short_period=short_period,
        long_period=long_period,
        min_crossover_pct=0.0001,  # extremely lenient to capture raw crossovers
    )

    all_signals = ma_all['signals']
    total_potential_crossovers = len(all_signals)  # This is actually the number that passed the tiny threshold

    # Better approach: re-implement just the crossover detection part to count raw crossovers
    # For accuracy, we'll calculate raw crossovers directly here.

    close_prices = df['close'].values
    short_ma = pd.Series(close_prices).rolling(window=short_period).mean()
    long_ma = pd.Series(close_prices).rolling(window=long_period).mean()
    valid_mask = ~short_ma.isna() & ~long_ma.isna()

    prev_short = np.roll(short_ma, 1)
    prev_long = np.roll(long_ma, 1)
    if len(prev_short) > 0:
        prev_short[0] = np.nan
        prev_long[0] = np.nan

    crossed_up = (prev_short <= prev_long) & (short_ma > long_ma) & (~np.isnan(prev_short)) & (~np.isnan(prev_long)) & valid_mask
    crossed_down = (prev_short >= prev_long) & (short_ma < long_ma) & (~np.isnan(prev_short)) & (~np.isnan(prev_long)) & valid_mask

    raw_crossovers = int((crossed_up | crossed_down).sum())

    results = {
        "total_bars": len(df),
        "raw_crossovers_detected": raw_crossovers,
        "threshold_results": []
    }

    for thresh in thresholds:
        killed_by_threshold = 0
        for sig in all_signals:
            # We need the pct_change. The current runner doesn't store it on signals easily.
            # Workaround: re-calculate for signals that would have been generated at this thresh.
            pass  # We'll do a cleaner version below

    # Cleaner approach: count how many raw crossovers would survive each threshold
    survivors_at_threshold = {}
    for thresh in thresholds:
        survivors = 0
        for i in range(len(df)):
            if crossed_up[i]:
                prev_s = prev_short[i]
                prev_l = prev_long[i]
                s = short_ma[i]
                l = long_ma[i]
                pct = ((s - l) / l) * 100
                if pct >= thresh:
                    survivors += 1
            elif crossed_down[i]:
                prev_s = prev_short[i]
                prev_l = prev_long[i]
                s = short_ma[i]
                l = long_ma[i]
                pct = ((l - s) / l) * 100
                if pct >= thresh:
                    survivors += 1
        survivors_at_threshold[thresh] = survivors

    results["survivors_by_threshold"] = survivors_at_threshold
    results["killed_by_threshold"] = {
        thresh: raw_crossovers - survivors 
        for thresh, survivors in survivors_at_threshold.items()
    }
    results["kill_rate_by_threshold"] = {
        thresh: (raw_crossovers - survivors) / raw_crossovers * 100 if raw_crossovers > 0 else 0
        for thresh, survivors in survivors_at_threshold.items()
    }

    return results


def analyze_rsi_kill_rates(
    df: pd.DataFrame,
    rsi_period: int = 14,
    oversold: float = 30.0,
    overbought: float = 70.0,
) -> Dict[str, Any]:
    """
    Rough diagnostic for RSI internal filters on recent data.
    """
    rsi_results = run_rsi_strategy_vectorized(
        df, "BTCUSDT",
        rsi_period=rsi_period,
        oversold_level=oversold,
        overbought_level=overbought,
    )

    # The current runner doesn't easily expose "potential crossings that were suppressed".
    # For now we return the actual signals generated + note the known internal filters from code inspection.

    return {
        "total_bars": len(df),
        "signals_generated": len(rsi_results['signals']),
        "known_internal_filters_from_code": [
            "For LONG: prev_rsi > 28 (very close to level)",
            "For LONG: rsi_momentum < 1.5",
            "For SHORT: prev_rsi < 72",
            "For SHORT: rsi_momentum > -1.5",
            "Regime adaptation inside runner",
        ],
        "note": "Full per-filter kill counts for RSI require more invasive instrumentation of the runner."
    }


if __name__ == "__main__":
    print("Loading recent data (last ~45 days)...")
    dl = DataLoader()
    df = dl.load("BTCUSDT", "1m", start_days_ago=45).reset_index().rename(columns={"index": "timestamp"})

    print(f"Running MA kill rate analysis on {len(df)} bars...")
    ma_results = analyze_ma_kill_rates(df)

    print("\n=== MA Crossover - % of Raw Crossovers Killed by pct_change Threshold ===")
    print(f"Total raw crossovers detected (lenient): {ma_results['raw_crossovers_detected']}")
    for thresh in sorted(ma_results['kill_rate_by_threshold'].keys()):
        kill_pct = ma_results['kill_rate_by_threshold'][thresh]
        killed = ma_results['killed_by_threshold'][thresh]
        print(f"  Threshold {thresh*100:.3f}% : {kill_pct:.1f}% killed ({killed} of {ma_results['raw_crossovers_detected']})")

    print("\nRunning RSI diagnostic...")
    rsi_results = analyze_rsi_kill_rates(df)
    print(f"RSI signals generated on same data: {rsi_results['signals_generated']}")
    print("Known internal suppression points (from code inspection):")
    for item in rsi_results['known_internal_filters_from_code']:
        print(f"  - {item}")

    print("\nScript complete. Extend this for full per-strategy tables as needed.")
