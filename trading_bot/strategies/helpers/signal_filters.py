"""
Signal filtering and position sizing utilities.

Provides functions for filtering signals based on regime quality gates,
calculating regime-aware position sizes, and applying strategy weights.
"""

from typing import Dict, Any, Optional

from .regime_utils import _map_hmm_label_to_regime_key


def calculate_regime_aware_position_size(
    regime: Dict[str, Any],
    base_size: float,
    current_price: float,
) -> float:
    """
    Adjust position size based on market regime.

    Uses regime-defined multipliers:
    - High volatility: reduce size
    - Strong trend: increase size
    - Ranging markets: neutral

    Args:
        regime: Regime dict from detect_regime() or regime string
        base_size: Base position size in coins
        current_price: Current price for value calculation

    Returns:
        Adjusted position size in coins
    """
    if not regime:
        return base_size

    # Handle both string and dictionary regimes
    if isinstance(regime, dict):
        vol_state = regime.get('vol_state', 'medium')
        trend_state = regime.get('trend_state', 'ranging')
    else:
        regime_str = str(regime) if regime else 'unknown'
        vol_state = 'high' if 'high' in regime_str else ('low' if 'low' in regime_str else 'medium')
        trend_state = 'strong_trend' if 'strong' in regime_str else ('weak_trend' if 'weak' in regime_str else 'ranging')

    # Apply regime multipliers
    if vol_state == 'high':
        return base_size * 0.7  # High volatility: reduce size
    if trend_state == 'strong_trend':
        return base_size * 1.2  # Strong trend: increase size
    if trend_state == 'weak_trend':
        return base_size * 1.05  # Weak trend: slight increase
    if vol_state == 'medium':
        return base_size * 0.9  # Medium volatility: reduce by 10%

    return base_size  # Ranging/low volatility: neutral


def apply_regime_signal_filter(
    signal: Dict[str, Any],
    regime: Dict[str, Any],
    min_confidence: float = None,
) -> bool:
    """
    Filter signals based on regime quality gates.

    Uses regime-defined confidence thresholds:
    - High volatility: require higher confidence
    - Strong trend: accept lower confidence
    - Ranging markets: suppress weak signals

    Args:
        signal: Signal dict with confidence field
        regime: Regime dict from detect_regime()
        min_confidence: Default minimum confidence threshold (optional)

    Returns:
        True if signal passes filter, False if suppressed
    """
    if not regime:
        # Use default threshold
        default_conf = min_confidence if min_confidence is not None else 0.6
        return signal.get('confidence', 0) >= default_conf

    vol_state = regime.get('vol_state', 'medium')
    trend_state = regime.get('trend_state', 'ranging')
    confidence = signal.get('confidence', 0)

    # Apply regime-based confidence thresholds
    if vol_state == 'high':
        if trend_state == 'strong_trend':
            min_conf = 0.55  # High vol + strong trend: lower threshold
        elif trend_state == 'ranging':
            min_conf = 0.65  # High vol + ranging: higher threshold
        else:
            min_conf = 0.6  # High vol + weak trend: moderate threshold
    elif trend_state == 'strong_trend':
        min_conf = 0.55  # Strong trend: accept lower confidence
    elif trend_state == 'weak_trend':
        min_conf = 0.6  # Weak trend: moderate threshold
    elif vol_state == 'low':
        min_conf = 0.55  # Low volatility: moderate threshold
    else:
        min_conf = 0.6  # Default: medium volatility

    return confidence >= min_conf


def get_strategy_weight(strategy_name: str, regime: Dict[str, Any]) -> float:
    """
    Return confidence multiplier for a strategy based on regime.

    - Trend-following (MACD/MA): +50% in strong trends
    - Mean-reversion (RSI/Stoch/StochRSI): +40% in ranging
    - All strategies: -40% in high volatility

    Args:
        strategy_name: Strategy name (e.g., 'ma', 'rsi', 'macd')
        regime: Regime dict with vol_state and trend_state

    Returns:
        Confidence multiplier (0.6 to 1.5)
    """
    if not regime:
        return 1.0

    vol_state = regime.get('vol_state', 'medium')
    trend_state = regime.get('trend_state', 'ranging')

    # High volatility: suppress all strategies (-40%)
    if vol_state == 'high':
        return 0.6

    # Trend-following strategies boosted in strong trends (+50%)
    if trend_state == 'strong_trend' and strategy_name in ('macd', 'ma'):
        return 1.5

    # Mean-reversion strategies boosted in ranging markets (+40%)
    if trend_state == 'ranging' and strategy_name in ('rsi', 'stochastic', 'stochrsi'):
        return 1.4

    return 1.0


def apply_strategy_weight(signal: Dict[str, Any], strategy_name: str, regime: Dict[str, Any]) -> Dict[str, Any]:
    """Apply regime-based weight to signal confidence."""
    if not regime:
        return signal
    weight = get_strategy_weight(strategy_name, regime)
    signal = signal.copy()
    signal['confidence'] = round(min(0.99, signal.get('confidence', 0) * weight), 3)
    return signal


def apply_regime_strategy_allocation(
    signals: Dict[str, Any],
    regime: str,
    config: Dict[str, Any],
    hmm_regime_label: Optional[int] = None
) -> Dict[str, Any]:
    """
    Filter and weight signals according to the regime_strategy_allocation config.
    Uses HMM label as a filter to select the appropriate regime config (hybrid approach).

    Args:
        signals: Dict of strategy results from run_all_strategies_vectorized
        regime: Current regime name (e.g., 'low_ranging', 'strong_trend')
        config: Full config dict with regime_strategy_allocation
        hmm_regime_label: Optional HMM regime label (0-3) for HMM-based regime selection

    Returns:
        Filtered signals dict with only enabled strategies for this regime
    """
    allocation = config.get('regime_strategy_allocation', {})

    # === HMM-BASED REGIME SELECTION (Hybrid Approach) ===
    # Use HMM label to select regime key from config
    # This preserves the 9-regime structure while using HMM as a filter
    if hmm_regime_label is not None:
        # Map HMM label to regime key
        hmm_regime_key = _map_hmm_label_to_regime_key(hmm_regime_label)
        regime_config = allocation.get(hmm_regime_key, allocation.get('default', {}))
    else:
        # Fallback to regime string or dict
        regime_config = allocation.get(regime, allocation.get('default', {}))

    enabled = set(regime_config.get('enabled_strategies', []))
    weights = regime_config.get('weights', {})
    max_multiplier = regime_config.get('max_exposure_multiplier', 1.0)
    confidence_threshold = regime_config.get('confidence_threshold', 0.60)
    cooldown_minutes = regime_config.get('cooldown_minutes', 30)

    filtered = {}
    for strategy_name, strategy_result in signals.items():
        if strategy_name not in enabled and strategy_name not in ['rsi_mean_reversion', 'atr_squeeze_breakout']:
            continue  # disable this strategy in this regime (new strats always for exp)

        # Apply weight to signal confidence
        weight = weights.get(strategy_name, 1.0)
        if 'signals' in strategy_result and strategy_result['signals']:
            for sig in strategy_result['signals']:
                current_weight = sig.get('weight', 1.0) * weight * max_multiplier
                sig['weight'] = round(current_weight, 3)
                # Also adjust confidence based on weight
                if 'confidence' in sig:
                    sig['confidence'] = round(min(0.99, sig.get('confidence', 0) * weight * max_multiplier), 3)

        filtered[strategy_name] = strategy_result

    # Return additional regime config params for signal filtering
    return {
        'filtered': filtered,
        'enabled_strategies': list(enabled),
        'weights': weights,
        'max_exposure_multiplier': max_multiplier,
        'confidence_threshold': confidence_threshold,
        'cooldown_minutes': cooldown_minutes,
    }
