"""
Vectorized strategy execution utilities.

Regime-aware strategy execution with adaptive parameters.
Runs strategies on historical data using vectorized pandas operations
instead of slow Python loops.

This module imports strategy implementations from modular components:
- strategy_runners.py: Individual strategy implementations
- regime_utils.py: Regime detection and parameter lookup
- signal_filters.py: Signal filtering and position sizing
- smc_proxies.py: SMC/ICT confluence detection
"""

from typing import Dict, Any, Optional
import logging
import pandas as pd

# Import strategy runners
from trading_bot.strategies.helpers.strategy_runners import (
    run_ma_strategy_vectorized,
    run_rsi_strategy_vectorized,
    run_stochastic_strategy_vectorized,
    run_stochrsi_strategy_vectorized,
    run_macd_strategy_vectorized,
    run_retracement_strategy_vectorized,
    run_bollinger_bands_strategy_vectorized,
    run_rsi_mean_reversion_lowvol_vectorized,
    run_atr_squeeze_breakout_vectorized,
)

# Import regime utilities
from trading_bot.strategies.helpers.regime_utils import (
    get_regime_adaptive_params,
    map_hmm_label_to_regime,
)

# Import signal filters
from trading_bot.strategies.helpers.signal_filters import (
    apply_regime_strategy_allocation,
)

# Import SMC proxies
from trading_bot.strategies.helpers.smc_proxies import (
    apply_smc_confluence_filter,
)


def run_all_strategies_vectorized(
    df: pd.DataFrame,
    symbol: str,
    logger: logging.Logger = None,
    regime: Dict[str, Any] = None,
    interval: str = "15m",
    use_regime_adaptation: bool = True,
    vol_threshold_low: float = None,
    vol_threshold_high: float = None,
    trend_threshold_ranging: float = None,
    trend_threshold_strong: float = None,
    regime_strategy_allocation: Dict[str, Any] = None,
    config: Dict[str, Any] = None,
) -> Dict[str, Any]:
    """
    Run all 6 strategies using vectorized operations.

    Strategies: MA Crossover, RSI, Stochastic, StochRSI, MACD, Retracement

    Returns combined results for all strategies.

    Args:
        df: DataFrame with OHLCV data
        symbol: Trading symbol
        logger: Optional logger
        regime: Optional pre-computed regime
        interval: Candle interval for regime detection annualization
        use_regime_adaptation: Whether to use regime-adaptive parameters (default: True)
        vol_threshold_low: Volatility threshold for low vs medium (annualized %)
        vol_threshold_high: Volatility threshold for medium vs high (annualized %)
        trend_threshold_ranging: Trend strength threshold for ranging vs weak trend (%)
        trend_threshold_strong: Trend strength threshold for weak vs strong trend (%)
        regime_strategy_allocation: Config-driven strategy allocation per regime
        config: Full config dict with regime_adaptive_params
    """
    # Lazy import HMM detector to avoid circular deps
    from trading_bot.regime_hmm import HMMRegimeDetector

    results = {}
    total_signals = 0

    # Use HMM-based regime detection
    _hmm_detector = None

    def _get_hmm_detector():
        nonlocal _hmm_detector
        if _hmm_detector is None:
            _hmm_detector = HMMRegimeDetector(
                model_path='models/hmm_regime_model.pkl',
                scaler_path='models/hmm_regime_scaler.pkl'
            )
        return _hmm_detector

    # Predict regimes for each candle using HMM
    hmm_detector = _get_hmm_detector()
    per_candle_regime = hmm_detector.predict_regime_per_candle(df=df, target_interval=interval)
    if logger:
        regime_counts = per_candle_regime.value_counts()
        logger.info(f"Per-candle HMM regime distribution:")
        for regime_label, count in regime_counts.items():
            if pd.notna(regime_label):
                label_str = str(regime_label) if regime_label != 'unknown' else 'unknown'
                logger.info(f"  Regime {label_str}: {count} candles ({count/len(per_candle_regime)*100:.1f}%)")

    # Use centralized correct mapper (fixes aggressive regime_adaptive_params + allocation never applying to bear_chop/low_vol_ranging)
    def map_regime_to_config_key(regime_label):
        """Map HMM regime label (0-3) to the semantic keys used in config regime_adaptive_params / regime_strategy_allocation."""
        if pd.isna(regime_label):
            return "low_vol_ranging"
        try:
            label = int(regime_label)
            return map_hmm_label_to_regime(label)
        except (ValueError, TypeError):
            return "low_vol_ranging"

    # Get current regime for strategy filtering (snapshot from first candle; full per-candle handling is in runners + allocation)
    current_regime_key = "low_vol_ranging"  # default
    if len(per_candle_regime) > 0 and not pd.isna(per_candle_regime.iloc[0]):
        current_regime_key = map_regime_to_config_key(per_candle_regime.iloc[0])

    # 1. MA Crossover - only if enabled for current regime
    ma_enabled = True
    if regime_strategy_allocation and current_regime_key in regime_strategy_allocation:
        ma_enabled = "ma" in regime_strategy_allocation[current_regime_key].get("enabled_strategies", [])

    if ma_enabled:
        # Get regime-adaptive parameters for MA
        ma_params = {'short_period': 10, 'long_period': 50, 'min_crossover_pct': 0.01}
        if use_regime_adaptation and config:
            adaptive_params = get_regime_adaptive_params(current_regime_key, 'ma', config)
            ma_params.update(adaptive_params)

        ma_results = run_ma_strategy_vectorized(
            df, symbol,
            short_period=ma_params['short_period'],
            long_period=ma_params['long_period'],
            min_crossover_pct=ma_params['min_crossover_pct'],
            logger=logger,
            per_candle_regime=per_candle_regime,
            use_regime_adaptation=use_regime_adaptation,
        )
        results['ma'] = ma_results
        total_signals += len(ma_results['signals'])
        if logger:
            logger.info(f"MA signals: {len(ma_results['signals'])}")
    else:
        results['ma'] = {'signals': []}
        if logger:
            logger.info(f"MA: disabled for current regime")

    # 2. RSI - only if enabled for current regime
    rsi_enabled = True
    if regime_strategy_allocation and current_regime_key in regime_strategy_allocation:
        rsi_enabled = "rsi" in regime_strategy_allocation[current_regime_key].get("enabled_strategies", [])

    if rsi_enabled:
        # Get regime-adaptive parameters for RSI
        rsi_params = {'rsi_period': 14, 'oversold_level': 30, 'overbought_level': 70}
        if use_regime_adaptation and config:
            adaptive_params = get_regime_adaptive_params(current_regime_key, 'rsi', config)
            rsi_params.update(adaptive_params)

        rsi_results = run_rsi_strategy_vectorized(
            df, symbol,
            rsi_period=rsi_params['rsi_period'],
            oversold_level=rsi_params['oversold_level'],
            overbought_level=rsi_params['overbought_level'],
            logger=logger,
            per_candle_regime=per_candle_regime,
            use_regime_adaptation=use_regime_adaptation,
        )
        results['rsi'] = rsi_results
        total_signals += len(rsi_results['signals'])
        if logger:
            logger.info(f"RSI signals: {len(rsi_results['signals'])}")
    else:
        results['rsi'] = {'signals': []}
        if logger:
            logger.info(f"RSI: disabled for current regime")

    # 3. Stochastic - only if enabled for current regime
    stoch_enabled = True
    if regime_strategy_allocation and current_regime_key in regime_strategy_allocation:
        stoch_enabled = "stochastic" in regime_strategy_allocation[current_regime_key].get("enabled_strategies", [])

    if stoch_enabled:
        # Get regime-adaptive parameters for Stochastic
        stoch_params = {'k_period': 14, 'd_period': 3, 'oversold_level': 20, 'overbought_level': 80}
        if use_regime_adaptation and config:
            adaptive_params = get_regime_adaptive_params(current_regime_key, 'stochastic', config)
            stoch_params.update(adaptive_params)

        stoch_results = run_stochastic_strategy_vectorized(
            df, symbol,
            k_period=stoch_params['k_period'],
            d_period=stoch_params['d_period'],
            oversold_level=stoch_params['oversold_level'],
            overbought_level=stoch_params['overbought_level'],
            logger=logger,
            per_candle_regime=per_candle_regime,
            use_regime_adaptation=use_regime_adaptation,
            config=config,
        )
        results['stochastic'] = stoch_results
        total_signals += len(stoch_results['signals'])
        if logger:
            logger.info(f"Stochastic signals: {len(stoch_results['signals'])}")
    else:
        results['stochastic'] = {'signals': []}
        if logger:
            logger.info(f"Stochastic: disabled for current regime")

    # 4. StochRSI - only if enabled for current regime
    stochrsi_enabled = True
    if regime_strategy_allocation and current_regime_key in regime_strategy_allocation:
        stochrsi_enabled = "stochrsi" in regime_strategy_allocation[current_regime_key].get("enabled_strategies", [])

    if stochrsi_enabled:
        # Get regime-adaptive parameters for StochRSI
        stochrsi_params = {'rsi_period': 14, 'k_period': 9, 'd_period': 3, 'oversold_level': 20, 'overbought_level': 80}
        if use_regime_adaptation and config:
            adaptive_params = get_regime_adaptive_params(current_regime_key, 'stochrsi', config)
            stochrsi_params.update(adaptive_params)

        stochrsi_results = run_stochrsi_strategy_vectorized(
            df, symbol,
            rsi_period=stochrsi_params['rsi_period'],
            k_period=stochrsi_params['k_period'],
            d_period=stochrsi_params['d_period'],
            oversold_level=stochrsi_params['oversold_level'],
            overbought_level=stochrsi_params['overbought_level'],
            logger=logger,
            per_candle_regime=per_candle_regime,
            use_regime_adaptation=use_regime_adaptation,
            config=config,
        )
        results['stochrsi'] = stochrsi_results
        total_signals += len(stochrsi_results['signals'])
        if logger:
            logger.info(f"StochRSI signals: {len(stochrsi_results['signals'])}")
    else:
        results['stochrsi'] = {'signals': []}
        if logger:
            logger.info(f"StochRSI: disabled for current regime")

    # 5. MACD - only if enabled for current regime
    macd_enabled = True
    if regime_strategy_allocation and current_regime_key in regime_strategy_allocation:
        macd_enabled = "macd" in regime_strategy_allocation[current_regime_key].get("enabled_strategies", [])

    if macd_enabled:
        # Get regime-adaptive parameters for MACD
        macd_params = {'fast_period': 12, 'slow_period': 26, 'signal_period': 9}
        if use_regime_adaptation and config:
            adaptive_params = get_regime_adaptive_params(current_regime_key, 'macd', config)
            macd_params.update(adaptive_params)

        macd_results = run_macd_strategy_vectorized(
            df, symbol,
            fast_period=macd_params['fast_period'],
            slow_period=macd_params['slow_period'],
            signal_period=macd_params['signal_period'],
            logger=logger,
            per_candle_regime=per_candle_regime,
            use_regime_adaptation=use_regime_adaptation,
        )
        results['macd'] = macd_results
        total_signals += len(macd_results['signals'])
        if logger:
            logger.info(f"MACD signals: {len(macd_results['signals'])}")
    else:
        results['macd'] = {'signals': []}
        if logger:
            logger.info(f"MACD: disabled for current regime")

    # 6. Retracement - only if enabled for current regime
    retracement_enabled = True
    if regime_strategy_allocation and current_regime_key in regime_strategy_allocation:
        retracement_enabled = "retracement" in regime_strategy_allocation[current_regime_key].get("enabled_strategies", [])

    if retracement_enabled:
        retracement_params = get_regime_adaptive_params(
            current_regime_key, 'retracement', config or {}
        )
        retracement_results = run_retracement_strategy_vectorized(
            df, symbol,
            lookback=retracement_params.get('lookback', 20),
            retracement_levels=retracement_params.get('levels', [0.382, 0.5, 0.618]),
            tolerance_pct=retracement_params.get('tolerance_pct', 0.5),
            min_swing_pct=retracement_params.get('min_swing_pct', 2.0),
            logger=logger,
            per_candle_regime=per_candle_regime,
            use_regime_adaptation=use_regime_adaptation,
        )
        results['retracement'] = retracement_results
        total_signals += len(retracement_results['signals'])
        if logger:
            logger.info(f"Retracement signals: {len(retracement_results['signals'])}")
    else:
        results['retracement'] = {'signals': []}
        if logger:
            logger.info(f"Retracement: disabled for current regime")

    # Bollinger Bands strategy - only if enabled for current regime
    bb_enabled = True
    if regime_strategy_allocation and current_regime_key in regime_strategy_allocation:
        bb_enabled = "bollinger_bands" in regime_strategy_allocation[current_regime_key].get("enabled_strategies", [])

    if bb_enabled:
        # Get regime-adaptive parameters for Bollinger Bands
        bb_params = {'bb_period': 20, 'bb_std_dev': 2.0}
        if use_regime_adaptation and config:
            adaptive_params = get_regime_adaptive_params(current_regime_key, 'bollinger_bands', config)
            bb_params.update(adaptive_params)

        bb_results = run_bollinger_bands_strategy_vectorized(
            df, symbol,
            bb_period=bb_params['bb_period'],
            bb_std_dev=bb_params['bb_std_dev'],
            logger=logger,
            per_candle_regime=per_candle_regime,
            use_regime_adaptation=use_regime_adaptation,
        )
        results['bollinger_bands'] = bb_results
        total_signals += len(bb_results['signals'])
        if logger:
            logger.info(f"Bollinger Bands signals: {len(bb_results['signals'])}")
    else:
        results['bollinger_bands'] = {'signals': []}
        if logger:
            logger.info(f"Bollinger Bands: disabled for current regime")

    # NEW bad-regime alternatives (mean-reversion + vol contraction) - experiment only
    # These run targeted for low_vol_ranging / bear_chop
    try:
        rv_results = run_rsi_mean_reversion_lowvol_vectorized(
            df, symbol,
            rsi_period=14,
            oversold=20,
            overbought=80,
            logger=logger,
            per_candle_regime=per_candle_regime,
            use_regime_adaptation=use_regime_adaptation,
        )
        results['rsi_mean_reversion'] = rv_results
        total_signals += len(rv_results.get('signals', []))
        if logger:
            logger.info(f"RSI Mean-Reversion (lowvol) signals: {len(rv_results.get('signals', []))}")
    except Exception as e:
        results['rsi_mean_reversion'] = {'signals': []}
        if logger:
            logger.warning(f"RSI mean-reversion experiment failed: {e}")

    try:
        sq_results = run_atr_squeeze_breakout_vectorized(
            df, symbol,
            atr_period=14,
            squeeze_threshold=0.8,  # tuned permissive for volume + strict breakout
            logger=logger,
            per_candle_regime=per_candle_regime,
            use_regime_adaptation=use_regime_adaptation,
        )
        results['atr_squeeze_breakout'] = sq_results
        total_signals += len(sq_results.get('signals', []))
        if logger:
            logger.info(f"ATR Squeeze Breakout signals: {len(sq_results.get('signals', []))}")
    except Exception as e:
        results['atr_squeeze_breakout'] = {'signals': []}
        if logger:
            logger.warning(f"ATR squeeze breakout experiment failed: {e}")

    # === Regime strategy allocation (now uses correct mapper via current_regime_key) ===
    # Apply regime-based filtering and weighting to signals
    if use_regime_adaptation and config and regime_strategy_allocation:
        # Get HMM regime label for current candle (first candle in window) - allocation still snapshot-based for now
        hmm_regime_label = None
        if len(per_candle_regime) > 0 and not pd.isna(per_candle_regime.iloc[0]):
            hmm_regime_label = int(per_candle_regime.iloc[0])

        signals = {
            'ma': ma_results,
            'rsi': rsi_results,
            'stochastic': stoch_results,
            'stochrsi': stochrsi_results,
            'macd': macd_results,
            'retracement': retracement_results,
            'bollinger_bands': bb_results,
            'rsi_mean_reversion': results.get('rsi_mean_reversion', {'signals': []}),
            'atr_squeeze_breakout': results.get('atr_squeeze_breakout', {'signals': []}),
        }
        result = apply_regime_strategy_allocation(
            signals=signals,
            regime=current_regime_key,
            config=config,
            hmm_regime_label=hmm_regime_label
        )
        # Update results with filtered signals
        filtered_signals = result.get('filtered', signals)
        ma_results = filtered_signals.get('ma', {'signals': []})
        rsi_results = filtered_signals.get('rsi', {'signals': []})
        stoch_results = filtered_signals.get('stochastic', {'signals': []})
        stochrsi_results = filtered_signals.get('stochrsi', {'signals': []})
        macd_results = filtered_signals.get('macd', {'signals': []})
        bb_results = filtered_signals.get('bollinger_bands', {'signals': []})
        # Recalculate total signals
        total_signals = (
            len(ma_results.get('signals', [])) +
            len(rsi_results.get('signals', [])) +
            len(stoch_results.get('signals', [])) +
            len(stochrsi_results.get('signals', [])) +
            len(macd_results.get('signals', [])) +
            len(bb_results.get('signals', []))
        )

    # Apply SMC/ICT confluence filter (Phase 2 - Bear Market Strategy)
    smc_config = config.get('smc_confluence') if config else None
    smc_enabled = smc_config.get('enabled', False) if isinstance(smc_config, dict) else False

    if smc_enabled:
        all_strategy_results = {
            'ma': ma_results,
            'rsi': rsi_results,
            'stochastic': stoch_results,
            'stochrsi': stochrsi_results,
            'macd': macd_results,
            'retracement': retracement_results,
            'bollinger_bands': bb_results,
        }

        # Determine if we should collect rejections for diagnostics
        detailed_export = False
        if isinstance(config, dict):
            detailed_export = config.get('backtest_detailed_export', False)
        else:
            detailed_export = getattr(config, 'BACKTEST_DETAILED_EXPORT', False)

        for strategy_name, strategy_result in all_strategy_results.items():
            if isinstance(strategy_result, dict) and 'signals' in strategy_result:
                original_count = len(strategy_result['signals'])
                if detailed_export:
                    filtered, smc_rejs = apply_smc_confluence_filter(
                        signals=strategy_result['signals'],
                        df=df,
                        per_candle_regime=per_candle_regime,
                        config=config,
                        logger=logger,
                        return_rejections=True,
                    )
                    strategy_result['signals'] = filtered
                    # Stash rejections on the result dict for later collection
                    strategy_result.setdefault('_smc_confluence_rejections', []).extend(smc_rejs)
                else:
                    filtered = apply_smc_confluence_filter(
                        signals=strategy_result['signals'],
                        df=df,
                        per_candle_regime=per_candle_regime,
                        config=config,
                        logger=logger,
                    )
                    strategy_result['signals'] = filtered

                if logger and len(filtered) < original_count:
                    logger.info(f"SMC filter: {strategy_name} reduced from {original_count} to {len(filtered)} signals")

    return {
        'ma': ma_results,
        'rsi': rsi_results,
        'stochastic': stoch_results,
        'stochrsi': stochrsi_results,
        'macd': macd_results,
        'retracement': retracement_results,
        'bollinger_bands': bb_results,
        'rsi_mean_reversion': results.get('rsi_mean_reversion', {'signals': []}),
        'atr_squeeze_breakout': results.get('atr_squeeze_breakout', {'signals': []}),
        'total_signals': total_signals,
    }
