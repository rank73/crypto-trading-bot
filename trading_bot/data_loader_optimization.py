"""
Optimization-specific data loader.

Provides data loading functions optimized for backtest optimization trials.
Preserves datetime index for proper regime detection.
"""

import logging
from datetime import datetime, timedelta
from pathlib import Path
from typing import Optional, List

import numpy as np
import pandas as pd

from trading_bot.data_loader import DataLoader
from trading_bot.cache import get_cache

logger = logging.getLogger(__name__)


def load_data_for_optimization(
    symbol: str = "BTCUSDT",
    interval: str = "15m",
    start_days_ago: int = 180,
    data_file: Optional[str] = None,
) -> pd.DataFrame:
    """
    Load historical data optimized for backtest optimization.

    This function preserves the datetime index for proper regime detection
    in HMM-based strategy analysis.

    Args:
        symbol: Trading pair symbol (e.g., 'BTCUSDT')
        interval: Candle interval ('1m', '5m', '15m', '1h', '4h', '1d')
        start_days_ago: Number of days of historical data to load
        data_file: Optional explicit data file name

    Returns:
        DataFrame with OHLCV data, datetime index preserved
    """
    # Use DataLoader to load the data
    data_loader = DataLoader()
    df = data_loader.load(
        symbol=symbol,
        interval=interval,
        start_days_ago=start_days_ago,
        start_date=None,
        end_date=None,
        data_file=data_file,
    )

    # Ensure datetime index is preserved (data_loader already sets it)
    # But verify it's not been reset
    if not isinstance(df.index, pd.DatetimeIndex):
        logger.warning("DataFrame index is not DatetimeIndex, converting...")
        if 'timestamp' in df.columns:
            df = df.set_index('timestamp')
            df.index = pd.to_datetime(df.index)

    logger.info(f"Loaded {len(df)} candles for {symbol} ({interval}) with datetime index")
    print(f"DEBUG: Loaded {len(df)} candles, dtype={df.index.dtype}, first={df.index[0] if len(df) > 0 else 'EMPTY'}")

    return df


def load_data_for_optimization_no_index_reset(
    symbol: str = "BTCUSDT",
    interval: str = "15m",
    start_days_ago: int = 180,
    data_file: Optional[str] = None,
) -> pd.DataFrame:
    """
    Load historical data without resetting the index.

    This is a wrapper that ensures the datetime index is preserved
    by NOT calling reset_index() after loading.

    Args:
        symbol: Trading pair symbol
        interval: Candle interval
        start_days_ago: Number of days of historical data
        data_file: Optional explicit data file name

    Returns:
        DataFrame with OHLCV data, datetime index preserved
    """
    # Load data using the standard loader
    df = load_data_for_optimization(
        symbol=symbol,
        interval=interval,
        start_days_ago=start_days_ago,
        data_file=data_file,
    )

    # Ensure we don't reset the index
    # The data_loader.load() already sets timestamp as index
    # We just need to make sure it's sorted by timestamp
    if not df.index.is_monotonic_increasing:
        df = df.sort_index()

    return df
