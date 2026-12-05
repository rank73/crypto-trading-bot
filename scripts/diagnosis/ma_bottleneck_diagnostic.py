#!/usr/bin/env python3
"""
Instance B – Runner Internal Bottleneck Analysis
MA Crossover Diagnostic Probe

This script creates a diagnostic version of the MA Crossover logic that counts
exactly where potential signals are rejected.

It is purely for analysis and does not modify any production code.
"""

import pandas as pd
import numpy as np
from collections import Counter
from typing import Dict, Any

def run_ma_bottleneck_diagnostic(
    df: pd.DataFrame,
    short_period: int = 10,
    long_period: int = 50,
    min_crossover_pct: float = 0.01,
) -> Dict[str, Any]:
    """
    Diagnostic version of MA Crossover that tracks rejection reasons.
    """
    if len(df) == 0:
        return {"error": "empty_df"}

    close_prices = df['close'].values
    short_ma = pd.Series(close_prices).rolling(window=short_period).mean()
    long_ma = pd.Series(close_prices).rolling(window=long_period).mean()

    # Stage 1: Valid mask (NaN filtering)
    valid_mask = ~short_ma.isna() & ~long_ma.isna()
    nan_rejections = (~valid_mask).sum()

    if not valid_mask.any():
        return {
            "total_bars": len(df),
            "rejections": {"nan_filter": int(nan_rejections)},
            "signals": 0,
        }

    # Detect crossovers
    prev_short_ma = np.roll(short_ma, 1)
    prev_long_ma = np.roll(long_ma, 1)
    if len(prev_short_ma) > 0:
        prev_short_ma[0] = np.nan
        prev_long_ma[0] = np.nan

    crossed_up = (prev_short_ma <= prev_long_ma) & (short_ma > long_ma) & (~np.isnan(prev_short_ma)) & (~np.isnan(prev_long_ma))
    crossed_down = (prev_short_ma >= prev_long_ma) & (short_ma < long_ma) & (~np.isnan(prev_short_ma)) & (~np.isnan(prev_long_ma))

    potential_crossovers = (crossed_up | crossed_down).sum()

    # Now apply the percentage threshold
    signals = []
    rejections = {
        "nan_filter": int(nan_rejections),
        "no_crossover": int(len(df) - potential_crossovers - nan_rejections),
        "below_min_crossover_pct": 0,
    }

    for i in range(len(df)):
        if not valid_mask.iloc[i]:
            continue

        if crossed_up[i]:
            prev_short = prev_short_ma[i]
            prev_long = prev_long_ma[i]
            short = short_ma[i]
            long = long_ma[i]
            pct_change = ((short - long) / long) * 100

            if pct_change >= min_crossover_pct:
                signals.append({"side": "LONG", "pct_change": pct_change})
            else:
                rejections["below_min_crossover_pct"] += 1

        elif crossed_down[i]:
            prev_short = prev_short_ma[i]
            prev_long = prev_long_ma[i]
            short = short_ma[i]
            long = long_ma[i]
            pct_change = ((long - short) / long) * 100

            if pct_change >= min_crossover_pct:
                signals.append({"side": "SHORT", "pct_change": pct_change})
            else:
                rejections["below_min_crossover_pct"] += 1

    total_potential = potential_crossovers
    final_signals = len(signals)

    breakdown = {}
    if total_potential > 0:
        breakdown = {
            "below_min_crossover_pct_pct": rejections["below_min_crossover_pct"] / total_potential * 100,
        }

    return {
        "total_bars": len(df),
        "rejections": rejections,
        "potential_crossovers": int(total_potential),
        "final_signals": final_signals,
        "signal_rate_per_potential": final_signals / total_potential if total_potential > 0 else 0,
        "breakdown_pct_of_potential": breakdown,
    }


if __name__ == "__main__":
    print("MA Bottleneck Diagnostic ready. Import and call run_ma_bottleneck_diagnostic(df).")
