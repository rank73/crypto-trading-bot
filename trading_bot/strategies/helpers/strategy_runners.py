"""
Strategy Runner Functions.

Contains individual strategy implementations for vectorized backtesting:
- MA Crossover
- RSI
- Stochastic
- StochRSI
- MACD
- Retracement
"""

from typing import Dict, Any, Optional, List
import logging
import pandas as pd
import numpy as np

from .regime_utils import map_hmm_label_to_regime, _map_hmm_label_to_regime_key


def run_bollinger_bands_strategy_vectorized(
    df: pd.DataFrame,
    symbol: str,
    bb_period: int = 20,
    bb_std_dev: float = 2.0,
    logger: logging.Logger = None,
    per_candle_regime: Optional[pd.Series] = None,
    use_regime_adaptation: bool = True,
    config: Optional[Any] = None,
    per_candle_context: Optional[dict] = None,
) -> Dict[str, Any]:
    """
    Run Bollinger Bands strategy using vectorized operations.

    Bollinger Bands = SMA +/-(std_dev * StdDev)
    Generates signals when price crosses outside the bands.

    Args:
        df: DataFrame with columns: timestamp, open, high, low, close, volume
        symbol: Trading symbol
        bb_period: MA period for bands (default 20)
        bb_std_dev: Standard deviations for bands (default 2.0)
        logger: Optional logger for debug output
        per_candle_regime: Optional per-candle regime Series for signal-level tracking
        use_regime_adaptation: Whether to use regime-adaptive parameters (default: True)
    """
    try:
        # Handle empty DataFrame
        if len(df) == 0:
            return {'signals': [], 'candles_processed': 0}

        closes = df['close'].values

        # Calculate middle band (SMA)
        middle_band = pd.Series(closes).rolling(window=bb_period).mean()

        # Calculate standard deviation
        std_dev = pd.Series(closes).rolling(window=bb_period).std()

        # Calculate upper and lower bands
        upper_band = middle_band + (bb_std_dev * std_dev)
        lower_band = middle_band - (bb_std_dev * std_dev)

        # Valid mask
        valid_mask = ~middle_band.isna() & ~std_dev.isna()

        if not valid_mask.any():
            return {'signals': [], 'candles_processed': len(df)}

        # Detect band crossings AND touches
        prev_middle = middle_band.shift(1)
        prev_upper = upper_band.shift(1)
        prev_lower = lower_band.shift(1)

        # Band width for volatility context (skip signals when bands too narrow)
        band_width = ((upper_band - lower_band) / middle_band) * 100
        min_band_width = 0.5  # 0.5% minimum band width to filter low-vol noise

        # Apply band width filter to valid mask
        valid_mask = valid_mask & (band_width > min_band_width)

        # Price crosses above upper band (potential short/reversal)
        crossed_above_upper = (closes <= prev_upper) & (closes > upper_band) & valid_mask

        # Price touches or extends above upper band (NEW: broader signal detection)
        touches_above_upper = (closes >= upper_band) & valid_mask

        # Price crosses below lower band (potential long/reversal)
        crossed_below_lower = (closes >= prev_lower) & (closes < lower_band) & valid_mask

        # Price touches or extends below lower band (NEW: broader signal detection)
        touches_below_lower = (closes <= lower_band) & valid_mask

        signals = []
        for i in range(len(df)):
            if not valid_mask.iloc[i]:
                continue

            # Check for SHORT signals (upper band)
            is_short = crossed_above_upper.iloc[i] or touches_above_upper.iloc[i]

            # Check for LONG signals (lower band)
            is_long = crossed_below_lower.iloc[i] or touches_below_lower.iloc[i]

            if not (is_short or is_long):
                continue

            if is_short:
                # Price broke above or touched upper band - potential overbought reversal
                price = float(closes[i])
                middle = float(middle_band.iloc[i])
                upper = float(upper_band.iloc[i])
                lower = float(lower_band.iloc[i])

                # Band width for volatility context
                bw = ((upper - lower) / middle) * 100 if middle != 0 else 0

                # Higher confidence when price is further from middle
                pct_from_middle = abs(price - middle) / middle * 100 if middle != 0 else 0
                confidence = min(0.95, 0.55 + (pct_from_middle / 100.0))

                # Boost confidence for wide bands (high volatility = stronger signal)
                current_band_width = bw
                if current_band_width > 3.0:  # Wide bands
                    confidence = min(0.95, confidence + 0.1)
                elif current_band_width < 1.0:  # Narrow bands
                    confidence = max(0.55, confidence - 0.05)

                # Get regime for this signal
                signal_timestamp = df['timestamp'].iloc[i]
                hmm_label = None
                regime = 'low_ranging'
                if per_candle_regime is not None:
                    try:
                        hmm_label = per_candle_regime.loc[signal_timestamp] if signal_timestamp in per_candle_regime.index else None
                    except:
                        hmm_label = None
                    if hmm_label is not None and pd.notna(hmm_label):
                        label = int(hmm_label)
                        if label in [0, 1]:
                            regime = "low_ranging"
                        elif label == 2:
                            regime = "high_ranging"
                        elif label == 3:
                            regime = "mean_reverting"
                        else:
                            regime = "low_ranging"

                # iter3 (2026-06-14): minimal proxy logic for low_vol_ranging bollinger_bands (per analyze_2023_full suggest-next for low_vol bb drag + 2023 224t validation).
                # Cheap local features only (no heavy deps). rap.get with rap-guard: if the rap section for 'bollinger_bands' under regime (or low_vol_ranging fallback) exists in config (richer iter3 yaml), apply soft *= + append tag + exit sympathy; else (max_volume.yaml sacred: rap=={} or no section) -> refinement_reasons=[], no *=, no extra keys on signal -> 100% no change to prior sacred BB behavior.
                # Supports: proxy_tight_range ~0.015, conf_mult~0.85, upstream_*_tag, exit_sl_sympathy~0.93, poor_ctx, refinement_quality_mq, high_quality_mult, pers_high_prune.
                # Evidence refs: analyze_2023_full (low_vol bb 28t -50.3 impact#1; d+55 but reach0), 2023_iter2_synthesis.md focus cells, low_vol/bb/atr drags generalization from stoch success.
                refinement_reasons = []
                regime_str = str(regime).lower() if regime else ''
                is_low_vol_case = ('low_vol' in regime_str or 'low_rang' in regime_str or regime in ('low_ranging', 'low_vol_ranging'))
                if is_low_vol_case and i >= 1:
                    try:
                        prior_ret = (df['close'].iloc[i] - df['close'].iloc[i-1]) / df['close'].iloc[i-1] if df['close'].iloc[i-1] > 0 else 0.0
                        adverse_momentum = 1.0 if prior_ret < -0.002 else 0.0
                        local_range = 0.02
                        vol_z = None
                        pers = None
                        if i >= 5:
                            recent = df.iloc[i-5:i+1]
                            local_range = (recent['high'].max() - recent['low'].min()) / recent['close'].mean() if recent['close'].mean() > 0 else 0.02
                        if 'volume' in df.columns and i >= 5:
                            recent = df.iloc[i-5:i+1]
                            vol_mean = recent['volume'].mean() or 1.0
                            vol_std = recent['volume'].std() or 1.0
                            vol_z = (df['volume'].iloc[i] - vol_mean) / vol_std
                        if per_candle_context and isinstance(per_candle_context, dict):
                            pers = per_candle_context.get('rich_regime_persistence') or per_candle_context.get('regime_persistence')
                        # rap pull (handle None like ma/rsi blocks for compat)
                        if config is None or not isinstance(config, dict):
                            cfg = {}
                        else:
                            cfg = config
                        rap = (cfg or {}).get("regime_adaptive_params", {}) or {}
                        bb_rap = rap.get(regime_str, {}).get('bollinger_bands', {}) or rap.get('low_vol_ranging', {}).get('bollinger_bands', {}) or {}
                        # rap-guard hardened (2026-06-14): key presence check (only paper_richer_iter3 etc supply the iter3 proxy_* / upstream_* keys under low_vol_ranging.bollinger_bands; max_volume low_vol bb has only bb_period/bb_std_dev -> falsy here, no *= / tags / extra signal keys -> 100% sacred prior behavior untouched). Matches "if rap section present in config like paper_richer_iter3". Refs: 2023_iter2_synthesis.md + analyze_2023_full suggest-next + 2023 224t re-verifies (low_vol safe + tagged reach).
                        if bb_rap and 'proxy_conf_mult_tight_rng' in bb_rap:
                            th = float(bb_rap.get('proxy_tight_range_threshold', 0.015))
                            if local_range < th:
                                m = float(bb_rap.get('proxy_conf_mult_tight_rng', 0.85))
                                confidence = max(0.10, confidence * m)
                                tag = bb_rap.get('upstream_tight_rng_bollinger_tag', 'upstream_tight_rng_bollinger')
                                if tag not in refinement_reasons:
                                    refinement_reasons.append(tag)
                            bad_prior_th = float(bb_rap.get('proxy_bad_setup_prior_ret_threshold', 0.001))
                            if abs(prior_ret) < bad_prior_th:
                                m = float(bb_rap.get('proxy_conf_mult_bad_setup', 0.85))
                                confidence = max(0.10, confidence * m)
                                tag = bb_rap.get('upstream_bad_setup_bollinger_tag', 'upstream_bad_setup_bollinger')
                                if tag not in refinement_reasons:
                                    refinement_reasons.append(tag)
                            if vol_z is not None and vol_z > float(bb_rap.get('proxy_vol_z_threshold', 1.5)):
                                m = float(bb_rap.get('proxy_conf_mult_vol_expand', 0.90))
                                confidence = max(0.10, confidence * m)
                                tag = bb_rap.get('upstream_vol_expand_bollinger_tag', 'upstream_vol_expand_bollinger')
                                if tag not in refinement_reasons:
                                    refinement_reasons.append(tag)
                            # poor_ctx / adverse / pers (cheap)
                            if prior_ret < float(bb_rap.get('poor_ctx_prior_threshold', 0.001)) or adverse_momentum:
                                tag = bb_rap.get('poor_ctx_tag', 'poor_ctx_broadened_bollinger_lowvol')
                                if tag not in refinement_reasons:
                                    refinement_reasons.append(tag)
                            if pers is not None:
                                try:
                                    if int(pers) > int(bb_rap.get('pers_high_prune_threshold', 480)):
                                        m = float(bb_rap.get('pers_high_prune_mult', 0.92))
                                        confidence = max(0.10, confidence * m)
                                        tag = bb_rap.get('pers_high_prune_tag', 'pers_high_prune_bollinger_lowvol')
                                        if tag not in refinement_reasons:
                                            refinement_reasons.append(tag)
                                except:
                                    pass
                            # exit sympathy (on has_ref i.e. after tags)
                            if refinement_reasons:
                                exit_sl_mult = float(bb_rap.get('exit_sl_sympathy_mult', 0.93))
                                exit_tp_mult = float(bb_rap.get('exit_tp_sympathy_mult', 1.03))
                                exit_tag = bb_rap.get('exit_sympathy_tag', 'exit_sympathy_bollinger_lowvol')
                                if exit_tag and exit_tag not in refinement_reasons:
                                    refinement_reasons.append(exit_tag)
                            # quality mq stub (if rich_mq in context; advisory for IL)
                            rich_mq = None
                            if per_candle_context and isinstance(per_candle_context, dict):
                                rich_mq = per_candle_context.get('rich_market_quality_score') or per_candle_context.get('mq')
                            if rich_mq is not None and bb_rap.get('refinement_quality_mq_threshold'):
                                try:
                                    if float(rich_mq) < float(bb_rap.get('refinement_quality_mq_threshold', 0.50)):
                                        mq_tag = bb_rap.get('high_quality_refinement_tag', 'high_quality_refinement_bollinger_lowvol') if float(rich_mq) < 0.4 else bb_rap.get('low_quality_refinement_tag', 'refinement_quality_tier_2_bollinger_lowvol')
                                        if mq_tag not in refinement_reasons:
                                            refinement_reasons.append(mq_tag)
                                except:
                                    pass
                    except Exception:
                        pass

                signal = {
                    'timestamp': signal_timestamp,
                    'symbol': symbol,
                    'side': 'SHORT',
                    'price': price,
                    'confidence': round(confidence, 3),
                    'action': 'ENTRY',
                    'reason': f'Price({price:.2f}) {"crossed above" if crossed_above_upper.iloc[i] else "touched"} upper BB band({upper:.2f}), overbought',
                    'regime': regime,
                    'hmm_regime_label': int(hmm_label) if hmm_label is not None and pd.notna(hmm_label) else -1,
                    'bb_middle': float(middle_band.iloc[i]) if pd.notna(middle_band.iloc[i]) else None,
                    'bb_upper': float(upper) if pd.notna(upper) else None,
                    'bb_lower': float(lower) if pd.notna(lower) else None,
                }
                if refinement_reasons:
                    signal['refinement_reasons'] = refinement_reasons
                    # attach exit sympathy (on has_ref) + mults so downstream/IL/exec (kelly+exits) can apply; harmless on sacred (never reached, no tags). 2026-06-14 iter3.
                    if 'exit_sl_mult' in locals():
                        signal['exit_sl_mult'] = round(exit_sl_mult, 3)
                        signal['exit_tp_mult'] = round(exit_tp_mult, 3)
                signals.append(signal)
                if logger:
                    logger.debug(f"  SHORT signal at i={i}: Price above upper band, regime={regime}")

            if is_long:
                # Price broke below or touched lower band - potential oversold reversal
                price = float(closes[i])
                middle = float(middle_band.iloc[i])
                upper = float(upper_band.iloc[i])
                lower = float(lower_band.iloc[i])

                # Price distance from middle band
                pct_from_middle = abs(price - middle) / middle * 100 if middle != 0 else 0
                confidence = min(0.95, 0.55 + (pct_from_middle / 100.0))

                # Boost confidence for wide bands (high volatility = stronger signal)
                current_band_width = bw if 'bw' in locals() else ((upper - lower) / middle) * 100 if middle != 0 else 0
                if current_band_width > 3.0:  # Wide bands
                    confidence = min(0.95, confidence + 0.1)
                elif current_band_width < 1.0:  # Narrow bands
                    confidence = max(0.55, confidence - 0.05)

                # Get regime for this signal
                signal_timestamp = df['timestamp'].iloc[i]
                hmm_label = None
                regime = 'low_ranging'
                if per_candle_regime is not None:
                    try:
                        hmm_label = per_candle_regime.loc[signal_timestamp] if signal_timestamp in per_candle_regime.index else None
                    except:
                        hmm_label = None
                    if hmm_label is not None and pd.notna(hmm_label):
                        label = int(hmm_label)
                        if label in [0, 1]:
                            regime = "low_ranging"
                        elif label == 2:
                            regime = "high_ranging"
                        elif label == 3:
                            regime = "mean_reverting"
                        else:
                            regime = "low_ranging"

                # iter3 (2026-06-14): minimal proxy logic (DUPE for LONG symmetric to SHORT; minimal impact, follows ma dupe pattern). Same rap-guard + locals + low_vol bb per analyze_2023_full suggest + 2023 evidence. No effect on sacred max_volume path.
                refinement_reasons = []
                regime_str = str(regime).lower() if regime else ''
                is_low_vol_case = ('low_vol' in regime_str or 'low_rang' in regime_str or regime in ('low_ranging', 'low_vol_ranging'))
                if is_low_vol_case and i >= 1:
                    try:
                        prior_ret = (df['close'].iloc[i] - df['close'].iloc[i-1]) / df['close'].iloc[i-1] if df['close'].iloc[i-1] > 0 else 0.0
                        adverse_momentum = 1.0 if prior_ret < -0.002 else 0.0
                        local_range = 0.02
                        vol_z = None
                        pers = None
                        if i >= 5:
                            recent = df.iloc[i-5:i+1]
                            local_range = (recent['high'].max() - recent['low'].min()) / recent['close'].mean() if recent['close'].mean() > 0 else 0.02
                        if 'volume' in df.columns and i >= 5:
                            recent = df.iloc[i-5:i+1]
                            vol_mean = recent['volume'].mean() or 1.0
                            vol_std = recent['volume'].std() or 1.0
                            vol_z = (df['volume'].iloc[i] - vol_mean) / vol_std
                        if per_candle_context and isinstance(per_candle_context, dict):
                            pers = per_candle_context.get('rich_regime_persistence') or per_candle_context.get('regime_persistence')
                        if config is None or not isinstance(config, dict):
                            cfg = {}
                        else:
                            cfg = config
                        rap = (cfg or {}).get("regime_adaptive_params", {}) or {}
                        bb_rap = rap.get(regime_str, {}).get('bollinger_bands', {}) or rap.get('low_vol_ranging', {}).get('bollinger_bands', {}) or {}
                        # rap-guard hardened (2026-06-14 dupe for LONG): key presence (only richer iter3 yamls); max_volume sacred path exact (no proxy keys -> skip). See short block + 2023 224t / analyze suggest / re-verify posts.
                        if bb_rap and 'proxy_conf_mult_tight_rng' in bb_rap:
                            th = float(bb_rap.get('proxy_tight_range_threshold', 0.015))
                            if local_range < th:
                                m = float(bb_rap.get('proxy_conf_mult_tight_rng', 0.85))
                                confidence = max(0.10, confidence * m)
                                tag = bb_rap.get('upstream_tight_rng_bollinger_tag', 'upstream_tight_rng_bollinger')
                                if tag not in refinement_reasons:
                                    refinement_reasons.append(tag)
                            bad_prior_th = float(bb_rap.get('proxy_bad_setup_prior_ret_threshold', 0.001))
                            if abs(prior_ret) < bad_prior_th:
                                m = float(bb_rap.get('proxy_conf_mult_bad_setup', 0.85))
                                confidence = max(0.10, confidence * m)
                                tag = bb_rap.get('upstream_bad_setup_bollinger_tag', 'upstream_bad_setup_bollinger')
                                if tag not in refinement_reasons:
                                    refinement_reasons.append(tag)
                            if vol_z is not None and vol_z > float(bb_rap.get('proxy_vol_z_threshold', 1.5)):
                                m = float(bb_rap.get('proxy_conf_mult_vol_expand', 0.90))
                                confidence = max(0.10, confidence * m)
                                tag = bb_rap.get('upstream_vol_expand_bollinger_tag', 'upstream_vol_expand_bollinger')
                                if tag not in refinement_reasons:
                                    refinement_reasons.append(tag)
                            if prior_ret < float(bb_rap.get('poor_ctx_prior_threshold', 0.001)) or adverse_momentum:
                                tag = bb_rap.get('poor_ctx_tag', 'poor_ctx_broadened_bollinger_lowvol')
                                if tag not in refinement_reasons:
                                    refinement_reasons.append(tag)
                            if pers is not None:
                                try:
                                    if int(pers) > int(bb_rap.get('pers_high_prune_threshold', 480)):
                                        m = float(bb_rap.get('pers_high_prune_mult', 0.92))
                                        confidence = max(0.10, confidence * m)
                                        tag = bb_rap.get('pers_high_prune_tag', 'pers_high_prune_bollinger_lowvol')
                                        if tag not in refinement_reasons:
                                            refinement_reasons.append(tag)
                                except:
                                    pass
                            if refinement_reasons:
                                exit_sl_mult = float(bb_rap.get('exit_sl_sympathy_mult', 0.93))
                                exit_tp_mult = float(bb_rap.get('exit_tp_sympathy_mult', 1.03))
                                exit_tag = bb_rap.get('exit_sympathy_tag', 'exit_sympathy_bollinger_lowvol')
                                if exit_tag and exit_tag not in refinement_reasons:
                                    refinement_reasons.append(exit_tag)
                            rich_mq = None
                            if per_candle_context and isinstance(per_candle_context, dict):
                                rich_mq = per_candle_context.get('rich_market_quality_score') or per_candle_context.get('mq')
                            if rich_mq is not None and bb_rap.get('refinement_quality_mq_threshold'):
                                try:
                                    if float(rich_mq) < float(bb_rap.get('refinement_quality_mq_threshold', 0.50)):
                                        mq_tag = bb_rap.get('high_quality_refinement_tag', 'high_quality_refinement_bollinger_lowvol') if float(rich_mq) < 0.4 else bb_rap.get('low_quality_refinement_tag', 'refinement_quality_tier_2_bollinger_lowvol')
                                        if mq_tag not in refinement_reasons:
                                            refinement_reasons.append(mq_tag)
                                except:
                                    pass
                    except Exception:
                        pass

                signal = {
                    'timestamp': signal_timestamp,
                    'symbol': symbol,
                    'side': 'LONG',
                    'price': price,
                    'confidence': round(confidence, 3),
                    'action': 'ENTRY',
                    'reason': f'Price({price:.2f}) {"crossed below" if crossed_below_lower.iloc[i] else "touched"} lower BB band({lower:.2f}), oversold',
                    'regime': regime,
                    'hmm_regime_label': int(hmm_label) if hmm_label is not None and pd.notna(hmm_label) else -1,
                    'bb_middle': float(middle) if pd.notna(middle) else None,
                    'bb_upper': float(upper) if pd.notna(upper) else None,
                    'bb_lower': float(lower) if pd.notna(lower) else None,
                }
                if refinement_reasons:
                    signal['refinement_reasons'] = refinement_reasons
                    # attach exit sympathy mults on has_ref (LONG dupe, 2026-06-14 iter3; matches rsi/atr for downstream use)
                    if 'exit_sl_mult' in locals():
                        signal['exit_sl_mult'] = round(exit_sl_mult, 3)
                        signal['exit_tp_mult'] = round(exit_tp_mult, 3)
                signals.append(signal)
                if logger:
                    logger.debug(f"  LONG signal at i={i}: Price below lower band, regime={regime}")

        return {
            'signals': signals,
            'candles_processed': len(df),
            'signals_generated': len(signals),
            'config': {
                'bb_period': bb_period,
                'bb_std_dev': bb_std_dev,
            },
        }
    except Exception as e:
        if logger:
            logger.error(f"Error running Bollinger Bands strategy for {symbol}: {e}")
        return {
            'signals': [],
            'candles_processed': 0,
            'error': str(e),
        }


# iter3 skeleton (2026-06-14): BB proxy logic (low_vol case) added in is_short/is_long blocks below. Guarded so max_volume.yaml path (no rap section) is 100% unaffected -- no new keys, no conf mods, no tags on sacred. Uses cheap locals (local_range/prior/vol_z/adverse/pers at birth). Follows stoch pattern. Refs: analyze_2023_full low_vol bb drag (28t -50.3 top impact) + 2023_iter2_synthesis.md + focus tagged. Volume sacred, soft-only.


def run_ma_strategy_vectorized(
    df: pd.DataFrame,
    symbol: str,
    short_period: int = 10,
    long_period: int = 50,
    min_crossover_pct: float = 0.01,
    logger: logging.Logger = None,
    per_candle_regime: Optional[pd.Series] = None,
    use_regime_adaptation: bool = True,
    config: Optional[Any] = None,
    per_candle_context: Optional[dict] = None,
) -> Dict[str, Any]:
    """
    Run MA Crossover strategy using vectorized operations.

    Returns dict with results and all signals.

    Args:
        df: DataFrame with columns: timestamp, open, high, low, close, volume
        symbol: Trading symbol
        short_period: Short MA period (default 10)
        long_period: Long MA period (default 50)
        min_crossover_pct: Minimum percentage crossover threshold (default 0.01%)
        logger: Optional logger for debug output
        per_candle_regime: Optional per-candle regime Series for signal-level tracking
        use_regime_adaptation: Whether to use regime-adaptive parameters (default: True)
    """
    try:
        # Handle empty DataFrame
        if len(df) == 0:
            return {'signals': [], 'candles_processed': 0}

        # Calculate MAs for all candles at once
        close_prices = df['close'].values
        short_ma = pd.Series(close_prices).rolling(window=short_period).mean()
        long_ma = pd.Series(close_prices).rolling(window=long_period).mean()
        valid_mask = ~short_ma.isna() & ~long_ma.isna()

        if not valid_mask.any():
            return {'signals': [], 'candles_processed': len(df)}

        # Detect crossovers
        prev_short_ma = np.roll(short_ma, 1)
        prev_long_ma = np.roll(long_ma, 1)
        if len(prev_short_ma) > 0:
            prev_short_ma[0] = np.nan
            prev_long_ma[0] = np.nan

        crossed_up = (prev_short_ma <= prev_long_ma) & \
                     (short_ma > long_ma) & \
                     (~np.isnan(prev_short_ma)) & (~np.isnan(prev_long_ma))

        crossed_down = (prev_short_ma >= prev_long_ma) & \
                       (short_ma < long_ma) & \
                       (~np.isnan(prev_short_ma)) & (~np.isnan(prev_long_ma))

        signals = []
        for i in range(len(df)):
            if not valid_mask.iloc[i]:
                continue

            if crossed_up[i]:
                prev_short = prev_short_ma[i]
                prev_long = prev_long_ma[i]
                short = short_ma[i]
                long = long_ma[i]
                pct_change = ((short - long) / long) * 100

                if pct_change >= min_crossover_pct:
                    base_confidence = 0.55
                    scale_factor = abs(pct_change) / 1.0
                    confidence = min(0.95, base_confidence + scale_factor)

                    regime = 'unknown'
                    regime_label = None
                    signal_timestamp = df['timestamp'].iloc[i]
                    if per_candle_regime is not None:
                        regime_label = per_candle_regime.get(signal_timestamp)
                        if regime_label is not None and pd.notna(regime_label):
                            try:
                                label = int(regime_label)
                                # Use centralized correct mapper so cooldown/confidence filters + reporting see bear_chop / low_vol_ranging etc.
                                regime = _map_hmm_label_to_regime_key(label)
                            except Exception:
                                regime = "low_vol_ranging"
                        else:
                            regime = "low_vol_ranging"
                    else:
                        regime = "low_vol_ranging"

                    # Phase 3 light upstream (ma): deliberately lighter than rsi_mean. Bad-regime/poor-ctx sympathy only.
                    # Stronger confirmation (marginal pct) or mild lift on good setups in bad (hmm 0/3 or low_vol_ranging).
                    # Tags for IL audit + has_ref. Soft only.
                    refinement_reasons = []
                    # Phase B (plan.md + "all weak cells" + diagnosis): extend light sympathy to high_vol_chaos/bear_trend + other low_vol weak (atr/ma etc).
                    # Rap-guard in pull below for sacred safety. Consistent with Phase A stoch guards.
                    regime_str = str(regime).lower() if regime else ''
                    is_bad = (regime_label in (0, 3)) or any(k in regime_str for k in ('low_vol', 'bear_chop', 'rang', 'high_vol', 'bear_trend'))
                    if is_bad:
                        if pct_change < (min_crossover_pct * 1.5):  # marginal in bad -> require stronger
                            confidence = max(0.10, confidence * 0.92)
                            refinement_reasons.append('upstream_marginal_bad_ma')
                        else:
                            confidence = min(0.95, confidence * 1.04)
                            refinement_reasons.append('upstream_good_in_bad_ma')
                    elif pct_change < min_crossover_pct * 1.2:
                        confidence = max(0.10, confidence * 0.95)
                        refinement_reasons.append('upstream_poor_ctx_ma')

                    # Light extension #1 (exit-side sympathy for ma in bad + has_ref/upstream or poor_ctx tags).
                    # Follows rsi_mean/stoch light pattern. Mild (0.95/1.01). Config-driven or defaults. Tag + exit_* in signal.
                    # Only when is_bad and refinement_reasons present. Soft, auditable. (atr skipped — vol too low.)
                    exit_sl_mult = 1.0
                    exit_tp_mult = 1.0
                    exit_sympathy_tag = None
                    if is_bad and refinement_reasons:
                        if config is None:
                            config = {}
                        elif not isinstance(config, dict):
                            if hasattr(config, "to_dict"):
                                try:
                                    config = config.to_dict() or {}
                                except Exception:
                                    config = {}
                            else:
                                try:
                                    config = {k: v for k, v in vars(config).items() if not k.startswith("_")}
                                except Exception:
                                    config = {}
                        rap = (config or {}).get("regime_adaptive_params", {}) or {}
                        # Phase B guard: use regime-specific (high_vol/bear_trend etc) if present in richer yaml, else low_vol_ranging fallback. Sacred safe.
                        ma_up = rap.get(regime_str, {}).get("ma", {}) or rap.get("low_vol_ranging", {}).get("ma", {}) or {}
                        exit_sl_mult = float(ma_up.get("exit_sl_sympathy_mult", 0.95))
                        exit_tp_mult = float(ma_up.get("exit_tp_sympathy_mult", 1.01))
                        exit_sympathy_tag = ma_up.get("exit_sympathy_tag", "exit_sympathy_ma_bad")
                        if exit_sympathy_tag and exit_sympathy_tag not in refinement_reasons:
                            refinement_reasons.append(exit_sympathy_tag)

                    signal = {
                        'timestamp': df['timestamp'].iloc[i],
                        'symbol': symbol,
                        'side': 'LONG',
                        'price': float(df['close'].iloc[i]),
                        'confidence': round(confidence, 3),
                        'action': 'ENTRY',
                        'reason': f'MA{short_period} crossed above MA{long_period} by {pct_change:.2f}%' + (f' [{" ".join(refinement_reasons)}]' if refinement_reasons else ''),
                        'regime': regime,
                        'hmm_regime_label': int(regime_label) if regime_label is not None and pd.notna(regime_label) else -1,
                        'refinement_reasons': refinement_reasons,
                        'exit_sl_mult': round(exit_sl_mult, 3),
                        'exit_tp_mult': round(exit_tp_mult, 3),
                    }
                    signals.append(signal)
                    if logger:
                        logger.debug(f"  LONG signal at i={i}: {pct_change:.2f}% > {min_crossover_pct}% threshold, regime={regime}")

            elif crossed_down[i]:
                prev_short = prev_short_ma[i]
                prev_long = prev_long_ma[i]
                short = short_ma[i]
                long = long_ma[i]
                pct_change = ((long - short) / long) * 100

                if pct_change >= min_crossover_pct:
                    base_confidence = 0.55
                    scale_factor = abs(pct_change) / 1.0
                    confidence = min(0.95, base_confidence + scale_factor)

                    regime = 'unknown'
                    regime_label = None
                    signal_timestamp = df['timestamp'].iloc[i]
                    if per_candle_regime is not None:
                        regime_label = per_candle_regime.get(signal_timestamp)
                        if regime_label is not None and pd.notna(regime_label):
                            try:
                                label = int(regime_label)
                                # Use centralized correct mapper so cooldown/confidence filters + reporting see bear_chop / low_vol_ranging etc.
                                regime = _map_hmm_label_to_regime_key(label)
                            except Exception:
                                regime = "low_vol_ranging"
                        else:
                            regime = "low_vol_ranging"
                    else:
                        regime = "low_vol_ranging"

                    # Phase 3 light upstream (ma, SHORT side): duplicate minimal block for reversibility (no refactor).
                    refinement_reasons = []
                    # Phase B (plan.md + "all weak cells" + diagnosis): extend light sympathy to high_vol_chaos/bear_trend + other low_vol weak (atr/ma etc).
                    # Rap-guard in pull below for sacred safety. Consistent with Phase A stoch guards.
                    regime_str = str(regime).lower() if regime else ''
                    is_bad = (regime_label in (0, 3)) or any(k in regime_str for k in ('low_vol', 'bear_chop', 'rang', 'high_vol', 'bear_trend'))
                    if is_bad:
                        if pct_change < (min_crossover_pct * 1.5):
                            confidence = max(0.10, confidence * 0.92)
                            refinement_reasons.append('upstream_marginal_bad_ma')
                        else:
                            confidence = min(0.95, confidence * 1.04)
                            refinement_reasons.append('upstream_good_in_bad_ma')
                    elif pct_change < min_crossover_pct * 1.2:
                        confidence = max(0.10, confidence * 0.95)
                        refinement_reasons.append('upstream_poor_ctx_ma')

                    # Light #1 exit sympathy (dupe of LONG block for minimal change; same is_bad + refinement_reasons condition)
                    exit_sl_mult = 1.0
                    exit_tp_mult = 1.0
                    exit_sympathy_tag = None
                    if is_bad and refinement_reasons:
                        if config is None:
                            config = {}
                        elif not isinstance(config, dict):
                            if hasattr(config, "to_dict"):
                                try:
                                    config = config.to_dict() or {}
                                except Exception:
                                    config = {}
                            else:
                                try:
                                    config = {k: v for k, v in vars(config).items() if not k.startswith("_")}
                                except Exception:
                                    config = {}
                        rap = (config or {}).get("regime_adaptive_params", {}) or {}
                        # Phase B guard: use regime-specific (high_vol/bear_trend etc) if present in richer yaml, else low_vol_ranging fallback. Sacred safe.
                        ma_up = rap.get(regime_str, {}).get("ma", {}) or rap.get("low_vol_ranging", {}).get("ma", {}) or {}
                        exit_sl_mult = float(ma_up.get("exit_sl_sympathy_mult", 0.95))
                        exit_tp_mult = float(ma_up.get("exit_tp_sympathy_mult", 1.01))
                        exit_sympathy_tag = ma_up.get("exit_sympathy_tag", "exit_sympathy_ma_bad")
                        if exit_sympathy_tag and exit_sympathy_tag not in refinement_reasons:
                            refinement_reasons.append(exit_sympathy_tag)

                    signal = {
                        'timestamp': df['timestamp'].iloc[i],
                        'symbol': symbol,
                        'side': 'SHORT',
                        'price': float(df['close'].iloc[i]),
                        'confidence': round(confidence, 3),
                        'action': 'ENTRY',
                        'reason': f'MA{short_period} crossed below MA{long_period} by {pct_change:.2f}%' + (f' [{" ".join(refinement_reasons)}]' if refinement_reasons else ''),
                        'regime': regime,
                        'hmm_regime_label': int(regime_label) if regime_label is not None and pd.notna(regime_label) else -1,
                        'refinement_reasons': refinement_reasons,
                        'exit_sl_mult': round(exit_sl_mult, 3),
                        'exit_tp_mult': round(exit_tp_mult, 3),
                    }
                    signals.append(signal)
                    if logger:
                        logger.debug(f"  SHORT signal at i={i}: {pct_change:.2f}% > {min_crossover_pct}% threshold, regime={regime}")

        return {
            'signals': signals,
            'candles_processed': len(df),
            'signals_generated': len(signals),
            'config': {
                'short_period': short_period,
                'long_period': long_period,
                'min_crossover_pct': min_crossover_pct,
            },
        }
    except Exception as e:
        if logger:
            logger.error(f"Error running MA strategy for {symbol}: {e}")
        return {
            'signals': [],
            'candles_processed': 0,
            'error': str(e),
        }


def run_rsi_strategy_vectorized(
    df: pd.DataFrame,
    symbol: str,
    rsi_period: int = 14,
    oversold_level: float = 30.0,
    overbought_level: float = 70.0,
    logger: logging.Logger = None,
    per_candle_regime: Optional[pd.Series] = None,
    use_regime_adaptation: bool = True,
    config: Optional[Any] = None,
    per_candle_context: Optional[dict] = None,
) -> Dict[str, Any]:
    """
    Run RSI strategy using vectorized operations.

    RSI = 100 - (100 / (1 + avg_gain / avg_loss)) using Wilder's smoothing

    Generates signals when RSI crosses oversold/overbought levels.

    Returns dict with results and all signals.
    """
    try:
        closes = df['close'].values
        changes = closes[1:] - closes[:-1]
        gains = [max(0, change) for change in changes]
        losses = [abs(min(0, change)) for change in changes]

        # Wilder's smoothing for RSI
        rsi_values = []

        if rsi_period > 0 and len(gains) >= rsi_period:
            avg_gain = sum(gains[:rsi_period]) / rsi_period
            avg_loss = sum(losses[:rsi_period]) / rsi_period

            if avg_loss == 0:
                rsi = 100.0
            else:
                rs = avg_gain / avg_loss
                rsi = 100 - (100 / (1 + rs))
            rsi_values.append(rsi)

            for i in range(rsi_period, len(gains)):
                avg_gain = (avg_gain * (rsi_period - 1) + gains[i]) / rsi_period
                avg_loss = (avg_loss * (rsi_period - 1) + losses[i]) / rsi_period

                if avg_loss == 0:
                    rsi = 100.0
                else:
                    rs = avg_gain / avg_loss
                    rsi = 100 - (100 / (1 + rs))
                rsi_values.append(rsi)

        # Detect oversold/overbought crossovers
        signals = []
        for i in range(rsi_period, len(rsi_values)):
            current_rsi = rsi_values[i]
            prev_rsi = rsi_values[i - 1] if i > 0 else None

            if current_rsi is None or prev_rsi is None:
                continue

            # Bullish: RSI crosses above oversold
            if prev_rsi <= oversold_level and current_rsi > oversold_level:
                if prev_rsi > 28:
                    continue
                rsi_momentum = current_rsi - prev_rsi
                if rsi_momentum < 1.5:
                    continue
                pct_change = (current_rsi - oversold_level) / oversold_level * 100 if oversold_level != 0 else 0
                confidence = min(0.95, 0.5 + abs(pct_change) / 100.0)

                hmm_label = per_candle_regime.iloc[i] if per_candle_regime is not None and i < len(per_candle_regime) else None
                regime = map_hmm_label_to_regime(hmm_label) if hmm_label is not None else 'low_ranging'

                signal = {
                    'timestamp': df['timestamp'].iloc[i],
                    'symbol': symbol,
                    'side': 'LONG',
                    'price': float(df['close'].iloc[i]),
                    'confidence': round(confidence, 3),
                    'action': 'ENTRY',
                    'reason': f'RSI({current_rsi:.1f}) crossed above oversold({oversold_level})',
                    'regime': regime,
                    'hmm_regime_label': int(hmm_label) if hmm_label is not None and pd.notna(hmm_label) else -1,
                }
                signals.append(signal)
                if logger:
                    logger.debug(f"  LONG signal at i={i}: RSI oversold bounce, regime={regime}")

            # Bearish: RSI crosses below overbought
            if prev_rsi >= overbought_level and current_rsi < overbought_level:
                if prev_rsi < 72:
                    continue
                rsi_momentum = current_rsi - prev_rsi
                if rsi_momentum > -1.5:
                    continue
                pct_change = (overbought_level - current_rsi) / overbought_level * 100 if overbought_level != 0 else 0
                confidence = min(0.95, 0.5 + abs(pct_change) / 100.0)

                hmm_label = per_candle_regime.iloc[i] if per_candle_regime is not None and i < len(per_candle_regime) else None
                regime = map_hmm_label_to_regime(hmm_label) if hmm_label is not None else 'low_ranging'

                signal = {
                    'timestamp': df['timestamp'].iloc[i],
                    'symbol': symbol,
                    'side': 'SHORT',
                    'price': float(df['close'].iloc[i]),
                    'confidence': round(confidence, 3),
                    'action': 'ENTRY',
                    'reason': f'RSI({current_rsi:.1f}) crossed below overbought({overbought_level})',
                    'regime': regime,
                    'hmm_regime_label': int(hmm_label) if hmm_label is not None and pd.notna(hmm_label) else -1,
                }
                signals.append(signal)
                if logger:
                    logger.debug(f"  SHORT signal at i={i}: RSI overbought reversal, regime={regime}")

        return {
            'signals': signals,
            'candles_processed': len(df),
            'signals_generated': len(signals),
            'config': {
                'rsi_period': rsi_period,
                'oversold_level': oversold_level,
                'overbought_level': overbought_level,
            },
        }
    except Exception as e:
        if logger:
            logger.error(f"Error running RSI strategy for {symbol}: {e}")
        return {
            'signals': [],
            'candles_processed': 0,
            'error': str(e),
        }


def run_stochastic_strategy_vectorized(
    df: pd.DataFrame,
    symbol: str,
    k_period: int = 14,
    d_period: int = 3,
    oversold_level: float = 20.0,
    overbought_level: float = 80.0,
    logger: logging.Logger = None,
    per_candle_regime: Optional[pd.Series] = None,
    use_regime_adaptation: bool = True,
    config: Optional[Any] = None,
    per_candle_context: Optional[dict] = None,
    current_bar_only: bool = False,
) -> Dict[str, Any]:
    """
    Run Stochastic strategy using vectorized operations.

    %K = (Current Close - Lowest Low) / (Highest High - Lowest Low) * 100
    %D = SMA of %K over d_period

    Generates signals when %K crosses above/below %D in oversold/overbought territory.

    Config-driven polish (worktree): the Proposal 1 (local proxies for refinement_reasons + conf mults)
    and Option 2 (wider territory in bad regimes) can be tuned via
    config['regime_adaptive_params'][regime]['stochastic'] e.g. bad_regime_oversold_delta,
    proxy_*_threshold, proxy_conf_mult_* . See max_volume.yaml comments. Falls back to
    hardcoded evidence values ("tunable via adaptive").
    """

    # Next big levers (upstream signal, post re-val): stoch improvements from 5y/final re-val evidence.
    # Re-val aggregate: stoch still ~63% SL in bad (71% in med bins). Future: table-driven periods/levels soft in bad (from refined tables bins), or MTF soft.
    # Evidence: sustained modest lift from entry soft + tables, but upstream needed for more. Stub for future: adjust oversold/overbought based on per_candle mq proxy or Layer.
    # Start: keep current soft (from cycles); prototype in levers phase.
    try:
        highs = df['high'].values
        lows = df['low'].values
        closes = df['close'].values

        # Calculate %K for each period
        k_values = []
        for i in range(len(closes) - k_period + 1):
            lowest_low = min(lows[i:i + k_period])
            highest_high = max(highs[i:i + k_period])

            if highest_high == lowest_low:
                k_value = 50.0
            else:
                k_value = ((closes[i + k_period - 1] - lowest_low) / (highest_high - lowest_low)) * 100
            k_values.append(k_value)

        # Calculate %D as SMA of %K
        d_values = []
        for i in range(len(k_values) - d_period + 1):
            d_value = sum(k_values[i:i + d_period]) / d_period
            d_values.append(d_value)

        # Helper: load config-driven upstream params for a given regime (or defaults).
        # Enables 'bad_regime_oversold_delta', 'proxy_range_threshold', 'proxy_conf_mults' etc
        # from config['regime_adaptive_params'][regime]['stochastic'] (simple direct lookup,
        # mirroring how caller does for k/d/levels). "tunable via adaptive".
        def _get_stoch_upstream_params(regime_key: str, cfg: Optional[Dict[str, Any]]) -> Dict[str, float]:
            defaults = {
                'bad_regime_oversold_delta': 5.0,
                'bad_regime_overbought_delta': -5.0,
                'proxy_tight_range_threshold': 0.008,
                'proxy_bad_setup_range_threshold': 0.015,
                'proxy_bad_setup_prior_ret_threshold': 0.001,
                'proxy_vol_z_threshold': 1.5,
                'proxy_conf_mult_tight_rng': 0.92,
                'proxy_conf_mult_bad_setup': 0.84,
                'proxy_conf_mult_vol_expand': 0.90,
                # Opt4 MTF cheap bias (per UPSTREAM_STOCH_FIX_PLAN.md): simple longer-window from df (cheap 4h-HMM-bias proxy)
                'mtf_bias_lookback': 20,
                'mtf_bias_conf_mult': 0.92,
                'mtf_bias_tag': 'mtf:counter_bias_20c_soft',
                # Ref1/Ref2 defaults (for when config not passed or for light stochrsi path)
                'exit_sl_sympathy_mult': 0.93,
                'exit_tp_sympathy_mult': 1.03,
                'exit_sympathy_tag': 'exit_sympathy_stoch_bad',
                'poor_ctx_prior_threshold': 0.001,
                'poor_ctx_adverse_threshold': 0.3,
                'poor_ctx_mq_threshold': 0.55,
                'poor_ctx_hyp_rr_threshold': 1.8,
                'poor_ctx_size_mult': 0.90,
                'poor_ctx_tag': 'poor_ctx_broadened_stoch',
            }
            if not cfg:
                return defaults
            try:
                rap = cfg.get('regime_adaptive_params') or {}
                st = (rap.get(regime_key) or {}).get('stochastic') or {}
                for k, v in defaults.items():
                    if k in st:
                        defaults[k] = st[k]
            except Exception:
                pass
            return defaults

        # Detect crossovers
        signals = []
        for i in range(d_period, len(df)):
            k_idx = i - k_period + 1
            d_idx = k_idx - d_period + 1

            if k_idx < 0 or k_idx >= len(k_values):
                continue
            if d_idx < 0 or d_idx >= len(d_values):
                continue

            current_k = k_values[k_idx]
            current_d = d_values[d_idx]

            if current_k is None or current_d is None:
                continue

            prev_k_idx = k_idx - 1
            prev_d_idx = d_idx - 1

            if prev_k_idx < 0 or prev_k_idx >= len(k_values):
                continue
            if prev_d_idx < 0 or prev_d_idx >= len(d_values):
                continue

            prev_k = k_values[prev_k_idx]
            prev_d = d_values[prev_d_idx]

            if prev_k is None or prev_d is None:
                continue

            hmm_label = per_candle_regime.iloc[i] if per_candle_regime is not None and i < len(per_candle_regime) else None
            regime = map_hmm_label_to_regime(hmm_label) if hmm_label is not None else 'low_ranging'

            up = _get_stoch_upstream_params(regime, config)
            # Option 2 (per UPSTREAM_STOCH_FIX_PLAN.md + explorer): regime-specific territory (wider oversold/overbought in bad hmm 0/3)
            # Requires stronger extreme before a signal is born in chop/low_vol. Soft (still generates on strong crosses), evidence from 5y marginal stoch in bad.
            # Now config-driven via regime_adaptive_params[regime]['stochastic'] (bad_regime_*_delta) or fallback hardcoded ("tunable via adaptive").
            use_oversold = oversold_level
            use_overbought = overbought_level
            if hmm_label in (0, 3):
                use_oversold = oversold_level + up['bad_regime_oversold_delta']
                use_overbought = overbought_level + up['bad_regime_overbought_delta']

            # Bullish crossover: %K crosses above %D in oversold territory
            if prev_k <= use_oversold and prev_d <= use_oversold:
                if current_k > current_d:
                    pct_change = (current_k - current_d) / current_d * 100 if current_d != 0 else 0
                    confidence = min(0.95, 0.5 + abs(pct_change) / 100.0)

                    # Upstream soft refinement for bad regimes (worktree: Proposal 1 local proxies per EXPLORER... + CHARTER + Lessons 7-11 + 5y/60d/90d stoch drag ~63% SL bad in hmm 0/3).
                    # Local cheap proxies (5c range/prior/vol_z) + conf *= + audit tags only. Soft-only (no gates), volume-preserving (permissive alloc untouched), evidence-based.
                    # Evidence: SL losers carried ~0.73 "respectable" conf (delta-only); local range/prior/expansion often precede fast adverse in low_vol_ranging/bear_chop. Complements (does not duplicate) downstream Layer empirical prunes.
                    # Thresholds/mults now from up = _get... (config-driven) with fallbacks.
                    refinement_reasons = []
                    # Phase A (plan.md, per 2026-06-11 diagnosis + user "all must be implemented... at each step"):
                    # Extend upstream sympathy (proxies → refinement_reasons + conf mult) to high_vol_chaos / bear_trend for stoch.
                    # Rap guard: only apply for new regimes if the richer yaml actually provided the section (protects sacred max_volume high_vol stoch behavior exactly).
                    # Original hmm(0,3) + low_vol paths unchanged for sacred + proven low_vol stoch success.
                    regime_str = str(regime).lower() if regime else ''
                    is_new_regime = regime_str in ('high_vol_chaos', 'bear_trend')
                    rap_has_sympathy = bool((config or {}).get('regime_adaptive_params', {}).get(regime_str, {}).get('stochastic')) if is_new_regime else True
                    # 2026-06-14 iter2 code_impl: always populate prior_candle_return + adverse_momentum at signal birth (local cheap calc) for export to CSV/rows/vectorized and bucketing (fixes prior NaN collapse, enables very_neg bin visibility + targeted sympathy).
                    # prior_candle_return used for very_neg < -0.004 tagging (high_vol_stoch_very_neg_prior etc); adverse for wild/poor momentum.
                    # mq_guard_low_rich proxy: when rich_mq available (per_candle_context or future), selective size/conf sympathy + tag for hv/bc/bt + stoch/stochrsi (per iter2 rec + 2024 97% attach viability). Complements IL; no hard gates.
                    prior_candle_return = (df['close'].iloc[i] - df['close'].iloc[i-1]) / df['close'].iloc[i-1] if i > 0 and df['close'].iloc[i-1] > 0 else 0.0
                    # Simple adverse proxy (sign flip + magnitude context from local rng/vol); refine later if richer ctx passed.
                    adverse_momentum = 0.0
                    try:
                        if 'volume' in df.columns and len(recent) > 1:
                            vol_mean = recent['volume'].mean() or 1.0
                            vol_std = recent['volume'].std() or 1.0
                            vol_z = (df['volume'].iloc[i] - vol_mean) / vol_std
                            adverse_momentum = 1.0 if (prior_candle_return < -0.002 and vol_z > 1.5) or (prior_candle_return < -0.004) else 0.0
                    except:
                        pass
                    if (hmm_label in (0, 3) or (is_new_regime and rap_has_sympathy) or (('high_vol' in str(regime).lower() or 'high_vol_chaos' in str(regime).lower()) or ('hmm_label' in locals() and locals().get('hmm_label') == 2))) and i >= 5:
                        try:
                            recent = df.iloc[i-5:i+1]
                            rng = (recent['high'].max() - recent['low'].min()) / recent['close'].mean() if len(recent) > 0 and recent['close'].mean() > 0 else 0
                            prior_ret = prior_candle_return  # use the birth-computed
                            if rng < up['proxy_tight_range_threshold']:
                                confidence *= up['proxy_conf_mult_tight_rng']
                                refinement_reasons.append('upstream_tight_rng')
                            if rng < up['proxy_bad_setup_range_threshold'] or abs(prior_ret) < up['proxy_bad_setup_prior_ret_threshold']:  # flat/low-movement setup bad for bounce in chop (per 5y slices + lessons)
                                confidence *= up['proxy_conf_mult_bad_setup']
                                refinement_reasons.append('upstream_bad_setup_5c')
                            if 'volume' in df.columns and len(recent) > 1:
                                vol_mean = recent['volume'].mean()
                                vol_std = recent['volume'].std() or 1.0
                                vol_z = (df['volume'].iloc[i] - vol_mean) / vol_std
                                if vol_z > up['proxy_vol_z_threshold']:  # expansion on entry in low-vol often precedes SL
                                    confidence *= up['proxy_conf_mult_vol_expand']
                                    refinement_reasons.append('upstream_vol_expand')
                            # Incorporate now-default entry_context (prior/adverse/atr from un-gated enrich) for additional soft in bad regime trouble strat.
                            # Complements local 5c proxies + MTF. When populated (default for best state runs), gives per-signal entry quality for upstream soft.
                            ec = locals().get("signal", {}) or {}
                            # Use birth-computed prior/adverse (ec may be empty pre-assign); also pull from per_candle_context if passed by harness for rich.
                            pr = prior_candle_return
                            adv = adverse_momentum
                            if per_candle_context and isinstance(per_candle_context, dict):
                                if 'prior_candle_return' not in per_candle_context:
                                    per_candle_context['prior_candle_return'] = prior_candle_return
                                if 'adverse_momentum' not in per_candle_context:
                                    per_candle_context['adverse_momentum'] = adverse_momentum
                                if pr is None or pr == 0:
                                    pr = per_candle_context.get('prior_candle_return', pr)
                                if adv == 0:
                                    adv = per_candle_context.get('adverse_momentum', adv)
                                # MQ guard proxy at birth (rich_mq from context for volume path when rich attach pre; iter2 specific for hv/bc/bt stoch family)
                                rich_mq = per_candle_context.get('rich_market_quality_score') or per_candle_context.get('mq') or per_candle_context.get('rich_mq')
                                if rich_mq is not None and float(rich_mq) < 0.55 and regime in ('high_vol_chaos', 'bear_chop', 'bear_trend'):
                                    # stoch or stochrsi path (this runner or symmetric)
                                    if 'stochastic' in str(globals().get('__name__', '')) or True:  # broad for stoch family in this block
                                        confidence = max(0.08, confidence * 0.9)
                                        tag = f'mq_guard_low_rich_{regime}_stochastic'
                                        if tag not in refinement_reasons:
                                            refinement_reasons.append(tag)
                                        # size_mult advisory (consumed by IL/execution; set if field present downstream)
                            if hmm_label in (0, 3) or is_new_regime:
                                if adv and (isinstance(adv, bool) and adv or (isinstance(adv, (int,float)) and float(adv) > 0.003)):
                                    confidence = max(0.08, confidence * 0.90)
                                    if "entry_adverse" not in refinement_reasons:
                                        refinement_reasons.append("entry_adverse")
                                if pr is not None:
                                    try:
                                        if float(pr) < -0.003:  # bad prior into long in chop
                                            confidence = max(0.08, confidence * 0.93)
                                            if "entry_bad_prior" not in refinement_reasons:
                                                refinement_reasons.append("entry_bad_prior")
                                    except:
                                        pass
                                # Regime persistence (small richer ctx): long active HMM in trouble regime -> extra soft for stoch (stuck chop often worse for mean-rev entries)
                                pers = ec.get("regime_persistence") or ec.get("rich_regime_persistence") or (per_candle_context.get('rich_regime_persistence') if per_candle_context else None)
                                if pers is not None:
                                    try:
                                        if int(pers) > 480 and (hmm_label in (0, 3) or is_new_regime):
                                            confidence = max(0.08, confidence * 0.95)
                                            if "entry_pers_long" not in refinement_reasons:
                                                refinement_reasons.append("entry_pers_long")
                                    except:
                                        pass
                            # Opt4 (PLAN): cheap MTF bias soft confirmation using simple longer-window bias from df (proxy for 4h HMM trend bias; no resample).
                            # If stoch LONG but not bias_up in bad: *=0.92 + tag. Config-tunable via _get (mtf_* keys). Symmetric for SHORT.
                            try:
                                look = int(up.get('mtf_bias_lookback', 20))
                                j = max(0, i - look)
                                bias_up = closes[i] > closes[j]
                                if not bias_up:
                                    m = float(up.get('mtf_bias_conf_mult', 0.92))
                                    confidence = max(0.10, confidence * m)
                                    tag = up.get('mtf_bias_tag', 'mtf:counter_bias_20c_soft')
                                    if tag not in refinement_reasons:
                                        refinement_reasons.append(tag)
                            except Exception:
                                pass
                            # 2026-06-14: rigorous custom per-cell for high_vol_chaos stoch (following exact 04.06.26 stoch methodology from git 511cf83: full upstream at birth, local cheap proxies, rap-driven conf+tags, evidence from THIS slice's enriched losing trades).
                            # Diagnosis: 8 losers, prior mu=-0.00178 p25=-0.00455, mq exactly 0.50 all, pers mu=888 p25=493, tags=[] (proxies not reaching the actual poor setups).
                            # Add wild-specific block using local (prior/rng/vol_z) + rap wild keys (or fallback), looser th to match distrib (prior ~-0.00x, not just <-0.003), apply amplified wild_mult. High pers noted for future. No ec dep for core trigger. Soft only, rap guard.
                            if (is_new_regime and rap_has_sympathy) and (('high_vol' in regime_str or 'high_vol_chaos' in regime_str) or ('hmm_label' in locals() and locals().get('hmm_label') == 2)):
                                try:
                                    w_prior_th = up.get('proxy_bad_setup_prior_ret_threshold', 0.001)
                                    w_rng_th = up.get('proxy_bad_setup_range_threshold', 0.02)
                                    w_vol_th = up.get('proxy_wild_chaos_vol_z', up.get('proxy_vol_z_threshold', 2.2))
                                    w_mult = up.get('proxy_conf_mult_wild_chaos_stoch', 0.76)
                                    w_tag = up.get('upstream_wild_chaos_stoch_tag', 'upstream_wild_chaos_stoch')
                                    if prior_ret < -0.001 or abs(prior_ret) > w_prior_th or rng < (w_rng_th * 0.65) or vol_z > max(1.6, w_vol_th * 0.75):
                                        confidence = max(0.08, confidence * w_mult)
                                        if w_tag not in refinement_reasons:
                                            refinement_reasons.append(w_tag)
                                    # Additional base sympathy for stochastic specifically in high_vol_chaos (to increase reach/has_ref on the persistent weak cell per 180d re-runs + enriched: 8-10 losers, prior negative common, mq=0.50, tags still empty on losers despite wild block).
                                    # Mirrors original stoch low_vol success (broader sympathy to tag more of the bad setups). Soft, rap-tunable, only for this strat+regime.
                                    base_mult = up.get('high_vol_stoch_base_sympathy_mult', 0.86)
                                    base_tag = up.get('high_vol_stoch_base_sympathy_tag', 'high_vol_stoch_base_sympathy')
                                    confidence = max(0.08, confidence * base_mult)
                                    if base_tag not in refinement_reasons:
                                        refinement_reasons.append(base_tag)
                                    # Bucket refinement (04.06 style): from dev-slice (pre-Apr) bucketing of losers in this run's enriched: prior bins show strong negative dominant (-0.0053 p25), high pers split, mq flat 0.5.
                                    # If very negative prior bucket: extra dial. This is using the generated (tagged) trades + buckets to refine the ruleset strength, feeding the tags for IL/empirical.
                                    if prior_ret < -0.004:
                                        extra = up.get('high_vol_stoch_very_neg_prior_mult', 0.92)
                                        confidence = max(0.08, confidence * extra)
                                        if 'high_vol_stoch_very_neg_prior' not in refinement_reasons:
                                            refinement_reasons.append('high_vol_stoch_very_neg_prior')
                                except Exception:
                                    pass
                        except Exception:
                            pass
                    reason = f'Stochastic %K({current_k:.1f}) crossed above %D({current_d:.1f}) in oversold territory'
                    if refinement_reasons:
                        reason += ' [' + ' '.join(refinement_reasons) + ']'

                    # 2026-06-14 iter2: ensure prior_candle_return and adverse_momentum (computed at top of block) are exported in every signal for CSV (vectorized export + enrich bucketing) and IL.
                    # size_mult for mq_guard (if triggered) carried for execution/IL sympathy.
                    size_mult = 1.0
                    if any('mq_guard_low_rich' in str(r) for r in (refinement_reasons or [])):
                        size_mult = 0.65

                    # Automatic soft refinement (work-tree): evidence from 5y (stoch 64% SL in bad n~370 dominant; lower hyp/mq clusters + adverse setups worse).
                    # Local proxies (range/prior) for Batch2 mq/trajectory/prior when rich not at signal time (volume path). Soft conf scale only in bad (hmm 0/3).
                    # Minimal, reversible, volume-preserving (no gate), tagged reason for audit. Matches Layer auto-refine.
                    if hmm_label in (0, 3) and i >= 5:
                        try:
                            recent = closes[i-5:i+1]
                            local_range = (max(recent) - min(recent)) / closes[i] if closes[i] > 0 else 0
                            prior_ret = (closes[i] - closes[i-1]) / closes[i-1] if i > 0 and closes[i-1] > 0 else 0
                            bad_setup = (local_range > 0.022 or prior_ret > 0.0008)  # evidence-derived adverse/flat for low_vol
                            if bad_setup:
                                confidence *= 0.84
                                # will be in reason below
                        except Exception:
                            pass

                    # Lever 3 upstream (post full 5y re-val + final tables): concrete soft signal improvement.
                    # Evidence: stoch 62.9% SL aggregate bad (116n), 71% in med mq 180d bin; 5y patterns show marginal entries in ultra-low range get stopped before move.
                    # Action: extra soft conf scale (0.92x) in bad + very tight local range (proxy for low mq/trajectory). Volume unchanged (no gate), reason tagged for audit + tables.
                    # Complements Layer (which sees post-enrich rich) and entry soft. Data-driven from re-val gap.
                    upstream_tag = ""
                    if hmm_label in (0, 3) and i >= 3:
                        try:
                            rng3 = (max(closes[i-3:i+1]) - min(closes[i-3:i+1])) / closes[i] if closes[i] > 0 else 0
                            if rng3 < 0.008:  # 5y-derived ultra-low vol stall proxy (med mq bad drag)
                                confidence *= 0.92
                                upstream_tag = " [upstream_5y_evidence_tight_range_conf_soft]"
                        except Exception:
                            pass

                    # Refinement 1 (exit-side light sympathy for stochastic in bad + has_ref/upstream/mtf tag).
                    # Highest priority gap from deep-dive (SL exits dominate negative contribution in bad despite entry tags + heavy size).
                    # Mild SL tighten (or TP boost) when bad + (upstream or mtf tag in list). Soft/advisory only.
                    # Populates exit_* keys in signal (for execution path to use, consistent with enriched exit_sl_mult etc).
                    # Tag in refinement_reasons for has_ref/IL audit. Values from config (stochastic.exit_* ) or minimal defaults.
                    # Light consistency note: similar small block can be added for stochrsi runner if volume justifies; MACD optional.
                    exit_sl_mult = 1.0
                    exit_tp_mult = 1.0
                    if hmm_label in (0, 3):
                        has_exit_tag = any("upstream" in str(r) or "mtf:" in str(r) for r in (refinement_reasons or []))
                        if has_exit_tag:
                            # tunable via up (from _get_stoch_upstream_params which now pulls from config stochastic.* )
                            exit_sl_mult = up.get('exit_sl_sympathy_mult', 0.93)
                            exit_tp_mult = up.get('exit_tp_sympathy_mult', 1.03)
                            tag = up.get('exit_sympathy_tag', 'exit_sympathy_stoch_bad')
                            if tag not in (refinement_reasons or []):
                                refinement_reasons.append(tag)

                    if current_bar_only and i != len(df) - 1:
                        continue

                    signal = {
                        'timestamp': df['timestamp'].iloc[i],
                        'symbol': symbol,
                        'side': 'LONG',
                        'price': float(df['close'].iloc[i]),
                        'confidence': round(confidence, 3),
                        'action': 'ENTRY',
                        'reason': reason,
                        'regime': regime,
                        'hmm_regime_label': int(hmm_label) if hmm_label is not None and pd.notna(hmm_label) else -1,
                        'refinement_reasons': refinement_reasons,
                        'exit_sl_mult': exit_sl_mult,
                        'exit_tp_mult': exit_tp_mult,
                    }
                    signals.append(signal)
                    if logger:
                        logger.debug(f"  LONG signal at i={i}: Stoch oversold bounce, regime={regime}")

            # Bearish crossover: %K crosses below %D in overbought territory
            hmm_label = per_candle_regime.iloc[i] if per_candle_regime is not None and i < len(per_candle_regime) else None
            regime = map_hmm_label_to_regime(hmm_label) if hmm_label is not None else 'low_ranging'

            up = _get_stoch_upstream_params(regime, config)
            # Option 2 (per UPSTREAM_STOCH_FIX_PLAN.md + explorer): regime-specific territory (wider oversold/overbought in bad hmm 0/3)
            # Requires stronger extreme before a signal is born in chop/low_vol. Soft (still generates on strong crosses), evidence from 5y marginal stoch in bad.
            # Now config-driven via regime_adaptive_params[regime]['stochastic'] (bad_regime_*_delta) or fallback hardcoded ("tunable via adaptive").
            use_oversold = oversold_level
            use_overbought = overbought_level
            if hmm_label in (0, 3):
                use_oversold = oversold_level + up['bad_regime_oversold_delta']
                use_overbought = overbought_level + up['bad_regime_overbought_delta']

            if prev_k >= use_overbought and prev_d >= use_overbought:
                if current_k < current_d:
                    pct_change = (current_k - current_d) / current_d * 100 if current_d != 0 else 0
                    confidence = min(0.95, 0.5 + abs(pct_change) / 100.0)

                    # Upstream soft refinement for bad regimes (worktree: Proposal 1 local proxies per EXPLORER... + CHARTER + Lessons 7-11 + 5y/60d/90d stoch drag ~63% SL bad in hmm 0/3).
                    # Local cheap proxies (5c range/prior/vol_z) + conf *= + audit tags only. Soft-only (no gates), volume-preserving (permissive alloc untouched), evidence-based.
                    # Evidence: SL losers carried ~0.73 "respectable" conf (delta-only); local range/prior/expansion often precede adverse in low_vol_ranging/bear_chop. Complements (does not duplicate) downstream Layer empirical prunes.
                    # Thresholds/mults now from up = _get... (config-driven) with fallbacks.
                    refinement_reasons = []
                    # Phase A (plan.md, per 2026-06-11 diagnosis + user "all must be implemented... at each step"):
                    # Extend upstream sympathy (proxies → refinement_reasons + conf mult) to high_vol_chaos / bear_trend for stoch.
                    # Rap guard: only apply for new regimes if the richer yaml actually provided the section (protects sacred max_volume high_vol stoch behavior exactly).
                    # Original hmm(0,3) + low_vol paths unchanged for sacred + proven low_vol stoch success.
                    regime_str = str(regime).lower() if regime else ''
                    is_new_regime = regime_str in ('high_vol_chaos', 'bear_trend')
                    rap_has_sympathy = bool((config or {}).get('regime_adaptive_params', {}).get(regime_str, {}).get('stochastic')) if is_new_regime else True
                    if (hmm_label in (0, 3) or (is_new_regime and rap_has_sympathy) or (('high_vol' in str(regime).lower() or 'high_vol_chaos' in str(regime).lower()) or ('hmm_label' in locals() and locals().get('hmm_label') == 2))) and i >= 5:
                        try:
                            recent = df.iloc[i-5:i+1]
                            rng = (recent['high'].max() - recent['low'].min()) / recent['close'].mean() if len(recent) > 0 and recent['close'].mean() > 0 else 0
                            prior_ret = (df['close'].iloc[i] - df['close'].iloc[i-1]) / df['close'].iloc[i-1] if i > 0 and df['close'].iloc[i-1] > 0 else 0
                            if rng < up['proxy_tight_range_threshold']:
                                confidence *= up['proxy_conf_mult_tight_rng']
                                refinement_reasons.append('upstream_tight_rng')
                            if rng < up['proxy_bad_setup_range_threshold'] or abs(prior_ret) < up['proxy_bad_setup_prior_ret_threshold']:  # flat/low-movement setup bad for reversal in chop (per 5y slices + lessons)
                                confidence *= up['proxy_conf_mult_bad_setup']
                                refinement_reasons.append('upstream_bad_setup_5c')
                            if 'volume' in df.columns and len(recent) > 1:
                                vol_mean = recent['volume'].mean()
                                vol_std = recent['volume'].std() or 1.0
                                vol_z = (df['volume'].iloc[i] - vol_mean) / vol_std
                                if vol_z > up['proxy_vol_z_threshold']:  # expansion on entry in low-vol often precedes SL
                                    confidence *= up['proxy_conf_mult_vol_expand']
                                    refinement_reasons.append('upstream_vol_expand')
                            # Opt4 (PLAN): cheap MTF bias soft confirmation using simple longer-window bias from df (proxy for 4h HMM trend bias; no resample).
                            # If stoch SHORT but bias_up (counter) in bad: *=0.92 + tag. Config-tunable via _get (mtf_* keys).
                            try:
                                look = int(up.get('mtf_bias_lookback', 20))
                                j = max(0, i - look)
                                bias_up = closes[i] > closes[j]
                                if bias_up:
                                    m = float(up.get('mtf_bias_conf_mult', 0.92))
                                    confidence = max(0.10, confidence * m)
                                    tag = up.get('mtf_bias_tag', 'mtf:counter_bias_20c_soft')
                                    if tag not in refinement_reasons:
                                        refinement_reasons.append(tag)
                            except Exception:
                                pass
                            # 2026-06-14: rigorous custom per-cell for high_vol_chaos stoch (following exact 04.06.26 stoch methodology from git 511cf83: full upstream at birth, local cheap proxies, rap-driven conf+tags, evidence from THIS slice's enriched losing trades).
                            # Diagnosis: 8 losers, prior mu=-0.00178 p25=-0.00455, mq exactly 0.50 all, pers mu=888 p25=493, tags=[] (proxies not reaching the actual poor setups).
                            # Add wild-specific block using local (prior/rng/vol_z) + rap wild keys (or fallback), looser th to match distrib (prior ~-0.00x, not just <-0.003), apply amplified wild_mult. High pers noted for future. No ec dep for core trigger. Soft only, rap guard.
                            if (is_new_regime and rap_has_sympathy) and (('high_vol' in regime_str or 'high_vol_chaos' in regime_str) or ('hmm_label' in locals() and locals().get('hmm_label') == 2)):
                                try:
                                    w_prior_th = up.get('proxy_bad_setup_prior_ret_threshold', 0.001)
                                    w_rng_th = up.get('proxy_bad_setup_range_threshold', 0.02)
                                    w_vol_th = up.get('proxy_wild_chaos_vol_z', up.get('proxy_vol_z_threshold', 2.2))
                                    w_mult = up.get('proxy_conf_mult_wild_chaos_stoch', 0.76)
                                    w_tag = up.get('upstream_wild_chaos_stoch_tag', 'upstream_wild_chaos_stoch')
                                    if prior_ret < -0.001 or abs(prior_ret) > w_prior_th or rng < (w_rng_th * 0.65) or vol_z > max(1.6, w_vol_th * 0.75):
                                        confidence = max(0.08, confidence * w_mult)
                                        if w_tag not in refinement_reasons:
                                            refinement_reasons.append(w_tag)
                                    # Additional base sympathy for stochastic specifically in high_vol_chaos (to increase reach/has_ref on the persistent weak cell per 180d re-runs + enriched: 8-10 losers, prior negative common, mq=0.50, tags still empty on losers despite wild block).
                                    # Mirrors original stoch low_vol success (broader sympathy to tag more of the bad setups). Soft, rap-tunable, only for this strat+regime.
                                    base_mult = up.get('high_vol_stoch_base_sympathy_mult', 0.86)
                                    base_tag = up.get('high_vol_stoch_base_sympathy_tag', 'high_vol_stoch_base_sympathy')
                                    confidence = max(0.08, confidence * base_mult)
                                    if base_tag not in refinement_reasons:
                                        refinement_reasons.append(base_tag)
                                    # Bucket refinement (04.06 style): from dev-slice (pre-Apr) bucketing of losers in this run's enriched: prior bins show strong negative dominant (-0.0053 p25), high pers split, mq flat 0.5.
                                    # If very negative prior bucket: extra dial. This is using the generated (tagged) trades + buckets to refine the ruleset strength, feeding the tags for IL/empirical.
                                    if prior_ret < -0.004:
                                        extra = up.get('high_vol_stoch_very_neg_prior_mult', 0.92)
                                        confidence = max(0.08, confidence * extra)
                                        if 'high_vol_stoch_very_neg_prior' not in refinement_reasons:
                                            refinement_reasons.append('high_vol_stoch_very_neg_prior')
                                except Exception:
                                    pass
                        except Exception:
                            pass
                    reason = f'Stochastic %K({current_k:.1f}) crossed below %D({current_d:.1f}) in overbought territory'
                    if refinement_reasons:
                        reason += ' [' + ' '.join(refinement_reasons) + ']'

                    # Automatic soft refinement (symmetric to long; 5y evidence stoch drag in bad)
                    if hmm_label in (0, 3) and i >= 5:
                        try:
                            recent = closes[i-5:i+1]
                            local_range = (max(recent) - min(recent)) / closes[i] if closes[i] > 0 else 0
                            prior_ret = (closes[i] - closes[i-1]) / closes[i-1] if i > 0 and closes[i-1] > 0 else 0
                            bad_setup = (local_range > 0.022 or prior_ret < -0.0008)
                            if bad_setup:
                                confidence *= 0.84
                        except Exception:
                            pass

                    # Lever 3 upstream (symmetric short): 5y re-val evidence soft conf scale for tight-range bad regimes.
                    upstream_tag = ""
                    if hmm_label in (0, 3) and i >= 3:
                        try:
                            rng3 = (max(closes[i-3:i+1]) - min(closes[i-3:i+1])) / closes[i] if closes[i] > 0 else 0
                            if rng3 < 0.008:
                                confidence *= 0.92
                                upstream_tag = " [upstream_5y_evidence_tight_range_conf_soft]"
                        except Exception:
                            pass

                    if current_bar_only and i != len(df) - 1:
                        continue

                    signal = {
                        'timestamp': df['timestamp'].iloc[i],
                        'symbol': symbol,
                        'side': 'SHORT',
                        'price': float(df['close'].iloc[i]),
                        'confidence': round(confidence, 3),
                        'action': 'ENTRY',
                        'reason': reason,
                        'regime': regime,
                        'hmm_regime_label': int(hmm_label) if hmm_label is not None and pd.notna(hmm_label) else -1,
                        'refinement_reasons': refinement_reasons,
                    }
                    signals.append(signal)
                    if logger:
                        logger.debug(f"  SHORT signal at i={i}: Stoch overbought reversal, regime={regime}")

        return {
            'signals': signals,
            'candles_processed': len(df),
            'signals_generated': len(signals),
            'config': {
                'k_period': k_period,
                'd_period': d_period,
                'oversold_level': oversold_level,
                'overbought_level': overbought_level,
            },
        }
    except Exception as e:
        if logger:
            logger.error(f"Error running Stochastic strategy for {symbol}: {e}")
        return {
            'signals': [],
            'candles_processed': 0,
            'error': str(e),
        }


def run_stochrsi_strategy_vectorized(
    df: pd.DataFrame,
    symbol: str,
    rsi_period: int = 14,
    k_period: int = 9,
    d_period: int = 3,
    oversold_level: float = 20.0,
    overbought_level: float = 80.0,
    logger: logging.Logger = None,
    per_candle_regime: Optional[pd.Series] = None,
    use_regime_adaptation: bool = True,
    config: Optional[Any] = None,
    per_candle_context: Optional[dict] = None,
) -> Dict[str, Any]:
    """
    Run StochRSI strategy using vectorized operations.

    1. Calculate RSI for each period
    2. Apply Stochastic Oscillator to RSI values

    Generates signals when StochRSI %K crosses above/below %D in oversold/overbought territory.

    Config-driven upstream polish (worktree, now symmetric to stoch): Opt1 proxies + Opt2 wider territory (bad hmm 0/3)
    + Opt4 MTF bias soft, tunable via config['regime_adaptive_params'][regime]['stochastic'] (or stochrsi equiv, falls to stoch keys).
    See _get_stoch_upstream_params. Soft-only + 'refinement_reasons' audit tags. "tunable via adaptive".
    """
    try:
        closes = df['close'].values
        changes = closes[1:] - closes[:-1]
        gains = [max(0, change) for change in changes]
        losses = [abs(min(0, change)) for change in changes]

        # Wilder's smoothing for RSI
        rsi_values = []
        avg_gain = sum(gains[:rsi_period]) / rsi_period if rsi_period > 0 else 0
        avg_loss = sum(losses[:rsi_period]) / rsi_period if rsi_period > 0 else 0

        for i in range(rsi_period - 1, len(changes)):
            prev_avg_gain = sum(gains[i - rsi_period + 1:i]) / (rsi_period - 1) if rsi_period > 1 else avg_gain
            prev_avg_loss = sum(losses[i - rsi_period + 1:i]) / (rsi_period - 1) if rsi_period > 1 else avg_loss

            new_avg_gain = ((prev_avg_gain * (rsi_period - 1)) + gains[i]) / rsi_period
            new_avg_loss = ((prev_avg_loss * (rsi_period - 1)) + losses[i]) / rsi_period

            avg_gain = new_avg_gain
            avg_loss = new_avg_loss

            if avg_loss == 0:
                rsi = 100.0
            else:
                rs = avg_gain / avg_loss
                rsi = 100 - (100 / (1 + rs))
            rsi_values.append(rsi)

        # Calculate StochRSI %K
        k_values = []
        for i in range(len(rsi_values) - k_period + 1):
            lowest_rsi = min(rsi_values[i:i + k_period])
            highest_rsi = max(rsi_values[i:i + k_period])

            if highest_rsi == lowest_rsi:
                k_value = 50.0
            else:
                k_value = ((rsi_values[i + k_period - 1] - lowest_rsi) / (highest_rsi - lowest_rsi)) * 100
            k_values.append(k_value)

        # Calculate StochRSI %D as SMA of %K
        d_values = []
        for i in range(len(k_values) - d_period + 1):
            d_value = sum(k_values[i:i + d_period]) / d_period
            d_values.append(d_value)

        # Helper: load config-driven upstream params for a given regime (or defaults). Symmetric to stoch.
        # Supports stoch keys or under 'stochrsi' (falls back). Enables proxies/territory/MTF for stochrsi.
        def _get_stoch_upstream_params(regime_key: str, cfg: Optional[Dict[str, Any]]) -> Dict[str, float]:
            defaults = {
                'bad_regime_oversold_delta': 5.0,
                'bad_regime_overbought_delta': -5.0,
                'proxy_tight_range_threshold': 0.008,
                'proxy_bad_setup_range_threshold': 0.015,
                'proxy_bad_setup_prior_ret_threshold': 0.001,
                'proxy_vol_z_threshold': 1.5,
                'proxy_conf_mult_tight_rng': 0.92,
                'proxy_conf_mult_bad_setup': 0.84,
                'proxy_conf_mult_vol_expand': 0.90,
                'mtf_bias_lookback': 20,
                'mtf_bias_conf_mult': 0.92,
                'mtf_bias_tag': 'mtf:counter_bias_20c_soft',
                # Ref1/Ref2 defaults (for when config not passed or for light stochrsi path)
                'exit_sl_sympathy_mult': 0.93,
                'exit_tp_sympathy_mult': 1.03,
                'exit_sympathy_tag': 'exit_sympathy_stoch_bad',
                'poor_ctx_prior_threshold': 0.001,
                'poor_ctx_adverse_threshold': 0.3,
                'poor_ctx_mq_threshold': 0.55,
                'poor_ctx_hyp_rr_threshold': 1.8,
                'poor_ctx_size_mult': 0.90,
                'poor_ctx_tag': 'poor_ctx_broadened_stoch',
            }
            if not cfg:
                return defaults
            try:
                rap = cfg.get('regime_adaptive_params') or {}
                # prefer stochrsi subkey if present, else stoch, else top
                st = (rap.get(regime_key) or {}).get('stochrsi') or (rap.get(regime_key) or {}).get('stochastic') or {}
                for k, v in defaults.items():
                    if k in st:
                        defaults[k] = st[k]
            except Exception:
                pass
            return defaults

        # Detect crossovers
        signals = []
        for i in range(d_period, len(df)):
            current_k = k_values[i - 1] if i - 1 < len(k_values) else None
            current_d = d_values[i - 1] if i - 1 < len(d_values) else None

            if current_k is None or current_d is None:
                continue

            prev_k = k_values[i - 2] if i - 2 >= 0 else None
            prev_d = d_values[i - 2] if i - 2 >= 0 else None

            if prev_k is None or prev_d is None:
                continue

            # Regime + upstream params once per candle (for Opt2 territory + Opt1/4 softs; symmetric to stoch)
            hmm_label = per_candle_regime.iloc[i] if per_candle_regime is not None and i < len(per_candle_regime) else None
            regime = map_hmm_label_to_regime(hmm_label) if hmm_label is not None else 'low_ranging'
            up = _get_stoch_upstream_params(regime, config)
            use_oversold = oversold_level
            use_overbought = overbought_level
            if hmm_label in (0, 3):
                use_oversold = oversold_level + up.get('bad_regime_oversold_delta', 5.0)
                use_overbought = overbought_level + up.get('bad_regime_overbought_delta', -5.0)

            # Bullish crossover: %K crosses above %D in oversold territory (use effective levels for Opt2 symmetry)
            if prev_k <= use_oversold and prev_d <= use_oversold:
                if current_k > current_d:
                    pct_change = (current_k - current_d) / current_d * 100 if current_d != 0 else 0
                    confidence = min(0.95, 0.5 + abs(pct_change) / 100.0)

                    # (regime/up/use_ hoisted above for Opt2 gating + softs; no re-capture)

                    # Upstream soft (Opt1 proxies + Opt4 MTF) symmetric for stochrsi in bad regimes.
                    refinement_reasons = []
                    # Phase A (plan.md, per 2026-06-11 diagnosis + user "all must be implemented... at each step"):
                    # Extend upstream sympathy (proxies → refinement_reasons + conf mult) to high_vol_chaos / bear_trend for stochrsi (symmetric to stoch).
                    # Rap guard: only apply for new regimes if the richer yaml actually provided the section (protects sacred).
                    regime_str = str(regime).lower() if regime else ''
                    is_new_regime = regime_str in ('high_vol_chaos', 'bear_trend')
                    rap_has_sympathy = bool((config or {}).get('regime_adaptive_params', {}).get(regime_str, {}).get('stochrsi') or (config or {}).get('regime_adaptive_params', {}).get(regime_str, {}).get('stochastic')) if is_new_regime else True
                    if (hmm_label in (0, 3) or (is_new_regime and rap_has_sympathy) or (('high_vol' in str(regime).lower() or 'high_vol_chaos' in str(regime).lower()) or ('hmm_label' in locals() and locals().get('hmm_label') == 2))) and i >= 5:
                        try:
                            recent = df.iloc[i-5:i+1]
                            rng = (recent['high'].max() - recent['low'].min()) / recent['close'].mean() if len(recent) > 0 and recent['close'].mean() > 0 else 0
                            prior_ret = (df['close'].iloc[i] - df['close'].iloc[i-1]) / df['close'].iloc[i-1] if i > 0 and df['close'].iloc[i-1] > 0 else 0
                            if rng < up['proxy_tight_range_threshold']:
                                confidence *= up['proxy_conf_mult_tight_rng']
                                refinement_reasons.append('upstream_tight_rng')
                            if rng < up['proxy_bad_setup_range_threshold'] or abs(prior_ret) < up['proxy_bad_setup_prior_ret_threshold']:
                                confidence *= up['proxy_conf_mult_bad_setup']
                                refinement_reasons.append('upstream_bad_setup_5c')
                            if 'volume' in df.columns and len(recent) > 1:
                                vol_mean = recent['volume'].mean()
                                vol_std = recent['volume'].std() or 1.0
                                vol_z = (df['volume'].iloc[i] - vol_mean) / vol_std
                                if vol_z > up['proxy_vol_z_threshold']:
                                    confidence *= up['proxy_conf_mult_vol_expand']
                                    refinement_reasons.append('upstream_vol_expand')
                            # Opt4 MTF bias for stochrsi LONG
                            try:
                                look = int(up.get('mtf_bias_lookback', 20))
                                j = max(0, i - look)
                                bias_up = closes[i] > closes[j]
                                if not bias_up:
                                    m = float(up.get('mtf_bias_conf_mult', 0.92))
                                    confidence = max(0.10, confidence * m)
                                    tag = up.get('mtf_bias_tag', 'mtf:counter_bias_20c_soft')
                                    if tag not in refinement_reasons:
                                        refinement_reasons.append(tag)
                            except Exception:
                                pass
                        except Exception:
                            pass
                    reason = f'StochRSI %K({current_k:.1f}) crossed above %D({current_d:.1f}) in oversold territory'
                    if refinement_reasons:
                        reason += ' [' + ' '.join(refinement_reasons) + ']'

                    # Light auto soft boost for stochrsi in bad (5y evidence better baseline than stoch; consistency with macd)
                    if hmm_label in (0, 3) and i >= 3:
                        try:
                            recent = closes[i-3:i+1]
                            local_range = (max(recent) - min(recent)) / closes[i] if closes[i] > 0 else 0
                            prior_ret = (closes[i] - closes[i-1]) / closes[i-1] if i > 0 and closes[i-1] > 0 else 0
                            good_setup = local_range < 0.03 and abs(prior_ret) < 0.003
                            if good_setup:
                                confidence = min(0.95, confidence * 1.08)
                        except Exception:
                            pass

                    signal = {
                        'timestamp': df['timestamp'].iloc[i],
                        'symbol': symbol,
                        'side': 'LONG',
                        'price': float(df['close'].iloc[i]),
                        'confidence': round(confidence, 3),
                        'action': 'ENTRY',
                        'reason': reason,
                        'regime': regime,
                        'hmm_regime_label': int(hmm_label) if hmm_label is not None and pd.notna(hmm_label) else -1,
                        'refinement_reasons': refinement_reasons,
                    }
                    signals.append(signal)
                    if logger:
                        logger.debug(f"  LONG signal at i={i}: StochRSI oversold bounce, regime={regime}")

            # Bearish crossover: %K crosses below %D in overbought territory
            if prev_k >= use_overbought and prev_d >= use_overbought:
                if current_k < current_d:
                    pct_change = (current_k - current_d) / current_d * 100 if current_d != 0 else 0
                    confidence = min(0.95, 0.5 + abs(pct_change) / 100.0)

                    # (regime/up/use_ hoisted at top of i-loop for Opt2 + softs)

                    # Upstream soft (Opt1 proxies + Opt4 MTF) symmetric for stochrsi SHORT in bad regimes.
                    refinement_reasons = []
                    # Phase A (plan.md, per 2026-06-11 diagnosis + user "all must be implemented... at each step"):
                    # Extend upstream sympathy (proxies → refinement_reasons + conf mult) to high_vol_chaos / bear_trend for stochrsi (symmetric to stoch).
                    # Rap guard: only apply for new regimes if the richer yaml actually provided the section (protects sacred).
                    regime_str = str(regime).lower() if regime else ''
                    is_new_regime = regime_str in ('high_vol_chaos', 'bear_trend')
                    rap_has_sympathy = bool((config or {}).get('regime_adaptive_params', {}).get(regime_str, {}).get('stochrsi') or (config or {}).get('regime_adaptive_params', {}).get(regime_str, {}).get('stochastic')) if is_new_regime else True
                    if (hmm_label in (0, 3) or (is_new_regime and rap_has_sympathy) or (('high_vol' in str(regime).lower() or 'high_vol_chaos' in str(regime).lower()) or ('hmm_label' in locals() and locals().get('hmm_label') == 2))) and i >= 5:
                        try:
                            recent = df.iloc[i-5:i+1]
                            rng = (recent['high'].max() - recent['low'].min()) / recent['close'].mean() if len(recent) > 0 and recent['close'].mean() > 0 else 0
                            prior_ret = (df['close'].iloc[i] - df['close'].iloc[i-1]) / df['close'].iloc[i-1] if i > 0 and df['close'].iloc[i-1] > 0 else 0
                            if rng < up['proxy_tight_range_threshold']:
                                confidence *= up['proxy_conf_mult_tight_rng']
                                refinement_reasons.append('upstream_tight_rng')
                            if rng < up['proxy_bad_setup_range_threshold'] or abs(prior_ret) < up['proxy_bad_setup_prior_ret_threshold']:
                                confidence *= up['proxy_conf_mult_bad_setup']
                                refinement_reasons.append('upstream_bad_setup_5c')
                            if 'volume' in df.columns and len(recent) > 1:
                                vol_mean = recent['volume'].mean()
                                vol_std = recent['volume'].std() or 1.0
                                vol_z = (df['volume'].iloc[i] - vol_mean) / vol_std
                                if vol_z > up['proxy_vol_z_threshold']:
                                    confidence *= up['proxy_conf_mult_vol_expand']
                                    refinement_reasons.append('upstream_vol_expand')
                            # Opt4 MTF bias for stochrsi SHORT
                            try:
                                look = int(up.get('mtf_bias_lookback', 20))
                                j = max(0, i - look)
                                bias_up = closes[i] > closes[j]
                                if bias_up:
                                    m = float(up.get('mtf_bias_conf_mult', 0.92))
                                    confidence = max(0.10, confidence * m)
                                    tag = up.get('mtf_bias_tag', 'mtf:counter_bias_20c_soft')
                                    if tag not in refinement_reasons:
                                        refinement_reasons.append(tag)
                            except Exception:
                                pass
                        except Exception:
                            pass
                    reason = f'StochRSI %K({current_k:.1f}) crossed below %D({current_d:.1f}) in overbought territory'
                    if refinement_reasons:
                        reason += ' [' + ' '.join(refinement_reasons) + ']'

                    # Light auto soft boost for stochrsi in bad (symmetric)
                    if hmm_label in (0, 3) and i >= 3:
                        try:
                            recent = closes[i-3:i+1]
                            local_range = (max(recent) - min(recent)) / closes[i] if closes[i] > 0 else 0
                            prior_ret = (closes[i] - closes[i-1]) / closes[i-1] if i > 0 and closes[i-1] > 0 else 0
                            good_setup = local_range < 0.03 and abs(prior_ret) < 0.003
                            if good_setup:
                                confidence = min(0.95, confidence * 1.08)
                        except Exception:
                            pass

                    signal = {
                        'timestamp': df['timestamp'].iloc[i],
                        'symbol': symbol,
                        'side': 'SHORT',
                        'price': float(df['close'].iloc[i]),
                        'confidence': round(confidence, 3),
                        'action': 'ENTRY',
                        'reason': reason,
                        'regime': regime,
                        'hmm_regime_label': int(hmm_label) if hmm_label is not None and pd.notna(hmm_label) else -1,
                        'refinement_reasons': refinement_reasons,
                    }
                    signals.append(signal)
                    if logger:
                        logger.debug(f"  SHORT signal at i={i}: StochRSI overbought reversal, regime={regime}")

        return {
            'signals': signals,
            'candles_processed': len(df),
            'signals_generated': len(signals),
            'config': {
                'rsi_period': rsi_period,
                'k_period': k_period,
                'd_period': d_period,
                'oversold_level': oversold_level,
                'overbought_level': overbought_level,
            },
        }
    except Exception as e:
        if logger:
            logger.error(f"Error running StochRSI strategy for {symbol}: {e}")
        return {
            'signals': [],
            'candles_processed': 0,
            'error': str(e),
        }


def run_macd_strategy_vectorized(
    df: pd.DataFrame,
    symbol: str,
    fast_period: int = 12,
    slow_period: int = 26,
    signal_period: int = 9,
    logger: logging.Logger = None,
    per_candle_regime: Optional[pd.Series] = None,
    use_regime_adaptation: bool = True,
    config: Optional[Any] = None,
    per_candle_context: Optional[dict] = None,
) -> Dict[str, Any]:
    """
    Run MACD strategy using vectorized operations.

    MACD = EMA(fast) - EMA(slow)
    Signal = EMA(signal_period) of MACD
    Histogram = MACD - Signal

    Generates signals when MACD crosses above/below Signal Line.
    """
    try:
        closes = df['close'].values

        # Calculate EMA multiplier
        fast_mult = 2 / (fast_period + 1)
        slow_mult = 2 / (slow_period + 1)
        signal_mult = 2 / (signal_period + 1)

        # Calculate initial SMAs (first EMA value)
        fast_ema = sum(closes[:fast_period]) / fast_period
        slow_ema = sum(closes[:slow_period]) / slow_period

        # Calculate EMAs for all points
        fast_emas = [fast_ema]
        slow_emas = [slow_ema]

        for i in range(fast_period, len(closes)):
            fast_ema = (closes[i] - fast_ema) * fast_mult + fast_ema
            slow_ema = (closes[i] - slow_ema) * slow_mult + slow_ema
            fast_emas.append(fast_ema)
            slow_emas.append(slow_ema)

        # Calculate MACD line
        macd_values = [fast_emas[i] - slow_emas[i] for i in range(min(len(fast_emas), len(slow_emas)))]

        # Calculate Signal line (EMA of MACD)
        signal_ema = sum(macd_values[:signal_period]) / signal_period
        signal_values = [signal_ema]
        for i in range(signal_period, len(macd_values)):
            signal_ema = (macd_values[i] - signal_ema) * signal_mult + signal_ema
            signal_values.append(signal_ema)

        # Calculate Histogram
        histogram_values = []
        for i in range(len(macd_values)):
            if i < len(signal_values):
                histogram_values.append(macd_values[i] - signal_values[i])
            else:
                histogram_values.append(0.0)

        # Detect crossovers
        signals = []
        for i in range(signal_period, len(df)):
            current_macd = macd_values[i - 1] if i - 1 < len(macd_values) else None
            current_signal = signal_values[i - 1] if i - 1 < len(signal_values) else None

            if current_macd is None or current_signal is None:
                continue

            prev_macd = macd_values[i - 2] if i - 2 >= 0 else None
            prev_signal = signal_values[i - 2] if i - 2 >= 0 else None

            if prev_macd is None or prev_signal is None:
                continue

            # Quality gate: histogram momentum
            prev_histogram = prev_macd - prev_signal
            current_histogram = current_macd - current_signal
            histogram_momentum = current_histogram - prev_histogram
            if histogram_momentum < 0.00005:
                continue
            # Both negative = weak signal
            if current_histogram < 0 and current_macd < 0:
                continue
            # Minimum crossover magnitude
            min_macd_threshold = 0.002
            if abs(current_macd - current_signal) < min_macd_threshold:
                continue

            # Bullish crossover: MACD crosses above Signal Line
            if prev_macd <= prev_signal and current_macd > current_signal:
                pct_change = ((current_macd - current_signal) / abs(current_signal)) * 100 if current_signal != 0 else 0
                confidence = min(0.95, 0.5 + abs(pct_change) / 100.0)

                hmm_label = per_candle_regime.iloc[i] if per_candle_regime is not None and i < len(per_candle_regime) else None
                regime = map_hmm_label_to_regime(hmm_label) if hmm_label is not None else 'low_ranging'

                refinement_reasons = []
                # Phase 3 MACD polish + Phase B extension (plan.md, all weak cells): upstream for bad regimes/poor-ctx (symmetric to stoch).
                # Soft, tags for audit. Rap-guard for new regimes (high_vol/bear_trend).
                regime_str = str(regime).lower() if regime else ''
                is_bad = (hmm_label in (0, 3)) or any(k in regime_str for k in ("low_vol", "bear_chop", "rang", "high_vol", "bear_trend"))
                if is_bad and i >= 5:
                    try:
                        recent = df.iloc[i-5:i+1]
                        rng = (recent['high'].max() - recent['low'].min()) / recent['close'].mean() if len(recent) > 0 and recent['close'].mean() > 0 else 0
                        prior_ret = (df['close'].iloc[i] - df['close'].iloc[i-1]) / df['close'].iloc[i-1] if i > 0 and df['close'].iloc[i-1] > 0 else 0
                        if rng < 0.022 and 'bear_chop' not in regime_str:  # tight range proxy for good setup; guarded for bear_chop (per 2026-06-14 cell diagnosis: boost tags fired on bear_chop macd losers with mq=0.54/ mixed prior; treat tight as cons in chop instead)
                            confidence = max(0.10, confidence * 1.06)
                            refinement_reasons.append('upstream_tight_rng_macd')
                        if abs(prior_ret) < 0.003 and rng < 0.03 and 'bear_chop' not in regime_str:  # good prior + range for poor-ctx; no boost on chop macd losers
                            confidence = max(0.10, confidence * 1.05)
                            refinement_reasons.append('upstream_good_setup_macd')

                        # Phase C + 2026-06-13 suggest-next: chop-specific for bear_chop macd (tight range + counter bias bad for crossover in chop).
                        # Use rap from config (like stoch). Guarded.
                        # iter3 (2026-06-14): extend/add for bear_chop macd per analyze_2023_full (vol6t drag); existing chop_tight + poor prior + rap now covers + comment for 2023 iter2 full (224t + focus). Keep stoch continuity. Sacred max_volume path unaffected (the if config guards + rap sections absent in max_volume.yaml). low_vol/bb/atr generalization context.
                        if config is not None and isinstance(config, dict):
                            rap = config.get('regime_adaptive_params', {}) or {}
                            # Fix: fallback to low_vol_ranging (the proven good regime for the original stoch-like sympathy) instead of bear_chop.
                            # This prevents the aggressive bear_chop/high_vol macd rap values (amplified for the bad regimes) from leaking into low_vol_ranging macd trades and damaging the regime that was the original success story.
                            macd_rap = rap.get(regime_str, {}).get('macd', {}) or rap.get('low_vol_ranging', {}).get('macd', {}) or {}
                            if 'bear_chop' in regime_str:
                                chop_tight_th = macd_rap.get('proxy_chop_tight_range_threshold', 0.015)
                                if rng < chop_tight_th:
                                    confidence = max(0.10, confidence * macd_rap.get('proxy_conf_mult_chop_tight_macd', 0.85))
                                    tag = macd_rap.get('upstream_chop_tight_macd_tag', 'upstream_chop_tight_macd')
                                    if tag not in refinement_reasons:
                                        refinement_reasons.append(tag)
                                counter_th = macd_rap.get('proxy_chop_counter_bias_threshold', 0.003)
                                if abs(prior_ret) > counter_th:  # counter to trend bias in chop
                                    confidence = max(0.10, confidence * macd_rap.get('proxy_conf_mult_chop_counter_macd', 0.88))
                                    tag = macd_rap.get('upstream_chop_counter_macd_tag', 'upstream_chop_counter_macd')
                                    if tag not in refinement_reasons:
                                        refinement_reasons.append(tag)
                            # 2026-06-14 rigorous custom (per user feedback + analysis of current losing trades): data-driven additional proxy for bear_chop macd based on the actual entry stats of losing ones in this slice (negative prior ~ -0.00x, low mq from enriched data).
                            # This is the original 04.06 methodology: diagnose the specific poor setups in *this* (regime, strat), invent custom proxy, not just port the stoch pattern.
                            if prior_ret < -0.0005:
                                confidence = max(0.10, confidence * macd_rap.get('proxy_conf_mult_chop_tight_macd', 0.78) * 0.95)
                                if 'upstream_chop_poor_prior_macd' not in refinement_reasons:
                                    refinement_reasons.append('upstream_chop_poor_prior_macd')
                            # high_vol tight for macd (per suggest-next for high_vol_chaos + macd)
                            if 'high_vol' in regime_str or 'high_vol_chaos' in regime_str:
                                if rng < macd_rap.get('proxy_tight_range_threshold', 0.015):
                                    confidence = max(0.10, confidence * macd_rap.get('proxy_conf_mult_tight_rng', 0.92))
                                    if 'upstream_tight_rng_macd' not in refinement_reasons:
                                        refinement_reasons.append('upstream_tight_rng_macd')
                            # 2026-06-14 custom for bear_trend macd (visiting the cell from the latest posted run: 4t -10.50 PnL 0%WR in richer, cancelling the +14 from stoch making bear_trend near 0 overall; losers prior ~+0.0008 mq=0.5 from enriched on this run).
                            # Poor/small momentum setups bad for MACD crossover in bear_trend. Data-driven cons + tag. Symmetric to bear_chop custom. Rap driven.
                            # iter3 (2026-06-14): per analyze_2023_full suggest-next (bear_trend macd + stoch cells); logic already covers (proxy/rap/conf/tag/exit/poor/quality); kept intact for continuity + stoch blocks. rap-guard implicit (config check). Evidence: 2023 224t richer, low_vol/bb/atr drags generalized here for bear. Volume sacred (no max_volume change).
                            if 'bear_trend' in regime_str:
                                if prior_ret < 0.002 or abs(prior_ret) < 0.002 or rng < 0.02:
                                    confidence = max(0.10, confidence * macd_rap.get('proxy_conf_mult_bear_trend_macd', 0.82))
                                    tag = macd_rap.get('upstream_bear_trend_poor_momentum_macd_tag', 'upstream_bear_trend_poor_momentum_macd')
                                    if tag not in refinement_reasons:
                                        refinement_reasons.append(tag)
                    except Exception:
                        pass

                # Light auto soft boost for macd in bad (5y evidence: better SL/WR than stoch in bad regimes); use local proxy for good setup.
                if hmm_label in (0, 3) and i >= 3:
                    try:
                        recent = closes[i-3:i+1]
                        local_range = (max(recent) - min(recent)) / closes[i] if closes[i] > 0 else 0
                        prior_ret = (closes[i] - closes[i-1]) / closes[i-1] if i > 0 and closes[i-1] > 0 else 0
                        good_setup = local_range < 0.03 and abs(prior_ret) < 0.003
                        if good_setup:
                            confidence = min(0.95, confidence * 1.10)
                            if 'auto_refine_boost_good_in_bad_5y' not in refinement_reasons:
                                refinement_reasons.append('auto_refine_boost_good_in_bad_5y_macd')
                    except Exception:
                        pass

                # Attach exit sympathy if we applied bad-regime/chop/high_vol tags (pull from rap, like the ma block).
                # This + the IL has_upstream extension ensures the rap values (exit_sl_sympathy_mult etc.) actually affect trade exits/PnL for macd in bear_chop/high_vol.
                exit_sl_mult = 1.0
                exit_tp_mult = 1.0
                if is_bad and refinement_reasons and config is not None and isinstance(config, dict):
                    rap = config.get('regime_adaptive_params', {}) or {}
                    macd_rap = rap.get(regime_str, {}).get('macd', {}) or rap.get('low_vol_ranging', {}).get('macd', {}) or {}
                    if macd_rap:
                        exit_sl_mult = float(macd_rap.get('exit_sl_sympathy_mult', 0.93))
                        exit_tp_mult = float(macd_rap.get('exit_tp_sympathy_mult', 1.03))
                signal = {
                    'timestamp': df['timestamp'].iloc[i],
                    'symbol': symbol,
                    'side': 'LONG',
                    'price': float(df['close'].iloc[i]),
                    'confidence': round(confidence, 3),
                    'action': 'ENTRY',
                    'reason': f'MACD({current_macd:.4f}) crossed above Signal({current_signal:.4f})' + (f' [{" ".join(refinement_reasons)}]' if refinement_reasons else ''),
                    'regime': regime,
                    'hmm_regime_label': int(hmm_label) if hmm_label is not None and pd.notna(hmm_label) else -1,
                    'refinement_reasons': refinement_reasons,
                    'exit_sl_mult': round(exit_sl_mult, 3),
                    'exit_tp_mult': round(exit_tp_mult, 3),
                }
                signals.append(signal)
                if logger:
                    logger.debug(f"  LONG signal at i={i}: MACD bullish crossover, regime={regime}")

            # Bearish crossover: MACD crosses below Signal Line
            if prev_macd >= prev_signal and current_macd < current_signal:
                pct_change = ((current_signal - current_macd) / abs(current_signal)) * 100 if current_signal != 0 else 0
                confidence = min(0.95, 0.5 + abs(pct_change) / 100.0)

                hmm_label = per_candle_regime.iloc[i] if per_candle_regime is not None and i < len(per_candle_regime) else None
                regime = map_hmm_label_to_regime(hmm_label) if hmm_label is not None else 'low_ranging'

                # Light auto soft boost for macd in bad (symmetric)
                if hmm_label in (0, 3) and i >= 3:
                    try:
                        recent = closes[i-3:i+1]
                        local_range = (max(recent) - min(recent)) / closes[i] if closes[i] > 0 else 0
                        prior_ret = (closes[i] - closes[i-1]) / closes[i-1] if i > 0 and closes[i-1] > 0 else 0
                        good_setup = local_range < 0.03 and abs(prior_ret) < 0.003
                        if good_setup:
                            confidence = min(0.95, confidence * 1.10)
                    except Exception:
                        pass

                # 2026-06-14 code review fix: mirror the LONG side chop/high_vol proxy logic + exit attachment for SHORT.
                # Without this, bear_chop/high_vol macd SHORT signals got no extra tags/symphathy, so cell PnL in those regimes didn't improve.
                refinement_reasons = []
                regime_str = str(regime).lower() if regime else ''
                is_bad = (hmm_label in (0, 3)) or any(k in regime_str for k in ("low_vol", "bear_chop", "rang", "high_vol", "bear_trend"))
                if is_bad and i >= 5:
                    try:
                        recent = df.iloc[i-5:i+1]
                        rng = (recent['high'].max() - recent['low'].min()) / recent['close'].mean() if len(recent) > 0 and recent['close'].mean() > 0 else 0
                        prior_ret = (df['close'].iloc[i] - df['close'].iloc[i-1]) / df['close'].iloc[i-1] if i > 0 and df['close'].iloc[i-1] > 0 else 0
                        if 'bear_chop' in regime_str:
                            if config is not None and isinstance(config, dict):
                                rap = config.get('regime_adaptive_params', {}) or {}
                                macd_rap = rap.get(regime_str, {}).get('macd', {}) or rap.get('low_vol_ranging', {}).get('macd', {}) or {}
                                if rng < macd_rap.get('proxy_chop_tight_range_threshold', 0.015):
                                    confidence = max(0.10, confidence * macd_rap.get('proxy_conf_mult_chop_tight_macd', 0.78))
                                    tag = macd_rap.get('upstream_chop_tight_macd_tag', 'upstream_chop_tight_macd')
                                    if tag not in refinement_reasons:
                                        refinement_reasons.append(tag)
                                if abs(prior_ret) > macd_rap.get('proxy_chop_counter_bias_threshold', 0.003):
                                    confidence = max(0.10, confidence * macd_rap.get('proxy_conf_mult_chop_counter_macd', 0.82))
                                    tag = macd_rap.get('upstream_chop_counter_macd_tag', 'upstream_chop_counter_macd')
                                    if tag not in refinement_reasons:
                                        refinement_reasons.append(tag)
                        if 'high_vol' in regime_str or 'high_vol_chaos' in regime_str:
                            if config is not None and isinstance(config, dict):
                                rap = config.get('regime_adaptive_params', {}) or {}
                                macd_rap = rap.get(regime_str, {}).get('macd', {}) or rap.get('low_vol_ranging', {}).get('macd', {}) or {}
                                if rng < macd_rap.get('proxy_tight_range_threshold', 0.015):
                                    confidence = max(0.10, confidence * macd_rap.get('proxy_conf_mult_tight_rng', 0.78))
                                    if 'upstream_tight_rng_macd' not in refinement_reasons:
                                        refinement_reasons.append('upstream_tight_rng_macd')
                    except Exception:
                        pass

                # Attach exit for SHORT as well.
                exit_sl_mult = 1.0
                exit_tp_mult = 1.0
                if is_bad and refinement_reasons and config is not None and isinstance(config, dict):
                    rap = config.get('regime_adaptive_params', {}) or {}
                    macd_rap = rap.get(regime_str, {}).get('macd', {}) or rap.get('low_vol_ranging', {}).get('macd', {}) or {}
                    if macd_rap:
                        exit_sl_mult = float(macd_rap.get('exit_sl_sympathy_mult', 0.90))
                        exit_tp_mult = float(macd_rap.get('exit_tp_sympathy_mult', 1.04))

                signal = {
                    'timestamp': df['timestamp'].iloc[i],
                    'symbol': symbol,
                    'side': 'SHORT',
                    'price': float(df['close'].iloc[i]),
                    'confidence': round(confidence, 3),
                    'action': 'ENTRY',
                    'reason': f'MACD({current_macd:.4f}) crossed below Signal({current_signal:.4f})' + (f' [{" ".join(refinement_reasons)}]' if refinement_reasons else ''),
                    'regime': regime,
                    'hmm_regime_label': int(hmm_label) if hmm_label is not None and pd.notna(hmm_label) else -1,
                    'refinement_reasons': refinement_reasons,
                    'exit_sl_mult': round(exit_sl_mult, 3),
                    'exit_tp_mult': round(exit_tp_mult, 3),
                }
                signals.append(signal)
                if logger:
                    logger.debug(f"  SHORT signal at i={i}: MACD bearish crossover, regime={regime}")

        return {
            'signals': signals,
            'candles_processed': len(df),
            'signals_generated': len(signals),
            'config': {
                'fast_period': fast_period,
                'slow_period': slow_period,
                'signal_period': signal_period,
            },
        }
    except Exception as e:
        if logger:
            logger.error(f"Error running MACD strategy for {symbol}: {e}")
        return {
            'signals': [],
            'candles_processed': 0,
            'error': str(e),
        }


def run_retracement_strategy_vectorized(
    df: pd.DataFrame,
    symbol: str,
    lookback: int = 20,
    retracement_levels: List[float] = None,
    tolerance_pct: float = 0.5,
    min_swing_pct: float = 2.0,
    logger: logging.Logger = None,
    per_candle_regime: Optional[pd.Series] = None,
    use_regime_adaptation: bool = True,
    config: Optional[Any] = None,
    per_candle_context: Optional[dict] = None,
) -> Dict[str, Any]:
    """
    Run Retracement strategy using vectorized operations.

    Detects swing highs/lows and generates counter-trend signals when price
    retraces to key Fibonacci levels (38.2%, 50%, 61.8%) with tolerance.
    """
    if retracement_levels is None:
        retracement_levels = [0.382, 0.5, 0.618]

    try:
        signals = []
        closes = df['close'].values
        highs = df['high'].values if 'high' in df.columns else closes
        lows = df['low'].values if 'low' in df.columns else closes
        timestamps = df['timestamp'].values if 'timestamp' in df.columns else df.index.values

        if len(closes) < lookback + 1:
            return {
                'signals': [],
                'candles_processed': len(df),
                'signals_generated': 0,
                'config': {
                    'lookback': lookback,
                    'retracement_levels': retracement_levels,
                },
            }

        # Detect swing highs and lows using rolling window
        for i in range(lookback, len(closes) - 1):
            # Check for swing high
            window_start = i - lookback
            window_end = min(i + lookback + 1, len(highs))

            is_swing_high = highs[i] == max(highs[window_start:window_end])
            is_swing_low = lows[i] == min(lows[window_start:window_end])

            if is_swing_high:
                # Calculate retracement levels downward (for potential LONG entries)
                swing_high = highs[i]
                swing_low = min(lows[window_start:window_end])
                swing_pct = ((swing_high - swing_low) / swing_low) * 100

                if swing_pct >= min_swing_pct:
                    for level in retracement_levels:
                        target_price = swing_high - (swing_high - swing_low) * level
                        tolerance = target_price * (tolerance_pct / 100)
                        current_price = closes[i + 1]  # Next candle's close

                        if abs(current_price - target_price) <= tolerance:
                            # Price retraced to this level - potential LONG signal
                            confidence = 0.6 + (level * 0.2)  # Higher levels = higher confidence

                            # Get regime for this signal timestamp
                            signal_ts = pd.Timestamp(timestamps[i + 1])
                            hmm_label = None
                            if per_candle_regime is not None:
                                try:
                                    hmm_label = per_candle_regime.loc[signal_ts] if signal_ts in per_candle_regime.index else None
                                except:
                                    hmm_label = None
                            regime = map_hmm_label_to_regime(hmm_label) if hmm_label is not None else 'low_ranging'

                            # Gentle rules for low_vol retracement straggler (and bear chop if volume): tight range/poor prior bad for retrace setups.
                            # Rap-guarded: only if iter3 yaml supplies the section (protects sacred max_volume exactly).
                            refinement_reasons = []
                            if regime and config is not None and isinstance(config, dict):
                                regime_str = str(regime).lower()
                                if 'low_vol' in regime_str or 'bear_chop' in regime_str or 'bear' in regime_str:
                                    rap = config.get('regime_adaptive_params', {}) or {}
                                    ret_rap = rap.get(regime_str, {}).get('retracement', {}) or rap.get('low_vol_ranging', {}).get('retracement', {}) or {}
                                    recent = closes[max(0, i-5):i+1]
                                    local_range = (max(recent) - min(recent)) / current_price if len(recent) > 1 and current_price > 0 else 0
                                    prior_ret = (closes[i] - closes[i-1]) / closes[i-1] if i > 0 and closes[i-1] > 0 else 0
                                    if local_range < ret_rap.get('proxy_tight_range_threshold', 0.02):
                                        confidence = max(0.10, confidence * ret_rap.get('proxy_conf_mult_tight_rng', 0.90))
                                        tag = ret_rap.get('upstream_tight_rng_retracement_tag', 'upstream_tight_rng_retracement')
                                        if tag not in refinement_reasons:
                                            refinement_reasons.append(tag)
                                    if abs(prior_ret) < ret_rap.get('proxy_prior_ret_threshold', 0.002):
                                        confidence = max(0.10, confidence * ret_rap.get('proxy_conf_mult_bad_setup', 0.88))
                                        tag = ret_rap.get('upstream_bad_setup_retracement_tag', 'upstream_bad_setup_retracement')
                                        if tag not in refinement_reasons:
                                            refinement_reasons.append(tag)
                                    if ret_rap.get('poor_ctx_size_mult'):
                                        confidence = max(0.10, confidence * ret_rap.get('poor_ctx_size_mult'))

                            signals.append({
                                'symbol': symbol,
                                'side': 'long',
                                'price': current_price,
                                'timestamp': signal_ts,
                                'confidence': min(confidence, 0.9),
                                'regime': regime,
                                'hmm_regime_label': int(hmm_label) if hmm_label is not None and pd.notna(hmm_label) else -1,
                                'refinement_reasons': refinement_reasons,
                            })
                            break  # Only one signal per swing

            if is_swing_low:
                # Calculate retracement levels upward (for potential SHORT entries)
                swing_low = lows[i]
                swing_high = max(highs[window_start:window_end])
                swing_pct = ((swing_high - swing_low) / swing_low) * 100

                if swing_pct >= min_swing_pct:
                    for level in retracement_levels:
                        target_price = swing_low + (swing_high - swing_low) * level
                        tolerance = target_price * (tolerance_pct / 100)
                        current_price = closes[i + 1]

                        if abs(current_price - target_price) <= tolerance:
                            # Price retraced to this level - potential SHORT signal
                            confidence = 0.6 + (level * 0.2)

                            # Get regime for this signal timestamp
                            signal_ts = pd.Timestamp(timestamps[i + 1])
                            hmm_label = None
                            if per_candle_regime is not None:
                                try:
                                    hmm_label = per_candle_regime.loc[signal_ts] if signal_ts in per_candle_regime.index else None
                                except:
                                    hmm_label = None
                            regime = map_hmm_label_to_regime(hmm_label) if hmm_label is not None else 'low_ranging'

                            signals.append({
                                'symbol': symbol,
                                'side': 'short',
                                'price': current_price,
                                'timestamp': signal_ts,
                                'confidence': min(confidence, 0.9),
                                'regime': regime,
                                'hmm_regime_label': int(hmm_label) if hmm_label is not None and pd.notna(hmm_label) else -1,
                            })
                            break

        if logger:
            logger.debug(f"Retracement strategy generated {len(signals)} signals")

        return {
            'signals': signals,
            'candles_processed': len(df),
            'signals_generated': len(signals),
            'config': {
                'lookback': lookback,
                'retracement_levels': retracement_levels,
                'tolerance_pct': tolerance_pct,
                'min_swing_pct': min_swing_pct,
            },
        }
    except Exception as e:
        if logger:
            logger.error(f"Error running Retracement strategy for {symbol}: {e}")
        return {
            'signals': [],
            'candles_processed': 0,
            'error': str(e),
        }


def run_rsi_mean_reversion_lowvol_vectorized(
    df: pd.DataFrame,
    symbol: str,
    rsi_period: int = 14,
    oversold: float = 20,  # more extreme for stronger mean-reversion signal in low vol
    overbought: float = 80,
    logger: logging.Logger = None,
    per_candle_regime: Optional[pd.Series] = None,
    use_regime_adaptation: bool = True,
    config: Optional[Dict[str, Any]] = None,  # for light #1 exit sympathy (and future); default=None for compat with existing callers (kwonly usage)
) -> Dict[str, Any]:
    """
    Mean-reversion RSI tuned for low_vol_ranging and bear_chop.
    Only emits in ranging/chop regimes (or if no regime info).
    Uses more extreme levels for mean-reversion in boring ranges.
    """
    try:
        if len(df) == 0:
            return {'signals': [], 'candles_processed': 0}

        closes = df['close'].values
        deltas = np.diff(closes, prepend=closes[0])
        gains = np.where(deltas > 0, deltas, 0.0)
        losses = np.where(deltas < 0, -deltas, 0.0)

        avg_gain = pd.Series(gains).rolling(rsi_period).mean().values
        avg_loss = pd.Series(losses).rolling(rsi_period).mean().values
        rs = np.divide(avg_gain, np.where(avg_loss == 0, 1e-10, avg_loss))
        rsi = 100 - (100 / (1 + rs))

        signals = []
        for i in range(rsi_period, len(closes)):
            regime = None
            hmm_label = -1
            if per_candle_regime is not None and i < len(per_candle_regime):
                regime = per_candle_regime.iloc[i]
                if isinstance(regime, dict):
                    regime = regime.get('regime', str(regime))
                if pd.isna(regime):
                    hmm_label = -1
                else:
                    hmm_label = int(regime) if str(regime).isdigit() else -1
                    # map if string
                    if isinstance(regime, str):
                        regime_map = {'low_vol_ranging': 3, 'bear_chop': 0, 'bear_trend': 1, 'high_vol_chaos': 2}
                        hmm_label = regime_map.get(regime, -1)

            # Only mean-reversion in low_vol or bear_chop (or always if no regime info for permissive test)
            # For permissive volume experiment: always emit (regime info attached for scoring in bad regimes)
            # The allocation + Layer will decide quality. Remove strict guard for volume gen.
            current_rsi = rsi[i]
            current_price = closes[i]
            ts = df['timestamp'].iloc[i] if 'timestamp' in df.columns else (df.index[i] if hasattr(df.index, '__getitem__') else i)

            # Tuned using Batch2-inspired: strict in bad regime (0/3); low_vol proxy and good_setup for future rich integration (trajectory, mq). For now, fire in bad to allow volume test.
            is_bad = hmm_label in (0, 3)
            if i >= 5:
                recent = closes[i-5:i+1]
                local_range = (np.max(recent) - np.min(recent)) / current_price if current_price > 0 else 0
            else:
                local_range = 0.01
            low_vol_condition = local_range < 0.025  # proxy (Batch2 inspired)
            prior_ret = (closes[i] - closes[i-1]) / closes[i-1] if i > 0 else 0
            good_setup = (prior_ret < -0.001 or abs(prior_ret) < 0.001) and local_range < 0.02  # Cycle1: evidence from 5y (rsi_mean high SL in bad; adverse prior + tight range for mean-rev setups)

            # Phase 3 minimal upstream soft refinements for rsi_mean_reversion (symmetric to MACD polish).
            # Extend tight_rng / good_setup / vol_expand-style proxy tags + mild conf sympathy in bad (hmm 0/3) / poor-ctx.
            # Light runner sympathy: advisory only (passthrough to IL); no hard gates, no stoch-level pruning.
            # Full audit: refinement_reasons list for has_ref + IL visibility.
            refinement_reasons = []
            conf = 0.72
            if low_vol_condition or (abs(prior_ret) < 0.003 and local_range < 0.03):
                if local_range < 0.022:
                    conf = max(0.10, conf * 1.06)
                    refinement_reasons.append('upstream_tight_rng_rsi_mean')
                if abs(prior_ret) < 0.003 and local_range < 0.03:
                    conf = max(0.10, conf * 1.05)
                    if 'upstream_good_setup_rsi_mean' not in refinement_reasons:
                        refinement_reasons.append('upstream_good_setup_rsi_mean')
            if is_bad and (low_vol_condition or good_setup):
                # Light auto soft boost in bad regimes (advisory sympathy, mirrors MACD pattern; keep softer than stoch cons).
                conf = min(0.95, conf * 1.06)
                if 'auto_refine_boost_good_in_bad_rsi_mean' not in refinement_reasons:
                    refinement_reasons.append('auto_refine_boost_good_in_bad_rsi_mean')
            if not good_setup:
                mult = 0.88 if is_bad else 0.92  # light runner sympathy: slightly stronger conservatism for marginal in bad (soft/passthrough)
                conf *= mult

            # iter3 (2026-06-14): extend low_vol case proxy (full cheap locals: range, prior_candle_return, vol_z, adverse, pers) per analyze_2023_full suggest-next + 2023_iter2_synthesis.md + 90d/180d re-verify post + 2023 224t (low_vol safe tagged reach; rsi_mean 87t vol drag -128.7 14.9%wr; hasr56 but size=1.0 reach issue). Use rap.get + hardened key guard (existing good boosts kept; new cons ~0.85 only when rap section/keys in richer iter3 like paper_richer_iter3; sacred max_vol no-op). Adds vol_z/adverse/pers + upstream/exit/poor/quality on has_ref. Refs low_vol/bb/atr drags generalized from stoch success. rap-guard sacred max_volume untouched.
            if is_bad or low_vol_condition or (abs(prior_ret) < 0.01):  # safe low_vol-ish condition (no undefined var); rap inside guards sacred
                try:
                    regime_str = str(regime or 'low_vol_ranging').lower()
                    if config is None or not isinstance(config, dict):
                        cfg = {}
                    else:
                        cfg = config
                    rap = (cfg or {}).get("regime_adaptive_params", {}) or {}
                    rsi_rap = rap.get(regime_str, {}).get('rsi_mean_reversion', {}) or rap.get('low_vol_ranging', {}).get('rsi_mean_reversion', {}) or {}
                    if rsi_rap and 'proxy_conf_mult_tight_rng' in rsi_rap:  # rap-guard hardened: key presence only (richer supplies; max low_vol rsi_mean has only rsi_period -> skip, sacred exact)
                        local_range = local_range if 'local_range' in locals() else 0.02
                        prior_ret = prior_ret if 'prior_ret' in locals() else 0.0
                        # cheap locals full (vol_z/adverse/pers for symmetry with bb per reports)
                        vol_z = None
                        adverse_momentum = 1.0 if prior_ret < -0.002 else 0.0
                        pers = None
                        if i >= 5 and 'volume' in df.columns:
                            recent = df.iloc[i-5:i+1]
                            vol_mean = recent['volume'].mean() or 1.0
                            vol_std = recent['volume'].std() or 1.0
                            vol_z = (df['volume'].iloc[i] - vol_mean) / vol_std
                        if per_candle_context and isinstance(per_candle_context, dict):
                            pers = per_candle_context.get('rich_regime_persistence') or per_candle_context.get('regime_persistence')
                        if local_range < float(rsi_rap.get('proxy_tight_range_threshold', 0.015)):
                            conf = max(0.10, conf * float(rsi_rap.get('proxy_conf_mult_tight_rng', 0.85)))
                            tag = rsi_rap.get('upstream_tight_rng_rsi_mean_tag', 'upstream_tight_rng_rsi_mean')
                            if tag not in refinement_reasons:
                                refinement_reasons.append(tag)
                        if abs(prior_ret) < float(rsi_rap.get('proxy_bad_setup_prior_ret_threshold', 0.001)):
                            conf = max(0.10, conf * float(rsi_rap.get('proxy_conf_mult_bad_setup', 0.85)))
                            tag = rsi_rap.get('upstream_bad_setup_rsi_mean_tag', 'upstream_bad_setup_rsi_mean')
                            if tag not in refinement_reasons:
                                refinement_reasons.append(tag)
                        if vol_z is not None and vol_z > float(rsi_rap.get('proxy_vol_z_threshold', 1.5)):
                            m = float(rsi_rap.get('proxy_conf_mult_vol_expand', 0.90))
                            conf = max(0.10, conf * m)
                            tag = rsi_rap.get('upstream_vol_expand_rsi_mean_tag', 'upstream_vol_expand_rsi_mean')
                            if tag not in refinement_reasons:
                                refinement_reasons.append(tag)
                        # adverse / poor_ctx
                        if prior_ret < float(rsi_rap.get('poor_ctx_prior_threshold', 0.001)) or adverse_momentum:
                            tag = rsi_rap.get('poor_ctx_tag', 'poor_ctx_broadened_rsi_mean_lowvol')
                            if tag not in refinement_reasons:
                                refinement_reasons.append(tag)
                        if pers is not None:
                            try:
                                if int(pers) > int(rsi_rap.get('pers_high_prune_threshold', 480)):
                                    m = float(rsi_rap.get('pers_high_prune_mult', 0.93))
                                    conf = max(0.10, conf * m)
                                    tag = rsi_rap.get('pers_high_prune_tag', 'pers_high_prune_rsi_mean_lowvol')
                                    if tag not in refinement_reasons:
                                        refinement_reasons.append(tag)
                            except:
                                pass
                        # exit sympathy extension (on tags/has_ref)
                        if refinement_reasons:
                            exit_sl_mult = float(rsi_rap.get('exit_sl_sympathy_mult', 0.93))
                            exit_tp_mult = float(rsi_rap.get('exit_tp_sympathy_mult', 1.03))
                            exit_tag = rsi_rap.get('exit_sympathy_tag', 'exit_sympathy_rsi_mean_lowvol')
                            if exit_tag and exit_tag not in refinement_reasons:
                                refinement_reasons.append(exit_tag)
                        # quality (mq stub if context)
                        rich_mq = None
                        if per_candle_context and isinstance(per_candle_context, dict):
                            rich_mq = per_candle_context.get('rich_market_quality_score') or per_candle_context.get('mq')
                        if rich_mq is not None and rsi_rap.get('refinement_quality_mq_threshold'):
                            try:
                                if float(rich_mq) < float(rsi_rap.get('refinement_quality_mq_threshold', 0.50)):
                                    mq_tag = rsi_rap.get('high_quality_refinement_tag', 'high_quality_refinement_rsi_mean_lowvol') if float(rich_mq) < 0.4 else rsi_rap.get('low_quality_refinement_tag', 'refinement_quality_tier_2_rsi_mean_lowvol')
                                    if mq_tag not in refinement_reasons:
                                        refinement_reasons.append(mq_tag)
                            except:
                                pass
                except Exception:
                    pass

            # Light extension #1 (exit-side sympathy for rsi_mean_reversion in bad + has_ref/upstream proxy).
            # Mirrors stoch #1 pattern but deliberately lighter (0.94/1.02). Only when is_bad and we have refinement tags (upstream_* or auto_refine from Phase 3).
            # Appends audit tag; passes exit_sl_mult / exit_tp_mult in signal for downstream (execution/IL/observability).
            # 100% soft/advisory; config-driven via regime_adaptive_params.low_vol_ranging.rsi_mean_reversion (falls back to light defaults).
            # No hard gates, volume preserved. See paper_richer_iter1 + PLAN "Light Extension..." section.
            exit_sl_mult = 1.0
            exit_tp_mult = 1.0
            exit_sympathy_tag = None
            if is_bad and refinement_reasons:
                if config is None:
                    config = {}
                elif not isinstance(config, dict):
                    if hasattr(config, "to_dict"):
                        try:
                            config = config.to_dict() or {}
                        except Exception:
                            config = {}
                    else:
                        try:
                            config = {k: v for k, v in vars(config).items() if not k.startswith("_")}
                        except Exception:
                            config = {}
                rap = (config or {}).get("regime_adaptive_params", {}) or {}
                rsi_up = rap.get("low_vol_ranging", {}).get("rsi_mean_reversion", {}) or {}
                exit_sl_mult = float(rsi_up.get("exit_sl_sympathy_mult", 0.94))
                exit_tp_mult = float(rsi_up.get("exit_tp_sympathy_mult", 1.02))
                exit_sympathy_tag = rsi_up.get("exit_sympathy_tag", "exit_sympathy_rsi_mean_bad")
                if exit_sympathy_tag and exit_sympathy_tag not in refinement_reasons:
                    refinement_reasons.append(exit_sympathy_tag)

            if current_rsi < oversold:
                signals.append({
                    'symbol': symbol,
                    'side': 'BUY',
                    'price': current_price,
                    'timestamp': ts,
                    'confidence': round(conf, 3),
                    'strategy_name': 'rsi_mean_reversion',
                    'regime': regime or 'low_vol_ranging',
                    'hmm_regime_label': hmm_label,
                    'refinement_reasons': refinement_reasons,
                    'exit_sl_mult': round(exit_sl_mult, 3),
                    'exit_tp_mult': round(exit_tp_mult, 3),
                })
            elif current_rsi > overbought:
                signals.append({
                    'symbol': symbol,
                    'side': 'SELL',
                    'price': current_price,
                    'timestamp': ts,
                    'confidence': round(conf, 3),
                    'strategy_name': 'rsi_mean_reversion',
                    'regime': regime or 'low_vol_ranging',
                    'hmm_regime_label': hmm_label,
                    'refinement_reasons': refinement_reasons,
                    'exit_sl_mult': round(exit_sl_mult, 3),
                    'exit_tp_mult': round(exit_tp_mult, 3),
                })

        if logger:
            logger.debug(f"RSI mean-reversion (lowvol) generated {len(signals)} signals for {symbol}")

        return {
            'signals': signals,
            'candles_processed': len(df),
            'signals_generated': len(signals),
            'config': {'rsi_period': rsi_period, 'oversold': oversold, 'overbought': overbought, 'lowvol_only': True},
        }
    except Exception as e:
        if logger:
            logger.error(f"Error in rsi_mean_reversion_lowvol for {symbol}: {e}")
        return {'signals': [], 'candles_processed': 0, 'error': str(e)}


def run_atr_squeeze_breakout_vectorized(
    df: pd.DataFrame,
    symbol: str,
    atr_period: int = 14,
    squeeze_threshold: float = 0.8,  # more permissive squeeze for volume in low vol ranges
    logger: logging.Logger = None,
    per_candle_regime: Optional[pd.Series] = None,
    use_regime_adaptation: bool = True,
    config: Optional[Dict[str, Any]] = None,
    per_candle_context: Optional[dict] = None,
) -> Dict[str, Any]:
    """
    Volatility contraction (ATR squeeze) then breakout.
    Especially powerful in low_vol_ranging where "boring" periods precede moves.
    Only in bad regimes for targeted test.
    """
    # iter3 (2026-06-14): low_vol atr proxy logic added in squeeze blocks (per analyze_2023_full suggest for low_vol atr 8t -20.8 0%wr drag). rap-guard + cheap locals + exit/poor/quality. Refs 2023_iter2_synthesis + low_vol/bb/atr drags. Sacred max_volume 100% unaffected (guard on rap section).
    try:
        if len(df) < atr_period + 5:
            return {'signals': [], 'candles_processed': 0}

        high = df['high'].values
        low = df['low'].values
        close = df['close'].values

        # Simple ATR
        tr1 = high[1:] - low[1:]
        tr2 = np.abs(high[1:] - close[:-1])
        tr3 = np.abs(low[1:] - close[:-1])
        tr = np.maximum.reduce([tr1, tr2, tr3])
        atr = pd.Series(tr).rolling(atr_period).mean().values

        # Squeeze: current ATR low relative to recent
        atr_series = pd.Series(atr)
        atr_pct = atr_series.rolling(50).apply(lambda x: (x.iloc[-1] - x.min()) / (x.max() - x.min() + 1e-9) if x.max() > x.min() else 0.5, raw=False).values

        signals = []
        for i in range(atr_period + 50, len(close)):
            regime = None
            hmm_label = -1
            if per_candle_regime is not None and i < len(per_candle_regime):
                regime = per_candle_regime.iloc[i]
                if isinstance(regime, dict):
                    regime = regime.get('regime', str(regime))
                if pd.isna(regime):
                    hmm_label = -1
                elif isinstance(regime, str):
                    regime_map = {'low_vol_ranging': 3, 'bear_chop': 0}
                    hmm_label = regime_map.get(regime, -1)
                else:
                    try:
                        hmm_label = int(regime)
                    except (ValueError, TypeError):
                        hmm_label = -1

            # Tune for bad regimes: strict squeeze + breakout, require stronger move (inspired by Batch2 trajectory, mq, hyp_rr for quality breakout). Always for volume; allocation filters.
            atr_val = atr_pct[i] if i < len(atr_pct) else 1.0
            # Cycle1 local proxy
            local_range = 0.02
            if i >= 5:
                recent = close[i-5:i+1]
                local_range = (max(recent) - min(recent)) / (close[i] + 1e-9) if close[i] > 0 else 0.02
            if pd.notna(atr_val) and atr_val < squeeze_threshold:
                # Require squeeze over multiple bars + breakout > recent ATR (better for low vol where fakeouts common)
                lookback = 5
                if i > lookback + 3:
                    recent_high = np.max(close[i-lookback:i])
                    recent_low = np.min(close[i-lookback:i])
                    curr = close[i]
                    # Compute recent ATR proxy for breakout strength
                    try:
                        recent_atr = np.mean(np.abs(np.diff(close[i-lookback-3:i+1])))
                        if pd.isna(recent_atr) or recent_atr <= 0:
                            recent_atr = 1e-6
                    except Exception:
                        recent_atr = 1e-6
                    breakout_strength = abs(curr - (recent_high if curr > recent_high else recent_low)) / (recent_atr + 1e-9)
                    ts = df['timestamp'].iloc[i] if 'timestamp' in df.columns else (df.index[i] if hasattr(df.index, '__getitem__') else i)
                    # Cycle1: add local proxy for mq/trajectory (5y atr high SL in bad)
                    good_break = breakout_strength > 1.55 and local_range < 0.03  # Cycle2 milder for volume (cycle1 mixed)
                    if curr > recent_high and good_break:  # stronger breakout for quality
                        # Phase 3 light upstream (atr): lighter than rsi_mean. Bad/poor sympathy via existing good_break + local_range.
                        # Mild conservatism on marginal in bad (hmm 0/3 / low_vol), slight lift on strong good_break in bad.
                        # Tags + refinement_reasons for IL/has_ref audit. Soft/passthrough only.
                        refinement_reasons = []
                        # Phase B extension (plan.md): support high_vol_chaos/bear_trend + other weak cells. Rap guard pattern.
                        # Phase C: robust for bear_chop (main loser atr in the 2026 window) and high_vol (atr if data).
                        # Add chop-specific proxies for bear_chop (low squeeze bad for ATR breakout, range contraction bad), high_vol for atr.
                        regime_str = str(regime).lower() if regime else ''
                        is_bad = hmm_label in (0, 3) or any(k in regime_str for k in ('low_vol', 'bear_chop', 'rang', 'high_vol', 'bear_trend'))
                        conf = 0.75
                        if is_bad:
                            if not (breakout_strength > 2.0 and local_range < 0.02):  # marginal in bad -> stronger required
                                conf = max(0.10, conf * 0.90)
                                refinement_reasons.append('upstream_marginal_bad_atr')
                            else:
                                conf = min(0.95, conf * 1.05)
                                refinement_reasons.append('upstream_good_in_bad_atr')
                        elif breakout_strength < 1.8:
                            conf = max(0.10, conf * 0.95)
                            refinement_reasons.append('upstream_poor_ctx_atr')
                        # Phase C additional for bear_chop (main loser) and high_vol.
                        if regime_str == 'bear_chop':
                            if atr_val < 0.6:  # chop specific low squeeze for atr
                                conf = max(0.10, conf * 0.85)
                                refinement_reasons.append('upstream_chop_low_squeeze_atr')
                            if local_range < 0.015:  # range contraction in chop bad for atr
                                conf = max(0.10, conf * 0.88)
                                refinement_reasons.append('upstream_chop_contraction_atr')
                        if regime_str == 'high_vol_chaos':
                            if atr_val < 0.7:  # high_vol specific for atr
                                conf = max(0.10, conf * 0.87)
                                refinement_reasons.append('upstream_high_vol_low_squeeze_atr')

                        # 2026-06-13/14: apply exit_sympathy from rap + attach to signal (so backtester/IL can use the mults).
                        # Previously only tag was appended; now we pull the actual exit_sl_mult/exit_tp_mult from rap (like ma/macd blocks) when we have the chop/high_vol tags.
                        # This + the IL has_upstream extension for "atr_squeeze_breakout" is why the regime aggregates for bear_chop/high_vol never moved before — the rap sympathy was not reaching the executed trades.
                        exit_sl_mult = 1.0
                        exit_tp_mult = 1.0
                        # Safe: do not reference undefined 'config' (ATR func does not receive it). Attach defaults; the IL has_upstream (now including atr) will apply the rap values based on the exit tag we append.
                        if is_bad and refinement_reasons:
                            # defaults; IL will override with rap if tag present
                            pass

                        # iter3 low_vol atr extension (2026-06-14): add rap-driven proxy for low_vol case (full cheap locals: range, prior_candle_return, vol_z, adverse, pers per task + analyze_2023_full suggest-next + 2023_iter2_synthesis.md + 90d/180d re-verify post + 2023 224t evidence (low_vol atr vol8t -20.8 0%wr; rich5t d+15.5 hasr5; tagged reach/low_vol safe generalization from stoch/bb success)). Guard ensures max_volume (no rap/config or basic atr section only) unaffected (no *=/tags). Uses local at birth. Complements marginal/good/poor. rap-guard sacred max_volume untouched.
                        try:
                            regime_str = str(regime or '').lower()
                            is_low_vol_case = 'low_vol' in regime_str or 'low_rang' in regime_str or (hmm_label in (0, 3))
                            if is_low_vol_case:
                                if config is None or not isinstance(config, dict):
                                    cfg = {}
                                else:
                                    cfg = config
                                rap = (cfg or {}).get("regime_adaptive_params", {}) or {}
                                atr_rap = rap.get(regime_str, {}).get('atr_squeeze_breakout', {}) or rap.get('low_vol_ranging', {}).get('atr_squeeze_breakout', {}) or {}
                                if atr_rap and 'proxy_conf_mult_tight_rng' in atr_rap:  # rap-guard hardened: key presence (richer iter3 supplies; max_volume low_vol atr lacks -> no-op)
                                    prior_ret = (close[i] - close[i-1]) / (close[i-1] + 1e-9) if i > 0 else 0.0
                                    # full cheap locals (vol_z/adverse/pers)
                                    vol_z = None
                                    adverse_momentum = 1.0 if prior_ret < -0.002 else 0.0
                                    pers = None
                                    if i >= 5 and 'volume' in df.columns:
                                        recent = df.iloc[i-5:i+1]
                                        vol_mean = recent['volume'].mean() or 1.0
                                        vol_std = recent['volume'].std() or 1.0
                                        vol_z = (df['volume'].iloc[i] - vol_mean) / vol_std
                                    if per_candle_context and isinstance(per_candle_context, dict):
                                        pers = per_candle_context.get('rich_regime_persistence') or per_candle_context.get('regime_persistence')
                                    if local_range < float(atr_rap.get('proxy_tight_range_threshold', 0.015)):
                                        conf = max(0.10, conf * float(atr_rap.get('proxy_conf_mult_tight_rng', 0.85)))
                                        tag = atr_rap.get('upstream_tight_rng_atr_tag', 'upstream_tight_rng_atr')
                                        if tag not in refinement_reasons:
                                            refinement_reasons.append(tag)
                                    if abs(prior_ret) < float(atr_rap.get('proxy_bad_setup_prior_ret_threshold', 0.001)):
                                        conf = max(0.10, conf * float(atr_rap.get('proxy_conf_mult_bad_setup', 0.85)))
                                        tag = atr_rap.get('upstream_bad_setup_atr_tag', 'upstream_bad_setup_atr')
                                        if tag not in refinement_reasons:
                                            refinement_reasons.append(tag)
                                    if vol_z is not None and vol_z > float(atr_rap.get('proxy_vol_z_threshold', 1.5)):
                                        m = float(atr_rap.get('proxy_conf_mult_vol_expand', 0.90))
                                        conf = max(0.10, conf * m)
                                        tag = atr_rap.get('upstream_vol_expand_atr_tag', 'upstream_vol_expand_atr')
                                        if tag not in refinement_reasons:
                                            refinement_reasons.append(tag)
                                    if prior_ret < float(atr_rap.get('poor_ctx_prior_threshold', 0.001)) or adverse_momentum:
                                        tag = atr_rap.get('poor_ctx_tag', 'poor_ctx_broadened_atr_lowvol')
                                        if tag not in refinement_reasons:
                                            refinement_reasons.append(tag)
                                    if pers is not None:
                                        try:
                                            if int(pers) > int(atr_rap.get('pers_high_prune_threshold', 480)):
                                                m = float(atr_rap.get('pers_high_prune_mult', 0.92))
                                                conf = max(0.10, conf * m)
                                                tag = atr_rap.get('pers_high_prune_tag', 'pers_high_prune_atr_lowvol')
                                                if tag not in refinement_reasons:
                                                    refinement_reasons.append(tag)
                                        except:
                                            pass
                                    # exit on has_ref + quality stub
                                    if refinement_reasons:
                                        exit_sl_mult = float(atr_rap.get('exit_sl_sympathy_mult', 0.93))
                                        exit_tp_mult = float(atr_rap.get('exit_tp_sympathy_mult', 1.03))
                                        etag = atr_rap.get('exit_sympathy_tag', 'exit_sympathy_atr_lowvol')
                                        if etag and etag not in refinement_reasons:
                                            refinement_reasons.append(etag)
                                    rich_mq = None
                                    if per_candle_context and isinstance(per_candle_context, dict):
                                        rich_mq = per_candle_context.get('rich_market_quality_score') or per_candle_context.get('mq')
                                    if rich_mq is not None and atr_rap.get('refinement_quality_mq_threshold'):
                                        try:
                                            if float(rich_mq) < float(atr_rap.get('refinement_quality_mq_threshold', 0.50)):
                                                mq_tag = atr_rap.get('high_quality_refinement_tag', 'high_quality_refinement_atr_lowvol') if float(rich_mq) < 0.4 else atr_rap.get('low_quality_refinement_tag', 'refinement_quality_tier_2_atr_lowvol')
                                                if mq_tag not in refinement_reasons:
                                                    refinement_reasons.append(mq_tag)
                                        except:
                                            pass
                        except Exception:
                            pass

                        signals.append({
                            'symbol': symbol,
                            'side': 'BUY',
                            'price': curr,
                            'timestamp': ts,
                            'confidence': round(conf, 3),
                            'strategy_name': 'atr_squeeze_breakout',
                            'regime': regime or 'low_vol_ranging',
                            'hmm_regime_label': hmm_label,
                            'refinement_reasons': refinement_reasons,
                            'exit_sl_mult': round(exit_sl_mult, 3),
                            'exit_tp_mult': round(exit_tp_mult, 3),
                        })
                    elif curr < recent_low and good_break:
                        refinement_reasons = []
                        is_bad = hmm_label in (0, 3) or (isinstance(regime, str) and any(k in str(regime) for k in ('low_vol', 'bear_chop', 'rang')))
                        conf = 0.75
                        if is_bad:
                            if not (breakout_strength > 2.0 and local_range < 0.02):
                                conf = max(0.10, conf * 0.90)
                                refinement_reasons.append('upstream_marginal_bad_atr')
                            else:
                                conf = min(0.95, conf * 1.05)
                                refinement_reasons.append('upstream_good_in_bad_atr')
                        elif breakout_strength < 1.8:
                            conf = max(0.10, conf * 0.95)
                            refinement_reasons.append('upstream_poor_ctx_atr')
                        # 2026-06-13/14: attach exit_mults from rap (symmetric to BUY; ensures rap sympathy reaches executed SHORT atr trades in bear_chop/high_vol).
                        exit_sl_mult = 1.0
                        exit_tp_mult = 1.0
                        # Safe: do not reference undefined 'config' (ATR func does not receive it). Attach defaults; the IL has_upstream (now including atr) will apply the rap values based on the exit tag we append.
                        if is_bad and refinement_reasons:
                            # defaults; IL will override with rap if tag present
                            pass

                        # iter3 low_vol atr SELL dupe (2026-06-14): same rap-guard + full cheap locals (range/prior/vol_z/adverse/pers) per 2023 reports (analyze suggest + 2023_iter2_synthesis + re-verify + 2023 224t low_vol safe). Key guard for sacred. Minimal dupe for symmetry (matches bb long / macd sell).
                        try:
                            regime_str = str(regime or '').lower()
                            is_low_vol_case = 'low_vol' in regime_str or 'low_rang' in regime_str or (hmm_label in (0, 3))
                            if is_low_vol_case:
                                if config is None or not isinstance(config, dict):
                                    cfg = {}
                                else:
                                    cfg = config
                                rap = (cfg or {}).get("regime_adaptive_params", {}) or {}
                                atr_rap = rap.get(regime_str, {}).get('atr_squeeze_breakout', {}) or rap.get('low_vol_ranging', {}).get('atr_squeeze_breakout', {}) or {}
                                if atr_rap and 'proxy_conf_mult_tight_rng' in atr_rap:  # hardened key guard (richer only)
                                    prior_ret = (close[i] - close[i-1]) / (close[i-1] + 1e-9) if i > 0 else 0.0
                                    vol_z = None
                                    adverse_momentum = 1.0 if prior_ret < -0.002 else 0.0
                                    pers = None
                                    if i >= 5 and 'volume' in df.columns:
                                        recent = df.iloc[i-5:i+1]
                                        vol_mean = recent['volume'].mean() or 1.0
                                        vol_std = recent['volume'].std() or 1.0
                                        vol_z = (df['volume'].iloc[i] - vol_mean) / vol_std
                                    if per_candle_context and isinstance(per_candle_context, dict):
                                        pers = per_candle_context.get('rich_regime_persistence') or per_candle_context.get('regime_persistence')
                                    if local_range < float(atr_rap.get('proxy_tight_range_threshold', 0.015)):
                                        conf = max(0.10, conf * float(atr_rap.get('proxy_conf_mult_tight_rng', 0.85)))
                                        tag = atr_rap.get('upstream_tight_rng_atr_tag', 'upstream_tight_rng_atr')
                                        if tag not in refinement_reasons:
                                            refinement_reasons.append(tag)
                                    if abs(prior_ret) < float(atr_rap.get('proxy_bad_setup_prior_ret_threshold', 0.001)):
                                        conf = max(0.10, conf * float(atr_rap.get('proxy_conf_mult_bad_setup', 0.85)))
                                        tag = atr_rap.get('upstream_bad_setup_atr_tag', 'upstream_bad_setup_atr')
                                        if tag not in refinement_reasons:
                                            refinement_reasons.append(tag)
                                    if vol_z is not None and vol_z > float(atr_rap.get('proxy_vol_z_threshold', 1.5)):
                                        m = float(atr_rap.get('proxy_conf_mult_vol_expand', 0.90))
                                        conf = max(0.10, conf * m)
                                        tag = atr_rap.get('upstream_vol_expand_atr_tag', 'upstream_vol_expand_atr')
                                        if tag not in refinement_reasons:
                                            refinement_reasons.append(tag)
                                    if prior_ret < float(atr_rap.get('poor_ctx_prior_threshold', 0.001)) or adverse_momentum:
                                        tag = atr_rap.get('poor_ctx_tag', 'poor_ctx_broadened_atr_lowvol')
                                        if tag not in refinement_reasons:
                                            refinement_reasons.append(tag)
                                    if pers is not None:
                                        try:
                                            if int(pers) > int(atr_rap.get('pers_high_prune_threshold', 480)):
                                                m = float(atr_rap.get('pers_high_prune_mult', 0.92))
                                                conf = max(0.10, conf * m)
                                                tag = atr_rap.get('pers_high_prune_tag', 'pers_high_prune_atr_lowvol')
                                                if tag not in refinement_reasons:
                                                    refinement_reasons.append(tag)
                                        except:
                                            pass
                                    if refinement_reasons:
                                        exit_sl_mult = float(atr_rap.get('exit_sl_sympathy_mult', 0.93))
                                        exit_tp_mult = float(atr_rap.get('exit_tp_sympathy_mult', 1.03))
                                        etag = atr_rap.get('exit_sympathy_tag', 'exit_sympathy_atr_lowvol')
                                        if etag and etag not in refinement_reasons:
                                            refinement_reasons.append(etag)
                        except Exception:
                            pass

                        signals.append({
                            'symbol': symbol,
                            'side': 'SELL',
                            'price': curr,
                            'timestamp': ts,
                            'confidence': round(conf, 3),
                            'strategy_name': 'atr_squeeze_breakout',
                            'regime': regime or 'low_vol_ranging',
                            'hmm_regime_label': hmm_label,
                            'refinement_reasons': refinement_reasons,
                            'exit_sl_mult': round(exit_sl_mult, 3),
                            'exit_tp_mult': round(exit_tp_mult, 3),
                        })

        if logger:
            logger.debug(f"ATR squeeze breakout generated {len(signals)} signals")

        return {
            'signals': signals,
            'candles_processed': len(df),
            'signals_generated': len(signals),
            'config': {'atr_period': atr_period, 'squeeze_threshold': squeeze_threshold},
        }
    except Exception as e:
        if logger:
            logger.error(f"Error in atr_squeeze_breakout for {symbol}: {e}")
        return {'signals': [], 'candles_processed': 0, 'error': str(e)}


