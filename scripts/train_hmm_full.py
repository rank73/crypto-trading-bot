"""
Train HMM regime detector on full BTCUSDT_1m.csv data.

This script:
1. Loads the full 1-minute BTCUSDT data (~3.3M rows)
2. Resamples to 4h OHLCV
3. Computes full feature set (log_return, volatility, adx, volume_ratio, range)
4. Trains a 4-state GaussianHMM model
5. Saves model and scaler for inference
"""

import pandas as pd
import numpy as np
from hmmlearn.hmm import GaussianHMM
import joblib
import os
from sklearn.preprocessing import StandardScaler

# Paths
DATA_PATH = "data/historical/BTCUSDT_1m.csv"
MODEL_PATH = "models/hmm_regime_model.pkl"
SCALER_PATH = "models/hmm_regime_scaler.pkl"


def compute_adx(df: pd.DataFrame, period: int = 14) -> pd.Series:
    """Compute ADX (Average Directional Index) using Wilder's smoothing."""
    high = df['high']
    low = df['low']
    close_prev = df['close'].shift(1)

    tr1 = high - low
    tr2 = abs(high - close_prev)
    tr3 = abs(low - close_prev)

    tr = np.maximum(tr1, np.maximum(tr2, tr3))

    dm_plus = high - high.shift(1)
    dm_minus = low.shift(1) - low

    # Keep as Series for ewm operations
    tr_ema = tr.ewm(span=period, adjust=False).mean()
    plus_dm_ema = dm_plus.ewm(span=period, adjust=False).mean()
    minus_dm_ema = dm_minus.ewm(span=period, adjust=False).mean()

    plus_di = 100 * (plus_dm_ema / tr_ema)
    minus_di = 100 * (minus_dm_ema / tr_ema)

    dx = 100 * abs(plus_di - minus_di) / (plus_di + minus_di)
    adx = dx.ewm(span=period, adjust=False).mean()

    return adx


def resample_to_4h(df_1m: pd.DataFrame) -> pd.DataFrame:
    """Resample 1-minute OHLCV data to 4-hour OHLCV."""
    df = df_1m.copy()

    # Convert timestamp if needed
    if 'timestamp' in df.columns:
        df['timestamp'] = pd.to_datetime(df['timestamp'], unit='ms')
        df = df.set_index('timestamp')
    elif isinstance(df.index, pd.DatetimeIndex):
        pass
    else:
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
    """Compute features for HMM training from OHLCV data."""
    df = df.copy()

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


def main():
    print("=" * 70)
    print("HMM Regime Detector Training - Full BTCUSDT_1m Data")
    print("=" * 70)

    # Step 1: Load 1m data
    print(f"\n[1/6] Loading {DATA_PATH}...")
    df_1m = pd.read_csv(DATA_PATH)
    print(f"    Loaded {len(df_1m):,} 1-minute candles")
    print(f"    Columns: {list(df_1m.columns)}")

    # Step 2: Resample to 4h
    print("\n[2/6] Resampling to 4h OHLCV...")
    df_4h = resample_to_4h(df_1m)
    print(f"    Resampled to {len(df_4h):,} 4-hour candles")
    print(f"    Time range: {df_4h.index[0]} to {df_4h.index[-1]}")

    # Step 3: Compute features
    print("\n[3/6] Computing HMM features...")
    print("    Features: log_return, volatility, adx, volume_ratio, range")
    df_features = compute_hmm_features(df_4h)
    print(f"    After dropping NaN: {len(df_features):,} candles")

    # Step 4: Prepare data
    print("\n[4/6] Preparing feature matrix...")
    feature_cols = ['log_return', 'volatility', 'adx', 'volume_ratio', 'range']
    features = df_features[feature_cols].values

    # Check for any remaining NaN or inf
    nan_count = np.isnan(features).sum()
    inf_count = np.isinf(features).sum()
    print(f"    NaN values: {nan_count:,}")
    print(f"    Inf values: {inf_count:,}")

    if nan_count > 0 or inf_count > 0:
        print("    WARNING: Data contains NaN or inf values!")
        # Clean data
        mask = ~np.isnan(features).any(axis=1) & ~np.isinf(features).any(axis=1)
        features = features[mask]
        print(f"    After cleaning: {len(features):,} samples")

    # Step 5: Train HMM
    print("\n[5/6] Training GaussianHMM (4 states)...")
    print("    Using StandardScaler for normalization...")

    scaler = StandardScaler()
    features_scaled = scaler.fit_transform(features)

    model = GaussianHMM(
        n_components=4,
        covariance_type='diag',
        n_iter=200,
        random_state=42
    )
    model.fit(features_scaled)

    print(f"    Trained on {len(features):,} samples")
    print(f"    Final log-likelihood: {model.score(features_scaled):.2f}")

    # Print regime characteristics
    print("\n    Regime Characteristics (mean values):")
    print("    " + "-" * 60)
    for i in range(model.n_components):
        means = model.means_[i][0]
        stds = np.sqrt(model.covars_[i].diagonal())
        print(f"    State {i}:")
        print(f"      log_return:   {means[0]:+8.6f}  (std: {stds[0]:.4f})")
        print(f"      volatility:   {means[1]:+8.6f}  (std: {stds[1]:.4f})")
        print(f"      adx:          {means[2]:+8.6f}  (std: {stds[2]:.4f})")
        print(f"      volume_ratio: {means[3]:+8.6f}  (std: {stds[3]:.4f})")
        print(f"      range:        {means[4]:+8.6f}  (std: {stds[4]:.4f})")

    # Calculate state occupancy
    print("\n    State Occupancy Probabilities:")
    print("    " + "-" * 60)
    state_prob = model.startprob_
    for i in range(model.n_components):
        print(f"    State {i}: {state_prob[i]:.4f} ({state_prob[i]*100:.1f}%)")

    # Step 6: Save model and scaler
    print("\n[6/6] Saving model and scaler...")
    os.makedirs('models', exist_ok=True)
    joblib.dump(model, MODEL_PATH)
    joblib.dump(scaler, SCALER_PATH)
    print(f"    Model saved to: {MODEL_PATH}")
    print(f"    Scaler saved to: {SCALER_PATH}")

    print("\n" + "=" * 70)
    print("✅ HMM Training Complete!")
    print("=" * 70)
    print(f"  Total 1m candles processed: {len(df_1m):,}")
    print(f"  4h candles used for training: {len(features):,}")
    print(f"  Model: {model.n_components} states, {model.n_iter} iterations")
    print(f"  Final log-likelihood: {model.score(features_scaled):.2f}")
    print("\n  Next steps:")
    print("  1. Load model with: joblib.load('models/hmm_regime_model.pkl')")
    print("  2. Use HMMRegimeDetector to predict regimes on new data")
    print("  3. Map regime states to trading strategies")


if __name__ == '__main__':
    main()
