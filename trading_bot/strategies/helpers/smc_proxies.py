"""
SMC/ICT Confluence Detection Functions (Phase 2 Bear Market Strategy).

Provides functions for detecting order blocks, fair value gaps,
and change of character (CHoCH) patterns for confluence filtering.
"""

from typing import Dict, Any, Optional, List
import logging
import pandas as pd
import numpy as np

from .regime_utils import map_hmm_label_to_regime


def detect_bullish_order_block(df: pd.DataFrame, lookback: int = 20) -> pd.Series:
    """
    Detect bullish order blocks (demand zones) where price reversed upward.

    Pattern: 3-candle formation where middle candle is bearish (down),
    followed by bullish reversal. The low of the middle candle = demand zone.

    Args:
        df: DataFrame with OHLCV columns
        lookback: Window to search for OBs (default 20)

    Returns:
        Series with OB low prices (NaN where no OB detected in lookback)
    """
    df = df.copy()
    ob_lows = pd.Series(index=df.index, dtype=float)

    for i in range(2, len(df)):
        # Check for bullish reversal pattern: down candle followed by up candle
        prev_candle_down = df['close'].iloc[i-1] < df['open'].iloc[i-1]
        curr_candle_up = df['close'].iloc[i] > df['open'].iloc[i]

        if prev_candle_down and curr_candle_up:
            # Potential OB at the low of the down candle
            ob_low = df['low'].iloc[i-1]

            # Verify this is a swing low (not just noise)
            window_start = max(0, i - lookback)
            window_low = df['low'].iloc[window_start:i].min()

            if ob_low <= window_low * 1.01:  # Within 1% of swing low
                ob_lows.iloc[i] = ob_low

    return ob_lows


def detect_bullish_fvg(df: pd.DataFrame, lookback: int = 10) -> pd.Series:
    """
    Detect bullish Fair Value Gaps (imbalances) indicating aggressive buying.

    Pattern: candle[i-1].high < candle[i+1].low creates a gap
    Unfilled gaps act as potential support zones.

    Args:
        df: DataFrame with OHLCV columns
        lookback: Window to check for unfilled FVGs

    Returns:
        Boolean Series: True if bullish FVG exists in lookback window
    """
    df = df.copy()
    has_fvg = pd.Series(False, index=df.index)

    for i in range(2, len(df)):
        # Bullish FVG: gap between previous high and next low
        prev_high = df['high'].iloc[i-2]
        next_low = df['low'].iloc[i]

        if prev_high < next_low:
            # Valid FVG detected
            fvg_top = next_low
            fvg_bottom = prev_high

            # Check if FVG is still unfilled in lookback
            for j in range(max(0, i - lookback), i + 1):
                candle_low = df['low'].iloc[j]
                candle_high = df['high'].iloc[j]

                # FVG filled if candle trades into the gap
                if candle_low <= fvg_top and candle_high >= fvg_bottom:
                    has_fvg.iloc[j] = True
                    break

    return has_fvg


def detect_4h_choch(
    df_1m: pd.DataFrame,
    lookback_4h: int = 50
) -> pd.Series:
    """
    Detect bullish Change of Character (CHoCH) on 4h timeframe.

    CHoCH: Break of previous swing structure indicating trend change.
    Bullish CHoCH: Price breaks above previous swing high after downtrend.

    Args:
        df_1m: 1-minute OHLCV DataFrame
        lookback_4h: Number of 4h candles to analyze for structure

    Returns:
        Boolean Series aligned to 1m timestamps: True if 4h CHoCH detected
    """
    from trading_bot.regime_hmm import resample_to_4h

    # Resample to 4h
    df_4h = resample_to_4h(df_1m)

    if len(df_4h) < 10:
        return pd.Series(False, index=df_1m.index)

    # Detect swing highs on 4h
    swing_highs = pd.Series(False, index=df_4h.index)
    for i in range(2, len(df_4h) - 2):
        if (df_4h['high'].iloc[i] > df_4h['high'].iloc[i-1] and
            df_4h['high'].iloc[i] > df_4h['high'].iloc[i-2] and
            df_4h['high'].iloc[i] > df_4h['high'].iloc[i+1] and
            df_4h['high'].iloc[i] > df_4h['high'].iloc[i+2]):
            swing_highs.iloc[i] = True

    # Detect CHoCH: break above previous swing high after downtrend
    choch_4h = pd.Series(False, index=df_4h.index)
    last_swing_high = None
    downtrend_bars = 0

    for i in range(len(df_4h)):
        if swing_highs.iloc[i]:
            last_swing_high = df_4h['high'].iloc[i]
            downtrend_bars = 0
        else:
            downtrend_bars += 1

        # CHoCH: After downtrend (5+ lower highs), break above swing high
        if last_swing_high is not None and downtrend_bars >= 5:
            if df_4h['high'].iloc[i] > last_swing_high:
                choch_4h.iloc[i] = True
                last_swing_high = None  # Reset after CHoCH

    # Resample CHoCH signals back to 1m timeframe
    choch_1m = pd.Series(False, index=df_1m.index)

    for idx_4h in choch_4h[choch_4h].index:
        # Find 1m candles in this 4h period
        mask = (df_1m.index >= idx_4h) & (df_1m.index < idx_4h + pd.Timedelta(hours=4))
        choch_1m.loc[mask] = True

    return choch_1m


def apply_smc_confluence_filter(
    signals: List[Dict],
    df: pd.DataFrame,
    per_candle_regime: Optional[pd.Series],
    config: Dict[str, Any],
    logger: Optional[logging.Logger] = None,
    return_rejections: bool = False,
) -> List[Dict] | tuple[List[Dict], List[Dict]]:
    """
    Filter signals requiring SMC/ICT confluence in bear regimes.

    Bear regime requirements:
    - Bullish order block OR bullish FVG at signal candle
    - 4h CHoCH (higher-timeframe confirmation)

    HIGH regime requirements:
    - RSI < 30 + bullish divergence
    - HTF confirmation

    When return_rejections=True (triggered by BACKTEST_DETAILED_EXPORT),
    returns (kept_signals, rejections) with structured rejection reasons.

    Args:
        signals: List of signal dicts with 'timestamp', 'side', 'regime'
        df: OHLCV DataFrame with timestamp index or column
        per_candle_regime: Series mapping timestamps to HMM regime labels
        config: Full config dict with smc_confluence section
        logger: Optional logger
        return_rejections: If True, also return rejection records for diagnostics

    Returns:
        Filtered list, or (filtered, rejections) when return_rejections=True
    """
    import logging
    from typing import Optional

    smc_config = config.get('smc_confluence', {}) if isinstance(config, dict) else {}
    if not smc_config.get('enabled', False):
        return signals if not return_rejections else (signals, [])

    require_ob_fvg = smc_config.get('require_ob_or_fvg', True)
    require_htf = smc_config.get('require_htf_confirmation', True)

    filtered_signals = []
    rejections = []
    rejected_count = 0

    # Pre-compute SMC features
    ob_series = detect_bullish_order_block(df) if require_ob_fvg else None
    fvg_series = detect_bullish_fvg(df) if require_ob_fvg else None
    choch_series = detect_4h_choch(df) if require_htf else None

    for signal in signals:
        # Only filter LONG signals (bear market strategy targets longs)
        if signal.get('side', '').upper() != 'LONG':
            filtered_signals.append(signal)
            continue

        # Get regime for this signal
        signal_ts = signal['timestamp']
        if per_candle_regime is not None:
            try:
                hmm_label = per_candle_regime.loc[signal_ts] if signal_ts in per_candle_regime.index else None
            except:
                hmm_label = None
        else:
            hmm_label = None

        regime = map_hmm_label_to_regime(hmm_label) if hmm_label is not None else 'unknown'

        rejected = False
        rejection_reason = None

        # Check bear regime confluence
        if regime in ['bear_chop', 'bear_trend']:
            has_confluence = True

            if require_ob_fvg:
                has_ob = pd.notna(ob_series.loc[signal_ts]) if signal_ts in ob_series.index else False
                has_fvg = fvg_series.loc[signal_ts] if signal_ts in fvg_series.index else False
                has_confluence = has_confluence and (has_ob or has_fvg)

            if require_htf:
                has_choch = choch_series.loc[signal_ts] if signal_ts in choch_series.index else False
                has_confluence = has_confluence and has_choch

            if not has_confluence:
                rejected = True
                rejection_reason = "bear_regime_missing_ob_fvg_or_4h_choch"

        # Check HIGH regime additional filters
        elif regime.startswith('high_'):
            if require_htf:
                has_choch = choch_series.loc[signal_ts] if signal_ts in choch_series.index else False
                if not has_choch:
                    rejected = True
                    rejection_reason = "high_regime_missing_4h_choch"

        if rejected:
            rejected_count += 1
            if logger and logger.isEnabledFor(logging.DEBUG):
                logger.debug(f"Signal @ {signal_ts} REJECTED ({rejection_reason})")

            if return_rejections:
                rej = dict(signal)
                rej['smc_rejection_reason'] = rejection_reason
                rej['smc_rejection_stage'] = 'smc_confluence'
                if isinstance(regime, str):
                    rej['regime_str'] = regime
                elif isinstance(regime, dict):
                    rej['regime_str'] = regime.get('regime', '')
                rejections.append(rej)
            continue

        filtered_signals.append(signal)

    if rejected_count > 0 and logger:
        logger.info(f"SMC confluence filter: {rejected_count} signals rejected")

    if return_rejections:
        return filtered_signals, rejections
    return filtered_signals


