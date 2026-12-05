"""
Shared regime detection utilities.

Centralized regime detection to avoid duplication across strategy_manager.py
and vectorized_runner.py.
"""

import logging
from typing import Dict, Any, Optional

import pandas as pd
import numpy as np


def detect_regime(
    df: pd.DataFrame,
    logger: logging.Logger = None,
    interval: str = "15m",
    vol_threshold_low: float = None,
    vol_threshold_high: float = None,
    trend_threshold_ranging: float = None,
    trend_threshold_strong: float = None,
) -> Dict[str, Any]:
    """Detect current market regime using rolling window for better reactivity.

    Uses last 200-300 candles (whichever is available) to compute regime,
    making it adaptive to recent market conditions rather than static full-history.

    Args:
        df: OHLCV dataframe
        logger: Optional logger for debug output
        interval: Candle interval (1m, 5m, 15m, 30m, 1h, 4h, 1d)
        vol_threshold_low: Volatility threshold for low vs medium (annualized %)
        vol_threshold_high: Volatility threshold for medium vs high (annualized %)
        trend_threshold_ranging: Trend strength threshold for ranging vs weak trend (%)
        trend_threshold_strong: Trend strength threshold for weak vs strong trend (%)
    """
    # Use config defaults if not provided
    if vol_threshold_low is None:
        vol_threshold_low = 0.20  # 20% annualized
    if vol_threshold_high is None:
        vol_threshold_high = 0.40  # 40% annualized
    if trend_threshold_ranging is None:
        trend_threshold_ranging = 0.50  # 0.5% deviation
    if trend_threshold_strong is None:
        trend_threshold_strong = 1.50  # 1.5% deviation
    if df is None or len(df) < 50:
        return {
            'regime': 'unknown',
            'volatility': 0.0,
            'trend_strength': 0.0,
            'market_state': 'ranging',
            'vol_state': 'medium',
            'trend_state': 'ranging',
        }

    # Use rolling window: last 200-300 candles for regime detection
    rolling_df = df.iloc[-300:].copy() if len(df) > 300 else df.copy()
    closes = rolling_df['close'].values
    returns = np.diff(closes) / closes[:-1]

    # Calculate proper annualization factor based on interval
    interval_map = {
        '1m': 252 * 24 * 60,
        '5m': 252 * 24 * 12,
        '15m': 252 * 24 * 4,
        '30m': 252 * 24 * 2,
        '1h': 252 * 24,
        '4h': 252 * 6,
        '1d': 252,
    }
    periods_per_year = interval_map.get(interval, 24192)
    volatility = np.std(returns) * np.sqrt(periods_per_year)

    ma_short = pd.Series(closes).rolling(window=20).mean()
    ma_long = pd.Series(closes).rolling(window=50).mean()
    trend = ma_short.iloc[-1] - ma_long.iloc[-1]
    trend_strength = abs(trend) / ma_long.iloc[-1] * 100

    # Volatility state (configurable thresholds)
    if volatility < vol_threshold_low:
        vol_state = 'low'
    elif volatility < vol_threshold_high:
        vol_state = 'medium'
    else:
        vol_state = 'high'

    # Trend state (configurable thresholds)
    if trend_strength > trend_threshold_strong:
        trend_state = 'strong_trend'
    elif trend_strength > trend_threshold_ranging:
        trend_state = 'weak_trend'
    else:
        trend_state = 'ranging'

    # Market state
    if trend > 0:
        market_state = 'uptrend' if trend_state != 'ranging' else 'sideways_up'
    else:
        market_state = 'downtrend' if trend_state != 'ranging' else 'sideways_down'

    if logger:
        logger.info(f"{'='*60}")
        logger.info(f"REGIME DETECTION UPDATE")
        logger.info(f"{'='*60}")
        logger.info(f"Volatility: {volatility*100:.2f}% ({vol_state})")
        logger.info(f"Trend Strength: {trend_strength:.2f}% ({trend_state})")
        logger.info(f"Market State: {market_state}")
        logger.info(f"{'='*60}\n")

    return {
        'regime': f"{vol_state}_{trend_state}",
        'volatility': float(volatility),
        'trend_strength': float(trend_strength),
        'market_state': market_state,
        'vol_state': vol_state,
        'trend_state': trend_state,
    }


def detect_regime_per_candle(
    df: pd.DataFrame,
    interval: str = "15m",
    vol_threshold_low: float = None,
    vol_threshold_high: float = None,
    trend_threshold_ranging: float = None,
    trend_threshold_strong: float = None,
) -> pd.Series:
    """Detect regime for each candle individually.

    Returns a pd.Series where each element is the regime type for that candle.
    Uses rolling windows to compute regime metrics per-candle.

    Args:
        df: OHLCV dataframe
        interval: Candle interval (1m, 5m, 15m, 30m, 1h, 4h, 1d)
        vol_threshold_low: Volatility threshold for low vs medium (annualized %)
        vol_threshold_high: Volatility threshold for medium vs high (annualized %)
        trend_threshold_ranging: Trend strength threshold for ranging vs weak trend (%)
        trend_threshold_strong: Trend strength threshold for weak vs strong trend (%)

    Returns:
        pd.Series of regime strings (one per candle)
    """
    # Use config defaults if not provided
    if vol_threshold_low is None:
        vol_threshold_low = 0.20  # 20% annualized
    if vol_threshold_high is None:
        vol_threshold_high = 0.40  # 40% annualized
    if trend_threshold_ranging is None:
        trend_threshold_ranging = 0.50  # 0.5% deviation
    if trend_threshold_strong is None:
        trend_threshold_strong = 1.50  # 1.5% deviation
    if df is None or len(df) < 50:
        return pd.Series(['unknown'] * len(df), index=df.index)

    closes = pd.Series(df['close'].values)
    returns = closes.pct_change().fillna(0)

    # Calculate proper annualization factor based on interval
    interval_map = {
        '1m': 252 * 24 * 60,
        '5m': 252 * 24 * 12,
        '15m': 252 * 24 * 4,
        '30m': 252 * 24 * 2,
        '1h': 252 * 24,
        '4h': 252 * 6,
        '1d': 252,
    }
    periods_per_year = interval_map.get(interval, 24192)

    # Rolling volatility (annualized)
    rolling_vol = returns.rolling(window=200).std() * np.sqrt(periods_per_year)

    # Rolling MA for trend detection
    ma_short = closes.rolling(window=20).mean()
    ma_long = closes.rolling(window=50).mean()
    trend = ma_short - ma_long
    trend_strength = abs(trend) / ma_long * 100

    # Volatility state - align indices with df
    vol_state = pd.Series(['medium'] * len(df), index=df.index)
    rolling_vol_aligned = rolling_vol.reindex(df.index)
    vol_state[rolling_vol_aligned < vol_threshold_low] = 'low'
    vol_state[rolling_vol_aligned >= vol_threshold_high] = 'high'

    # Trend state
    trend_state = pd.Series(['ranging'] * len(df), index=df.index)
    trend_strength_aligned = trend_strength.reindex(df.index)
    trend_state[trend_strength_aligned > trend_threshold_strong] = 'strong_trend'
    trend_state[(trend_strength_aligned > trend_threshold_ranging) & (trend_strength_aligned <= trend_threshold_strong)] = 'weak_trend'

    # Combine into regime strings
    regime = vol_state + '_' + trend_state

    # Handle unknown/missing values
    regime = regime.fillna('unknown')

    return regime
