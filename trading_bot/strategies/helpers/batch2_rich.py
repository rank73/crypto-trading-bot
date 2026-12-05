"""
Batch 2 Rich Context Functions — canonical shared implementation (unification).

These three functions are the single source of truth for the Batch 2 diagnostic
contexts (exit, market, composite conviction) used by the Intelligence Layer,
per-candle rich state generation, historical reference datasets, and ShadowRunner
observability.

This is the new *canonical* implementation as of the 2026-06 unification.

Origin:
- Real logic developed and validated in trading_bot/shadow.py
  (_compute_exit_context ~lines 431-532, _compute_market_context ~534-616,
   _compute_composite_conviction ~618-693).
- Extracted here (2026-06-01) as part of the approved Batch2 unification plan
  (Post-Explorer Refinement section) so that shadow.py and execution_helpers.py
  both delegate here.

Key properties (designed to match populated artifacts from attribution/17k/reference data):
- exit_ctx keys: atr_based, expected_move_*, risk_reward_ratio (often ~2.0-2.4),
  sl_pct/tp_pct (0.025-0.10 regime dependent), atr_value, stop_loss etc when ATR path,
  exit_source (e.g. "batch2_regime_fallback" (canonical for method) or "batch2_rich_atr_based"), side.
- market_ctx: higher_tf_bias_proxy, recent_volatility, liquidation_risk_proxy,
  recent_structure, regime_stability_proxy, atr_vol_state ("high"/"low"/"normal"),
  atr_percentile, current_atr, funding_snapshot.
- composite: composite_conviction (0.1-0.95), conviction_components with deltas
  exactly as before (good_risk_reward +0.10 when rr>2, ranging_penalty -0.06,
  low_vol_bonus +0.03-0.04, high_vol_penalty -0.06/-0.05, strong_regime_bonus +0.08,
  atr_exit_quality +0.04, sizing_floor -0.08, etc.), conviction_source: "batch2_rich_heuristics".
- market_quality_score ~0.3-0.9 varying with regime/vol/rr; hyp_rr 1.5-3+.

Reuses without duplication (lazy imports to prevent cycles):
- trading_bot.strategies.helpers.atr_calculator.calculate_atr
- trading_bot.execution_helpers.calculate_atr_based_sl_tp  (and its atr_to_price_distance)

Signatures exactly match the historical stubs that were placed in execution_helpers.py
(to keep all caller import sites stable: from trading_bot.execution_helpers import ...).

In generators, model_versions["batch2"] is set to "canonical_2026-06_unified" (bumped from 2026-05).

All edits are minimal + heavily commented for easy reversal.

This module must remain pure (no side effects, never raises on bad input,
defensive everywhere) — it is an observability / analysis helper only.
"""

import pandas as pd
import numpy as np
from typing import Any, Dict, Optional
import logging

logger = logging.getLogger(__name__)


def compute_batch2_exit_context(df_window, regime_name, context=None, side="LONG"):
    """Regime-aware + ATR-based exit context (Batch 2, canonical).

    Reuses the validated production logic via lazy imports:
    - calculate_atr (strategies/helpers/atr_calculator)
    - calculate_atr_based_sl_tp (preferred when ATR exits enabled in config)

    Produces diagnostic fields for /analyze-export and rich state:
    stop_loss, take_profit, sl_pct, tp_pct, atr_value, sl_atr_multiplier,
    tp_atr_multiplier, risk_reward_ratio, atr_based (bool), expected_move_* etc.

    Signature matches the historical stub in execution_helpers.py exactly.
    Now respects `side` (LONG/SHORT) for hypothetical exits in generators.
    """
    # Unification note (reversible): body extracted verbatim from
    # shadow.py:_compute_exit_context (with side support + source marker update).
    # Previous shadow hardcoded side="LONG"; now uses param for fidelity in
    # generate_per_candle_state etc. Fallbacks and keys identical to prior artifacts.

    ctx: Dict[str, Any] = {
        "source": "batch2_rich_exit_context",
        "regime": regime_name,
        "atr_based": False,
        "side": side,
    }
    if len(df_window) < 20:
        ctx["error"] = "insufficient_bars_for_atr"
        return ctx

    try:
        from trading_bot.strategies.helpers.atr_calculator import calculate_atr
        from trading_bot.execution_helpers import calculate_atr_based_sl_tp

        last_price = float(df_window["close"].iloc[-1])

        atr_series = calculate_atr(df_window, period=14, method='ema')
        atr_value = float(atr_series.iloc[-1]) if not pd.isna(atr_series.iloc[-1]) else None

        if atr_value is None or atr_value <= 0:
            raise ValueError("invalid_atr")

        ctx["expected_move_1x_atr"] = round(atr_value, 2)
        ctx["expected_move_2x_atr"] = round(atr_value * 2, 2)

        exit_result = None
        try:
            cfg_dict = {}  # minimal; callers can pass more via context if needed
            exit_result = calculate_atr_based_sl_tp(
                entry_price=last_price,
                atr_value=atr_value,
                regime=regime_name,
                side=side,
                config=cfg_dict,
            )
        except Exception as e:
            logger.debug(f"[batch2_rich] ATR-based SL/TP non-fatal: {e}")

        if isinstance(exit_result, dict) and 'stop_loss' in exit_result:
            ctx.update(exit_result)
            ctx["atr_based"] = True
            ctx["atr_value"] = round(atr_value, 4)
            ctx["exit_source"] = "batch2_rich_atr_based"
        else:
            sl_pct = 0.04
            tp_pct = 0.08
            if 'strong' in regime_name.lower():
                sl_pct, tp_pct = 0.035, 0.10
            elif 'ranging' in regime_name.lower() or 'chop' in regime_name.lower():
                sl_pct, tp_pct = 0.025, 0.06

            if side == 'LONG':
                stop_loss = last_price * (1 - sl_pct)
                take_profit = last_price * (1 + tp_pct)
            else:
                stop_loss = last_price * (1 + sl_pct)
                take_profit = last_price * (1 - tp_pct)

            ctx.update({
                "stop_loss": round(stop_loss, 2),
                "take_profit": round(take_profit, 2),
                "sl_pct": sl_pct,
                "tp_pct": tp_pct,
                "atr_value": round(atr_value, 4) if atr_value else None,
                "exit_source": "batch2_regime_fallback",  # historical canonical name for method in hypothetical_* for analysis compat
            })

        if ctx.get("stop_loss") and ctx.get("take_profit"):
            risk = abs(last_price - ctx["stop_loss"])
            reward = abs(ctx["take_profit"] - last_price)
            ctx["risk_reward_ratio"] = round(reward / risk, 2) if risk > 0 else None

    except Exception as e:
        ctx["exit_error"] = str(e)[:120]
        last_price = float(df_window["close"].iloc[-1]) if len(df_window) > 0 else 0.0
        ctx.update({
            "stop_loss": round(last_price * 0.95, 2),
            "take_profit": round(last_price * 1.10, 2),
            "sl_pct": 0.05,
            "tp_pct": 0.10,
            "exit_source": "hard_fallback",
        })

    return ctx


def compute_batch2_market_context(df_window, regime_name=None, context=None):
    """Higher-TF bias proxy, volatility/liquidation risk context (Batch 2, canonical)."""
    ctx: Dict[str, Any] = {
        "source": "batch2_rich_market_context",
        "regime": regime_name or "unknown",
    }
    try:
        closes = pd.to_numeric(df_window["close"], errors="coerce")

        if len(closes) >= 30:
            recent = closes.iloc[-30:].reset_index(drop=True)
            x = pd.Series(range(len(recent)))
            slope = float(np.polyfit(x, recent, 1)[0]) if len(recent) > 1 else 0.0
            bias = "up" if slope > 0 else "down" if slope < 0 else "flat"
            ctx["higher_tf_bias_proxy"] = {
                "bias": bias,
                "slope_per_bar": round(slope, 6),
                "window": 30,
            }

        if len(closes) >= 20:
            returns = closes.pct_change().dropna()
            vol = float(returns.std())
            ctx["recent_volatility"] = round(vol, 6)
            ctx["liquidation_risk_proxy"] = round(min(vol * 800, 12.0), 2)

        ctx["funding_snapshot"] = {"note": "requires external funding rate API", "available": False}

        if len(df_window) >= 10:
            recent_high = float(df_window["high"].iloc[-10:].max())
            recent_low = float(df_window["low"].iloc[-10:].min())
            last = float(df_window["close"].iloc[-1])
            ctx["recent_structure"] = {
                "distance_to_recent_high_pct": round((recent_high - last) / last * 100, 3),
                "distance_to_recent_low_pct": round((last - recent_low) / last * 100, 3),
            }

        if len(closes) >= 40:
            try:
                from trading_bot.strategies.helpers.atr_calculator import calculate_atr as _calc_atr
                atr_series_full = _calc_atr(df_window, period=14, method='ema')
                current_atr = float(atr_series_full.iloc[-1]) if not pd.isna(atr_series_full.iloc[-1]) else None
                recent_atrs = atr_series_full.iloc[-40:].dropna()
                if current_atr and len(recent_atrs) > 5:
                    atr_pctile = float((recent_atrs < current_atr).sum() / len(recent_atrs))
                    if atr_pctile > 0.8:
                        vol_state = "high"
                    elif atr_pctile < 0.2:
                        vol_state = "low"
                    else:
                        vol_state = "normal"
                    ctx["atr_vol_state"] = vol_state
                    ctx["atr_percentile"] = round(atr_pctile, 3)
                    ctx["current_atr"] = round(current_atr, 4)
            except Exception:
                pass

    except Exception as e:
        ctx["market_context_error"] = str(e)[:120]

    return ctx


def compute_batch2_composite_conviction(state_row, regime_name=None, hyp_long=None, hyp_short=None, context=None):
    """Lightweight composite conviction / signal quality score (Batch 2, canonical).

    Produces `composite_conviction` (maps to market_quality_score in rich records)
    and the detailed `conviction_components` dict used by Intelligence Layer tables
    and analyzers.
    """
    score = 0.5
    components = {}

    try:
        # state_row may be a dict or the exit_ctx in some call patterns
        sizing_ctx = context or {}
        exit_ctx = hyp_long or state_row if isinstance(state_row, dict) else {}
        market_ctx = context or {}

        if sizing_ctx.get("applied_floor"):
            score -= 0.08
            components["sizing_floor"] = -0.08
        elif sizing_ctx.get("applied_cap"):
            score += 0.05
            components["sizing_cap"] = 0.05

        rr = exit_ctx.get("risk_reward_ratio") if isinstance(exit_ctx, dict) else None
        if rr and rr > 2.0:
            score += 0.10
            components["good_risk_reward"] = 0.10
        elif rr and rr < 1.2:
            score -= 0.07
            components["poor_risk_reward"] = -0.07

        vol = market_ctx.get("recent_volatility") if isinstance(market_ctx, dict) else None
        if vol:
            if vol > 0.002:
                score -= 0.06
                components["high_vol_penalty"] = -0.06
            elif vol < 0.0005:
                score += 0.04
                components["low_vol_bonus"] = 0.04

        regime = regime_name or ""
        if "strong" in regime.lower():
            score += 0.08
            components["strong_regime_bonus"] = 0.08
        elif "chop" in regime.lower() or "ranging" in regime.lower():
            score -= 0.06
            components["ranging_penalty"] = -0.06

        if isinstance(exit_ctx, dict) and exit_ctx.get("atr_based"):
            score += 0.04
            components["atr_exit_quality"] = 0.04

        stability = market_ctx.get("regime_stability_proxy") if isinstance(market_ctx, dict) else None
        if stability and stability > 0.75:
            score += 0.05
            components["high_regime_stability"] = 0.05
        elif stability and stability < 0.35:
            score -= 0.04
            components["low_regime_stability"] = -0.04

        vol_state = market_ctx.get("atr_vol_state") if isinstance(market_ctx, dict) else None
        if vol_state == "high":
            score -= 0.05
            components["high_vol_penalty"] = -0.05
        elif vol_state == "low":
            score += 0.03
            components["low_vol_bonus"] = 0.03

        score = max(0.1, min(0.95, score))
    except Exception:
        pass

    return {
        "composite_conviction": round(score, 3),
        "conviction_components": components,
        "conviction_source": "batch2_rich_heuristics",
    }
