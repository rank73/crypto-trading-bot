#!/usr/bin/env python3
"""
Instance B – Runner Internal Bottleneck Analysis
MACD Diagnostic Probe

Tracks rejection reasons inside the MACD runner on recent data.
"""

import pandas as pd
import numpy as np
from typing import Dict, Any

def run_macd_bottleneck_diagnostic(
    df: pd.DataFrame,
    fast_period: int = 12,
    slow_period: int = 26,
    signal_period: int = 9,
) -> Dict[str, Any]:
    """
    Diagnostic MACD that counts rejections at each internal quality gate.
    """
    if len(df) < slow_period + signal_period:
        return {"error": "insufficient_data"}

    closes = df['close'].values

    # Calculate EMAs (same logic as production)
    fast_mult = 2 / (fast_period + 1)
    slow_mult = 2 / (slow_period + 1)
    signal_mult = 2 / (signal_period + 1)

    fast_ema = sum(closes[:fast_period]) / fast_period
    slow_ema = sum(closes[:slow_period]) / slow_period

    fast_emas = [fast_ema]
    slow_emas = [slow_ema]

    for i in range(fast_period, len(closes)):
        fast_ema = (closes[i] - fast_ema) * fast_mult + fast_ema
        slow_ema = (closes[i] - slow_ema) * slow_mult + slow_ema
        fast_emas.append(fast_ema)
        slow_emas.append(slow_ema)

    macd_values = [fast_emas[i] - slow_emas[i] for i in range(min(len(fast_emas), len(slow_emas)))]

    signal_ema = sum(macd_values[:signal_period]) / signal_period
    signal_values = [signal_ema]
    for i in range(signal_period, len(macd_values)):
        signal_ema = (macd_values[i] - signal_ema) * signal_mult + signal_ema
        signal_values.append(signal_ema)

    histogram_values = []
    for i in range(len(macd_values)):
        if i < len(signal_values):
            histogram_values.append(macd_values[i] - signal_values[i])
        else:
            histogram_values.append(0.0)

    # Now count rejections at each gate
    total_possible = len(df) - signal_period
    rejected_nan = 0
    rejected_weak_momentum = 0
    rejected_both_negative = 0
    rejected_min_magnitude = 0
    final_signals = 0

    for i in range(signal_period, len(df)):
        if i-1 >= len(macd_values) or i-1 >= len(signal_values):
            rejected_nan += 1
            continue

        current_macd = macd_values[i-1]
        current_signal = signal_values[i-1]

        if current_macd is None or current_signal is None:
            rejected_nan += 1
            continue

        prev_macd = macd_values[i-2] if i-2 >= 0 else None
        prev_signal = signal_values[i-2] if i-2 >= 0 else None

        if prev_macd is None or prev_signal is None:
            rejected_nan += 1
            continue

        prev_histogram = prev_macd - prev_signal
        current_histogram = current_macd - current_signal
        histogram_momentum = current_histogram - prev_histogram

        # Gate 1: Weak momentum
        if histogram_momentum < 0.00005:
            rejected_weak_momentum += 1
            continue

        # Gate 2: Both negative (weak)
        if current_histogram < 0 and current_macd < 0:
            rejected_both_negative += 1
            continue

        # Gate 3: Minimum crossover magnitude
        if abs(current_macd - current_signal) < 0.002:
            rejected_min_magnitude += 1
            continue

        # Would have generated a signal
        final_signals += 1

    total_potential_after_nan = total_possible - rejected_nan

    return {
        "total_bars": len(df),
        "rejections": {
            "nan_or_none": rejected_nan,
            "weak_histogram_momentum": rejected_weak_momentum,
            "both_negative_weak": rejected_both_negative,
            "below_min_magnitude": rejected_min_magnitude,
        },
        "final_signals": final_signals,
        "potential_after_basic_filters": total_potential_after_nan,
    }


if __name__ == "__main__":
    print("MACD Bottleneck Diagnostic ready.")
