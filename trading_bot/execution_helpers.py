"""
Execution helpers for vectorized backtester.

This module provides focused helper functions for signal filtering,
position sizing, and SL/TP calculations to reduce the complexity
of the main execute_trades() function.
"""

import numpy as np
import pandas as pd
import logging
from dataclasses import asdict, dataclass
from typing import Dict, Any, List, Optional, Tuple, Union

from trading_bot.strategies.helpers.regime_utils import (
    _map_hmm_label_to_regime_key,
    normalize_regime_key_for_sizing,
    map_hmm_label_to_regime,
)


def get_atr_value_for_signal(
    signal: Dict[str, Any],
    df: pd.DataFrame,
) -> Optional[float]:
    """
    Extract ATR value for a signal's timestamp from the dataframe.

    This is a shared helper to avoid duplicate ATR lookup logic in vectorized_backtester.py.

    Args:
        signal: Signal dictionary with 'timestamp' field
        df: DataFrame with 'atr' column and either DatetimeIndex or 'timestamp' column

    Returns:
        ATR value if found, None otherwise
    """
    atr_value = None
    if 'timestamp' in signal and 'atr' in df.columns:
        signal_time = pd.to_datetime(signal['timestamp'])
        # Check if dataframe has DatetimeIndex or timestamp column
        if isinstance(df.index, pd.DatetimeIndex):
            df_index = df.index.get_indexer([signal_time], method='nearest')[0]
        elif 'timestamp' in df.columns:
            # Use timestamp column for lookup
            df_index = df['timestamp'].searchsorted(signal_time, side='left')
            if df_index >= len(df):
                df_index = len(df) - 1
        else:
            # Fallback: no time-based index available
            df_index = -1

        if df_index >= 0 and not pd.isna(df.iloc[df_index]['atr']):
            atr_value = df.iloc[df_index]['atr']

    return atr_value


def validate_signals(signals: List[Dict], logger: Optional[logging.Logger] = None) -> List[Dict]:
    """
    Filter out signals with NaN/Inf values in critical fields.

    Args:
        signals: List of signal dictionaries
        logger: Optional logger for warnings

    Returns:
        List of valid signals with finite values
    """
    valid_signals = []

    for i, signal in enumerate(signals):
        # Check critical fields for NaN/Inf
        price = signal.get('price', 0)
        if not isinstance(price, (int, float)) or not np.isfinite(price):
            if logger:
                logger.warning(f"Skipping signal {i}: invalid price {price}")
            continue

        confidence = signal.get('confidence', 0)
        if not isinstance(confidence, (int, float)) or not np.isfinite(confidence):
            if logger:
                logger.warning(f"Skipping signal {i}: invalid confidence {confidence}")
            continue

        # Check stop_loss and take_profit if present
        stop_loss = signal.get('stop_loss')
        if stop_loss is not None and not np.isfinite(stop_loss):
            if logger:
                logger.warning(f"Skipping signal {i}: invalid stop_loss {stop_loss}")
            continue

        take_profit = signal.get('take_profit')
        if take_profit is not None and not np.isfinite(take_profit):
            if logger:
                logger.warning(f"Skipping signal {i}: invalid take_profit {take_profit}")
            continue

        valid_signals.append(signal)

    if len(valid_signals) != len(signals):
        if logger:
            logger.warning(f"Filtered {len(signals) - len(valid_signals)} invalid signals")

    return valid_signals


def apply_signal_cooldown(
    signals: List[Dict],
    regime_cooldowns: Dict[str, int],
    logger: Optional[logging.Logger] = None
) -> List[Dict]:
    """
    Apply time-based cooldown filtering between signals.

    Args:
        signals: List of signals (must be sorted by timestamp)
        regime_cooldowns: Dict mapping regime types to cooldown minutes
        logger: Optional logger for debug output

    Returns:
        List of signals that passed cooldown filter
    """
    filtered_signals = []
    last_signal_time = None
    rejected_cooldown = 0

    for i, signal in enumerate(signals):
        signal_time = signal['timestamp']
        signal_regime = signal.get('regime', 'unknown')
        regime_type = str(signal_regime) if signal_regime else 'unknown'

        # Determine regime-specific cooldown
        regime_specific_cooldown = regime_cooldowns.get(regime_type, regime_cooldowns.get('default', 30))
        current_cooldown_delta = pd.Timedelta(minutes=regime_specific_cooldown)

        # Apply cooldown - skip if within cooldown period
        if last_signal_time is not None and signal_time < last_signal_time + current_cooldown_delta:
            rejected_cooldown += 1
            if logger and logger.isEnabledFor(logging.DEBUG):
                logger.debug(f"Signal {i} @ {signal_time}: REJECTED (cooldown) - {regime_type} regime requires {regime_specific_cooldown}min")
            continue

        filtered_signals.append(signal)
        last_signal_time = signal_time

    if rejected_cooldown > 0:
        if logger:
            logger.info(f"Cooldown filter: {rejected_cooldown} signals rejected")

    return filtered_signals


def apply_regime_confidence_filter(
    signals: List[Dict],
    regime_confidence_thresholds: Dict[str, float],
    optimizer: Any = None,
    logger: Optional[logging.Logger] = None
) -> List[Dict]:
    """
    Filter signals by regime-aware confidence thresholds.

    Args:
        signals: List of signals
        regime_confidence_thresholds: Dict mapping regime types to min confidence
        optimizer: Optional Phase0Optimizer for dynamic thresholds
        logger: Optional logger

    Returns:
        List of signals that passed confidence filter
    """
    filtered_signals = []
    rejected_confidence = 0

    for i, signal in enumerate(signals):
        signal_confidence = signal.get('confidence', 0.5)
        signal_regime = signal.get('regime', 'unknown')
        regime_type = str(signal_regime) if signal_regime else 'unknown'

        # Determine min confidence threshold
        if optimizer:
            min_confidence = optimizer.get_confidence_threshold(regime_type)
        else:
            min_confidence = regime_confidence_thresholds.get(regime_type, regime_confidence_thresholds.get('default', 0.6))

        if signal_confidence < min_confidence:
            rejected_confidence += 1
            if logger and logger.isEnabledFor(logging.DEBUG):
                logger.debug(f"Signal {i} @ {signal['timestamp']}: REJECTED (low confidence) - {signal_confidence:.3f} < {min_confidence:.3f} for {regime_type}")
            continue

        filtered_signals.append(signal)

    if rejected_confidence > 0:
        if logger:
            logger.info(f"Confidence filter: {rejected_confidence} signals rejected")

    return filtered_signals


def filter_signals(
    signals: List[Dict],
    regime_cooldowns: Dict[str, int],
    regime_confidence_thresholds: Dict[str, float],
    use_regime_adaptation: bool = True,
    optimizer: Any = None,
    logger: Optional[logging.Logger] = None
) -> Dict[str, Any]:
    """
    Main entry point for signal filtering with comprehensive stats.

    Applies validation, cooldown, and confidence filtering in sequence.

    Args:
        signals: List of raw signals
        regime_cooldowns: Dict mapping regime types to cooldown minutes
        regime_confidence_thresholds: Dict mapping regime types to min confidence
        use_regime_adaptation: Whether to use regime-adaptive filtering
        optimizer: Optional Phase0Optimizer for dynamic thresholds
        logger: Optional logger

    Returns:
        Dict with 'signals' (filtered list) and 'stats' (filtering breakdown)
    """
    # Step 1: Validate signals (remove NaN/Inf)
    valid_signals = validate_signals(signals, logger)

    # Step 2: Sort by timestamp
    sorted_signals = sorted(valid_signals, key=lambda x: x['timestamp'])

    # Step 3: Apply cooldown filter (if regime adaptation enabled)
    if use_regime_adaptation:
        filtered_signals = apply_signal_cooldown(sorted_signals, regime_cooldowns, logger)
    else:
        filtered_signals = sorted_signals
        if logger:
            logger.info("Skipping cooldown filter (regime adaptation disabled)")

    # Step 4: Apply confidence filter (if regime adaptation enabled)
    if use_regime_adaptation:
        filtered_signals = apply_regime_confidence_filter(
            filtered_signals,
            regime_confidence_thresholds,
            optimizer,
            logger
        )
    else:
        if logger:
            logger.info("Skipping confidence filter (regime adaptation disabled)")

    # Calculate stats
    stats = {
        'total_signals': len(signals),
        'valid_signals': len(valid_signals),
        'final_count': len(filtered_signals),
        'rejected_invalid': len(signals) - len(valid_signals),
        'rejected_cooldown': len(sorted_signals) - len(filtered_signals) if use_regime_adaptation else 0,
        'rejected_confidence': 0,  # Combined with cooldown when both applied
    }

    return {
        'signals': filtered_signals,
        'stats': stats,
    }


def _normalize_regime_key_for_filter(regime: Any) -> str:
    if isinstance(regime, dict):
        regime = regime.get("regime") or regime.get("label") or ""
    return str(regime or "").lower().replace(" ", "_").strip()


def _normalize_regime_max_hold_map(raw: Any) -> Dict[str, float]:
    if not isinstance(raw, dict):
        return {}
    out: Dict[str, float] = {}
    for key, val in raw.items():
        try:
            out[str(key).lower().replace(" ", "_").strip()] = float(val)
        except (TypeError, ValueError):
            continue
    return out


def resolve_max_hold_hours_for_trade(
    trade: Dict[str, Any],
    default_hours: float,
    regime_hours: Optional[Dict[str, float]] = None,
) -> float:
    """Resolve max-hold using the position entry regime (not current signal regime)."""
    regime_map = _normalize_regime_max_hold_map(regime_hours)
    if not regime_map:
        return float(default_hours or 0.0)
    regime_key = _normalize_regime_key_for_filter(trade.get("regime"))
    if regime_key in regime_map:
        return regime_map[regime_key]
    if "default" in regime_map:
        return regime_map["default"]
    return float(default_hours or 0.0)


def _resolve_signal_regime_key(signal: Dict) -> str:
    """Resolve canonical regime key from signal fields (string or HMM label)."""
    for field in ("regime", "layer_regime"):
        key = _normalize_regime_key_for_filter(signal.get(field))
        if key:
            return key
    for hmm_field in ("hmm_regime_label", "layer_hmm_label", "hmm_label"):
        raw = signal.get(hmm_field)
        if raw is None or (isinstance(raw, float) and pd.isna(raw)):
            continue
        try:
            return map_hmm_label_to_regime(int(raw))
        except (TypeError, ValueError):
            continue
    return ""


def _signal_adverse_momentum(signal: Dict) -> bool:
    """True when entry momentum is adverse (aligned with enrich_trade_with_entry_context)."""
    if signal.get("adverse_momentum") is not None:
        return bool(signal.get("adverse_momentum"))
    ec = signal.get("entry_context")
    if isinstance(ec, dict) and ec.get("adverse_momentum") is not None:
        return bool(ec.get("adverse_momentum"))
    try:
        prior = float(signal.get("prior_candle_return", 0) or 0)
    except (TypeError, ValueError):
        prior = 0.0
    side = str(signal.get("side", "")).upper()
    if side == "LONG":
        return prior < -0.003
    if side == "SHORT":
        return prior > 0.003
    return False


def _resolve_research_bear_chop_sleeve(config: Any) -> Dict[str, Any]:
    raw: Dict[str, Any] = {}
    if isinstance(config, dict):
        raw = config.get("research_bear_chop_sleeve") or {}
    elif hasattr(config, "RESEARCH_BEAR_CHOP_SLEEVE"):
        raw = getattr(config, "RESEARCH_BEAR_CHOP_SLEEVE") or {}
    elif hasattr(config, "_yaml_config"):
        raw = (getattr(config, "_yaml_config") or {}).get("research_bear_chop_sleeve") or {}
    return raw if isinstance(raw, dict) else {}


def _consecutive_hmm_label_streak(hmm_state_history: Optional[List[Any]], hmm_label: Any) -> int:
    if hmm_label is None or not hmm_state_history:
        return 0
    streak = 0
    for label in reversed(hmm_state_history):
        if label == hmm_label:
            streak += 1
        else:
            break
    return streak


def research_bear_chop_sleeve_allows_entry(
    signal: Dict[str, Any],
    config: Any,
    *,
    hmm_label_streak: int = 0,
    funding_store: Any = None,
    logger: Optional[logging.Logger] = None,
) -> bool:
    """Entry gates from ``research_bear_chop_sleeve`` (persist / funding)."""
    sleeve = _resolve_research_bear_chop_sleeve(config)
    if not sleeve.get("enabled"):
        return True

    regime_key = _resolve_signal_regime_key(signal)
    min_bars_map = sleeve.get("min_bars_in_regime") or {}
    min_bars = min_bars_map.get(regime_key)
    if min_bars is not None:
        try:
            required = int(min_bars)
        except (TypeError, ValueError):
            required = 0
        if required > 0 and hmm_label_streak < required:
            if logger:
                logger.debug(
                    "[BearChopSleeve] blocked entry regime=%s streak=%s required=%s",
                    regime_key,
                    hmm_label_streak,
                    required,
                )
            return False

    funding_map = sleeve.get("funding_gate_max_rate") or {}
    gate_max = funding_map.get(regime_key)
    if gate_max is not None and funding_store is not None:
        try:
            limit = float(gate_max)
        except (TypeError, ValueError):
            limit = 0.0
        if limit > 0:
            from trading_bot.funding import _to_ms

            rate = abs(funding_store.rate_at(_to_ms(signal.get("timestamp"))))
            if rate > limit:
                if logger:
                    logger.debug(
                        "[BearChopSleeve] funding gate regime=%s rate=%s limit=%s",
                        regime_key,
                        rate,
                        limit,
                    )
                return False
    return True


def _update_trade_mfe_pct(trade: Dict[str, Any], position: Any, mark_price: float) -> None:
    try:
        entry = float(trade.get("entry_price", 0) or 0)
        mark = float(mark_price or 0)
    except (TypeError, ValueError):
        return
    if entry <= 0 or mark <= 0:
        return
    side = str(getattr(position, "side", trade.get("side", ""))).lower()
    if side == "long":
        mfe = (mark - entry) / entry
    elif side == "short":
        mfe = (entry - mark) / entry
    else:
        return
    trade["mfe_pct"] = max(float(trade.get("mfe_pct", 0) or 0), float(mfe))


def apply_research_entry_context_filters(
    signals: List[Dict],
    config: Any,
    logger: Optional[logging.Logger] = None,
) -> List[Dict]:
    """
    Research entry context gates (one-knob ablations).

    Config section ``research_entry_filters``:
      enabled: true
      skip_adverse_in_regimes: [bear_chop]
      skip_prior_neg_in_regimes: []  # optional: prior_candle_return < 0
    """
    raw = {}
    if isinstance(config, dict):
        raw = config.get("research_entry_filters") or {}
    elif hasattr(config, "RESEARCH_ENTRY_FILTERS"):
        raw = getattr(config, "RESEARCH_ENTRY_FILTERS") or {}
    elif hasattr(config, "_yaml_config"):
        raw = (getattr(config, "_yaml_config") or {}).get("research_entry_filters") or {}
    if not isinstance(raw, dict) or not raw.get("enabled"):
        return signals

    skip_adverse = {
        str(r).lower() for r in (raw.get("skip_adverse_in_regimes") or [])
    }
    skip_prior_neg = {
        str(r).lower() for r in (raw.get("skip_prior_neg_in_regimes") or [])
    }
    if not skip_adverse and not skip_prior_neg:
        return signals

    kept: List[Dict] = []
    dropped = 0
    for sig in signals:
        regime_key = _resolve_signal_regime_key(sig)
        if regime_key in skip_adverse and _signal_adverse_momentum(sig):
            dropped += 1
            continue
        if regime_key in skip_prior_neg:
            try:
                prior = float(sig.get("prior_candle_return", 0) or 0)
            except (TypeError, ValueError):
                prior = 0.0
            if prior < 0:
                dropped += 1
                continue
        kept.append(sig)

    if logger and dropped:
        logger.info(
            "[ResearchEntryFilters] dropped %s signals (adverse=%s prior_neg=%s)",
            dropped,
            sorted(skip_adverse),
            sorted(skip_prior_neg),
        )
    return kept


def calculate_kelly_position_size(
    kelly_fraction: float,
    account_balance: float,
    regime: str,
    regime_risk_multipliers: Dict[str, float],
    min_position_pct: float = 0.01,
    max_position_pct: float = 0.20,
    max_position_value: float = None
) -> float:
    """
    Calculate position size using Kelly criterion with regime adjustments.

    This is a simplified wrapper around KellyPositionSizer for use in
    the refactored execute_trades() function.

    Args:
        kelly_fraction: Kelly fraction (0-1), typically from KellyPositionSizer
        account_balance: Current account balance in USDT
        regime: Current market regime type (e.g., 'low_ranging', 'strong_trend')
        regime_risk_multipliers: Dict mapping regime types to risk multipliers
        min_position_pct: Minimum position as fraction of balance (default 1%)
        max_position_pct: Maximum position as fraction of balance (default 20%)
        max_position_value: Optional absolute maximum position value

    Returns:
        Position size in USDT
    """
    if kelly_fraction is None or kelly_fraction <= 0:
        # Use minimum position if Kelly is invalid
        return account_balance * min_position_pct

    # Apply regime risk multiplier
    regime_multiplier = regime_risk_multipliers.get(regime, 1.0)
    adjusted_kelly = kelly_fraction * regime_multiplier

    # Calculate position size
    position_value = account_balance * adjusted_kelly

    # Apply bounds
    min_value = account_balance * min_position_pct
    max_value = account_balance * max_position_pct

    if max_position_value:
        max_value = min(max_value, max_position_value)

    position_value = max(min_value, min(position_value, max_value))

    # Final hard floor: never allow position value below the documented minimum
    min_position_value = getattr(config, 'POSITION_MIN_POSITION_VALUE_USDT', 50.0) if 'config' in dir() else 50.0
    # Note: the wrapper receives account_balance, so we enforce via the caller in practice.
    # The definitive floor is applied in the backtester path after this call.

    return position_value


def create_dca_ladder_entries(
    signal: Dict[str, Any],
    config: Dict[str, Any],
    account_balance: float,
    logger: Optional[logging.Logger] = None
) -> List[Dict[str, Any]]:
    """
    Create tiered DCA/ladder entries from a single signal.

    Splits position into 3-5 tranches at predefined support levels.
    Initial entry is immediate; remaining tranches are limit orders.

    Args:
        signal: Signal dict with 'price', 'side', 'confidence', 'regime', 'hmm_regime_label'
        config: Full config dict with 'dca_ladder' section
        account_balance: Current account balance for risk calculation
        logger: Optional logger for debug output

    Returns:
        List of entry dicts: [{'price', 'size', 'is_limit', 'level'}, ...]
        Empty list if DCA disabled or regime not applicable
    """
    dca_config = config.get('dca_ladder', {})
    if not dca_config.get('enabled', False):
        return [signal]  # DCA disabled, return original signal as-is

    # Check if this regime should use DCA
    apply_regimes = dca_config.get('apply_regimes', ['high_weak_trend', 'high_ranging'])
    hmm_label = signal.get('hmm_regime_label')
    regime_key = _map_hmm_label_to_regime_key(hmm_label) if hmm_label is not None else signal.get('regime', '')

    if regime_key not in apply_regimes:
        return [signal]  # Not a DCA regime, return original

    # Get DCA parameters
    levels = dca_config.get('levels', [-0.05, -0.10, -0.17])
    tranche_sizes = dca_config.get('tranche_sizes', [0.25, 0.35, 0.40])
    initial_pct = dca_config.get('initial_entry_pct', 0.25)
    max_total_risk = dca_config.get('max_total_risk', 0.03)

    entry_price = signal['price']
    side = signal.get('side', 'LONG').upper()

    # Calculate base position size (from existing Kelly sizing)
    # Use signal's position_size or calculate from confidence
    base_size = signal.get('position_size', signal.get('size', 0))
    if base_size == 0:
        # Fallback: use confidence-based sizing
        base_size = account_balance * 0.02 * signal.get('confidence', 0.6)

    # Ensure tranche sizes sum to 1.0
    total_tranche = sum(tranche_sizes)
    if abs(total_tranche - 1.0) > 0.01:
        tranche_sizes = [s / total_tranche for s in tranche_sizes]

    # Build ladder entries
    ladder_entries = []
    total_exposure = 0.0

    for i, (level, tranche_pct) in enumerate(zip(levels, tranche_sizes)):
        # Calculate tranche price
        if i == 0:
            # First tranche: immediate entry at current price
            tranche_price = entry_price
            is_limit = False
        else:
            # Subsequent tranches: limit orders at support levels
            # For LONG: levels are negative (buy lower), for SHORT: levels are positive (sell higher)
            if side == 'LONG':
                tranche_price = entry_price * (1 + level)
            else:
                tranche_price = entry_price * (1 - level)  # SHORT: sell at higher prices
            is_limit = True

        # Calculate tranche size
        tranche_size = base_size * tranche_pct

        # Check risk cap
        tranche_value = tranche_size * tranche_price
        if total_exposure + tranche_value > account_balance * max_total_risk:
            if logger:
                logger.warning(f"DCA ladder: Risk cap reached, truncating at tranche {i}")
            break

        total_exposure += tranche_value

        ladder_entries.append({
            'price': tranche_price,
            'size': tranche_size,
            'is_limit': is_limit,
            'level': level if i > 0 else 0.0,
            'tranche_index': i,
        })

    if logger and logger.isEnabledFor(logging.DEBUG):
        logger.debug(f"DCA ladder created: {len(ladder_entries)} tranches, total exposure ${total_exposure:.2f}")

    return ladder_entries


def apply_safety_rails(
    signal: Dict[str, Any],
    consecutive_bear_bars: int,
    unrealized_dd_pct: float,
    last_ladder_time: Optional[Any] = None,
    last_force_close_time: Optional[Any] = None,
    current_time: Optional[Any] = None,
    config: Dict[str, Any] = None,
    logger: Optional[logging.Logger] = None
) -> Tuple[bool, str, Dict[str, Any]]:
    """
    Apply Phase 4 hard safety rails to filter/modify signals.

    Enforces:
    - Max exposure per setup: 2x normal position size (already enforced elsewhere)
    - Max DD per trade series: -7% unrealized → force close
    - Cooldown after ladder: 3 hours, after force close: 4 hours
    - Extended bear override: 8+ consecutive bear bars → drop to 35% size + extra confluence

    Args:
        signal: Signal dict with 'side', 'position_size', 'confidence'
        consecutive_bear_bars: Count of consecutive bear regime candles
        unrealized_dd_pct: Current unrealized drawdown percentage (negative = loss)
        last_ladder_time: Timestamp of last DCA ladder entry (or None)
        last_force_close_time: Timestamp of last force close (or None)
        current_time: Current timestamp for cooldown checks
        config: Config dict with 'safety_rails' section
        logger: Optional logger for debug output

    Returns:
        Tuple of (should_trade: bool, reason: str, modified_signal: Dict or original)
        - should_trade: False if signal should be blocked
        - reason: "cooldown", "max_dd", "passed", or "bear_override"
        - modified_signal: Signal with reduced size if bear override applies
    """
    if config is None:
        config = {}

    rails_config = config.get('safety_rails', {})
    if not rails_config.get('enabled', False):
        return True, "passed", signal

    # 1. Check max drawdown force close (-7% unrealized)
    max_dd_threshold = rails_config.get('max_dd_per_trade_pct', -0.07)
    if unrealized_dd_pct <= max_dd_threshold:
        if logger:
            logger.warning(f"Safety Rails: Max DD hit ({unrealized_dd_pct:.1%} <= {max_dd_threshold:.1%}), blocking trade")
        return False, "max_dd", signal

    # 2. Check cooldown periods
    if current_time is not None:
        # Cooldown after ladder: 3 hours default
        ladder_cooldown_hours = rails_config.get('cooldown_after_ladder_hours', 3)
        if last_ladder_time is not None:
            time_since_ladder = (current_time - last_ladder_time).total_seconds() / 3600
            if time_since_ladder < ladder_cooldown_hours:
                if logger and logger.isEnabledFor(logging.DEBUG):
                    logger.debug(f"Safety Rails: Ladder cooldown active ({time_since_ladder:.1f}h < {ladder_cooldown_hours}h)")
                return False, "cooldown", signal

        # Cooldown after force close: 4 hours default
        force_close_cooldown_hours = rails_config.get('cooldown_after_force_close_hours', 4)
        if last_force_close_time is not None:
            time_since_force_close = (current_time - last_force_close_time).total_seconds() / 3600
            if time_since_force_close < force_close_cooldown_hours:
                if logger and logger.isEnabledFor(logging.DEBUG):
                    logger.debug(f"Safety Rails: Force close cooldown active ({time_since_force_close:.1f}h < {force_close_cooldown_hours}h)")
                return False, "cooldown", signal

    # 3. Extended bear override: 8+ consecutive bear bars
    bear_bar_threshold = rails_config.get('extended_bear_bar_threshold', 8)
    if consecutive_bear_bars >= bear_bar_threshold:
        bear_size_reduction = rails_config.get('extended_bear_size_reduction', 0.35)
        require_extra_confluence = rails_config.get('extended_bear_require_extra_confluence', True)

        # Reduce position size to 35%
        original_size = signal.get('size', signal.get('position_size', 0))
        reduced_size = original_size * bear_size_reduction

        if 'size' in signal:
            signal['size'] = reduced_size
        elif 'position_size' in signal:
            signal['position_size'] = reduced_size

        # Apply extra confluence requirement if configured
        if require_extra_confluence:
            # Reduce confidence to force higher-quality signals through
            original_conf = signal.get('confidence', 0.5)
            signal['confidence'] = original_conf * 0.7  # 30% confidence penalty

        if logger:
            logger.info(f"Safety Rails: Extended bear override ({consecutive_bear_bars} bars) - size reduced to {bear_size_reduction:.0%}, conf {original_conf:.2f}→{signal.get('confidence', 0):.2f}")

        return True, "bear_override", signal

    return True, "passed", signal


def apply_anti_martingale_scaling(
    signal: Dict[str, Any],
    position_entry_price: float,
    current_price: float,
    add_count: int,
    config: Dict[str, Any],
    logger: Optional[logging.Logger] = None
) -> Optional[Dict[str, Any]]:
    """
    Apply Anti-Martingale Lite scaling to add to winning positions.

    Only adds on strength/recovery (+1.5% favorable move AND new SMC signal).
    Max 2 adds per position, each add = 50% of initial size.
    Total exposure capped at 2x initial size.

    Args:
        signal: Signal dict with 'price', 'side', 'position_size', 'confidence'
        position_entry_price: Original entry price of the position
        current_price: Current market price
        add_count: Number of previous adds to this position (0, 1, or 2)
        config: Full config dict with 'anti_martingale_lite' section
        logger: Optional logger for debug output

    Returns:
        Dict with scaled position info if add conditions met, None otherwise:
        {
            'add_size': float,      # Size to add
            'add_price': float,     # Price for the add
            'new_add_count': int,   # Updated add count
            'total_exposure': float # Total position size after add
        }
    """
    am_config = config.get('anti_martingale_lite', {})
    if not am_config.get('enabled', False):
        return None

    # Check max adds reached
    max_adds = am_config.get('max_adds', 2)
    if add_count >= max_adds:
        if logger and logger.isEnabledFor(logging.DEBUG):
            logger.debug(f"Anti-Martingale: Max adds ({max_adds}) reached, skipping")
        return None

    # Check for favorable move (+1.5% default)
    activation_profit = am_config.get('activation_profit_pct', 0.015)
    side = signal.get('side', 'LONG').upper()

    if side == 'LONG':
        favorable_move = (current_price - position_entry_price) / position_entry_price
    else:  # SHORT
        favorable_move = (position_entry_price - current_price) / position_entry_price

    if favorable_move < activation_profit:
        if logger and logger.isEnabledFor(logging.DEBUG):
            logger.debug(f"Anti-Martingale: Favorable move {favorable_move:.2%} < {activation_profit:.2%}, skipping")
        return None

    # Check SMC signal requirement (if enabled)
    if am_config.get('require_smc_signal', True):
        # Signal must be from SMC strategy or have SMC confluence flag
        strategy = signal.get('strategy', '').lower()
        has_smc = 'smc' in strategy or signal.get('smc_confluence', False)
        if not has_smc:
            if logger and logger.isEnabledFor(logging.DEBUG):
                logger.debug(f"Anti-Martingale: SMC signal required but not present, skipping")
            return None

    # Calculate add size (50% of initial)
    initial_size = signal.get('position_size', signal.get('size', 0))
    if initial_size == 0:
        if logger:
            logger.warning("Anti-Martingale: Initial position size is 0, cannot scale")
        return None

    add_size_pct = am_config.get('add_size_pct', 0.50)
    add_size = initial_size * add_size_pct

    # Check total exposure cap (2x initial)
    max_total = am_config.get('max_total_exposure', 2.0)
    total_after_add = initial_size * (1 + add_size_pct * (add_count + 1))

    if total_after_add > initial_size * max_total:
        if logger and logger.isEnabledFor(logging.DEBUG):
            logger.debug(f"Anti-Martingale: Would exceed {max_total}x cap, skipping")
        return None

    new_add_count = add_count + 1

    if logger:
        logger.info(f"Anti-Martingale: Adding {add_size:.2f} ({add_size_pct:.0%} of initial) - favorable move {favorable_move:.2%}, add #{new_add_count}")

    return {
        'add_size': add_size,
        'add_price': current_price,
        'new_add_count': new_add_count,
        'total_exposure': total_after_add,
        'favorable_move_pct': favorable_move,
    }


def calculate_kelly_position_size_with_sizer(
    kelly_fraction: float,
    account_balance: float,
    regime: str,
    kelly_config: Any,
    min_position_pct: float = 0.01,
    max_position_pct: float = 0.20
) -> float:
    """
    Calculate position size using KellyPositionSizer class directly.

    This wraps the full inline Kelly sizing logic from execute_trades()
    to support the refactored architecture.

    Args:
        kelly_fraction: Kelly fraction (0-1), e.g., 0.01 for 1% of capital
        account_balance: Current account balance in USDT
        regime: Current market regime type (e.g., 'low_ranging', 'high_strong_trend')
        kelly_config: KellyConfig instance with kelly_fraction, regime_risk_multipliers, etc.
        min_position_pct: Minimum position as fraction of balance (default 1%)
        max_position_pct: Maximum position as fraction of balance (default 20%)

    Returns:
        Position size in USDT
    """
    from trading_bot.strategies.kelly_position_sizer import KellyPositionSizer

    # Create KellyPositionSizer with config
    kelly_sizer = KellyPositionSizer(kelly_config)

    # Calculate position size using the sizer
    position_value = kelly_sizer.calculate_position_size(
        kelly_fraction=kelly_fraction,
        account_balance=account_balance,
        regime=regime,
    )

    # Apply bounds (KellyPositionSizer already applies some bounds, but ensure consistency)
    min_value = account_balance * min_position_pct
    max_value = account_balance * max_position_pct

    position_value = max(min_value, min(position_value, max_value))

    # Final guarantee: the $50 (or configured) floor is the very last operation
    # This prevents later division or other math from defeating the minimum.
    min_position_value_usdt = 50.0
    if position_value < min_position_value_usdt:
        position_value = min_position_value_usdt

    return position_value


def calculate_regime_aware_sl_tp_for_signal(
    signal: Dict[str, Any],
    use_regime_adaptation: bool,
    config: Dict[str, Any],
    optimizer: Any = None,
    atr_value: Optional[float] = None
) -> Dict[str, float]:
    """
    Calculate stop loss and take profit for a single signal.

    This wraps the calculate_regime_aware_sl_tp function from vectorized_runner
    with proper regime key mapping for HMM-based regime detection.

    Args:
        signal: Signal dict with 'price', 'side', 'regime', 'hmm_regime_label'
        use_regime_adaptation: Whether to use regime-adaptive SL/TP
        config: Full config dict with exit_strategy parameters
        optimizer: Optional optimizer for regime-specific parameters

    Returns:
        Dict with 'stop_loss' and 'take_profit' prices
    """
    from trading_bot.strategies.helpers.regime_utils import calculate_regime_aware_sl_tp, _map_hmm_label_to_regime_key

    entry_price = signal['price']
    side = signal.get('side', 'LONG')
    hmm_regime_label = signal.get('hmm_regime_label')

    # Get regime-specific SL/TP from config
    exit_strategy = config.get('exit_strategy', {})
    side_key = 'long' if side == 'LONG' else 'short'

    sl_pct = None
    tp_pct = None
    regime_key: Optional[str] = None

    if use_regime_adaptation:
        if hmm_regime_label is not None:
            regime_key = _map_hmm_label_to_regime_key(hmm_regime_label)
        else:
            resolved = _resolve_signal_regime_key(signal)
            if resolved:
                regime_key = resolved

    if use_regime_adaptation and regime_key:
        # Try ATR-based calculation first if ATR value provided and ATR exits enabled
        atr_config = config.get('atr_exits', {})
        if atr_value is not None and atr_config.get('enabled', False):
            atr_result = calculate_atr_based_sl_tp(
                entry_price=entry_price,
                atr_value=atr_value,
                regime=regime_key,
                side=side,
                config=config
            )
            if atr_result is not None:
                return atr_result

        # Percentage-based calculation from config exit_strategy
        if regime_key in exit_strategy.get(side_key, {}):
            regime_config = exit_strategy[side_key][regime_key]
            sl_pct = regime_config.get('stop_loss_pct')
            tp_pct = regime_config.get('take_profit_pct')

    # If no regime-specific values found, use defaults
    if sl_pct is None or tp_pct is None:
        # Use default values from config or hardcoded defaults
        default_config = exit_strategy.get('default', {})
        sl_pct = sl_pct or default_config.get('stop_loss_pct', 0.05)
        tp_pct = tp_pct or default_config.get('take_profit_pct', 0.10)

    # Calculate SL/TP prices
    if side == 'LONG':
        stop_loss = entry_price * (1 - sl_pct)
        take_profit = entry_price * (1 + tp_pct)
    else:  # SHORT
        stop_loss = entry_price * (1 + sl_pct)
        take_profit = entry_price * (1 - tp_pct)

    res = {
        'stop_loss': stop_loss,
        'take_profit': take_profit,
        'sl_pct': sl_pct,
        'tp_pct': tp_pct,
    }
    # Smarter exits lever v2: extract real entry rich / layer fields + strategy/hmm for table lookup (like Layer).
    # The passed signal here may be synthetic in some paths; callers in create_ now merge rich fields (layer_*, rich_*) + strategy_name.
    entry_rich = {}
    if isinstance(signal, dict):
        for k in ['market_quality_score', 'layer_market_quality_score', 'rich_market_quality_score',
                  'hypothetical_rr', 'rich_hyp_rr_long', 'hypothetical_rr_long',
                  'entry_rich', 'rich_state', 'intelligence_rich_state_used',
                  'adverse_momentum', 'prior_candle_return', 'trajectory_score', 'entry_atr']:
            if k in signal and signal[k] is not None:
                entry_rich[k] = signal[k]
        # Also pull hmm/regime for bad check if not passed separately
        if 'regime' not in entry_rich and 'layer_regime' in signal:
            entry_rich['regime'] = signal.get('layer_regime')
        if 'hmm_regime_label' not in entry_rich and 'layer_hmm_label' in signal:
            entry_rich['hmm_label'] = signal.get('layer_hmm_label')
        # Strategy for lookup (set on signals in backtester prep + runners)
        if 'strategy' not in entry_rich:
            entry_rich['strategy'] = signal.get('strategy') or signal.get('strategy_name') or signal.get('signal_type')
    regime_for_adjust = (signal.get('regime') if isinstance(signal, dict) else None) or (signal.get('layer_regime') if isinstance(signal, dict) else None) or (signal.get('hmm_regime_label') if isinstance(signal, dict) else None)
    strat_for_lookup = entry_rich.get('strategy') if isinstance(entry_rich, dict) else None
    hmm_for_lookup = entry_rich.get('hmm_label') or entry_rich.get('layer_hmm_label') if isinstance(entry_rich, dict) else None
    res = apply_soft_rich_exit_adjust(res, entry_rich or None, regime_for_adjust, strategy=strat_for_lookup, hmm_label=hmm_for_lookup)
    return res


# Exits Lever v2 (lookup-driven from 5y tables, exactly like Intelligence Layer).
# Soft-only: reliability-weighted historical similar trades (hmm/strat/qb from tables: wr, mean_pnl, n)
# + rich features at entry (mq, hyp, adverse, prior etc) decide sl_mult / tp_mult.
# Reasons tagged e.g. "empirical_exit_v2_hmm_0__stochastic__qmed_n44_wr0.23..._low_mq_adverse".
# Fallback to v1 heuristic if no tables. Minimal, reversible, auditable.
# Called from calculate... (wired with layer/rich from post-Layer signal in create_new...).
def apply_soft_rich_exit_adjust(sl_tp: dict, entry_rich: dict = None, regime: str = None, strategy: str = None, hmm_label: Any = None) -> dict:
    """v2 smarter exits: table lookup + rich (preferred) or v1 heuristic fallback.
    Evidence-based soft SL/TP using final_5year_refined tables (reuse wr/mean_pnl/n as proxy for
    historical similar-trade exit risk) + current rich (mq/hyp/adverse/prior/trajectory).
    100% soft (mults only, 0.8-1.6x clipped). See intelligence_layer.compute_soft_exit_adjust_from_empirical.
    """
    if not sl_tp:
        return sl_tp or {}

    # Try v2 lookup-driven first (if tables + context available)
    try:
        from trading_bot.strategies.helpers.intelligence_layer import (
            ensure_empirical_tables_loaded,
            compute_soft_exit_adjust_from_empirical,
            get_empirical_exit_adjust,
        )
        # Ensure tables (config path usually already loaded by Layer in same run; graceful no-op if not)
        # We pass None here; in full paths Layer ensure ran with config having the path.
        ensure_empirical_tables_loaded(None)

        # Build rich proxy for lookup (support layer_ and rich_ keys like v1 + wiring)
        rich_proxy: Dict[str, Any] = {}
        if entry_rich:
            for k in ("market_quality_score", "layer_market_quality_score", "rich_market_quality_score",
                      "hypothetical_rr", "rich_hyp_rr_long", "hypothetical_rr_long",
                      "adverse_momentum", "prior_candle_return", "entry_atr", "trajectory_score"):
                if k in entry_rich and entry_rich[k] is not None:
                    rich_proxy[k] = entry_rich[k]
            # Also support nested entry_context from some rich passthroughs
            if "entry_context" in entry_rich and isinstance(entry_rich["entry_context"], dict):
                rich_proxy.update(entry_rich["entry_context"])

        # Strategy + hmm from args (preferred, from updated wiring) or entry_rich
        strat = strategy or (entry_rich.get("strategy") if entry_rich else None) or (entry_rich.get("strategy_name") if entry_rich else None)
        hmm = hmm_label
        if hmm is None and entry_rich:
            hmm = entry_rich.get("layer_hmm_label") or entry_rich.get("hmm_label") or entry_rich.get("hmm_regime_label")

        base_sl = float(sl_tp.get("sl_pct", 0.05))
        base_tp = float(sl_tp.get("tp_pct", 0.10))

        if strat:
            adj = compute_soft_exit_adjust_from_empirical(
                hmm_label=hmm,
                strategy=strat,
                rich_state=rich_proxy or entry_rich,
                base_sl_pct=base_sl,
                base_tp_pct=base_tp,
            )
            if adj and adj.get("exit_intelligence_reason", "").startswith("empirical_exit_v2"):
                out = dict(sl_tp)
                out["sl_pct"] = adj["sl_pct"]
                out["tp_pct"] = adj["tp_pct"]
                out["sl_mult"] = adj.get("sl_mult", 1.0)
                out["tp_mult"] = adj.get("tp_mult", 1.0)
                out["exit_intelligence_reason"] = adj["exit_intelligence_reason"]
                return out
    except Exception as e:
        # Never break exits on v2 issues; fall through to v1
        pass

    # Fallback: original v1 heuristic (evidence from re-val 62.9% etc). Preserves prior behavior when no tables.
    if not entry_rich:
        return sl_tp
    mq = entry_rich.get('market_quality_score') or entry_rich.get('layer_market_quality_score') or entry_rich.get('rich_market_quality_score', 0.6)
    hyp = entry_rich.get('hypothetical_rr') or entry_rich.get('rich_hyp_rr_long') or entry_rich.get('hypothetical_rr_long', 2.0)
    try:
        mq = float(mq) if mq is not None else 0.6
    except (ValueError, TypeError):
        mq = 0.6
    try:
        hyp = float(hyp) if hyp is not None else 2.0
    except (ValueError, TypeError):
        hyp = 2.0
    is_bad_regime = False
    if regime:
        r = str(regime).lower()
        if 'low' in r or 'bear_chop' in r or 'ranging' in r or 'chop' in r:
            is_bad_regime = True
    if is_bad_regime and mq < 0.62 and hyp < 2.3:
        out = dict(sl_tp)
        base_sl = out.get('sl_pct', 0.05)
        out['sl_pct'] = base_sl * 1.30
        if 'tp_pct' in out:
            out['tp_pct'] = out.get('tp_pct', 0.10) * 1.05
        out.setdefault("exit_intelligence_reason", "v1_heuristic_poor_bad_mq_hyp")  # for audit continuity
        return out
    return sl_tp


def calculate_atr_based_sl_tp(
    entry_price: float,
    atr_value: float,
    regime: str,
    side: str,
    config: Dict[str, Any]
) -> Dict[str, float]:
    """
    Calculate stop loss and take profit using ATR-based multipliers.

    This replaces fixed-percentage SL/TP with dynamic, volatility-adjusted values.
    ATR-based exits adapt to market conditions automatically.

    Args:
        entry_price: Entry price for the position
        atr_value: Current ATR value (14-period on 15m)
        regime: Regime key (e.g., 'high_weak_trend', 'low_ranging')
        side: 'LONG' or 'SHORT'
        config: Full config dict with atr_exits parameters

    Returns:
        Dict with 'stop_loss', 'take_profit', 'sl_pct', 'tp_pct'
    """
    from trading_bot.strategies.helpers.atr_calculator import atr_to_price_distance

    # Get ATR exit configuration
    atr_config = config.get('atr_exits', {})
    if not atr_config.get('enabled', False):
        # ATR exits not enabled, return None to fall back to percentage-based
        return None

    # Determine regime category
    regime_lower = regime.lower() if regime else ''
    if 'weak_trend' in regime_lower or 'bear' in regime_lower:
        regime_key = 'bear_weak_trend'
    elif 'ranging' in regime_lower:
        regime_key = 'ranging'
    elif 'strong_trend' in regime_lower:
        regime_key = 'strong_trend'
    else:
        regime_key = 'default'

    # Get multipliers for this regime
    regime_multipliers = atr_config.get(regime_key, atr_config.get('default', {}))
    sl_multiplier = regime_multipliers.get('sl_atr_multiplier', 2.0)
    tp_multiplier = regime_multipliers.get('tp_atr_multiplier', 3.5)
    min_sl_pct = regime_multipliers.get('min_sl_pct', 0.03)
    max_sl_pct = regime_multipliers.get('max_sl_pct', 0.15)

    # Calculate SL/TP distances using ATR
    sl_distance = atr_to_price_distance(
        atr_value=atr_value,
        multiplier=sl_multiplier,
        current_price=entry_price,
        min_pct=min_sl_pct,
        max_pct=max_sl_pct
    )

    tp_distance = atr_to_price_distance(
        atr_value=atr_value,
        multiplier=tp_multiplier,
        current_price=entry_price,
        min_pct=min_sl_pct * 1.5,  # TP floor slightly higher than SL
        max_pct=max_sl_pct * 1.5
    )

    # Convert to percentages for logging
    sl_pct = sl_distance / entry_price
    tp_pct = tp_distance / entry_price

    # Calculate final prices
    if side.upper() == 'LONG':
        stop_loss = entry_price - sl_distance
        take_profit = entry_price + tp_distance
    else:  # SHORT
        stop_loss = entry_price + sl_distance
        take_profit = entry_price - tp_distance

    return {
        'stop_loss': stop_loss,
        'take_profit': take_profit,
        'sl_pct': sl_pct,
        'tp_pct': tp_pct,
        'atr_value': atr_value,
        'sl_atr_multiplier': sl_multiplier,
        'tp_atr_multiplier': tp_multiplier,
    }


def check_exit_conditions_for_position(
    position: Any,
    trade: Dict[str, Any],
    signal_price: float,
    regime: Dict[str, Any],
    use_regime_adaptation: bool,
    check_protective_stops_per_candle: bool,
    trailing_stop_trail_distance_pct: float,
    trailing_stop_activation_pct: float = 1.0,
    trailing_stop_max_trail_distance_pct: Optional[float] = None,
    trailing_stop_enabled: bool = False,
    exit_on_opposite_signal: bool = True,
    signal_side: Optional[str] = None,
    bar_high: Optional[float] = None,
    bar_low: Optional[float] = None,
    max_hold_hours: float = 0.0,
    current_timestamp: Any = None,
    research_bear_chop_sleeve: Optional[Dict[str, Any]] = None,
) -> Optional[Dict[str, Any]]:
    """
    Check if a position should exit and return exit info if so.

    Checks exits in priority order:
    1. Protective stops (stop loss, take profit, trailing stop) - continuous monitoring
    2. Max hold / no-progress (research_bear_chop_sleeve)
    3. Opposite signal exit - strategy-driven exit

    Args:
        position: Position object with check_stop_hit, check_tp_hit, check_trailing_stop_hit methods
        trade: Trade dict with entry_price, timestamp, strategy, etc.
        signal_price: Current price from signal for exit calculation
        regime: Current regime dict with 'regime' key
        use_regime_adaptation: Whether to use regime-adaptive trailing stops
        check_protective_stops_per_candle: Whether to monitor protective stops continuously
        trailing_stop_trail_distance_pct: Trailing stop trail distance percentage
        exit_on_opposite_signal: Whether to exit on opposite direction signal
        signal_side: Optional signal side for opposite signal check

    Returns:
        Dict with 'position', 'trade', 'exit_price', 'exit_reason', 'capital' if exit should occur,
        None otherwise
    """
    # Apply slippage on exit (opposite direction of entry)
    regime_type = regime.get('regime', 'unknown') if isinstance(regime, dict) else str(regime)
    slippage = (
        get_slippage(regime)
        if use_regime_adaptation
        else 0.0
    )

    if position.side == 'long':
        exit_price = signal_price * (1 - slippage)  # Sell with negative slippage
    else:
        exit_price = signal_price * (1 + slippage)  # Buy back with negative slippage

    # Check protective stops (HIGHEST priority)
    should_exit = False
    exit_reason = None
    actual_exit = exit_price

    if check_protective_stops_per_candle:
        # Continuous per-candle monitoring (live/paper trading behavior)
        if hasattr(position, "update_price"):
            position.update_price(signal_price)

        trailing_cfg = trailing_params_from_trade(
            trade,
            fallback_activation_pct=trailing_stop_activation_pct,
            fallback_trail_distance_pct=trailing_stop_trail_distance_pct,
            fallback_max_trail_distance_pct=trailing_stop_max_trail_distance_pct,
            fallback_enabled=bool(trailing_stop_enabled),
        )
        trailing_enabled = trailing_cfg.enabled
        trail_activation_pct = trailing_cfg.activation_pct
        trail_distance_pct = trailing_cfg.trail_distance_pct
        max_trail_pct = trailing_cfg.max_trail_distance_pct

        if use_regime_adaptation and trailing_enabled and position.trailing_stop_active:
            position.update_trailing_stop(
                exit_price,
                max_trail_pct,
            )

        sl_probe = exit_price
        tp_probe = exit_price
        if bar_high is not None and bar_low is not None:
            if position.side == "long":
                sl_probe = bar_low * (1 - slippage)
                tp_probe = bar_high * (1 - slippage)
            else:
                sl_probe = bar_high * (1 + slippage)
                tp_probe = bar_low * (1 + slippage)

        # Check stop loss (intrabar adverse extreme when available)
        if position.check_stop_hit(sl_probe):
            actual_exit = position.stop_loss
            exit_reason = 'stop_loss'
            should_exit = True
        # Check take profit (intrabar favorable extreme when available)
        elif position.check_tp_hit(tp_probe):
            actual_exit = position.take_profit
            exit_reason = 'take_profit'
            should_exit = True
        # Check trailing stop (close-based)
        elif (
            use_regime_adaptation
            and trailing_enabled
            and position.check_trailing_stop_hit(exit_price)
        ):
            actual_exit = position.trailing_stop_price
            exit_reason = 'trailing_stop'
            should_exit = True
        # Check if trailing stop should activate
        elif use_regime_adaptation and trailing_enabled and not position.trailing_stop_active:
            position.activate_trailing_stop(
                trail_activation_pct,
                trail_distance_pct,
            )

    _update_trade_mfe_pct(trade, position, exit_price)

    hours_held = 0.0
    if current_timestamp is not None:
        from trading_bot.funding import hold_hours

        entry_ts = trade.get("entry_timestamp") or trade.get("timestamp")
        hours_held = hold_hours(entry_ts, current_timestamp)

    if not should_exit and max_hold_hours and max_hold_hours > 0 and current_timestamp is not None:
        if hours_held >= max_hold_hours:
            exit_reason = "max_hold"
            should_exit = True

    if not should_exit and research_bear_chop_sleeve and research_bear_chop_sleeve.get("enabled"):
        entry_regime_raw = trade.get("regime", {})
        if isinstance(entry_regime_raw, dict):
            entry_regime = str(entry_regime_raw.get("regime", "")).lower().replace(" ", "_")
        else:
            entry_regime = str(entry_regime_raw or "").lower().replace(" ", "_")
        np_map = research_bear_chop_sleeve.get("no_progress_exits") or {}
        np_cfg = np_map.get(entry_regime)
        if isinstance(np_cfg, dict) and current_timestamp is not None:
            try:
                np_hours = float(np_cfg.get("hours", 0) or 0)
                np_mfe = float(np_cfg.get("min_mfe_pct", 0) or 0)
            except (TypeError, ValueError):
                np_hours = 0.0
                np_mfe = 0.0
            mfe_pct = float(trade.get("mfe_pct", 0) or 0)
            if np_hours > 0 and hours_held >= np_hours and mfe_pct < np_mfe:
                exit_reason = "no_progress"
                should_exit = True

    # Strategy-driven exit ONLY on OPPOSITE direction signal
    # e.g., LONG position + SHORT signal = exit
    # This is the PRIMARY exit mechanism for strategy signals
    if not should_exit and signal_side is not None and signal_side != position.side:
        # Only exit on opposite signal if exit_on_opposite_signal is True
        if exit_on_opposite_signal:
            exit_reason = 'signal'
            should_exit = True

    # Return exit info if should_exit is True
    if should_exit:
        return {
            'position': position,
            'trade': trade,
            'exit_price': actual_exit,
            'exit_reason': exit_reason,
        }

    return None


def execute_exits(
    exit_infos: List[Dict[str, Any]],
    commission: float,
    performance_tracker: Any = None,
    logger: Optional[logging.Logger] = None,
    *,
    funding_store: Any = None,
    exit_timestamp: Any = None,
    mark_price: Optional[float] = None,
) -> Tuple[List[Dict[str, Any]], float]:
    """
    Execute exits for all positions and return updated trades and final capital.

    This function handles:
    - Calling exit_position() for each exit
    - Adding exit reason and regime for performance tracking
    - Logging high-signal exits (stop_loss, take_profit)
    - Recording trades to performance tracker
    - Returning updated trade list and final capital

    Args:
        exit_infos: List of dicts with 'position', 'trade', 'exit_price', 'exit_reason', 'capital'
        commission: Fee rate for exit calculation
        performance_tracker: Optional performance tracker for recording trades
        logger: Optional logger for high-signal logging

    Returns:
        Tuple of (List of updated trade dicts, final capital after all exits)
    """
    from trading_bot.models import exit_position

    updated_trades = []
    final_capital = 0.0

    for exit_info in exit_infos:
        position = exit_info['position']
        trade = exit_info['trade']
        actual_exit = exit_info['exit_price']
        exit_reason = exit_info['exit_reason']
        capital = exit_info.get('capital', trade.get('entry_balance', 0))

        # Exit the position using shared helper
        new_balance, updated_trade = exit_position(
            position=position,
            trade=trade,
            exit_price=actual_exit,
            fee_rate=commission,
            current_balance=capital,
            exit_timestamp=trade.get('timestamp'),
        )

        # Add exit reason and regime for performance tracking (ensure canonical)
        updated_trade['exit_reason'] = exit_reason
        orig_reg = trade.get('regime', {'regime': 'unknown'})
        if isinstance(orig_reg, dict):
            raw = orig_reg.get('regime')
            canon = normalize_regime_key_for_sizing(raw) if raw is not None else 'unknown'
            updated_trade['regime'] = {**orig_reg, 'regime': canon}
        else:
            updated_trade['regime'] = {'regime': normalize_regime_key_for_sizing(orig_reg)}
        from trading_bot.models import compute_return_pct

        side = trade.get('side', getattr(position, 'side', 'long'))
        updated_trade['return_pct'] = compute_return_pct(
            side, trade['entry_price'], actual_exit,
        )
        updated_trade['trailing_stop_active'] = bool(
            getattr(position, "trailing_stop_active", False)
        )
        if trade.get("mfe_pct") is not None:
            updated_trade["mfe_pct"] = trade.get("mfe_pct")

        if funding_store is not None:
            from trading_bot.funding import apply_funding_to_closed_trade

            before_paid = float(trade.get("funding_paid_cumulative", 0.0))
            apply_funding_to_closed_trade(
                updated_trade,
                position,
                exit_ts=exit_timestamp or trade.get("exit_timestamp"),
                mark_price=mark_price or actual_exit,
                store=funding_store,
            )
            delta_paid = float(updated_trade.get("funding_paid", 0.0)) - before_paid
            if delta_paid:
                new_balance -= delta_paid

        # High-signal logging for regime-aware exits
        if exit_reason in ['stop_loss', 'take_profit', 'trailing_stop']:
            regime_type = trade.get('regime', {}).get('regime', 'unknown')
            if logger and logger.isEnabledFor(logging.INFO):
                logger.info(
                    f"EXIT TRIGGERED: {exit_reason.upper()} | "
                    f"Regime: {regime_type} | "
                    f"Entry: ${trade['entry_price']:,.2f} -> "
                    f"Exit: ${actual_exit:,.2f} | "
                    f"PnL: ${updated_trade['pnl']:,.2f} "
                    f"({updated_trade['return_pct']*100:.2f}%) | "
                    f"Rule: {exit_reason}"
                )

        updated_trades.append(updated_trade)

        # Record trade for performance tracking
        if performance_tracker and trade:
            regime_type = trade.get('regime', {}).get('regime', 'unknown')
            performance_tracker.record_trade(
                strategy=trade.get('strategy', 'unknown'),
                regime=regime_type,
                pnl=updated_trade['pnl'],
                is_win=updated_trade['pnl'] > 0,
                confidence=trade.get('confidence', 0.0),
                entry_price=trade.get('entry_price', 0),
                exit_price=actual_exit,
                timestamp=trade.get('timestamp'),
            )

        # Track final capital (last exit's new balance)
        final_capital = new_balance

    return updated_trades, final_capital


def get_slippage(
    regime: Dict[str, Any],
    *,
    slippage_basis_pct: float = 0.08,
    slippage_high_vol_multiplier: float = 1.5,
    slippage_extreme_vol_multiplier: float = 2.0,
) -> float:
    """
    Get slippage as decimal for exit pricing (parity with backtest entry slippage).

    Prefers explicit regime['slippage'] when set; otherwise uses calculate_slippage().
    """
    if isinstance(regime, dict) and regime.get("slippage") is not None:
        return float(regime["slippage"])
    return calculate_slippage(
        regime,
        slippage_basis_pct=slippage_basis_pct,
        slippage_high_vol_multiplier=slippage_high_vol_multiplier,
        slippage_extreme_vol_multiplier=slippage_extreme_vol_multiplier,
    )


def get_atr_trailing_stop_params(
    atr_value: float,
    entry_price: float,
    activation_profit_pct: float = 0.015,
    trail_atr_multiplier: float = 1.5,
    config: Optional[Dict[str, Any]] = None
) -> Tuple[float, float]:
    """
    Calculate ATR-based trailing stop activation and trail distance.

    Args:
        atr_value: Current ATR value
        entry_price: Entry price for percentage calculations
        activation_profit_pct: Profit threshold to activate trailing (default 1.5%)
        trail_atr_multiplier: ATR multiplier for trail distance (default 1.5x)
        config: Optional config for additional parameters

    Returns:
        Tuple of (activation_distance_pct, trail_distance_pct) as percentages
    """
    # Calculate trail distance from ATR
    trail_distance = atr_value * trail_atr_multiplier
    trail_distance_pct = (trail_distance / entry_price) * 100  # Convert to percentage

    # Activation threshold (convert to percentage)
    activation_pct = activation_profit_pct * 100

    return (activation_pct, trail_distance_pct)


def apply_short_bias(
    signal: Dict[str, Any],
    hmm_state_history: List[int],
    config: Dict[str, Any]
) -> Dict[str, Any]:
    """
    Apply short bias when HMM detects prolonged bear market states.

    If the last N states are all bear states (state 0), increase short position
    sizing and confidence while reducing long position sizing.

    Args:
        signal: Signal dict with 'side', 'position_size', 'confidence'
        hmm_state_history: List of recent HMM state labels (0=bear, 1-3=other)
        config: Config dict with short_bias parameters

    Returns:
        Modified signal dict with adjusted sizing and confidence
    """
    short_bias_config = config.get('short_bias', {})
    if not short_bias_config.get('enabled', False):
        return signal

    bear_state_threshold = short_bias_config.get('bear_state_threshold', 3)
    short_size_multiplier = short_bias_config.get('short_size_multiplier', 1.3)
    long_size_multiplier = short_bias_config.get('long_size_multiplier', 0.6)
    confidence_boost = short_bias_config.get('confidence_boost', 0.05)

    # Check if we have enough history
    if len(hmm_state_history) < bear_state_threshold:
        return signal

    # Check for prolonged bear state (assuming state 0 = bear_trend from HMM)
    bear_state = 0
    recent_states = hmm_state_history[-bear_state_threshold:]

    if all(s == bear_state for s in recent_states):
        # Prolonged bear market detected
        signal_side = signal.get('side', 'LONG').upper()
        original_size = signal.get('size', signal.get('position_size', 0))

        # Skip if signal already has zero size (was filtered earlier)
        if original_size == 0:
            return signal

        if signal_side == 'SHORT':
            # Boost short positions
            if 'size' in signal:
                signal['size'] *= short_size_multiplier
            elif 'position_size' in signal:
                signal['position_size'] *= short_size_multiplier
            if 'confidence' in signal:
                signal['confidence'] = min(1.0, signal['confidence'] + confidence_boost)
            print(f"[SHORT BIAS] Prolonged bear detected (states: {recent_states}) - SHORT boosted: size {original_size:.6f}→{signal.get('size', signal.get('position_size', 0)):.6f}, conf +{confidence_boost}")
        elif signal_side == 'LONG':
            # Reduce long positions in bear market
            if 'size' in signal:
                signal['size'] *= long_size_multiplier
            elif 'position_size' in signal:
                signal['position_size'] *= long_size_multiplier
            print(f"[SHORT BIAS] Prolonged bear detected (states: {recent_states}) - LONG reduced: size {original_size:.6f}→{signal.get('size', signal.get('position_size', 0)):.6f}")

    return signal


TRAILING_LEGACY_REGIME_ALIASES: Dict[str, str] = {
    "low_ranging": "bear_chop",
    "low_weak_trend": "bear_trend",
    "high_ranging": "high_vol_chaos",
    "medium_ranging": "high_vol_chaos",
    "high_weak_trend": "high_vol_chaos",
    "high_strong_trend": "bear_trend",
    "medium_weak_trend": "bear_trend",
    "medium_strong_trend": "bear_trend",
    "low_strong_trend": "low_vol_ranging",
}


@dataclass(frozen=True)
class TrailingStopParams:
    """Trailing thresholds as human percentages (1.0 = 1%) for Position methods."""

    enabled: bool
    activation_pct: float
    trail_distance_pct: float
    max_trail_distance_pct: float

    def as_dict(self) -> Dict[str, float]:
        return {
            "enabled": self.enabled,
            "activation_pct": self.activation_pct,
            "trail_distance_pct": self.trail_distance_pct,
            "max_trail_distance_pct": self.max_trail_distance_pct,
        }


def _canonical_trailing_regime(regime: Optional[Dict[str, Any]]) -> str:
    if isinstance(regime, dict):
        raw = regime.get("regime")
    else:
        raw = regime
    if raw is None:
        return "default"
    return normalize_regime_key_for_sizing(raw) or "default"


def _lookup_trailing_regime_block(
    adjustments: Dict[str, Any],
    canonical: str,
) -> Dict[str, Any]:
    if not adjustments:
        return {}
    if canonical in adjustments:
        return adjustments.get(canonical) or {}
    for legacy_key, block in adjustments.items():
        if not isinstance(block, dict):
            continue
        alias = TRAILING_LEGACY_REGIME_ALIASES.get(str(legacy_key).lower())
        if alias == canonical:
            return block
    return adjustments.get("default") or {}


def _decimal_to_trailing_pct(value: Any, default: float) -> float:
    try:
        dec = float(value if value is not None else default)
    except (TypeError, ValueError):
        dec = default
    return dec * 100.0


def resolve_trailing_stop_params(
    config: Any,
    regime: Optional[Dict[str, Any]] = None,
    *,
    atr_value: Optional[float] = None,
    entry_price: Optional[float] = None,
) -> TrailingStopParams:
    """
    Resolve trailing stop parameters for a regime.

    Config stores decimals (0.01 = 1%). Returned values are human percentages (1.0 = 1%)
    for Position.activate_trailing_stop / update_trailing_stop.
    """
    regime = regime if isinstance(regime, dict) else {}
    activation_dec = float(getattr(config, "TRAILING_STOP_ACTIVATION_THRESHOLD_PCT", 0.01))
    trail_dec = float(getattr(config, "TRAILING_STOP_TRAIL_DISTANCE_PCT", 0.02))
    max_trail_dec = float(getattr(config, "TRAILING_STOP_MAX_TRAIL_DISTANCE_PCT", 0.05))
    # Integrity freeze: never bare-True when global key is missing.
    enabled = bool(getattr(config, "TRAILING_STOP_ENABLED", False))

    use_regime = bool(getattr(config, "TRAILING_STOP_USE_REGIME_ADJUSTMENTS", False))
    if use_regime:
        adjustments = getattr(config, "TRAILING_STOP_REGIME_ADJUSTMENTS", {}) or {}
        canon = _canonical_trailing_regime(regime)
        block = _lookup_trailing_regime_block(adjustments, canon)
        if block:
            if "enabled" in block:
                enabled = bool(block.get("enabled", False))
            if block.get("activation_threshold_pct") is not None:
                activation_dec = float(block["activation_threshold_pct"])
            if block.get("trail_distance_pct") is not None:
                trail_dec = float(block["trail_distance_pct"])
            if block.get("max_trail_distance_pct") is not None:
                max_trail_dec = float(block["max_trail_distance_pct"])

            mode = str(block.get("mode", "pct")).lower()
            if mode == "atr" and atr_value is not None and entry_price and entry_price > 0:
                act_pct, trail_pct = get_atr_trailing_stop_params(
                    atr_value=float(atr_value),
                    entry_price=float(entry_price),
                    activation_profit_pct=activation_dec,
                    trail_atr_multiplier=float(block.get("trail_atr_multiplier", 1.5)),
                )
                min_trail = _decimal_to_trailing_pct(
                    block.get("min_trail_distance_pct"), trail_dec
                )
                max_trail = _decimal_to_trailing_pct(
                    block.get("max_trail_distance_pct"), max_trail_dec
                )
                trail_pct = max(min_trail, min(trail_pct, max_trail))
                return TrailingStopParams(
                    enabled=enabled,
                    activation_pct=act_pct,
                    trail_distance_pct=trail_pct,
                    max_trail_distance_pct=max_trail,
                )

    return TrailingStopParams(
        enabled=enabled,
        activation_pct=activation_dec * 100.0,
        trail_distance_pct=trail_dec * 100.0,
        max_trail_distance_pct=max_trail_dec * 100.0,
    )


def freeze_trailing_params_on_trade(
    trade: Dict[str, Any],
    config: Any,
    regime: Optional[Dict[str, Any]] = None,
) -> None:
    """Store entry-regime trailing params on the trade for the life of the position.

    Always materializes an explicit freeze when global trailing is OFF so restore
    paths cannot re-enable trailing via missing-key defaults (Wave 1 PR1/PR2).
    """
    global_enabled = bool(getattr(config, "TRAILING_STOP_ENABLED", False))
    if not bool(getattr(config, "TRAILING_STOP_FREEZE_AT_ENTRY", True)):
        if not global_enabled:
            trade["trailing_params"] = {
                "enabled": False,
                "activation_pct": 0.0,
                "trail_distance_pct": 0.0,
                "max_trail_distance_pct": 0.0,
            }
        return
    entry_price = float(trade.get("entry_price", 0) or 0)
    atr_value = trade.get("entry_atr")
    params = resolve_trailing_stop_params(
        config,
        regime or trade.get("regime"),
        atr_value=atr_value,
        entry_price=entry_price if entry_price > 0 else None,
    )
    trade["trailing_params"] = params.as_dict()


def trailing_params_from_trade(
    trade: Dict[str, Any],
    *,
    fallback_activation_pct: float,
    fallback_trail_distance_pct: float,
    fallback_max_trail_distance_pct: Optional[float],
    fallback_enabled: bool = False,
    config: Any = None,
) -> TrailingStopParams:
    """Resolve per-trade trailing params.

    Priority for ``enabled``:
      1. trade['trailing_params']['enabled'] if key present
      2. fallback_enabled (caller should pass global/static)
      3. config.TRAILING_STOP_ENABLED / resolve_trailing_stop_params when config given
      4. False — never bare True (Wave 1 PR1)
    """
    global_enabled = bool(fallback_enabled)
    if config is not None:
        try:
            regime = trade.get("regime") if isinstance(trade, dict) else None
            global_enabled = bool(
                resolve_trailing_stop_params(config, regime).enabled
            )
        except Exception:
            global_enabled = bool(
                getattr(config, "TRAILING_STOP_ENABLED", fallback_enabled)
            )

    frozen = trade.get("trailing_params") if isinstance(trade, dict) else None
    if isinstance(frozen, dict) and frozen:
        if "enabled" in frozen:
            enabled = bool(frozen["enabled"])
        else:
            enabled = bool(global_enabled)
        return TrailingStopParams(
            enabled=enabled,
            activation_pct=float(
                frozen.get("activation_pct", fallback_activation_pct)
            ),
            trail_distance_pct=float(
                frozen.get("trail_distance_pct", fallback_trail_distance_pct)
            ),
            max_trail_distance_pct=float(
                frozen.get(
                    "max_trail_distance_pct",
                    fallback_max_trail_distance_pct or fallback_trail_distance_pct,
                )
            ),
        )
    return TrailingStopParams(
        enabled=bool(global_enabled),
        activation_pct=fallback_activation_pct,
        trail_distance_pct=fallback_trail_distance_pct,
        max_trail_distance_pct=(
            fallback_max_trail_distance_pct
            if fallback_max_trail_distance_pct is not None
            else fallback_trail_distance_pct
        ),
    )


def ensure_trade_exit_freeze(
    trade: Dict[str, Any],
    position: Any,
    config: Any,
) -> Dict[str, Any]:
    """Backfill SL/TP/trailing_params on trade from position + global config (Wave 1 PR2)."""
    trade = dict(trade or {})
    if position is not None:
        if trade.get("stop_loss") is None and getattr(position, "stop_loss", None) is not None:
            trade["stop_loss"] = position.stop_loss
        if trade.get("take_profit") is None and getattr(position, "take_profit", None) is not None:
            trade["take_profit"] = position.take_profit
        trade.setdefault("stop_loss", getattr(position, "stop_loss", None))
        trade.setdefault("take_profit", getattr(position, "take_profit", None))
        trade.setdefault("symbol", getattr(position, "symbol", None))
        trade.setdefault("side", getattr(position, "side", None))
        trade.setdefault("entry_price", getattr(position, "entry_price", None))
        size = getattr(position, "size", None)
        if size is not None:
            trade.setdefault("size", size)
            trade.setdefault("position_size", size)

    if config is not None:
        freeze_trailing_params_on_trade(trade, config, trade.get("regime"))
        if not isinstance(trade.get("trailing_params"), dict) or not trade.get("trailing_params"):
            trade["trailing_params"] = {
                "enabled": bool(getattr(config, "TRAILING_STOP_ENABLED", False)),
                "activation_pct": 0.0,
                "trail_distance_pct": 0.0,
                "max_trail_distance_pct": 0.0,
            }
        elif "enabled" not in trade["trailing_params"]:
            trade["trailing_params"]["enabled"] = bool(
                getattr(config, "TRAILING_STOP_ENABLED", False)
            )
        if not bool(getattr(config, "TRAILING_STOP_ENABLED", False)) and position is not None:
            if hasattr(position, "trailing_stop_active"):
                position.trailing_stop_active = False
            if hasattr(position, "trailing_stop_price"):
                position.trailing_stop_price = None
    return trade


def resolve_trailing_stop_exit_pcts(
    config: Any,
    regime: Optional[Dict[str, Any]] = None,
) -> Dict[str, float]:
    """
    Trailing stop thresholds as percentages for check_exit_conditions_for_position.

    Config stores decimals (0.01 = 1%). Position/check_exit expect percentage values
    (1.0 = 1%) before the internal /100 conversion in activation path.
    """
    params = resolve_trailing_stop_params(config, regime)
    return {
        "activation_pct": params.activation_pct,
        "trail_distance_pct": params.trail_distance_pct,
        "max_trail_distance_pct": params.max_trail_distance_pct,
        "enabled": params.enabled,
    }


def get_trailing_stop_params(
    regime: Dict[str, Any],
    activation_distance_pct: float = 0.02,
    trail_distance_pct: float = 0.01,
    config: Optional[Any] = None,
) -> Tuple[float, float]:
    """
    Get trailing stop activation and trail distance as percentages.

    When config is provided and regime adjustments are enabled, per-regime values apply.
    Otherwise explicit decimal overrides are converted to percentages.
    """
    if config is not None and bool(
        getattr(config, "TRAILING_STOP_USE_REGIME_ADJUSTMENTS", False)
    ):
        params = resolve_trailing_stop_params(config, regime)
        return (params.activation_pct, params.trail_distance_pct)
    return (activation_distance_pct * 100, trail_distance_pct * 100)


def calculate_slippage(
    regime: Dict[str, Any],
    slippage_basis_pct: float = 0.08,
    slippage_high_vol_multiplier: float = 1.5,
    slippage_extreme_vol_multiplier: float = 2.0
) -> float:
    """
    Calculate regime-aware slippage.

    Args:
        regime: Regime dict with vol_state key
        slippage_basis_pct: Base slippage percentage
        slippage_high_vol_multiplier: Multiplier for high volatility
        slippage_extreme_vol_multiplier: Multiplier for extreme volatility

    Returns:
        Slippage as decimal (e.g., 0.001 = 0.1%)
    """
    base_slippage = slippage_basis_pct / 100  # Convert to decimal

    # Handle both string and dictionary regimes
    if isinstance(regime, dict):
        vol_state = regime.get('vol_state', 'medium')
    else:
        # Extract vol_state from regime string (e.g., "high_ranging" -> "high")
        regime_str = str(regime) if regime else 'unknown'
        if 'high' in regime_str:
            vol_state = 'high'
        elif 'medium' in regime_str:
            vol_state = 'medium'
        elif 'low' in regime_str:
            vol_state = 'low'
        else:
            vol_state = 'medium'

    if vol_state == 'high':
        multiplier = slippage_high_vol_multiplier
    elif vol_state == 'extreme':
        multiplier = slippage_extreme_vol_multiplier
    else:
        multiplier = 1.0

    return base_slippage * multiplier




def calculate_performance(trades: list, initial_capital: float) -> dict:
    """
    Calculate backtest performance metrics.

    Args:
        trades: List of trade dicts with 'pnl' and 'exit_reason' keys
        initial_capital: Starting capital

    Returns:
        Dict with performance metrics
    """
    if not trades:
        return {
            'final_capital': initial_capital,
            'total_return': 0.0,
            'total_return_pct': 0.0,
            'num_trades': 0,
            'win_rate': 0.0,
            'max_drawdown': 0.0,
            'exit_reasons': {},
        }

    total_pnl = sum(t['pnl'] for t in trades)
    final_capital = initial_capital + total_pnl
    total_return = final_capital - initial_capital
    total_return_pct = total_return / initial_capital * 100

    wins = sum(1 for t in trades if t['pnl'] > 0)
    win_rate = wins / len(trades) * 100 if trades else 0.0

    # Calculate exit reasons
    exit_reasons = {}
    for t in trades:
        reason = t.get('exit_reason', 'unknown')
        exit_reasons[reason] = exit_reasons.get(reason, 0) + 1

    # Calculate drawdown
    equity = [initial_capital]
    cumulative_pnl = 0
    for t in trades:
        cumulative_pnl += t['pnl']
        equity.append(initial_capital + cumulative_pnl)

    peak = equity[0]
    max_drawdown = 0.0
    for value in equity:
        if value > peak:
            peak = value
        drawdown = (peak - value) / peak * 100 if peak > 0 else 0
        if drawdown > max_drawdown:
            max_drawdown = drawdown

    return {
        'final_capital': final_capital,
        'total_return': total_return,
        'total_return_pct': total_return_pct,
        'num_trades': len(trades),
        'win_rate': win_rate,
        'max_drawdown': max_drawdown,
        'avg_trade_return': sum(t['return_pct'] for t in trades) / len(trades) if trades else 0,
        'exit_reasons': exit_reasons,
    }


# =============================================================================
# PHASE 3: LIGHTWEIGHT SMC PROXIES (No Extra Data Needed)
# =============================================================================

def detect_order_blocks(
    df: pd.DataFrame,
    lookback: int = 20
) -> pd.DataFrame:
    """
    Detect order blocks: last bullish candle before strong bearish impulse (and vice versa).

    Order blocks act as dynamic support/resistance zones for entry validation
    and stop placement.

    Args:
        df: DataFrame with 'high', 'low', 'close', 'open' columns
        lookback: Rolling window for average body calculation

    Returns:
        DataFrame with 'bullish_ob' and 'bearish_ob' boolean columns added
    """
    df = df.copy()

    # Calculate candle body and impulse strength
    df['body'] = abs(df['close'] - df['open'])
    df['bullish'] = df['close'] > df['open']
    df['bearish'] = df['close'] < df['open']

    # Detect strong impulses (body > 1.5x average of last N candles)
    avg_body = df['body'].rolling(window=lookback).mean()
    df['strong_bullish_impulse'] = (df['bullish']) & (df['body'] > avg_body * 1.5)
    df['strong_bearish_impulse'] = (df['bearish']) & (df['body'] > avg_body * 1.5)

    # Order block: the candle immediately before the impulse
    df['bullish_ob'] = df['strong_bearish_impulse'].shift(-1) & df['bullish'].shift(-1)
    df['bearish_ob'] = df['strong_bullish_impulse'].shift(-1) & df['bearish'].shift(-1)

    return df


def is_liquidity_sweep(
    df: pd.DataFrame,
    current_idx: int,
    lookback: int = 10
) -> bool:
    """
    Detect if price just wicked through recent swing low/high (false breakout).

    Liquidity sweeps occur when price briefly breaks a recent high/low to trigger
    stop losses before reversing. Signals during sweeps should be ignored.

    Args:
        df: DataFrame with 'high', 'low' columns
        current_idx: Current candle index to check
        lookback: Number of candles to look back for swing levels

    Returns:
        True if signal should be ignored (liquidity sweep detected)
    """
    if current_idx < lookback:
        return False

    recent = df.iloc[max(0, current_idx - lookback):current_idx + 1]

    swing_low = recent['low'].min()
    swing_high = recent['high'].max()

    current_candle = df.iloc[current_idx]

    # Check for wick through swing levels (0.2% buffer to avoid noise)
    wick_below_swing = current_candle['low'] < swing_low * 0.998
    wick_above_swing = current_candle['high'] > swing_high * 1.002

    return wick_below_swing or wick_above_swing


def check_market_structure(
    df: pd.DataFrame,
    current_idx: int,
    signal_side: str,
    regime: Optional[Union[Dict[str, Any], str]] = None
) -> bool:
    """
    Check if signal aligns with market structure (BOS/CHoCH).

    Only take longs after bullish BOS/CHoCH (higher highs + higher lows).
    Only take shorts after bearish BOS/CHoCH (lower highs + lower lows).
    This kills most false signals in ranging/choppy markets.

    Regime-aware: In bear regimes, relax the filter to allow more LONG signals
    since bear markets rarely show bullish structure.

    Args:
        df: DataFrame with 'high', 'low' columns
        current_idx: Index of current signal in dataframe
        signal_side: 'LONG' or 'SHORT'
        regime: Optional regime dict with 'vol_state' and 'trend_state', or string

    Returns:
        True if signal passes structure filter, False otherwise
    """
    if current_idx < 20:
        return True  # Not enough data for structure analysis

    recent = df.iloc[current_idx - 20:current_idx]

    # Simple structure detection: compare recent extremes
    highs = recent['high'].values
    lows = recent['low'].values

    # Bullish structure: higher high and higher low in last 5 vs previous
    bullish_structure = (highs[-1] > highs[-5]) and (lows[-1] > lows[-5])

    # Bearish structure: lower high and lower low
    bearish_structure = (highs[-1] < highs[-5]) and (lows[-1] < lows[-5])

    # === REGIME-AWARE FILTERING ===
    # In bear regimes (high volatility + weak trend/ranging), relax the filter
    # to allow more LONG signals since bear markets rarely show bullish structure
    if regime is not None:
        # Handle both dict and string regime formats
        if isinstance(regime, str):
            # Parse regime string to extract vol_state
            regime_lower = regime.lower()
            vol_state = 'high' if 'high' in regime_lower else ('low' if 'low' in regime_lower else 'medium')
        elif isinstance(regime, dict):
            vol_state = regime.get('vol_state', 'medium')
        else:
            vol_state = 'medium'

        # HIGH volatility regimes are bearish - relax filter for LONG signals
        if vol_state == 'high' and signal_side.upper() == 'LONG':
            # Only require ONE of: higher high OR higher low (not both)
            partial_bullish = (highs[-1] > highs[-5]) or (lows[-1] > lows[-5])
            if partial_bullish:
                return True  # Allow signal with partial structure
            # Still reject if completely bearish structure
            if bearish_structure:
                return False

    # Validate signal direction against structure
    if signal_side.upper() == 'LONG' and not bullish_structure:
        return False
    if signal_side.upper() == 'SHORT' and not bearish_structure:
        return False

    return True


def apply_smc_filters(
    signal: Dict[str, Any],
    df: pd.DataFrame,
    current_idx: int,
    config: Dict[str, Any]
) -> Tuple[bool, str]:
    """
    Apply all SMC proxy filters to a signal.

    Combines order block proximity, liquidity sweep detection, and
    market structure alignment into a single filter decision.

    Args:
        signal: Signal dict with 'side', 'price', 'regime', etc.
        df: Full dataframe with OHLC data
        current_idx: Index of current signal in dataframe
        config: Config with smc_filters section

    Returns:
        Tuple of (passes_filter: bool, reason: str)
    """
    smc_config = config.get('smc_filters', {})
    if not smc_config.get('enabled', False):
        return True, "SMC disabled"

    signal_side = signal.get('side', 'LONG').upper()
    signal_price = signal.get('price', 0)

    # Extract regime from signal for regime-aware filtering
    signal_regime = signal.get('regime', None)

    # 1. Liquidity sweep filter (highest priority - false breakout killer)
    if smc_config.get('liquidity_sweep_filter', False):
        if is_liquidity_sweep(df, current_idx):
            return False, "liquidity_sweep"

    # 2. Market structure filter (regime-aware)
    if smc_config.get('market_structure_filter', False):
        if not check_market_structure(df, current_idx, signal_side, signal_regime):
            return False, "market_structure"

    # 3. Order block proximity (optional - for entry validation)
    if smc_config.get('order_block_filter', False):
        # Check if signal is near an order block (within 0.5% of recent OB)
        # This is a simplified check - full implementation would track OB levels
        pass

    return True, "passed"



def export_performance_insights(performance_tracker: Any, min_trades: int = 10) -> dict:
    """
    Export strategy performance insights by regime.

    Args:
        performance_tracker: StrategyPerformanceTracker instance
        min_trades: Minimum trades required for consideration

    Returns:
        Dict with performance insights by regime
    """
    if not performance_tracker:
        return {'error': 'No performance tracker available'}

    insights = performance_tracker.get_all_regime_insights(min_trades=min_trades)

    # Calculate summary statistics
    summary = {
        'total_regimes': len(insights),
        'best_strategy_overall': None,
        'highest_win_rate': 0.0,
        'recommendations': [],
    }

    for regime, regime_insights in insights.items():
        if regime_insights.get('best_strategy'):
            best_strategy = regime_insights['best_strategy']
            win_rate = regime_insights['win_rate']

            if win_rate > summary['highest_win_rate']:
                summary['highest_win_rate'] = win_rate
                summary['best_strategy_overall'] = best_strategy

            # Collect recommendations
            for rec in regime_insights.get('recommendations', []):
                summary['recommendations'].append({
                    'regime': regime,
                    'recommendation': rec,
                })

    return {
        'insights': insights,
        'summary': summary,
    }


def close_final_positions(
    open_positions: list,
    last_price: float,
    last_time: Any,
    commission: float,
    capital: float,
    use_regime_adaptation: bool,
    check_protective_stops_per_candle: bool,
    performance_tracker: Any = None,
    logger: Any = None,
    report_open_as_unrealized: bool = True
) -> tuple:
    """
    Handle remaining open positions at the end of backtest.

    This function provides two modes for handling open positions:

    1. **Unrealized mode (default)**: Positions are marked as 'unrealized' with
       their current PnL but NOT recorded in performance_tracker. This prevents
       skewed metrics from forced closes.

    2. **Manual close mode**: Positions are forcibly closed at last_price with
       exit_reason='manual_close'. This can skew results and is NOT recommended.

    Args:
        open_positions: List of dicts with 'position' and 'trade' keys
        last_price: Price at last candle for exit
        last_time: Timestamp at last candle
        commission: Fee rate for exit calculation
        capital: Current capital balance
        use_regime_adaptation: Whether to use regime-adaptive trailing stops
        check_protective_stops_per_candle: Whether to monitor protective stops
        performance_tracker: Optional performance tracker for recording trades
        logger: Optional logger for high-signal logging
        report_open_as_unrealized: If True, mark positions as unrealized without
            recording to performance_tracker (recommended). If False, forcibly
            close positions with manual_close exit reason (NOT recommended).

    Returns:
        Tuple of (List of trade dicts, final capital, List of unrealized positions)
    """
    from trading_bot.models import exit_position

    updated_trades = []
    final_capital = capital
    unrealized_positions = []

    for pos_entry in open_positions:
        open_position = pos_entry['position']
        open_trade = pos_entry['trade']

        if not open_trade:
            continue

        # Calculate unrealized PnL based on current price
        if open_position.side == 'long':
            return_pct = (last_price - open_trade['entry_price']) / open_trade['entry_price']
            pnl = return_pct * (open_trade.get('position_size', 0) * open_trade['entry_price'])
        else:  # short
            return_pct = (open_trade['entry_price'] - last_price) / open_trade['entry_price']
            pnl = return_pct * (open_trade.get('position_size', 0) * open_trade['entry_price'])

        # Create trade record with unrealized PnL
        updated_trade = {
            'entry_price': open_trade['entry_price'],
            'exit_price': last_price,
            'pnl': pnl,
            'return_pct': return_pct,
            'side': open_position.side,
            'position_size': open_trade.get('position_size', 0),
            'entry_timestamp': open_trade.get('timestamp'),
            'exit_timestamp': last_time,
            'exit_reason': 'unrealized',
            'strategy': open_trade.get('strategy', 'unknown'),
        }

        # Use regime from trade if available (canonical for reporting)
        trade_regime = open_trade.get('regime', {'regime': 'unknown'})
        if isinstance(trade_regime, dict):
            raw = trade_regime.get('regime')
            canon = normalize_regime_key_for_sizing(raw) if raw is not None else 'unknown'
            updated_trade['regime'] = {**trade_regime, 'regime': canon}
        else:
            updated_trade['regime'] = {'regime': normalize_regime_key_for_sizing(trade_regime)}

        # Add unrealized PnL to trade record
        updated_trade['unrealized_pnl'] = pnl

        # IMPORTANT: Do NOT record unrealized trades to performance_tracker
        # This prevents skewed metrics from forced closes
        if report_open_as_unrealized:
            # Just collect unrealized positions for reporting
            unrealized_positions.append(updated_trade)
            # Do NOT add to updated_trades or record to performance_tracker
        else:
            # Legacy mode: forcibly close positions (NOT recommended)
            updated_trade['exit_reason'] = 'manual_close'
            updated_trades.append(updated_trade)

    return updated_trades, final_capital, unrealized_positions


# =============================================================================
# SMC/ICT SL/TP Helpers (Phase 2 - Bear Market Strategy)
# =============================================================================

def calculate_sl_from_order_block(
    signal: Dict[str, Any],
    df: pd.DataFrame,
    atr_series: Optional[pd.Series] = None,
    atr_buffer_multiplier: float = 0.5,
    logger: Optional[logging.Logger] = None
) -> float:
    """
    Calculate stop-loss price just below order block low with ATR protection.

    Used for SMC confluence entries where SL should be placed at the
    demand zone boundary (order block low) rather than arbitrary ATR levels.

    Args:
        signal: Signal dict with 'timestamp' and 'price'
        df: OHLCV DataFrame with timestamp index or column
        atr_series: Pre-computed ATR series (optional)
        atr_buffer_multiplier: ATR multiplier to add below OB (default 0.5)
        logger: Optional logger

    Returns:
        Stop-loss price (below OB low + ATR buffer)
    """
    signal_ts = signal.get('timestamp')
    entry_price = signal.get('price', 0)

    # Find order block low near signal timestamp
    # For now, use a simple approach: look back 20 candles for swing low
    try:
        if 'timestamp' in df.columns:
            df_idx = df.set_index('timestamp')
        else:
            df_idx = df

        if signal_ts not in df_idx.index:
            # Fallback to ATR-based SL
            if atr_series is not None and signal_ts in atr_series.index:
                atr = atr_series.loc[signal_ts]
                return entry_price * (1 - 0.02)  # 2% default
            return entry_price * 0.98

        # Find recent swing low (potential OB)
        lookback = 20
        signal_loc = df_idx.index.get_loc(signal_ts)
        window_start = max(0, signal_loc - lookback)
        window_end = signal_loc

        window_lows = df_idx['low'].iloc[window_start:window_end]
        ob_low = window_lows.min()

        # Calculate ATR buffer
        atr_buffer = 0
        if atr_series is not None and signal_ts in atr_series.index:
            atr = atr_series.loc[signal_ts]
            atr_buffer = atr * atr_buffer_multiplier

        sl_price = ob_low - atr_buffer

        # Ensure SL is below entry (safety check)
        if sl_price >= entry_price:
            sl_price = entry_price * 0.98  # Fallback to 2% below entry

        if logger and logger.isEnabledFor(logging.DEBUG):
            logger.debug(f"SL from OB: entry={entry_price:.2f}, ob_low={ob_low:.2f}, atr_buffer={atr_buffer:.2f}, sl={sl_price:.2f}")

        return float(sl_price)

    except Exception as e:
        if logger:
            logger.warning(f"Error calculating SL from OB: {e}, using fallback")
        return entry_price * 0.98  # 2% fallback


def initialize_regime_configs(config: Any) -> Dict[str, Any]:
    """
    Initialize all regime-aware configuration dictionaries from config.

    Extracts regime confidence thresholds, cooldowns, and trailing stop
    parameters into a single config bundle for execute_trades().

    Args:
        config: Config object or dict with regime parameters

    Returns:
        Dict with 'confidence_thresholds', 'cooldowns', 'trailing_stop' keys
    """
    # Regime-aware confidence thresholds (from config.py)
    regime_confidence_thresholds = {
        'high_weak_trend': getattr(config, 'REGIME_CONFIDENCE_HIGH_VOL_WEAK_TREND', 0.7),
        'high_ranging': getattr(config, 'REGIME_CONFIDENCE_HIGH_VOL_RANGING', 0.6),
        'high_strong_trend': getattr(config, 'REGIME_CONFIDENCE_HIGH_VOL_STRONG_TREND', 0.8),
        'medium_weak_trend': getattr(config, 'REGIME_CONFIDENCE_HIGH_VOL_WEAK_TREND', 0.7),
        'medium_ranging': getattr(config, 'REGIME_CONFIDENCE_HIGH_VOL_RANGING', 0.6),
        'medium_strong_trend': getattr(config, 'REGIME_CONFIDENCE_HIGH_VOL_STRONG_TREND', 0.8),
        'low_ranging': getattr(config, 'REGIME_CONFIDENCE_LOW_VOL_RANGING', 0.5),
        'low_vol_ranging': getattr(config, 'REGIME_CONFIDENCE_LOW_VOL_RANGING', 0.5),
        'unknown': getattr(config, 'REGIME_CONFIDENCE_HIGH_VOL_WEAK_TREND', 0.7),
        'default': getattr(config, 'REGIME_CONFIDENCE_HIGH_VOL_WEAK_TREND', 0.7),
    }

    # Regime-aware cooldown periods (in minutes)
    regime_cooldowns = {
        'high_weak_trend': getattr(config, 'REGIME_COOLDOWN_HIGH_VOL_WEAK_TREND', 60),
        'high_ranging': getattr(config, 'REGIME_COOLDOWN_HIGH_VOL_RANGING', 45),
        'high_strong_trend': getattr(config, 'REGIME_COOLDOWN_HIGH_VOL_STRONG_TREND', 30),
        'medium_weak_trend': getattr(config, 'REGIME_COOLDOWN_HIGH_VOL_WEAK_TREND', 60),
        'medium_ranging': getattr(config, 'REGIME_COOLDOWN_HIGH_VOL_RANGING', 45),
        'medium_strong_trend': getattr(config, 'REGIME_COOLDOWN_HIGH_VOL_STRONG_TREND', 30),
        'low_ranging': getattr(config, 'REGIME_COOLDOWN_LOW_VOL_RANGING', 30),
        'unknown': getattr(config, 'REGIME_COOLDOWN_DEFAULT', 45),
        'default': getattr(config, 'REGIME_COOLDOWN_DEFAULT', 45),
    }

    # Trailing stop configuration
    trailing_stop = {
        'activation_pct': getattr(config, 'TRAILING_STOP_ACTIVATION_THRESHOLD_PCT', 0.01),
        'trail_distance_pct': getattr(config, 'TRAILING_STOP_TRAIL_DISTANCE_PCT', 0.02),
        'max_trail_distance_pct': getattr(config, 'TRAILING_STOP_MAX_TRAIL_DISTANCE_PCT', 0.05),
        'min_profit_pct': getattr(config, 'TRAILING_STOP_MIN_PROFIT_PCT', 0.02),
        'regime_adjustments': getattr(config, 'TRAILING_STOP_REGIME_ADJUSTMENTS', {}),
    }

    return {
        'confidence_thresholds': regime_confidence_thresholds,
        'cooldowns': regime_cooldowns,
        'trailing_stop': trailing_stop,
    }


def apply_smc_filtering(
    signals: List[Dict],
    df: pd.DataFrame,
    config: Any,
    logger: Optional[logging.Logger] = None,
    return_rejections: bool = False,
) -> List[Dict] | tuple[List[Dict], List[Dict]]:
    """
    Apply SMC (Smart Money Concepts) proxy filters to signals.

    Wraps apply_smc_filters with loop handling and logging.

    When return_rejections=True (used when BACKTEST_DETAILED_EXPORT is enabled),
    also returns structured rejection records so we can diagnose exactly which
    SMC rule is killing signals in which regimes.

    Args:
        signals: List of signals to filter
        df: DataFrame with OHLCV data
        config: Config object or dict
        logger: Optional logger for debug output
        return_rejections: If True, return (kept_signals, rejections) instead of just kept_signals

    Returns:
        List of kept signals, or (kept_signals, rejections) when return_rejections=True
        Each rejection record is the original signal augmented with:
            smc_rejection_reason, smc_rejection_stage
    """
    from trading_bot.execution_helpers import apply_smc_filters

    smc_filtered = []
    rejections = []

    cfg_dict = config.to_dict() if hasattr(config, 'to_dict') else config
    detailed = bool(getattr(config, 'BACKTEST_DETAILED_EXPORT', False)) or cfg_dict.get('backtest_detailed_export', False)

    for i, signal in enumerate(signals):
        passes, reason = apply_smc_filters(
            signal=signal,
            df=df,
            current_idx=i,
            config=cfg_dict
        )
        if passes:
            smc_filtered.append(signal)
        else:
            if logger:
                logger.debug(f"Signal {i} filtered by SMC: {reason}")

            if return_rejections or detailed:
                rej = dict(signal)  # shallow copy is fine for diagnostics
                rej['smc_rejection_reason'] = reason
                rej['smc_rejection_stage'] = 'phase3_smc_filters'
                # Try to enrich with regime string for easier analysis
                regime = signal.get('regime')
                if isinstance(regime, dict):
                    rej['regime_str'] = regime.get('regime', '')
                elif isinstance(regime, str):
                    rej['regime_str'] = regime
                rejections.append(rej)

    # Robust side-channel capture for diagnostic runs (bypasses all Python scoping issues
    # between run_backtest and execute_trades / inner loops).
    if (return_rejections or detailed) and rejections:
        if hasattr(config, '_smc_phase3_rejections'):
            try:
                config._smc_phase3_rejections.extend(rejections)
            except Exception:
                pass
        else:
            # Attach to the config object itself so the caller can retrieve it later
            try:
                setattr(config, '_smc_phase3_rejections', list(rejections))
            except Exception:
                pass

    rejected_count = len(signals) - len(smc_filtered)
    print(f"[SMC Phase 3] Filtered {len(signals)} → {len(smc_filtered)} signals ({rejected_count} rejected)")

    if return_rejections or detailed:
        return smc_filtered, rejections
    return smc_filtered


def initialize_safety_rails_state(config: Any) -> Dict[str, Any]:
    """
    Initialize Safety Rails tracking state from config.

    Args:
        config: Config object or dict with SAFETY_RAILS section

    Returns:
        Dict with 'enabled', 'consecutive_bear_bars', 'last_ladder_time', 'last_force_close_time'
    """
    safety_rails_enabled = False
    if hasattr(config, 'SAFETY_RAILS'):
        safety_rails_config = config.SAFETY_RAILS
        safety_rails_enabled = safety_rails_config.get('enabled', False) if isinstance(safety_rails_config, dict) else False

    return {
        'enabled': safety_rails_enabled,
        'consecutive_bear_bars': 0,
        'last_ladder_time': None,
        'last_force_close_time': None,
    }


def check_and_apply_anti_martingale(
    signal: Dict,
    open_positions: List[Dict],
    fill_price: float,
    config: Any,
    logger: Optional[logging.Logger] = None
) -> Optional[Dict]:
    """
    Check if anti-martingale scaling should be applied to an existing position.

    Returns anti-martingale result dict if conditions are met, None otherwise.

    Args:
        signal: Current signal being processed
        open_positions: List of currently open positions
        fill_price: Current fill price for the signal
        config: Config object or dict
        logger: Optional logger

    Returns:
        Anti-martingale result dict or None
    """
    am_config = getattr(config, 'ANTI_MARTINGALE_LITE', {}) if hasattr(config, 'ANTI_MARTINGALE_LITE') else {}
    am_enabled = am_config.get('enabled', False) if isinstance(am_config, dict) else False

    if not am_enabled or len(open_positions) == 0:
        return None

    signal_side = signal.get('side', 'LONG').upper()

    for pos_entry in open_positions:
        existing_pos = pos_entry['position']
        existing_trade = pos_entry['trade']

        # Check if same side (both long or both short)
        if (existing_pos.side == 'long' and signal_side == 'LONG') or \
           (existing_pos.side == 'short' and signal_side == 'SHORT'):

            current_add_count = existing_trade.get('anti_martingale_adds', 0)

            result = apply_anti_martingale_scaling(
                signal=signal,
                position_entry_price=existing_pos.entry_price,
                current_price=fill_price,
                add_count=current_add_count,
                config=config.to_dict() if hasattr(config, 'to_dict') else config,
                logger=logger,
            )

    return None


def create_new_position_from_signal(
    signal: Dict,
    capital: float,
    fill_price: float,
    commission: float,
    config: Any,
    regime: Any,
    use_regime_adaptation: bool,
    atr_value: Optional[float],
    hmm_state_history: List,
    open_positions: List[Dict],
    df: pd.DataFrame,
    logger: Optional[logging.Logger] = None,
    kelly_config: Optional[Any] = None,
) -> Tuple[Optional[Any], float, Optional[Dict], bool]:
    """
    Create a new position from a signal, or scale existing via anti-martingale.

    Full orchestrator: short bias, SL/TP, position sizing, DCA, anti-martingale, trailing init.
    Returns position/trade if new position created, or (None, capital, None, True) if scaled.

    Args:
        signal: Signal dict to process
        capital: Current account capital
        fill_price: Fill price with slippage applied
        commission: Fee rate
        config: Config object or dict
        regime: Current regime (dict or str)
        use_regime_adaptation: Whether to use regime-aware SL/TP
        atr_value: ATR value for trailing stops (if available)
        hmm_state_history: HMM state history for short bias (modified in place)
        open_positions: Currently open positions (for anti-martingale check)
        df: DataFrame for ATR lookups
        logger: Optional logger

    Returns:
        Tuple of (position or None, updated_capital, trade or None, was_scaled: bool)
    """
    from trading_bot.models import Signal, execute_signal

    # Apply short bias
    hmm_state_history.append(signal.get('hmm_regime_label', 1))
    if len(hmm_state_history) > 10:
        hmm_state_history[:] = hmm_state_history[-10:]

    signal = apply_short_bias(
        signal=signal,
        hmm_state_history=hmm_state_history,
        config=config.to_dict() if hasattr(config, 'to_dict') else config
    )

    # Get ATR if not provided
    if atr_value is None:
        atr_value = get_atr_value_for_signal(signal, df)

    # Calculate regime-aware SL/TP (always run for both static and regime-adaptive modes)
    # This fixes static backtest showing 0 trades (SL/TP not set when use_regime_adaptation=False)
    regime_dict = regime if isinstance(regime, dict) else {}
    if not regime_dict and isinstance(regime, str):
        regime_str = str(regime).lower()
        regime_dict = {
            'vol_state': 'high' if 'high' in regime_str else ('low' if 'low' in regime_str else 'medium'),
            'trend_state': 'strong_trend' if 'strong' in regime_str else ('weak_trend' if 'weak' in regime_str else 'ranging')
        }

    # Pass full original signal fields (incl. layer_*, rich_* from Intelligence Layer + rich passthrough) so smarter exits v2 can use table lookup (hmm/strat/qb + rich) + real entry-time mq/hyp/adverse etc for dynamic soft SL/TP.
    # Strategy + hmm carried for exact Layer-style key lookup. This completes/enhances the wire for exits v2.
    temp_signal = {
        'price': fill_price,
        'side': signal.get('side', 'LONG').upper(),
        'regime': regime_dict,
        'hmm_regime_label': signal.get('hmm_regime_label'),
        # carry rich/layer for apply_soft v2 (strategy for table key, more rich for modulation)
        'strategy': signal.get('strategy') or signal.get('strategy_name'),
        'strategy_name': signal.get('strategy_name'),
        'layer_market_quality_score': signal.get('layer_market_quality_score'),
        'layer_hmm_label': signal.get('layer_hmm_label') or signal.get('hmm_regime_label'),
        'layer_regime': signal.get('layer_regime') or signal.get('regime'),
        'rich_market_quality_score': signal.get('rich_market_quality_score'),
        'rich_hyp_rr_long': signal.get('rich_hyp_rr_long'),
        'adverse_momentum': signal.get('adverse_momentum'),
        'prior_candle_return': signal.get('prior_candle_return'),
        'trajectory_score': signal.get('trajectory_score'),
    }
    sl_tp = calculate_regime_aware_sl_tp_for_signal(
        signal=temp_signal,
        use_regime_adaptation=use_regime_adaptation,
        config=config.to_dict() if hasattr(config, 'to_dict') else config,
        atr_value=atr_value
    )

    signal['stop_loss'] = sl_tp['stop_loss']
    signal['take_profit'] = sl_tp['take_profit']

    # Propagate v2 (or v1) exit intel to signal for trade record + export audit (json will carry; mirrors intelligence_* from Layer)
    if isinstance(sl_tp, dict) and sl_tp.get("exit_intelligence_reason"):
        signal["exit_intelligence_reason"] = sl_tp.get("exit_intelligence_reason")
        signal["exit_sl_mult"] = sl_tp.get("sl_mult")
        signal["exit_tp_mult"] = sl_tp.get("tp_mult")

    # Structure TP: do not aim geo TP above last N-day highest close (hybrid clamp/block).
    try:
        from trading_bot.structure_tp import (
            apply_structure_tp_to_prices,
            prior_nday_max_close_from_ohlcv,
            structure_meta_dict,
            structure_tp_cfg,
        )

        st_cfg = structure_tp_cfg(config)
        if st_cfg.enabled:
            # Prefer pre-resolved daily structure (live fetch); else derive from OHLCV.
            struct_px = signal.get("structure_max_close")
            if struct_px is not None:
                try:
                    struct_px = float(struct_px)
                except (TypeError, ValueError):
                    struct_px = None
            if struct_px is None or struct_px <= 0:
                struct_px = prior_nday_max_close_from_ohlcv(
                    df,
                    lookback_days=st_cfg.lookback_days,
                    asof=signal.get("timestamp") or signal.get("entry_timestamp"),
                )
            st_res = apply_structure_tp_to_prices(
                config=config,
                side=str(signal.get("side") or "long"),
                entry_price=float(fill_price),
                take_profit=float(signal["take_profit"]),
                structure_max_close=struct_px,
            )
            signal["structure_tp"] = structure_meta_dict(st_res)
            if st_res.action == "block":
                signal["structure_tp_block"] = True
                signal["structure_tp_block_reason"] = st_res.reason
                if logger:
                    logger.info(
                        "Structure TP block %s entry=%.2f geo_tp=%.2f structure=%.2f room=%.2f%%",
                        signal.get("symbol"),
                        float(fill_price),
                        float(sl_tp["take_profit"]),
                        float(struct_px or 0),
                        100.0 * float(st_res.room_pct or 0),
                    )
                return None, capital, None, False
            if st_res.action == "clamp" and st_res.take_profit is not None:
                signal["take_profit"] = float(st_res.take_profit)
                if logger:
                    logger.info(
                        "Structure TP clamp %s entry=%.2f geo_tp=%.2f -> tp=%.2f structure=%.2f",
                        signal.get("symbol"),
                        float(fill_price),
                        float(sl_tp["take_profit"]),
                        float(st_res.take_profit),
                        float(struct_px or 0),
                    )
    except Exception as st_err:
        if logger:
            logger.debug("Structure TP skip (non-fatal): %s", st_err)

    # Check anti-martingale first (before creating new position)
    am_result = check_and_apply_anti_martingale(
        signal=signal,
        open_positions=open_positions,
        fill_price=fill_price,
        config=config,
        logger=logger,
    )

    if am_result:
        # Scaled into existing position
        add_size = am_result['add_size']
        for pos_entry in open_positions:
            existing_pos = pos_entry['position']
            existing_trade = pos_entry['trade']
            signal_side = signal.get('side', 'LONG').upper()
            if (existing_pos.side == 'long' and signal_side == 'LONG') or \
               (existing_pos.side == 'short' and signal_side == 'SHORT'):
                existing_pos.size += add_size
                existing_trade['anti_martingale_adds'] = am_result['new_add_count']
                existing_trade['total_exposure'] = am_result['total_exposure']
                if logger:
                    logger.info(f"Anti-Martingale: Scaled into existing {signal_side} position, add #{am_result['new_add_count']}, total size now {existing_pos.size:.6f}")
                break
        return None, capital, None, True  # Signal to skip new position creation

    # Position sizing via Kelly
    from trading_bot.strategies.kelly_position_sizer import KellyPositionSizer, KellyConfig
    from trading_bot.strategies.helpers.regime_utils import normalize_regime_key_for_sizing

    # Use the passed kelly_config (preferred, has real regime multipliers).
    # Fall back to a bare KellyConfig() only for non-backtester call sites.
    if kelly_config is None:
        kelly_config = KellyConfig()

    # Use canonical normalizer so we always pass a clean key that exists in the multipliers
    regime_key = normalize_regime_key_for_sizing(regime)

    # Use max risk pct for position sizing to ensure meaningful trade sizes
    # This fixes the issue of $200 positions (2% of $10k) being too small
    kelly_fraction = config.POSITION_MAX_RISK_PCT

    position_value = calculate_kelly_position_size_with_sizer(
        kelly_fraction=kelly_fraction,
        account_balance=capital,
        regime=regime_key,
        kelly_config=kelly_config,
        min_position_pct=kelly_config.min_position_pct,
        max_position_pct=kelly_config.max_position_pct,
    )
    position_size = position_value / fill_price
    signal['size'] = position_size

    # DCA ladder
    ladder_entries = create_dca_ladder_entries(
        signal=signal,
        config=config.to_dict() if hasattr(config, 'to_dict') else config,
        account_balance=capital,
        logger=logger,
    )

    if len(ladder_entries) > 1:
        total_size = sum(e['size'] for e in ladder_entries)
        weighted_price = sum(e['price'] * e['size'] for e in ladder_entries) / total_size if total_size > 0 else fill_price
        fill_price = weighted_price
        position_size = total_size
        signal['size'] = position_size
        if logger:
            logger.info(f"DCA ladder: {len(ladder_entries)} tranches, avg entry ${fill_price:.2f}, total size {position_size:.6f}")

    # Execute signal to create position
    position, capital, trade = execute_signal(
        signal=Signal.from_dict(signal),
        fill_price=fill_price,
        fee_rate=commission,
        leverage=1.0,
        initial_balance=capital
    )

    from trading_bot.funding import init_trade_funding_fields

    init_trade_funding_fields(trade, signal.get("timestamp"))

    # Ensure SL/TP survive on trade dict (execute_signal may omit them).
    if signal.get("stop_loss") is not None:
        trade["stop_loss"] = float(signal["stop_loss"])
        if getattr(position, "stop_loss", None) is None:
            position.set_stop_loss(float(signal["stop_loss"]))
    if signal.get("take_profit") is not None:
        trade["take_profit"] = float(signal["take_profit"])
        if getattr(position, "take_profit", None) is None:
            position.set_take_profit(float(signal["take_profit"]))
        else:
            # Keep position in sync after structure clamp.
            position.set_take_profit(float(signal["take_profit"]))

    # Initialize anti-martingale tracking
    trade['anti_martingale_adds'] = 0

    # Add regime to trade for reporting (store *canonical* name for clean downstream reporting/CSV/analysis)
    # Prefer HMM label if available on the signal (from rich/layer at decision time).
    hmm_label = signal.get('layer_hmm_label') or signal.get('hmm_regime_label')
    if hmm_label is not None and not (isinstance(hmm_label, float) and pd.isna(hmm_label)):
        try:
            canon = map_hmm_label_to_regime(hmm_label)
            trade['regime'] = {'regime': canon}
        except Exception:
            canon = normalize_regime_key_for_sizing(regime)
            trade['regime'] = {'regime': canon} if isinstance(regime, (str, int, float, dict)) else {'regime': 'unknown'}
    elif isinstance(regime, dict):
        raw = regime.get('regime')
        canon = normalize_regime_key_for_sizing(raw) if raw is not None else 'unknown'
        trade['regime'] = {**regime, 'regime': canon}  # preserve other keys like vol/trend if present
    else:
        canon = normalize_regime_key_for_sizing(regime)
        trade['regime'] = {'regime': canon}

    # Capture originating strategy for observability and future diagnostics
    # (signals from vectorized_runner / strategy_manager carry 'strategy_name' or 'strategy')
    strat = signal.get('strategy_name') or signal.get('strategy') or signal.get('signal_type') or 'unknown'
    trade['strategy'] = strat
    # Maintain backward compat with existing CSV exports that use 'signal_type'
    trade['signal_type'] = strat

    if isinstance(signal.get("structure_tp"), dict):
        trade["structure_tp"] = signal["structure_tp"]
    if signal.get("structure_max_close") is not None:
        trade["structure_max_close"] = signal.get("structure_max_close")

    # Propagate decision-time layer/rich info from signal (set by intelligence_layer using rich at signal ts)
    # so final trade records reflect exactly what the Layer saw for its soft decision (hmm, regime, mq, reason, size_mult).
    # This resolves the order-of-operations mismatch where runner regime vs. rich_state at layer may differ,
    # allowing post-analysis to see if "bad" bucket was used at decision for trades that ended up bad.
    for k in [
        'intelligence_adjusted_confidence', 'intelligence_size_multiplier', 'intelligence_reason',
        'intelligence_rich_state_used',
        'layer_hmm_label', 'layer_regime', 'layer_market_quality_score', 'layer_mq',
        'refinement_reasons',  # upstream stoch prototype (Opt1/Opt2) audit tags from signal gen
        'exit_intelligence_reason', 'exit_sl_mult', 'exit_tp_mult',
        'dynamic_ensemble_mult', 'dynamic_ensemble_reason',  # regime-adaptive ensemble / dyn soft selector (top-level IL meta, 5y table driven)
    ]:
        if k in signal and signal[k] is not None:
            trade[k] = signal[k]

    freeze_trailing_params_on_trade(trade, config, trade.get("regime"))

    return position, capital, trade, False


def check_exits_for_signal(
    open_positions: List[Dict],
    signal: Dict,
    use_regime_adaptation: bool,
    check_protective_stops_per_candle: bool,
    trailing_stop_params: Dict,
    exit_on_opposite_signal: bool,
    max_hold_hours: float = 0.0,
    regime_max_hold_hours: Optional[Dict[str, float]] = None,
    research_bear_chop_sleeve: Optional[Dict[str, Any]] = None,
) -> List[Dict]:
    """
    Check exit conditions for all open positions based on current signal.

    Returns list of exit info dicts for positions that should exit.

    Args:
        open_positions: List of {'position': Position, 'trade': dict}
        signal: Current signal dict
        use_regime_adaptation: Whether to use regime-aware exits
        check_protective_stops_per_candle: Check stops every candle
        trailing_stop_params: Dict with trailing_stop_*_pct keys
        exit_on_opposite_signal: Exit on opposite signal

    Returns:
        List of exit info dicts with position, trade, exit_price, exit_reason, capital
    """
    exit_infos = []

    for pos_entry in open_positions:
        open_position = pos_entry['position']
        open_trade = pos_entry['trade']
        base_exit_price = signal['price']
        regime = signal.get('regime', {})
        hold_limit = resolve_max_hold_hours_for_trade(
            open_trade, max_hold_hours, regime_max_hold_hours
        )

        per_trade_trailing = trailing_params_from_trade(
            open_trade,
            fallback_activation_pct=trailing_stop_params.get("activation_pct", 1.0),
            fallback_trail_distance_pct=trailing_stop_params.get("trail_distance_pct", 2.0),
            fallback_max_trail_distance_pct=trailing_stop_params.get("max_trail_distance_pct"),
            fallback_enabled=bool(trailing_stop_params.get("enabled", False)),
        )

        # Intrabar extremes when present (live OHLCV last bar / backtest candle).
        # Without these, harness mark-to-market only probes last/mid — TP wicks miss.
        bar_high = signal.get("bar_high")
        if bar_high is None:
            bar_high = signal.get("high")
        bar_low = signal.get("bar_low")
        if bar_low is None:
            bar_low = signal.get("low")
        try:
            bar_high = float(bar_high) if bar_high is not None else None
        except (TypeError, ValueError):
            bar_high = None
        try:
            bar_low = float(bar_low) if bar_low is not None else None
        except (TypeError, ValueError):
            bar_low = None

        exit_result = check_exit_conditions_for_position(
            position=open_position,
            trade=open_trade,
            signal_price=base_exit_price,
            regime=regime,
            use_regime_adaptation=use_regime_adaptation,
            check_protective_stops_per_candle=check_protective_stops_per_candle,
            trailing_stop_trail_distance_pct=per_trade_trailing.trail_distance_pct,
            trailing_stop_activation_pct=per_trade_trailing.activation_pct,
            trailing_stop_max_trail_distance_pct=per_trade_trailing.max_trail_distance_pct,
            trailing_stop_enabled=per_trade_trailing.enabled,
            exit_on_opposite_signal=exit_on_opposite_signal,
            signal_side=signal.get('side'),
            bar_high=bar_high,
            bar_low=bar_low,
            max_hold_hours=hold_limit,
            current_timestamp=signal.get("timestamp"),
            research_bear_chop_sleeve=research_bear_chop_sleeve,
        )

        if exit_result:
            exit_infos.append({
                'position': exit_result['position'],
                'trade': exit_result['trade'],
                'exit_price': exit_result['exit_price'],
                'exit_reason': exit_result['exit_reason'],
                'capital': 0,  # Will be set by caller
            })

    return exit_infos


def enrich_trade_with_entry_context(
    trade: dict,
    signal: dict,
    df: "pd.DataFrame",
    fill_price: float,
) -> dict:
    """
    Enrich the newly created trade with entry-time context (prior candle, adverse momentum,
    entry_atr, volume surge, lags, atr-norm) + 'entry_context' dict.

    Called for best-state volume + rich paths (gated previously only on DETAILED_EXPORT for
    extra smc etc; now default-on via ATTACH_ENTRY_CONTEXT or detailed, because cheap/safe
    and powers IL/dyn/v2/upstream soft + richer 5y tables). Fully defensive (no raise, sensible
    defaults on miss/NaN/error). Complements rich_state join (mq/hyp/qc/hmm from Batch2).
    """
    import pandas as pd

    ctx: dict = {}

    try:
        ts = signal.get("timestamp")
        pos = None
        if ts is not None and isinstance(df, pd.DataFrame) and len(df) > 0:
            # Normalize timestamp lookup: exact fast path, else iloc nearest (defensive for volume path / passthrough / i+1 ts in retrace / tz/precision diffs)
            if "timestamp" in df.columns:
                try:
                    ts_norm = pd.Timestamp(ts)
                    ts_ser = pd.to_datetime(df["timestamp"])
                    exact_mask = (ts_ser == ts_norm)
                    if exact_mask.any():
                        pos = int(exact_mask.values.argmax())
                    else:
                        diffs = (ts_ser - ts_norm).abs()
                        pos = int(diffs.values.argmin())
                except Exception:
                    pos = None
            if pos is None:
                try:
                    if ts in getattr(df, "index", []):
                        locs = df.index.get_indexer([ts])
                        if len(locs) > 0 and locs[0] >= 0:
                            pos = int(locs[0])
                except Exception:
                    pos = None
            if pos is None and len(df) > 0:
                pos = len(df) - 1  # fallback (volume/passthrough edge)

            if pos is not None and 0 <= pos < len(df):
                # entry_atr (always populate, even if no col or na — for volume/passthrough)
                if "atr" in df.columns:
                    try:
                        atr_val = df["atr"].iloc[pos]
                        if pd.notna(atr_val):
                            ctx["entry_atr"] = float(atr_val)
                    except Exception:
                        pass
                if "entry_atr" not in ctx:
                    ctx["entry_atr"] = None
                trade["entry_atr"] = ctx["entry_atr"]

                # Prior candle + enhanced features (iloc always; multi-prior, volume surge, atr-norm adverse)
                if pos > 0:
                    try:
                        prev = df.iloc[pos - 1]
                        curr = df.iloc[pos]
                        prev_ret = 0.0
                        if "close" in df.columns and "open" in df.columns:
                            o = prev.get("open")
                            c = prev.get("close")
                            if o:
                                prev_ret = (c - o) / o
                            ctx["prior_candle_return"] = round(float(prev_ret), 6)
                        else:
                            ctx["prior_candle_return"] = 0.0

                        # prior return over multiple lags (for richer volume path analysis / v2/Layer)
                        for lag in [2, 3]:
                            if pos >= lag:
                                pbar = df.iloc[pos - lag]
                                if "close" in df.columns and "open" in df.columns:
                                    oo = pbar.get("open")
                                    cc = pbar.get("close")
                                    if oo:
                                        pret = (cc - oo) / oo
                                        ctx[f"prior_candle_return_lag{lag}"] = round(float(pret), 6)

                        if "volume" in df.columns:
                            try:
                                if pos > 1:
                                    prev2_vol = df.iloc[pos - 2]["volume"]
                                    if prev2_vol:
                                        ratio = float(prev["volume"] / prev2_vol)
                                        ctx["prior_volume_ratio"] = round(ratio, 3)
                                # volume surge (new for volume path rich features)
                                if pos >= 5:
                                    m = float(df["volume"].iloc[pos-5:pos].mean() or 0)
                                    if m > 0:
                                        surge = float(df["volume"].iloc[pos] / m)
                                        ctx["volume_surge"] = round(surge, 3)
                            except Exception:
                                pass

                        # adverse_momentum (always) + normalized by ATR if avail (for rich/v2)
                        side = str(signal.get("side", "")).upper()
                        prev_ret = ctx.get("prior_candle_return", 0.0)
                        adverse = False
                        try:
                            if side == "LONG":
                                if prev_ret < -0.003:
                                    adverse = True
                                elif fill_price and prev.get("close") and (prev["close"] - fill_price) / fill_price < -0.002:
                                    adverse = True
                            elif side == "SHORT":
                                if prev_ret > 0.003:
                                    adverse = True
                                elif fill_price and prev.get("close") and (fill_price - prev["close"]) / prev["close"] < -0.002:
                                    adverse = True
                        except Exception:
                            pass
                        ctx["adverse_momentum"] = adverse

                        atr = ctx.get("entry_atr")
                        if atr and atr > 0 and prev_ret is not None and "close" in df.columns:
                            try:
                                cl = float(curr.get("close") or df["close"].iloc[pos])
                                if cl > 0:
                                    atr_norm = float(prev_ret) / (atr / cl)
                                    ctx["adverse_momentum_atr_norm"] = round(atr_norm, 4)
                            except Exception:
                                pass
                    except Exception:
                        pass
                else:
                    ctx["prior_candle_return"] = 0.0
                    ctx["adverse_momentum"] = False
                    if "entry_atr" not in ctx:
                        ctx["entry_atr"] = None
    except Exception:
        # Swallow everything — diagnostics must never break a run
        pass

    # Always populate core fields (prior_candle_return, adverse_momentum, entry_atr) even in volume/passthrough / miss / no ts / error path
    if "prior_candle_return" not in ctx:
        ctx["prior_candle_return"] = 0.0
    if "adverse_momentum" not in ctx:
        ctx["adverse_momentum"] = False
    if "entry_atr" not in ctx:
        ctx["entry_atr"] = None
    # Promote cores to top-level trade for csv/audit/rich (matches prior intent + NaN reduction in volume path)
    trade["prior_candle_return"] = ctx["prior_candle_return"]
    trade["adverse_momentum"] = ctx["adverse_momentum"]
    trade["entry_atr"] = ctx.get("entry_atr")
    trade["entry_context"] = ctx
    return trade


def _resolve_signal_regime_key_for_blacklist(s: Dict) -> str:
    """Resolve canonical regime for blacklist matching.

    Prefer explicit regime string/dict, then HMM label mapping. Trade records
    ultimately use HMM→regime when present (create_new_position_from_signal);
    matching that here closes leaks when signal['regime'] is wrong/default.
    """
    regime = s.get("regime", {})
    if isinstance(regime, dict):
        key = regime.get("regime") or regime.get("label") or regime.get("name") or ""
    else:
        key = regime if regime is not None else ""
    key = str(key or "").strip().lower().replace(" ", "_")
    if key and key not in ("unknown", "none", "nan", ""):
        # If signal regime is already canonical, keep it — but when HMM is present
        # and would disagree, prefer HMM (matches trade labeling).
        hmm = s.get("layer_hmm_label")
        if hmm is None:
            hmm = s.get("hmm_regime_label")
        if hmm is not None and not (isinstance(hmm, float) and pd.isna(hmm)):
            try:
                return str(map_hmm_label_to_regime(hmm)).strip().lower().replace(" ", "_")
            except Exception:
                return key
        return key
    hmm = s.get("layer_hmm_label")
    if hmm is None:
        hmm = s.get("hmm_regime_label")
    if hmm is not None and not (isinstance(hmm, float) and pd.isna(hmm)):
        try:
            return str(map_hmm_label_to_regime(hmm)).strip().lower().replace(" ", "_")
        except Exception:
            pass
    return key


def filter_signals_by_regime_strategy_blacklist(signals, blacklist):
    """
    Minimal entry-quality lever: drop signals from blacklisted strategies
    inside specific regimes only.

    Args:
        signals: list of signal dicts (must have 'strategy_name' and 'regime'
                 and/or hmm_regime_label / layer_hmm_label)
        blacklist: dict like {"bear_chop": ["stochastic"], "low_vol_ranging": ["stochastic"]}

    Returns:
        Filtered list of signals (safe no-op if blacklist empty or missing keys).
    """
    if not blacklist:
        return signals

    # Normalize blacklist keys once
    bl_norm = {
        str(k).strip().lower().replace(" ", "_"): list(v or [])
        for k, v in blacklist.items()
    }

    filtered = []
    for s in signals:
        try:
            regime_key = _resolve_signal_regime_key_for_blacklist(s)
            strat = s.get("strategy_name") or s.get("signal_type", "")
            blocked = bl_norm.get(regime_key) or []
            if strat in blocked:
                continue
            filtered.append(s)
        except Exception:
            # Never drop a signal because of a bad blacklist entry
            filtered.append(s)
    return filtered


def _normalize_side_for_blacklist(side: Any) -> str:
    s = str(side or "").strip().upper()
    if s in ("SHORT", "SELL", "S"):
        return "SHORT"
    if s in ("LONG", "BUY", "B"):
        return "LONG"
    return s


def filter_signals_by_regime_side_blacklist(signals, side_blacklist):
    """Drop signals by regime × side (entry-quality lever for micro entry research).

    Args:
        signals: list of signal dicts
        side_blacklist: dict like {"low_vol_ranging": ["SHORT"], "bear_trend": ["SHORT"]}

    Returns:
        Filtered list (safe no-op if empty).
    """
    if not side_blacklist:
        return signals

    bl_norm = {
        str(k).strip().lower().replace(" ", "_"): {
            _normalize_side_for_blacklist(x) for x in (v or [])
        }
        for k, v in side_blacklist.items()
    }

    filtered = []
    for s in signals:
        try:
            regime_key = _resolve_signal_regime_key_for_blacklist(s)
            side = _normalize_side_for_blacklist(s.get("side"))
            blocked = bl_norm.get(regime_key) or set()
            if side in blocked:
                continue
            filtered.append(s)
        except Exception:
            filtered.append(s)
    return filtered


# =============================================================================
# BATCH 2 RICH CONTEXT (unification — 2026-06-01)
# =============================================================================
# Thin delegators providing the stable public API.
#
# All historical callers import from here:
#   from trading_bot.execution_helpers import (
#       compute_batch2_exit_context,
#       compute_batch2_market_context,
#       compute_batch2_composite_conviction,
#   )
#
# Real implementations live in trading_bot/strategies/helpers/batch2_rich.py
# (extracted from shadow.py _compute_* for single source of truth across
#  Intelligence Layer, per-candle generators, reference data, and shadow).
#
# Reversible: delete this entire section + the batch2_rich.py file;
#             callers will see NameError until old logic is restored.
# No "stub": True markers — these now always return rich non-stub dicts.
# =============================================================================

from trading_bot.strategies.helpers.batch2_rich import (
    compute_batch2_exit_context as _batch2_exit,
    compute_batch2_market_context as _batch2_market,
    compute_batch2_composite_conviction as _batch2_conviction,
)


def compute_batch2_exit_context(df_window, regime_name, context=None, side="LONG"):
    """Delegator to canonical Batch 2 exit context (post-unification).

    Full docs + logic: see trading_bot/strategies/helpers/batch2_rich.py
    (origin: shadow.py _compute_exit_context).
    """
    return _batch2_exit(df_window, regime_name, context=context, side=side)


def compute_batch2_market_context(df_window, regime_name=None, context=None):
    """Delegator to canonical Batch 2 market context (post-unification).

    Full docs + logic: see trading_bot/strategies/helpers/batch2_rich.py
    (origin: shadow.py _compute_market_context).
    """
    return _batch2_market(df_window, regime_name, context=context)


def compute_batch2_composite_conviction(state_row, regime_name=None, hyp_long=None, hyp_short=None, context=None):
    """Delegator to canonical Batch 2 composite conviction (post-unification).

    Full docs + logic: see trading_bot/strategies/helpers/batch2_rich.py
    (origin: shadow.py _compute_composite_conviction).
    Param names kept identical to historical stub for zero caller changes.
    """
    return _batch2_conviction(state_row, regime_name, hyp_long, hyp_short, context)

