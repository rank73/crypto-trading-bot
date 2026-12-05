"""
ATR (Average True Range) Calculator

Provides ATR calculation for dynamic stop-loss and take-profit sizing.
Uses Wilder's smoothing method (standard for ATR).
"""

import pandas as pd
import numpy as np
from typing import Optional


def calculate_atr(
    df: pd.DataFrame,
    period: int = 14,
    method: str = 'sma'
) -> pd.Series:
    """
    Calculate Average True Range (ATR) for a given period.

    ATR measures market volatility by decomposing the entire range of an asset price
    for a given period. Used for dynamic SL/TP sizing.

    Args:
        df: DataFrame with 'high', 'low', 'close' columns
        period: ATR period (default 14 for 15m timeframe = ~3.5 hours lookback)
        method: 'sma' (simple moving average) or 'ema' (exponential, Wilder's method)

    Returns:
        pd.Series with ATR values, NaN for first 'period' rows
    """
    if not all(col in df.columns for col in ['high', 'low', 'close']):
        raise ValueError("DataFrame must contain 'high', 'low', 'close' columns")

    high = df['high']
    low = df['low']
    close = df['close']

    # Calculate True Range components
    tr1 = high - low
    tr2 = (high - close.shift(1)).abs()
    tr3 = (low - close.shift(1)).abs()

    # True Range = max of the three
    true_range = pd.concat([tr1, tr2, tr3], axis=1).max(axis=1)

    # Calculate ATR based on method
    if method == 'ema':
        # Wilder's smoothing (equivalent to EMA with alpha=1/period)
        atr = true_range.ewm(alpha=1/period, adjust=False).mean()
    else:
        # Simple moving average (more responsive to recent volatility)
        atr = true_range.rolling(window=period).mean()

    return atr


def calculate_atr_from_price_series(
    high: pd.Series,
    low: pd.Series,
    close: pd.Series,
    period: int = 14
) -> pd.Series:
    """
    Calculate ATR from separate price series.

    Convenience wrapper for when prices are not in a DataFrame.

    Args:
        high: High prices
        low: Low prices
        close: Close prices
        period: ATR period

    Returns:
        ATR values as pd.Series
    """
    df = pd.DataFrame({'high': high, 'low': low, 'close': close})
    return calculate_atr(df, period=period)


def get_atr_at_index(
    atr_series: pd.Series,
    index: int,
    fallback_pct: float = 0.02
) -> float:
    """
    Safely get ATR value at a specific index with fallback.

    Args:
        atr_series: ATR values
        index: Index to retrieve
        fallback_pct: Fallback percentage if ATR is NaN (e.g., 0.02 = 2%)

    Returns:
        ATR value or fallback
    """
    if index >= len(atr_series) or pd.isna(atr_series.iloc[index]):
        # Return None to indicate fallback should be used
        return None
    return atr_series.iloc[index]


def atr_to_price_distance(
    atr_value: float,
    multiplier: float,
    current_price: float,
    min_pct: float = 0.01,
    max_pct: float = 0.20
) -> float:
    """
    Convert ATR value to price distance with floors and caps.

    Args:
        atr_value: Current ATR value
        multiplier: ATR multiplier (e.g., 2.0 for 2x ATR)
        current_price: Current price for percentage calculations
        min_pct: Minimum distance as percentage of price (floor)
        max_pct: Maximum distance as percentage of price (cap)

    Returns:
        Price distance (absolute, not percentage)
    """
    # Calculate raw ATR-based distance
    raw_distance = atr_value * multiplier

    # Calculate floor and cap in absolute prices
    min_distance = current_price * min_pct
    max_distance = current_price * max_pct

    # Apply constraints
    final_distance = max(min_distance, min(raw_distance, max_distance))

    return final_distance
