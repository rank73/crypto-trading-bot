"""
HMM-based regime detection utilities.

Implements Hidden Markov Model regime detection trained on 4h BTCUSDT data.
Provides feature engineering for HMM training and regime prediction.
"""

import logging
import joblib
import os
from typing import Dict, Any, Optional, Tuple, List

import pandas as pd
import numpy as np
import pickle


def resample_to_4h(df_1m: pd.DataFrame) -> pd.DataFrame:
    """
    Resample 1-minute OHLCV data to 4-hour OHLCV data.

    Args:
        df_1m: 1-minute OHLCV dataframe with columns [open, high, low, close, volume]
               and timestamp column (either named 'timestamp' or first column)

    Returns:
        4-hour OHLCV dataframe with resampled OHLCV data
    """
    df = df_1m.copy()

    # Convert timestamp if needed
    if 'timestamp' in df.columns:
        df['timestamp'] = pd.to_datetime(df['timestamp'], unit='ms')
        df = df.set_index('timestamp')
    elif isinstance(df.index, pd.DatetimeIndex):
        pass
    else:
        # Assume first column is timestamp
        df.insert(0, 'timestamp', pd.to_datetime(df.iloc[:, 0], unit='ms'))
        df = df.set_index('timestamp')

    # Resample to 4h
    df_4h = df.resample('4h').agg({
        'open': 'first',
        'high': 'max',
        'low': 'min',
        'close': 'last',
        'volume': 'sum',
    }).dropna()

    return df_4h


def compute_hmm_features(df: pd.DataFrame) -> pd.DataFrame:
    """
    Compute features for HMM training from OHLCV data.

    Features:
    1. Log returns: ln(close_t / close_{t-1})
    2. Realized volatility: 20-period rolling std of returns (annualized)
    3. ADX (Average Directional Index): 14-period trend strength
    4. Volume ratio: current volume / 20-period rolling mean volume
    5. Range: (high - low) / close

    Args:
        df: 4-hour OHLCV dataframe with columns [open, high, low, close, volume]

    Returns:
        DataFrame with computed features: [log_return, volatility, adx, volume_ratio, range]
    """
    df = df.copy()

    # Fixed window sizes (matching HMM model training)
    window_volatility = 20
    window_adx = 14
    window_volume = 20

    # 1. Log returns
    df['log_return'] = np.log(df['close'] / df['close'].shift(1))

    # 2. Realized volatility (annualized for 4h)
    # 4h candles: 6 per day * 252 trading days = 1512 per year
    df['volatility'] = df['log_return'].rolling(window=window_volatility).std() * np.sqrt(1512)

    # 3. ADX
    df['adx'] = compute_adx(df, period=window_adx)

    # 4. Volume ratio
    df['volume_ratio'] = df['volume'] / df['volume'].rolling(window=window_volume).mean()

    # 5. Range
    df['range'] = (df['high'] - df['low']) / df['close']

    # Drop NaN rows (first ~50 rows will have NaN due to rolling windows)
    df = df.dropna()

    return df


def compute_adx(df: pd.DataFrame, period: int = 14) -> pd.Series:
    """
    Compute ADX (Average Directional Index).

    Implementation follows Wilder's smoothing method.

    Args:
        df: OHLCV dataframe
        period: ADX calculation period (default 14)

    Returns:
        pd.Series of ADX values
    """
    df = df.copy()

    # True Range (TR)
    high = df['high']
    low = df['low']
    close_prev = df['close'].shift(1)

    tr1 = high - low
    tr2 = abs(high - close_prev)
    tr3 = abs(low - close_prev)

    df['tr'] = np.maximum(tr1, np.maximum(tr2, tr3))

    # +DM (Positive Directional Movement)
    dm_plus = high - high.shift(1)
    dm_minus = low.shift(1) - low

    plus_dm = np.where(
        (dm_plus > dm_minus) & (dm_plus > 0),
        dm_plus,
        0
    )

    minus_dm = np.where(
        (dm_minus > dm_plus) & (dm_minus > 0),
        dm_minus,
        0
    )

    df['plus_dm'] = plus_dm
    df['minus_dm'] = minus_dm

    # Wilder's Smoothing (equivalent to EMA with span = period)
    # smoothed_tr = EMA(tr, period)
    # smoothed_plus_dm = EMA(plus_dm, period)
    # smoothed_minus_dm = EMA(minus_dm, period)

    # Calculate +DI and -DI
    # Use Wilder's smoothing via ewm(span=period, adjust=False)
    tr_ema = df['tr'].ewm(span=period, adjust=False).mean()
    plus_dm_ema = df['plus_dm'].ewm(span=period, adjust=False).mean()
    minus_dm_ema = df['minus_dm'].ewm(span=period, adjust=False).mean()

    # +DI and -DI
    df['plus_di'] = 100 * (plus_dm_ema / tr_ema)
    df['minus_di'] = 100 * (minus_dm_ema / tr_ema)

    # DX (Directional Average)
    df['dx'] = 100 * abs(df['plus_di'] - df['minus_di']) / (df['plus_di'] + df['minus_di'])

    # ADX (Average Directional Index) - EMA of DX
    df['adx'] = df['dx'].ewm(span=period, adjust=False).mean()

    return df['adx']


def normalize_features(
    df: pd.DataFrame,
    feature_cols: list,
    means: np.ndarray = None,
    stds: np.ndarray = None,
) -> Tuple[pd.DataFrame, np.ndarray, np.ndarray]:
    """
    Normalize features using z-score normalization.

    Args:
        df: DataFrame with feature columns
        feature_cols: List of feature column names
        means: Pre-computed means (for inference). If None, computes from data.
        stds: Pre-computed stds (for inference). If None, computes from data.

    Returns:
        Tuple of (normalized_df, means, stds)
    """
    df = df.copy()

    # Compute or use provided normalization parameters
    if means is None:
        means = df[feature_cols].mean().values
    if stds is None:
        stds = df[feature_cols].std().values

    # Avoid division by zero
    stds = np.where(stds == 0, 1, stds)

    # Normalize
    df_normalized = df.copy()
    for i, col in enumerate(feature_cols):
        df_normalized[col] = (df[col] - means[i]) / stds[i]

    return df_normalized, means, stds


class HMMRegimeDetector:
    """
    HMM-based regime detector for market regime classification.

    Loads a pre-trained GaussianHMM model and uses it to predict
    market regimes from OHLCV data.
    """

    # Class-level cache for the trained model (shared across all instances)
    _model_cache = None
    _means_cache = None
    _stds_cache = None

    def __init__(self, model_path: str = None, scaler_path: str = None):
        """
        Initialize HMM regime detector.

        Args:
            model_path: Path to trained HMM model pickle file
            scaler_path: Path to feature normalization parameters pickle file
        """
        try:
            import joblib
            from hmmlearn import hmm

            self.joblib = joblib
            self.hmm = hmm

            self.model = None
            self.means_ = None
            self.stds_ = None
            self.feature_names = ['log_return', 'volatility', 'adx', 'volume_ratio', 'range']

            if model_path:
                self.load_model(model_path, scaler_path)

        except ImportError as e:
            raise ImportError(
                f"HMM dependencies not installed. Install with: pip install hmmlearn joblib\n"
                f"Original error: {e}"
            )

    def load_model(self, model_path: str, scaler_path: Optional[str] = None):
        """Load the trained HMM model and scaler (supports both dict and StandardScaler)."""
        # Check if model is already cached
        if HMMRegimeDetector._model_cache is not None:
            self.model = HMMRegimeDetector._model_cache
            self.means_ = HMMRegimeDetector._means_cache
            self.stds_ = HMMRegimeDetector._stds_cache
            return

        self.model = joblib.load(model_path)
        print(f"✅ Loaded HMM model with {self.model.n_components} states")

        if scaler_path and os.path.exists(scaler_path):
            scaler = joblib.load(scaler_path)
            if isinstance(scaler, dict) and "mean" in scaler:
                # Old dict format
                self.means_ = np.array(scaler["mean"])
                self.stds_ = np.array(scaler["std"])
                print("Loaded scaler (old dict format)")
            else:
                # New clean StandardScaler object
                self.means_ = scaler.mean_
                self.stds_ = scaler.scale_
                print("✅ Loaded scaler (StandardScaler object)")
            self.scaler = scaler
        else:
            print("Warning: No scaler found")

        # Cache the model for future use
        HMMRegimeDetector._model_cache = self.model
        HMMRegimeDetector._means_cache = self.means_
        HMMRegimeDetector._stds_cache = self.stds_

    def _extract_features(self, df: pd.DataFrame) -> np.ndarray:
        """
        Extract feature matrix from OHLCV dataframe.

        Args:
            df: OHLCV dataframe with computed features

        Returns:
            numpy array of features
        """
        return df[self.feature_names].values

    def predict_regime(self, df_4h: pd.DataFrame) -> pd.Series:
        """
        Predict regime for each 4h candle.

        Args:
            df_4h: DataFrame with OHLCV data and computed features

        Returns:
            pd.Series of regime labels (0, 1, 2, 3)
        """
        if self.model is None:
            raise RuntimeError("Model not loaded. Call load_model() first.")

        # Extract features
        features = self._extract_features(df_4h)

        # Normalize
        if self.means_ is not None and self.stds_ is not None:
            means = np.array(self.means_)
            stds = np.array(self.stds_)
            stds = np.where(stds == 0, 1, stds)
            features_normalized = (features - means) / stds
        else:
            # Compute from data (not recommended for inference)
            features_normalized = (features - features.mean(axis=0)) / features.std(axis=0)

        # Predict
        regimes = self.model.predict(features_normalized)

        return pd.Series(regimes, index=df_4h.index)

    def predict_regime_probs(self, df_4h: pd.DataFrame) -> pd.DataFrame:
        """
        Predict regime probabilities for each candle.

        Args:
            df_4h: DataFrame with OHLCV data and computed features

        Returns:
            DataFrame with columns [regime_0_prob, regime_1_prob, ...]
        """
        if self.model is None:
            raise RuntimeError("Model not loaded. Call load_model() first.")

        # Extract features
        features = self._extract_features(df_4h)

        # Normalize
        if self.means_ is not None and self.stds_ is not None:
            means = np.array(self.means_)
            stds = np.array(self.stds_)
            stds = np.where(stds == 0, 1, stds)
            features_normalized = (features - means) / stds
        else:
            features_normalized = (features - features.mean(axis=0)) / features.std(axis=0)

        # Get probabilities
        log_probs = self.model.predict_log_proba(features_normalized)
        probs = np.exp(log_probs)

        # Create DataFrame
        prob_cols = [f'regime_{i}_prob' for i in range(self.model.n_components_)]
        return pd.DataFrame(probs, columns=prob_cols, index=df_4h.index)

    def get_regime_interpretation(self, regime_label: int) -> Dict[str, Any]:
        """
        Get interpretation of a regime label based on mean features.

        Args:
            regime_label: Integer regime label (0-3)

        Returns:
            Dictionary with regime interpretation
        """
        if self.model is None:
            return {'error': 'Model not loaded'}

        means = self.model.means_[regime_label][0]

        # Interpret based on feature values
        interpretation = {
            'label': regime_label,
            'log_return': float(means[0]),
            'volatility': float(means[1]),
            'adx': float(means[2]),
            'volume_ratio': float(means[3]),
            'range': float(means[4]),
        }

        # Classify regime type
        vol = means[1]
        adx = means[2]

        if vol > 0.4:
            vol_type = 'high'
        elif vol > 0.2:
            vol_type = 'medium'
        else:
            vol_type = 'low'

        if adx > 25:
            trend_type = 'strong_trend'
        elif adx > 20:
            trend_type = 'weak_trend'
        else:
            trend_type = 'ranging'

        interpretation['volatility_type'] = vol_type
        interpretation['trend_type'] = trend_type
        interpretation['regime_name'] = f"{vol_type}_{trend_type}"

        return interpretation

    # Class-level cache for regime predictions (keyed by data hash)
    _regime_cache: Dict[str, pd.Series] = {}

    @classmethod
    def clear_cache(cls):
        """Clear all cached regime predictions."""
        cls._regime_cache.clear()
        print("✅ Cleared regime prediction cache")

    def predict_regime_per_candle(
        self,
        df: pd.DataFrame,
        target_interval: str = '15m',
    ) -> pd.Series:
        """
        Predict regime for each candle in original dataframe.

        HMM was trained on 4h data, so we:
        1. Resample input df to 4h
        2. Compute features and predict regimes for 4h candles
        3. Map 4h regimes back to original timeframe (each 4h regime applies to all candles within that 4h window)

        Args:
            df: Input dataframe with OHLCV data
            target_interval: Original candle interval (1m, 5m, 15m, etc.)

        Returns:
            Series of regime labels aligned with original df index
        """
        # Create a cache key based on data hash (use string representation for hashability)
        cache_key = f"{hash(str(df.to_numpy().tobytes()))}_{target_interval}"

        # Check if we already have predictions for this data
        if cache_key in HMMRegimeDetector._regime_cache:
            print(f"✅ Using cached regime predictions for {len(df)} candles")
            return HMMRegimeDetector._regime_cache[cache_key]

        # Resample to 4h for HMM prediction
        df_4h = resample_to_4h(df)

        if len(df_4h) == 0:
            # Return all NaN if no 4h data
            result = pd.Series([np.nan] * len(df), index=df.index)
            HMMRegimeDetector._regime_cache[cache_key] = result
            return result

        # Compute features for 4h data (don't drop NaN yet)
        df_4h_features = compute_hmm_features(df_4h)

        # Identify valid rows (all features non-NaN)
        valid_mask = df_4h_features[self.feature_names].notna().all(axis=1)
        valid_count = valid_mask.sum()

        if valid_count == 0:
            # No valid data - return all NaN
            result = pd.Series([np.nan] * len(df), index=df.index)
            HMMRegimeDetector._regime_cache[cache_key] = result
            return result

        # Predict regimes only on valid rows
        df_4h_valid = df_4h_features[valid_mask]
        regime_4h_valid = self.predict_regime(df_4h_valid)

        # Create full regime series aligned with df_4h.index
        # Invalid rows get NaN regime
        regime_4h_full = pd.Series(np.nan, index=df_4h.index, dtype=float)
        regime_4h_full[df_4h_features.index[valid_mask]] = regime_4h_valid.values

        # Map 4h regimes back to original timeframe using time-floor alignment
        regime_original = map_regime_to_original_timeframe(regime_4h_full, df)

        # Cache the result
        HMMRegimeDetector._regime_cache[cache_key] = regime_original

        return regime_original


def map_regime_to_original_timeframe(
    regime_4h: pd.Series,
    df: pd.DataFrame,
) -> pd.Series:
    """
    Map 4h regimes back to original timeframe using merge_asof.

    Each 4h regime applies to all original candles within that 4h window.
    Uses merge_asof for clean time-series alignment: for each 15m timestamp,
    get the most recent 4h regime BEFORE or AT that time.

    Args:
        regime_4h: Series of 4h regime labels with DatetimeIndex
        df: DataFrame with OHLCV data (may have RangeIndex or DatetimeIndex)

    Returns:
        Series of regime labels aligned with original df index
    """
    # Ensure regime_4h has DatetimeIndex
    if not isinstance(regime_4h.index, pd.DatetimeIndex):
        regime_4h = pd.Series(regime_4h.values, index=pd.to_datetime(regime_4h.index))

    # Create regime DataFrame with explicit timestamp column
    regime_df = pd.DataFrame({
        'timestamp': regime_4h.index,
        'regime': regime_4h.values
    }).sort_values('timestamp')

    # Handle df index - use timestamp column if it exists, otherwise use index
    if 'timestamp' in df.columns:
        # df has a timestamp column (common case)
        left_df = pd.DataFrame({
            'timestamp': df['timestamp']
        }).sort_values('timestamp')
    else:
        # df uses index as timestamp
        left_df = pd.DataFrame({
            'timestamp': df.index
        }).sort_values('timestamp')

    # Use merge_asof: for each 15m timestamp, get the latest 4h regime BEFORE or AT that time
    result = pd.merge_asof(
        left_df,
        regime_df,
        on='timestamp',
        direction='backward'  # most recent past 4h regime
    )['regime']

    return pd.Series(result.values, index=df.index if 'timestamp' not in df.columns else df.index)
