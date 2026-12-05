"""
Historical data loader for backtesting.

Loads pre-fetched OHLCV data from CSV files in data/historical/.
No network calls in the load path.

Utilities for loading test data:
- load_full_dataset: Load entire dataset
- load_recent_candles: Load last N candles
"""

import logging
from datetime import datetime, timedelta
from pathlib import Path
from typing import Optional, List

import numpy as np
import pandas as pd

from .cache import get_cache

logger = logging.getLogger(__name__)


class DataLoader:
    """
    Offline historical data loader.

    Reads pre-fetched OHLCV CSV files from data/historical/.
    """

    def __init__(self, data_dir: Optional[str] = None):
        """
        Initialize data loader.

        Args:
            data_dir: Directory containing historical data CSVs.
                      Defaults to data/historical/ relative to project root.
        """
        if data_dir is None:
            project_root = Path(__file__).parent.parent
            self.data_dir = project_root / "data" / "historical"
        else:
            self.data_dir = Path(data_dir)

        # Ensure directory exists
        self.data_dir.mkdir(parents=True, exist_ok=True)

    def load(
        self,
        symbol: str,
        interval: str,
        start_days_ago: Optional[int] = None,
        start_date: Optional[datetime] = None,
        end_date: Optional[datetime] = None,
        data_file: Optional[str] = None
    ) -> pd.DataFrame:
        """
        Load historical OHLCV data for a symbol.

        Args:
            symbol: Trading pair symbol (e.g., 'BTCUSDT')
            interval: Candle interval ('1m', '5m', '1h', '4h', '1d')
            start_days_ago: Number of days of historical data to load (from data file end)
            start_date: Explicit start date (overrides start_days_ago)
            end_date: Explicit end date (overrides start_days_ago)
            data_file: Optional explicit data file name (e.g., 'BTCUSDT_1m_2025.csv')

        Returns:
            DataFrame with columns: timestamp, open, high, low, close, volume

        Raises:
            FileNotFoundError: If no data file exists for the requested symbol/interval
        """
        # Check cache first with full parameter key
        cache = get_cache()
        # Create a cache key that includes the date range parameters
        # This ensures different date ranges are cached separately
        cached_data = cache.get_with_params(
            symbol, interval, start_days_ago, start_date, end_date
        )
        if cached_data is not None:
            logger.debug(f"Cache hit for {symbol}/{interval} with params")
            return cached_data

        # Normalize symbol (remove /)
        symbol_normalized = symbol.replace('/', '')

        if interval == '1m' or interval in ('5m', '15m', '30m', '1h', '4h', '6h', '1d'):
            from trading_bot.historical_data_sync import (
                auto_sync_enabled,
                ensure_symbol_data_fresh,
            )

            if auto_sync_enabled():
                ensure_symbol_data_fresh(
                    symbol_normalized,
                    '1m',
                    self.data_dir,
                    explicit_data_file=data_file,
                )

        # Build filename to check file existence first
        interval_map = {
            '1m': '1m', '5m': '5m', '15m': '15m', '30m': '30m',
            '1h': '1h', '4h': '4h', '6h': '6h',
            '1d': '1d', '1w': '1w'
        }
        interval_normalized = interval_map.get(interval, interval)

        # Use explicit data file if provided
        if data_file:
            filepath = self.data_dir / data_file
        else:
            filepath = self.data_dir / f"{symbol_normalized}_{interval_normalized}.csv"

        # Check if interval-specific file exists
        if not filepath.exists():
            # Try alternative naming: just symbol.csv (no interval suffix)
            alt_filepath = self.data_dir / f"{symbol_normalized}.csv"
            if alt_filepath.exists():
                filepath = alt_filepath
            else:
                raise FileNotFoundError(
                    f"Historical data not found: {filepath}. "
                    f"Run data/download_historical.py to fetch data for {symbol}."
                )

        # Load file to get actual date range (before date filtering)
        # This ensures we use the file's end date, not datetime.now()
        df_raw = pd.read_csv(filepath)

        # Handle millisecond timestamps (int64)
        if df_raw['timestamp'].dtype in ['int64', 'int32', 'float64']:
            df_raw['timestamp'] = pd.to_datetime(df_raw['timestamp'], unit='ms', errors='coerce')
        elif df_raw['timestamp'].dtype in ['object', 'str', 'string']:
            df_raw['timestamp'] = pd.to_datetime(df_raw['timestamp'], errors='coerce')

        # Get the actual end date from the file
        file_end_date = df_raw['timestamp'].max()
        file_start_date = df_raw['timestamp'].min()

        # Calculate date range from file's end date (not from datetime.now())
        # This ensures backtest uses available data range correctly
        if start_date is None and start_days_ago is not None and start_days_ago > 0:
            end_date = file_end_date  # Use file's end date, not datetime.now()
            start_date = end_date - timedelta(days=start_days_ago)

        if start_date is None or end_date is None:
            # Default: use full data range in file
            start_date = None
            end_date = None

        # Use df_raw (already loaded) for column validation and processing
        df = df_raw.copy()

        # Ensure correct column names
        expected_columns = ['timestamp', 'open', 'high', 'low', 'close', 'volume']
        current_columns = list(df.columns)

        # Check if we have the expected columns (case-insensitive)
        has_required = all(col.lower() in [c.lower() for c in current_columns] for col in expected_columns)

        if not has_required:
            logger.warning(f"Unexpected columns: {current_columns}, expected: {expected_columns}")
            # Try to map common variations (binance-historical-data format)
            col_map = {}
            for col in current_columns:
                col_lower = col.lower()
                if col_lower in ['time', 'date', 'datetime', 'timestamp', 'ts', 'open_time']:
                    col_map[col] = 'timestamp'
                elif col_lower == 'open':
                    col_map[col] = 'open'
                elif col_lower == 'high':
                    col_map[col] = 'high'
                elif col_lower == 'low':
                    col_map[col] = 'low'
                elif col_lower == 'close':
                    col_map[col] = 'close'
                elif col_lower in ['vol', 'volume', 'v']:
                    col_map[col] = 'volume'
                else:
                    # Keep extra columns (binance-historical-data adds quote_volume, count, etc.)
                    col_map[col] = col
            df = df.rename(columns=col_map)

        # Validate required columns exist after any renaming
        required_cols = ['timestamp', 'open', 'high', 'low', 'close', 'volume']
        missing = [col for col in required_cols if col not in df.columns]
        if missing:
            raise ValueError(f"Missing required columns after loading: {missing}. Available: {list(df.columns)}")

        # Convert timestamp (handles datetime strings, Unix seconds, and Unix milliseconds)
        # binance-historical-data outputs open_time in Unix milliseconds
        if df['timestamp'].dtype in ['object', 'str', 'string']:
            # Try parsing as datetime strings first
            df['timestamp'] = pd.to_datetime(df['timestamp'], errors='coerce')
            if df['timestamp'].isna().all():
                # If that fails, try as Unix timestamps (seconds)
                df['timestamp'] = pd.to_datetime(df['timestamp'], unit='s', errors='coerce')
                if df['timestamp'].isna().all():
                    # If that fails, try as Unix timestamps (milliseconds)
                    df['timestamp'] = pd.to_datetime(df['timestamp'], unit='ms', errors='coerce')
        else:
            # Already numeric - binance-historical-data outputs Unix milliseconds
            # Check if the values are in millisecond range (10^9+) or second range (10^6+)
            # Reasonable Unix timestamps for 2020-2030 are between 1.5e9 and 2.1e9
            sample_val = df['timestamp'].iloc[0]
            if isinstance(sample_val, (int, float, np.integer)):
                if sample_val > 2_000_000_000:
                    # Milliseconds (e.g., 1775174400000)
                    df['timestamp'] = pd.to_datetime(df['timestamp'], unit='ms', errors='coerce')
                else:
                    # Seconds (e.g., 1775174400)
                    df['timestamp'] = pd.to_datetime(df['timestamp'], unit='s', errors='coerce')

        # Filter to requested date range (only if dates are explicitly provided)
        if start_date is not None:
            df = df[df['timestamp'] >= start_date]
        if end_date is not None:
            df = df[df['timestamp'] <= end_date]

        # Sort by timestamp and set as index
        df = df.sort_values('timestamp').set_index('timestamp')

        logger.info(f"Loaded {len(df)} candles for {symbol} ({interval}) from {df.index.min()} to {df.index.max()}")

        print(f"DEBUG: Loaded {len(df)} candles, dtype={df.index.dtype}, first={df.index[0] if len(df) > 0 else 'EMPTY'}")

        # Resample to requested interval if needed (e.g., 1m data -> 15m interval)
        if interval != '1m':
            df = self._resample_dataframe(df, interval)

        # Cache the result with full parameter key
        cache.set_with_params(symbol, interval, df, start_days_ago, start_date, end_date)

        return df

    def _resample_dataframe(self, df: pd.DataFrame, interval: str) -> pd.DataFrame:
        """
        Resample a DataFrame with timestamp index to requested interval.

        Args:
            df: DataFrame with timestamp index
            interval: Target interval ('1m', '5m', '15m', '1h', '4h', '1d')

        Returns:
            Resampled DataFrame with timestamp index
        """
        # Define resampling rules
        interval_map = {
            '1m': '1min',
            '5m': '5min',
            '15m': '15min',
            '30m': '30min',
            '1h': '1h',
            '4h': '4h',
            '6h': '6h',
            '1d': '1D'
        }

        if interval not in interval_map:
            raise ValueError(f"Unsupported interval: {interval}. Supported: {list(interval_map.keys())}")

        resample_rule = interval_map[interval]

        # Resample OHLCV data - use DataFrame resample for proper column handling
        resampled = df.resample(resample_rule).agg({
            'open': 'first',
            'high': 'max',
            'low': 'min',
            'close': 'last',
            'volume': 'sum'
        })

        # Drop rows with all NaN values
        resampled = resampled.dropna(how='all')

        # Keep timestamp as index (don't reset)
        return resampled

    def _resample_to_interval(
        self,
        df_raw: pd.DataFrame,
        symbol: str,
        interval: str,
        start_date: Optional[datetime],
        end_date: Optional[datetime]
    ) -> pd.DataFrame:
        """
        Resample raw 1-minute data to requested interval.

        Args:
            df_raw: Raw DataFrame with 1-minute data
            symbol: Trading pair symbol
            interval: Target interval ('1m', '5m', '15m', '1h', '4h', '1d')
            start_date: Optional start date filter
            end_date: Optional end date filter

        Returns:
            Resampled DataFrame with requested interval
        """
        # Ensure timestamp is datetime and set as index
        df = df_raw.copy()

        # Handle millisecond timestamps (int64)
        if df['timestamp'].dtype in ['int64', 'int32', 'float64']:
            # Convert milliseconds to datetime
            df['timestamp'] = pd.to_datetime(df['timestamp'], unit='ms', errors='coerce')
        elif df['timestamp'].dtype in ['object', 'str', 'string']:
            df['timestamp'] = pd.to_datetime(df['timestamp'], errors='coerce')

        df = df.set_index('timestamp')

        # Apply date filters (only if specified)
        if start_date is not None:
            df = df[df.index >= start_date]
        if end_date is not None:
            df = df[df.index <= end_date]

        # Define resampling rules
        interval_map = {
            '1m': '1min',
            '5m': '5min',
            '15m': '15min',
            '30m': '30min',
            '1h': '1h',
            '4h': '4h',
            '6h': '6h',
            '1d': '1D'
        }

        if interval not in interval_map:
            raise ValueError(f"Unsupported interval: {interval}. Supported: {list(interval_map.keys())}")

        resample_rule = interval_map[interval]

        # Resample OHLCV data - use DataFrame resample for proper column handling
        resampled = df.resample(resample_rule).agg({
            'open': 'first',
            'high': 'max',
            'low': 'min',
            'close': 'last',
            'volume': 'sum'
        })

        # Drop rows with all NaN values
        resampled = resampled.dropna(how='all')

        # Reset index and rename timestamp column
        resampled = resampled.reset_index()
        resampled = resampled.rename(columns={'index': 'timestamp'})

        return resampled

    def load_multiple(
        self,
        symbols: List[str],
        interval: str,
        start_days_ago: int = 90
    ) -> pd.DataFrame:
        """
        Load and concatenate historical data for multiple symbols.

        Args:
            symbols: List of trading pair symbols
            interval: Candle interval
            start_days_ago: Number of days of historical data

        Returns:
            Concatenated DataFrame with symbol column added
        """
        dataframes = []

        for symbol in symbols:
            df = self.load(symbol, interval, start_days_ago)
            df['symbol'] = symbol
            dataframes.append(df)

        if not dataframes:
            raise ValueError("No data loaded")

        combined = pd.concat(dataframes, ignore_index=True)
        logger.info(f"Loaded {len(combined)} total candles for {len(symbols)} symbols")

        return combined


def load_data(
    symbol: str,
    interval: str,
    start_days_ago: int = 90,
    data_dir: Optional[str] = None
) -> pd.DataFrame:
    """
    Convenience function to load historical data.

    Args:
        symbol: Trading pair symbol
        interval: Candle interval
        start_days_ago: Days of historical data
        data_dir: Optional custom data directory

    Returns:
        DataFrame with OHLCV data
    """
    loader = DataLoader(data_dir)
    return loader.load(symbol, interval, start_days_ago)


# =============================================================================
# Test Data Utilities
# =============================================================================

def load_full_dataset(
    symbol: str = "BTCUSDT",
    interval: str = "1m",
) -> pd.DataFrame:
    """Load the entire consolidated historical dataset."""
    loader = DataLoader()
    df = loader.load(
        symbol=symbol,
        interval=interval,
        start_date=None,
        end_date=None,
    )
    return df


def load_recent_candles(
    symbol: str = "BTCUSDT",
    interval: str = "1m",
    count: int = 10_000,
) -> pd.DataFrame:
    """Load only the most recent N candles (great for fast tests).

    Loads full dataset and slices to the most recent N candles.
    """
    df = load_full_dataset(symbol, interval)
    return df.iloc[-count:].copy()


def get_candle_slice(
    df: pd.DataFrame,
    candle_count: int,
    warmup_candles: int = 50,
) -> pd.DataFrame:
    """Return a clean slice for testing with warmup period already skipped."""
    start_idx = warmup_candles
    end_idx = min(start_idx + candle_count, len(df))
    slice_df = df.iloc[start_idx:end_idx].copy()
    return slice_df
