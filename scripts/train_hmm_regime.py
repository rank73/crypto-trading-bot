#!/usr/bin/env python3
"""
Train HMM regime detection model on 4h BTCUSDT data.

This is a one-time offline training script. After training, the model
and normalization parameters are saved to models/hmm_regime_model.pkl
and models/hmm_regime_scaler.pkl respectively.

Usage:
    python scripts/train_hmm_regime.py
"""

import pandas as pd
import numpy as np
from pathlib import Path
import joblib
import logging

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)


def load_1m_data(data_dir: Path) -> pd.DataFrame:
    """Load 1m BTCUSDT data and resample to 4h."""
    df_path = data_dir / "BTCUSDT_1m.csv"

    if not df_path.exists():
        raise FileNotFoundError(f"1m data not found at {df_path}")

    logger.info(f"Loading 1m data from {df_path}")
    df_1m = pd.read_csv(df_path)

    # Convert timestamp
    if df_1m['timestamp'].dtype in ['int64', 'int32', 'float64']:
        df_1m['timestamp'] = pd.to_datetime(df_1m['timestamp'], unit='ms')
    elif df_1m['timestamp'].dtype in ['object', 'str']:
        df_1m['timestamp'] = pd.to_datetime(df_1m['timestamp'])

    logger.info(f"Loaded {len(df_1m):,} 1m candles from {df_1m['timestamp'].min()} to {df_1m['timestamp'].max()}")

    # Resample to 4h
    df_1m = df_1m.set_index('timestamp')
    df_4h = df_1m.resample('4h').agg({
        'open': 'first',
        'high': 'max',
        'low': 'min',
        'close': 'last',
        'volume': 'sum',
    }).dropna()

    logger.info(f"Resampled to {len(df_4h):,} 4h candles from {df_4h.index[0]} to {df_4h.index[-1]}")

    return df_4h


def compute_features(df: pd.DataFrame) -> pd.DataFrame:
    """
    Compute HMM features from OHLCV data.

    Features:
    1. Log returns
    2. Realized volatility (20-period rolling std, annualized)
    3. ADX (14-period)
    4. Volume ratio
    5. Range
    """
    df = df.copy()

    # 1. Log returns
    df['log_return'] = np.log(df['close'] / df['close'].shift(1))

    # 2. Realized volatility (annualized for 4h: 6/day * 252 days = 1512)
    df['volatility'] = df['log_return'].rolling(window=20).std() * np.sqrt(1512)

    # 3. ADX (14-period)
    df['adx'] = compute_adx(df)

    # 4. Volume ratio
    df['volume_ratio'] = df['volume'] / df['volume'].rolling(window=20).mean()

    # 5. Range
    df['range'] = (df['high'] - df['low']) / df['close']

    # Drop NaN rows
    df = df.dropna()

    return df


def compute_adx(df: pd.DataFrame, period: int = 14) -> pd.Series:
    """Compute ADX using Wilder's smoothing method."""
    high = df['high']
    low = df['low']
    close_prev = df['close'].shift(1)

    # True Range
    tr1 = high - low
    tr2 = abs(high - close_prev)
    tr3 = abs(low - close_prev)
    tr = np.maximum(tr1, np.maximum(tr2, tr3))

    # Directional Movement
    dm_plus = high - high.shift(1)
    dm_minus = low.shift(1) - low

    plus_dm = pd.Series(np.where((dm_plus > dm_minus) & (dm_plus > 0), dm_plus, 0), index=high.index)
    minus_dm = pd.Series(np.where((dm_minus > dm_plus) & (dm_minus > 0), dm_minus, 0), index=high.index)

    # Wilder's Smoothing
    tr_ema = tr.ewm(span=period, adjust=False).mean()
    plus_dm_ema = plus_dm.ewm(span=period, adjust=False).mean()
    minus_dm_ema = minus_dm.ewm(span=period, adjust=False).mean()

    # +DI and -DI
    plus_di = 100 * (plus_dm_ema / tr_ema)
    minus_di = 100 * (minus_dm_ema / tr_ema)

    # DX
    dx = 100 * abs(plus_di - minus_di) / (plus_di + minus_di)

    # ADX
    adx = dx.ewm(span=period, adjust=False).mean()

    return adx


def train_hmm(X: np.ndarray, n_components: int = 4, n_iter: int = 1000) -> object:
    """Train GaussianHMM model."""
    from hmmlearn import hmm

    logger.info(f"Training GaussianHMM with {n_components} states, {n_iter} iterations...")

    model = hmm.GaussianHMM(
        n_components=n_components,
        covariance_type="full",
        n_iter=n_iter,
        random_state=42
    )

    model.fit(X)

    return model


def analyze_regimes(model: object, X: np.ndarray, feature_names: list) -> None:
    """Analyze and print regime characteristics."""
    regimes = model.predict(X)

    print("\n" + "="*80)
    print("HMM REGIME ANALYSIS")
    print("="*80)

    for i in range(model.n_components):
        mask = (regimes == i)
        freq = mask.sum() / len(regimes) * 100

        print(f"\nRegime {i}:")
        print(f"  Frequency: {freq:.1f}% ({mask.sum():,} candles)")
        print(f"  Mean features:")

        for j, name in enumerate(feature_names):
            mean_val = X[mask, j].mean()
            std_val = X[mask, j].std()
            print(f"    {name}: {mean_val:.4f} (+/- {std_val:.4f})")

        # Interpret regime
        vol = X[mask, 1].mean()  # volatility
        adx = X[mask, 2].mean()  # ADX

        vol_type = "high" if vol > 0.4 else ("medium" if vol > 0.2 else "low")
        trend_type = "strong_trend" if adx > 25 else ("weak_trend" if adx > 20 else "ranging")

        print(f"  Classification: {vol_type}_{trend_type}")


def save_model(model: object, means: np.ndarray, stds: np.ndarray, output_dir: Path) -> None:
    """Save trained model and normalization parameters."""
    output_dir.mkdir(parents=True, exist_ok=True)

    model_path = output_dir / "hmm_regime_model.pkl"
    scaler_path = output_dir / "hmm_regime_scaler.pkl"

    joblib.dump(model, model_path)
    joblib.dump({'mean': means, 'std': stds}, scaler_path)

    logger.info(f"Saved model to {model_path}")
    logger.info(f"Saved scaler to {scaler_path}")


def main():
    """Main training pipeline."""
    # Paths
    project_root = Path(__file__).parent.parent
    data_dir = project_root / "data" / "historical"
    model_dir = project_root / "models"

    # Feature names for reference
    feature_names = ['log_return', 'volatility', 'adx', 'volume_ratio', 'range']

    # Step 1: Load data
    df_4h = load_1m_data(data_dir)

    # Step 2: Compute features
    logger.info("Computing features...")
    df_features = compute_features(df_4h)
    logger.info(f"Computed features for {len(df_features):,} candles")

    # Step 3: Prepare feature matrix
    X = df_features[feature_names].values

    # Compute normalization parameters
    means = X.mean(axis=0)
    stds = X.std(axis=0)

    # Avoid division by zero
    stds = np.where(stds == 0, 1, stds)

    # Normalize features
    X_normalized = (X - means) / stds

    logger.info("Feature normalization:")
    for i, name in enumerate(feature_names):
        logger.info(f"  {name}: mean={means[i]:.6f}, std={stds[i]:.6f}")

    # Step 3: Train HMM
    model = train_hmm(X_normalized, n_components=4, n_iter=1000)

    # Step 4: Analyze regimes (use normalized data for HMM analysis)
    X_normalized = (X - means) / stds
    analyze_regimes(model, X_normalized, feature_names)

    # Step 5: Save model
    save_model(model, means, stds, model_dir)

    # Step 6: Print model info
    print("\n" + "="*80)
    print("TRAINING COMPLETE")
    print("="*80)
    print(f"\nModel file: {model_dir / 'hmm_regime_model.pkl'}")
    print(f"Scaler file: {model_dir / 'hmm_regime_scaler.pkl'}")

    print("\nTransition matrix (state -> state):")
    print(model.transmat_)

    print("\nLog probabilities (average per state):")
    for i in range(model.n_components):
        log_prob = model.means_[i][0]
        print(f"  State {i}: {log_prob:.4f}")


if __name__ == '__main__':
    main()
