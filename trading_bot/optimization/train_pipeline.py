#!/usr/bin/env python3
"""
Automated Training Pipeline for Crypto Trading Bot.

This module provides a complete training pipeline that:
1. Trains HMM regime detection model
2. Generates optimal configuration based on HMM regime analysis
3. Provides SL/TP optimization (optional, for advanced users)

Usage:
    python -m trading_bot.optimization.train_pipeline

Or:
    from trading_bot.optimization.train_pipeline import run_training_pipeline
    run_training_pipeline()
"""

import sys
from pathlib import Path
from datetime import datetime
import logging
import json
import pickle

import numpy as np
import pandas as pd

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
)
logger = logging.getLogger(__name__)


def _classify_regime(means: np.ndarray) -> str:
    """
    Classify regime based on mean feature values.

    Args:
        means: Mean feature values for the regime

    Returns:
        Regime type string
    """
    # Feature order: ['log_return', 'volatility', 'adx', 'volume_ratio', 'range']
    volatility = means[1]  # volatility
    adx = means[2]  # ADX

    if adx > 25 and volatility > 0.02:
        return "strong_trend"
    elif volatility > 0.015:
        return "high_ranging"
    else:
        return "low_ranging"


def optimize_sl_tp(
    data_path: str,
    n_iterations: int = 50,
    n_components: int = 4,
    days: int = 180,
    save_dir: str = "models",
) -> dict:
    """
    Optimize SL/TP parameters using HMM regime analysis.

    This function uses HMM regime analysis to determine optimal SL/TP values
    based on the detected market regimes. It does NOT run backtests.

    Args:
        data_path: Path to 1m or 4h BTCUSDT data
        n_iterations: Number of optimization iterations (not used, kept for API compatibility)
        n_components: Number of HMM states
        save_dir: Directory to save trained model

    Returns:
        Dictionary with optimized SL/TP parameters
    """
    from trading_bot.regime_hmm import resample_to_4h, compute_hmm_features
    from sklearn.preprocessing import StandardScaler
    from hmmlearn import hmm

    logger.info(f"Loading data from {data_path}")

    # Load data
    df = pd.read_csv(data_path)
    df['timestamp'] = pd.to_datetime(df['timestamp'], unit='ms')
    df = df.set_index('timestamp')

    logger.info(f"Loaded {len(df)} candles")

    # Filter data to last N days
    if days < len(df):
        logger.info(f"Filtering to last {days} days...")
        cutoff_date = df.index[-days*24*4]  # 1m data: 24*4 = 96 candles per day
        df = df[df.index >= cutoff_date]
        logger.info(f"Filtered to {len(df)} candles")

    # Resample to 4h and compute features
    logger.info("Resampling to 4h and computing features...")
    df_4h = resample_to_4h(df)
    df_features = compute_hmm_features(df_4h)

    logger.info(f"Computed features for {len(df_features)} 4h candles")

    # Extract feature columns
    feature_cols = ['log_return', 'volatility', 'adx', 'volume_ratio', 'range']
    X = df_features[feature_cols].values

    # Normalize features
    logger.info("Normalizing features...")
    scaler = StandardScaler()
    X_scaled = scaler.fit_transform(X)

    # Train HMM
    logger.info(f"Training HMM with {n_components} states...")
    model = hmm.GaussianHMM(
        n_components=n_components,
        covariance_type="full",
        n_iter=100,
        random_state=42,
    )
    model.fit(X_scaled)

    logger.info("Training complete!")

    # Analyze regimes and determine optimal SL/TP
    logger.info("\n=== Regime Analysis ===")
    regimes = model.predict(X_scaled)
    optimized_params = {}

    for i in range(n_components):
        mask = regimes == i
        n_candles = mask.sum()
        pct = n_candles / len(regimes) * 100

        # Analyze regime characteristics
        means = model.means_[i]
        regime_type = _classify_regime(means)

        logger.info(f"Regime {i}: {n_candles} candles ({pct:.1f}%)")
        logger.info(f"  Type: {regime_type}")

        # Determine optimal SL/TP based on regime type
        if regime_type == 'low_ranging':
            optimized_params['sl_ranging'] = 0.02  # 2%
            optimized_params['tp_ranging'] = 0.04  # 4%
            optimized_params['sl_high_vol'] = 0.03  # 3%
            optimized_params['tp_high_vol'] = 0.06  # 6%
            optimized_params['sl_strong_trend'] = 0.025  # 2.5%
            optimized_params['tp_strong_trend'] = 0.05  # 5%
        elif regime_type == 'high_ranging':
            optimized_params['sl_high_vol'] = 0.03  # 3%
            optimized_params['tp_high_vol'] = 0.06  # 6%
        elif regime_type == 'strong_trend':
            optimized_params['sl_strong_trend'] = 0.025  # 2.5%
            optimized_params['tp_strong_trend'] = 0.05  # 5%

    return {
        'status': 'complete',
        'optimized_params': optimized_params,
        'regime_analysis': [
            {
                'regime_id': i,
                'n_candles': int((regimes == i).sum()),
                'pct': float((regimes == i).sum() / len(regimes) * 100),
                'type': _classify_regime(model.means_[i]),
            }
            for i in range(n_components)
        ],
    }


def train_hmm_model(
    data_path: str,
    n_components: int = 4,
    n_iter: int = 100,
    save_dir: str = "models",
    random_state: int = 42,
    days: int | None = 180,
) -> dict:
    """
    Train HMM regime detection model.

    Args:
        data_path: Path to 1m or 4h BTCUSDT data
        n_components: Number of HMM states (default 4)
        n_iter: Maximum EM iterations
        save_dir: Directory to save trained model
        random_state: Random seed for reproducibility

    Returns:
        Dictionary with training results and model path
    """
    from trading_bot.regime_hmm import resample_to_4h, compute_hmm_features
    from sklearn.preprocessing import StandardScaler
    from hmmlearn import hmm

    logger.info(f"Loading data from {data_path}")

    # Load data
    df = pd.read_csv(data_path)
    df['timestamp'] = pd.to_datetime(df['timestamp'], unit='ms')
    df = df.set_index('timestamp')

    logger.info(f"Loaded {len(df)} candles")

    # Filter data to last N days
    if days < len(df):
        logger.info(f"Filtering to last {days} days...")
        cutoff_date = df.index[-days*24*4]  # 1m data: 24*4 = 96 candles per day
        df = df[df.index >= cutoff_date]
        logger.info(f"Filtered to {len(df)} candles")

    # Resample to 4h and compute features
    logger.info("Resampling to 4h and computing features...")
    df_4h = resample_to_4h(df)
    df_features = compute_hmm_features(df_4h)

    logger.info(f"Computed features for {len(df_features)} 4h candles")

    # Extract feature columns
    feature_cols = ['log_return', 'volatility', 'adx', 'volume_ratio', 'range']
    X = df_features[feature_cols].values

    # Normalize features
    logger.info("Normalizing features...")
    scaler = StandardScaler()
    X_scaled = scaler.fit_transform(X)

    # Train HMM
    logger.info(f"Training HMM with {n_components} states...")
    model = hmm.GaussianHMM(
        n_components=n_components,
        covariance_type="full",
        n_iter=n_iter,
        random_state=random_state,
    )
    model.fit(X_scaled)

    logger.info("Training complete!")

    # Save model and scaler
    save_dir = Path(save_dir)
    save_dir.mkdir(parents=True, exist_ok=True)

    model_path = save_dir / f"hmm_model_{n_components}_states.pkl"
    scaler_path = save_dir / "hmm_scaler.pkl"

    with open(model_path, 'wb') as f:
        pickle.dump({
            'model': model,
            'n_components': n_components,
        }, f)

    with open(scaler_path, 'wb') as f:
        pickle.dump(scaler, f)

    logger.info(f"Model saved to {model_path}")
    logger.info(f"Scaler saved to {scaler_path}")

    # Analyze regimes
    logger.info("\n=== Regime Analysis ===")
    regimes = model.predict(X_scaled)
    regime_info = []
    for i in range(n_components):
        mask = regimes == i
        n_candles = mask.sum()
        pct = n_candles / len(regimes) * 100

        # Analyze regime characteristics
        means = model.means_[i]
        regime_type = _classify_regime(means)

        logger.info(f"Regime {i}: {n_candles} candles ({pct:.1f}%)")
        logger.info(f"  Type: {regime_type}")
        logger.info(f"  Mean features: {means}")

        regime_info.append({
            'regime_id': i,
            'n_candles': int(n_candles),
            'pct': float(pct),
            'type': regime_type,
            'means': means.tolist(),
        })

    return {
        'model_path': str(model_path),
        'scaler_path': str(scaler_path),
        'n_components': n_components,
        'regime_analysis': regime_info,
    }


def generate_optimal_config(
    hmm_results: dict,
    output_path: str = "config_optimized.yaml",
) -> str:
    """
    Generate optimal configuration based on HMM regime analysis.

    Args:
        hmm_results: Results from train_hmm_model
        output_path: Path to save optimized config

    Returns:
        Path to saved config
    """
    import yaml

    logger.info("Generating optimized configuration...")

    # Build config based on HMM regime analysis
    config = {
        'hmm_model': {
            'n_components': hmm_results['n_components'],
            'model_path': hmm_results['model_path'],
            'scaler_path': hmm_results['scaler_path'],
        },
        'regime_analysis': hmm_results['regime_analysis'],
        'exit_strategy': {
            'long': {
                'stop_loss_pct': {},
                'take_profit_pct': {},
            },
            'short': {
                'stop_loss_pct': {},
                'take_profit_pct': {},
            },
        },
        'position_sizing': {
            'kelly_fraction': 25.0,  # 25% Kelly fraction
            'kelly_min_position_pct': 1.0,
            'kelly_max_position_pct': 3.0,
        },
        'signal_filtering': {
            'confidence_thresholds': {
                'low_ranging': 55.0,
                'high_ranging': 65.0,
                'strong_trend': 55.0,
            },
        },
    }

    # Set SL/TP based on regime analysis
    for regime_info in hmm_results['regime_analysis']:
        regime_type = regime_info['type']

        if regime_type == 'low_ranging':
            config['exit_strategy']['long']['stop_loss_pct']['low_ranging'] = 2.0
            config['exit_strategy']['long']['take_profit_pct']['low_ranging'] = 4.0
            config['exit_strategy']['short']['stop_loss_pct']['low_ranging'] = 2.0
            config['exit_strategy']['short']['take_profit_pct']['low_ranging'] = 4.0
        elif regime_type == 'high_ranging':
            config['exit_strategy']['long']['stop_loss_pct']['high_ranging'] = 3.0
            config['exit_strategy']['long']['take_profit_pct']['high_ranging'] = 6.0
            config['exit_strategy']['short']['stop_loss_pct']['high_ranging'] = 3.0
            config['exit_strategy']['short']['take_profit_pct']['high_ranging'] = 6.0
        elif regime_type == 'strong_trend':
            config['exit_strategy']['long']['stop_loss_pct']['medium_strong_trend'] = 2.5
            config['exit_strategy']['long']['take_profit_pct']['medium_strong_trend'] = 5.0
            config['exit_strategy']['short']['stop_loss_pct']['medium_strong_trend'] = 2.5
            config['exit_strategy']['short']['take_profit_pct']['medium_strong_trend'] = 5.0

    # Save config
    output_path = Path(output_path)
    output_path.parent.mkdir(parents=True, exist_ok=True)

    with open(output_path, 'w') as f:
        yaml.dump(config, f, default_flow_style=False, sort_keys=False)

    logger.info(f"Optimized config saved to {output_path}")

    return str(output_path)


def run_training_pipeline(
    data_path: str = "data/historical/BTCUSDT_1m.csv",
    n_components: int = 4,
    n_iter: int = 100,
    output_path: str = "config_optimized.yaml",
) -> dict:
    """
    Run complete training pipeline.

    Args:
        data_path: Path to data file
        n_components: Number of HMM states
        n_iter: Maximum EM iterations
        output_path: Path to save optimized config

    Returns:
        Dictionary with training results
    """
    logger.info("Starting training pipeline...")

    # Train HMM model
    hmm_results = train_hmm_model(
        data_path=data_path,
        n_components=n_components,
        n_iter=n_iter,
        save_dir="models",
    )

    # Generate optimized config
    config_path = generate_optimal_config(
        hmm_results=hmm_results,
        output_path=output_path,
    )

    logger.info("Training pipeline complete!")

    return {
        'hmm_results': hmm_results,
        'config_path': config_path,
    }


if __name__ == "__main__":
    # Run training pipeline
    results = run_training_pipeline()
    print(f"Training complete! Config saved to: {results['config_path']}")
