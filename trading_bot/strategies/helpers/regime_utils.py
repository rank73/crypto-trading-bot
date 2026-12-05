"""
Regime detection and mapping utilities.

Provides functions for mapping HMM regime labels to semantic regime names,
looking up regime-adaptive parameters, and calculating regime-aware SL/TP.
"""

from typing import Any, Dict, Optional
import pandas as pd
import numpy as np
import logging

logger = logging.getLogger(__name__)


def map_hmm_label_to_regime(label: Any) -> str:
    """
    Map HMM regime label (0, 1, 2, 3) to semantic regime name.

    Based on 180-day regime distribution:
    - Regime 0: Bear chop (28.62%)
    - Regime 1: Dominant bear market (53.83%)
    - Regime 2: Volatile chop (5.44%)
    - Regime 3: Calm mean-reversion (12.11%)

    This is the centralized version - other modules should import this
    instead of defining their own copy.

    Args:
        label: HMM regime label (int) or NaN

    Returns:
        Semantic regime name (e.g., 'bear_chop', 'bear_trend', 'high_vol_chaos', 'low_vol_ranging')
    """
    if pd.isna(label) or label is None:
        return 'low_vol_ranging'

    try:
        label = int(label)
        # Correct mapping based on actual HMM regime semantics
        if label == 0:
            return "bear_chop"  # Bear chop (28.62%)
        elif label == 1:
            return "bear_trend"  # Dominant bear market (53.83%)
        elif label == 2:
            return "high_vol_chaos"  # Volatile chop (5.44%)
        elif label == 3:
            return "low_vol_ranging"  # Calm mean-reversion (12.11%)
        else:
            return "low_vol_ranging"
    except (ValueError, TypeError):
        return "low_vol_ranging"


def _map_hmm_label_to_regime_key(hmm_label: Optional[int]) -> str:
    """
    Map HMM regime label to semantic regime name.

    HMM provides macro context (4 states), mapped directly to semantic regime names
    that match config.yaml exit_strategy and regime_strategy_allocation keys.

    HMM Regime Distribution (from 180-day backtest):
      - State 0 (28.62%): bear_chop - bear chop conditions
      - State 1 (53.83%): bear_trend - dominant bear regime (CRITICAL FIX)
      - State 2 (5.44%): high_vol_chaos - volatile chop
      - State 3 (12.11%): low_vol_ranging - calm mean-reversion

    Args:
        hmm_label: HMM regime label (0-3) or None

    Returns:
        Semantic regime name matching config.yaml exit_strategy keys
    """
    if hmm_label is None:
        return 'bear_trend'  # Default to dominant regime (53.83% of time)

    # Map HMM states to semantic regime names
    # CRITICAL FIX: State 1 (bear_trend) was incorrectly mapped to low_weak_trend
    mapping = {
        0: 'bear_chop',        # was low_ranging
        1: 'bear_trend',       # was low_weak_trend → CRITICAL FIX
        2: 'high_vol_chaos',   # was high_ranging
        3: 'low_vol_ranging',  # stays
    }
    return mapping.get(hmm_label, 'bear_trend')  # default to dominant regime


def get_regime_adaptive_params(
    regime: str,
    strategy_name: str,
    config: Dict[str, Any]
) -> Dict[str, Any]:
    """
    Get regime-adaptive parameters for a strategy.

    Args:
        regime: Current regime name (e.g., 'low_ranging', 'strong_trend')
        strategy_name: Strategy name (e.g., 'ma', 'rsi', 'macd')
        config: Full config dict with regime_adaptive_params

    Returns:
        Dict with parameter overrides for this regime/strategy combination
    """
    regime_adaptive_params = config.get('regime_adaptive_params', {})

    # Get params for this regime
    regime_params = regime_adaptive_params.get(regime, {})

    # Get params for this strategy within the regime
    strategy_params = regime_params.get(strategy_name, {})

    return strategy_params


def calculate_regime_aware_sl_tp(
    regime: Dict[str, Any],
    entry_price: float,
    side: str,
    volatility_multiplier: float = 1.0,
    hmm_regime_label: Optional[int] = None,
    sl_pct: Optional[float] = None,
    tp_pct: Optional[float] = None,
    config: Optional[Dict[str, Any]] = None,
) -> Dict[str, float]:
    """Calculate SL/TP based on regime with volatility adjustment.

    Uses absolute percentage values tuned for crypto volatility:
    - High volatility regimes: wider stops to avoid noise
    - Ranging regimes: tighter stops for mean-reversion
    - Strong trends: moderate stops to let winners run

    Args:
        regime: Current regime detection dict with vol_state and trend_state
        entry_price: Price at which position is entered
        side: 'LONG' or 'SHORT'
        volatility_multiplier: ATR/volatility scaling factor (1.0 = no scaling)
        hmm_regime_label: Optional HMM regime label (0-3) for HMM-based SL/TP
        sl_pct: Optional stop loss percentage (overrides regime-based calculation)
        tp_pct: Optional take profit percentage (overrides regime-based calculation)
        config: Optional config dict with exit_strategy parameters

    Returns:
        Dict with 'stop_loss' and 'take_profit' prices
    """
    # === USE CONFIG SL/TP VALUES IF PROVIDED ===
    # If sl_pct/tp_pct are passed from backtester, use them directly
    # This ensures config.yaml exit_strategy parameters are respected
    if sl_pct is not None and tp_pct is not None:
        # Passed values from backtester (widened config) take absolute precedence
        # Do NOT let any later fallback logic overwrite them
        # Early return with the correct values
        if side == 'LONG':
            return {'stop_loss': entry_price * (1 - sl_pct), 'take_profit': entry_price * (1 + tp_pct)}
        return {'stop_loss': entry_price * (1 + sl_pct), 'take_profit': entry_price * (1 - tp_pct)}

    # === HMM-BASED REGIME SELECTION (Hybrid Approach) ===
    # Use HMM label to select regime key from config.yaml exit_strategy
    # This preserves the 9-regime structure while using HMM as a filter
    if config is not None:
        hmm_regime_key = _map_hmm_label_to_regime_key(hmm_regime_label)

        # Get exit_strategy from config
        exit_strategy = config.get('exit_strategy', {})

        # Determine side key (long/short)
        side_key = 'long' if side == 'LONG' else 'short'

        # Get regime-specific SL/TP from config
        # Config structure: exit_strategy -> long/short -> regime_key -> stop_loss_pct/take_profit_pct
        regime_sl_tp = None

        if hmm_regime_label is not None and hmm_regime_key in exit_strategy.get(side_key, {}):
            # Try HMM-mapped regime key first
            regime_config = exit_strategy.get(side_key, {}).get(hmm_regime_key, {})
            if regime_config:
                sl_pct_from_config = regime_config.get('stop_loss_pct')
                tp_pct_from_config = regime_config.get('take_profit_pct')
                if sl_pct_from_config is not None and tp_pct_from_config is not None:
                    sl_pct, tp_pct = sl_pct_from_config, tp_pct_from_config
                    regime_sl_tp = f"{side_key}/{hmm_regime_key}"
        else:
            # Fallback to vol_state/trend_state from regime dict
            if isinstance(regime, dict):
                vol_state = regime.get('vol_state', 'medium')
                trend_state = regime.get('trend_state', 'ranging')
            elif isinstance(regime, str):
                if '_' in regime:
                    parts = regime.split('_')
                    vol_state = parts[0]
                    trend_state = f'{parts[1]}_trend' if len(parts) > 1 and 'trend' in parts[1] else parts[1] if len(parts) > 1 else 'ranging'
                else:
                    vol_state = regime
                    trend_state = 'ranging'
                vol_state = vol_state
            else:
                vol_state = 'medium'
                trend_state = 'ranging'

            # Apply regime-based SL/TP percentages (fallback when config not provided)
            # These values should match config.yaml EXIT_* parameters
            if vol_state == 'high':
                sl_pct, tp_pct = 0.03, 0.06  # High volatility: wider stops
            elif trend_state == 'strong_trend':
                sl_pct, tp_pct = 0.025, 0.05  # Strong trend: moderate stops
            elif trend_state == 'ranging':
                sl_pct, tp_pct = 0.02, 0.04  # Ranging: tighter stops
            else:
                sl_pct, tp_pct = 0.025, 0.05  # Default

        # If no regime-specific values found, use default fallback
        # Only apply fallback if nothing was provided from config/backtester
        if regime_sl_tp is None and hmm_regime_label is not None and (sl_pct is None or tp_pct is None):
            # Use default regime fallback values
            regime_defaults = {
                'low_ranging': (0.0800, 0.1000),    # bear_chop: 8% SL, 10% TP
                'low_weak_trend': (0.0600, 0.0800), # bear_trend: 6% SL, 8% TP
                'high_ranging': (0.0500, 0.0700),   # high_vol_chaos: 5% SL, 7% TP
                'medium_ranging': (0.0400, 0.0600), # default
            }
            sl_pct, tp_pct = regime_defaults.get(
                _map_hmm_label_to_regime_key(hmm_regime_label),
                (0.0400, 0.0600)
            )

    # Apply volatility multiplier (ATR-based scaling)
    sl_pct = sl_pct * volatility_multiplier
    tp_pct = tp_pct * volatility_multiplier

    # Minimum thresholds to avoid overly tight stops
    sl_pct, tp_pct = max(sl_pct, 0.01), max(tp_pct, 0.02)

    if side == 'LONG':
        return {'stop_loss': entry_price * (1 - sl_pct), 'take_profit': entry_price * (1 + tp_pct)}
    return {'stop_loss': entry_price * (1 + sl_pct), 'take_profit': entry_price * (1 - tp_pct)}


def normalize_regime_key_for_sizing(regime: Any) -> str:
    """
    Normalize a regime (str or dict) to a key present in
    KELLY_POSITION_SIZING['regime_risk_multipliers'].

    Prefers the 4 canonical HMM names (bear_chop, bear_trend,
    high_vol_chaos, low_vol_ranging) so the Kelly sizer stops
    silently falling back to 1.0 on unknown keys.
    """
    if isinstance(regime, dict):
        regime = regime.get('regime', '') or ''

    if not regime:
        return 'low_vol_ranging'

    key = str(regime).lower().replace(' ', '_')

    # Map legacy / variant names to the canonical 4 used in multipliers
    aliases = {
        'low_ranging': 'low_vol_ranging',
        'low_weak_trend': 'bear_trend',
        'high_ranging': 'high_vol_chaos',
        'medium_ranging': 'low_vol_ranging',
    }
    canonical = aliases.get(key, key)

    # Debug log for unknown keys (helps catch future regime naming drift)
    if canonical not in ('bear_chop', 'bear_trend', 'high_vol_chaos', 'low_vol_ranging'):
        logger.debug(
            f"normalize_regime_key_for_sizing: unknown regime key '{regime}' "
            f"normalized to '{canonical}' (will fall back to 1.0 multiplier if absent from kelly config)"
        )

    return canonical
