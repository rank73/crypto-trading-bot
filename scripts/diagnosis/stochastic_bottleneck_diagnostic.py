#!/usr/bin/env python3
"""
Instance B – Runner Internal Bottleneck Analysis
Stochastic Diagnostic Probe
"""

import pandas as pd
import numpy as np
from typing import Dict, Any

def run_stochastic_bottleneck_diagnostic(
    df: pd.DataFrame,
    k_period: int = 14,
    d_period: int = 3,
    oversold_level: float = 20.0,
    overbought_level: float = 80.0,
) -> Dict[str, Any]:
    """
    Diagnostic Stochastic that counts how many potential territory crossovers are suppressed
    by the requirement that both %K and %D must be in the extreme zone on the previous bar.
    """
    if len(df) < k_period + d_period:
        return {"error": "insufficient_data"}

    highs = df['high'].values
    lows = df['low'].values
    closes = df['close'].values

    k_values = []
    for i in range(len(closes) - k_period + 1):
        lowest_low = min(lows[i:i + k_period])
        highest_high = max(highs[i:i + k_period])
        if highest_high == lowest_low:
            k_values.append(50.0)
        else:
            k_values.append(((closes[i + k_period - 1] - lowest_low) / (highest_high - lowest_low)) * 100)

    d_values = []
    for i in range(len(k_values) - d_period + 1):
        d_values.append(sum(k_values[i:i + d_period]) / d_period)

    total_possible = len(df) - k_period - d_period + 1

    # Count how many times we had a crossover while both were in territory on prev bar
    signals = 0
    territory_crossovers = 0   # Would have been a signal if we ignored some filters

    for i in range(d_period, len(df)):
        k_idx = i - k_period + 1
        d_idx = k_idx - d_period + 1

        if k_idx < 0 or d_idx < 0:
            continue

        current_k = k_values[k_idx]
        current_d = d_values[d_idx]
        prev_k = k_values[k_idx - 1] if k_idx - 1 >= 0 else None
        prev_d = d_values[d_idx - 1] if d_idx - 1 >= 0 else None

        if prev_k is None or prev_d is None:
            continue

        # Count "territory crossovers" (the base condition)
        is_territory_crossover = False
        if prev_k <= oversold_level and prev_d <= oversold_level and current_k > current_d:
            is_territory_crossover = True
        elif prev_k >= overbought_level and prev_d >= overbought_level and current_k < current_d:
            is_territory_crossover = True

        if is_territory_crossover:
            territory_crossovers += 1
            # In current code, if we reach here we generate the signal (no further hard filters visible)
            signals += 1

    return {
        "total_bars": len(df),
        "territory_crossovers": territory_crossovers,
        "signals_generated": signals,
        "suppression_rate": (territory_crossovers - signals) / territory_crossovers if territory_crossovers > 0 else 0,
        "note": "Stochastic has fewer hard internal filters beyond the territory requirement compared to MA/RSI/MACD."
    }


if __name__ == "__main__":
    print("Stochastic Bottleneck Diagnostic ready.")
