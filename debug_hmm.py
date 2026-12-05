import pandas as pd
import numpy as np
from trading_bot.data_loader import load_data
from trading_bot.regime_hmm import resample_to_4h, compute_hmm_features, HMMRegimeDetector

# Load data
df = load_data('BTCUSDT_1m', interval='15m')
print(f'Original data: {len(df)} candles')
print(f'First timestamp: {df.index[0]}')
print(f'Last timestamp: {df.index[-1]}')

# Test the predict_regime_per_candle function
detector = HMMRegimeDetector(model_path='models/hmm_regime_model.pkl', scaler_path='models/hmm_regime_scaler.pkl')
regimes = detector.predict_regime_per_candle(df)

print(f'\nDetected regimes: {len(regimes)} candles')
print(f'Regime distribution: {regimes.value_counts().to_dict()}')
print(f'NaN count: {regimes.isna().sum()}')
print(f'First 10 regimes: {regimes.head(10).tolist()}')
print(f'Last 10 regimes: {regimes.tail(10).tolist()}')

# Debug: Check the 4h data
df_4h = resample_to_4h(df)
print(f'\n4h resampled: {len(df_4h)} candles')
print(f'4h first timestamp: {df_4h.index[0]}')
print(f'4h last timestamp: {df_4h.index[-1]}')

features = compute_hmm_features(df_4h)
features = features.dropna()
print(f'\nFeatures after dropna: {len(features)} candles')
print(f'Features first index: {features.index[0]}')
print(f'Features last index: {features.index[-1]}')

regime_4h = detector.predict_regime(features)
print(f'\nPredicted regimes: {len(regime_4h)} candles')
print(f'Regime distribution: {regime_4h.value_counts().to_dict()}')
print(f'Regime first index: {regime_4h.index[0]}')
print(f'Regime last index: {regime_4h.index[-1]}')
