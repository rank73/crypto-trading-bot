"""
attribution_diagnostics.py
Minimal, isolated, replay-only diagnostic helper for precise hostile strict-good rejection attribution.

Authorized by: Philosophy Guardian decision 2026-06-01 (subagent 019e8056-fdf8-7390-9a15-4c5622e23dab)
Scope: Campaign Phase 0/1 only. Diagnostic flag only. Zero production / default / live / vectorized impact.
Remove entirely after data delivery to state_edge_score sketch + 4.6 (single conditional + comment block).

This module provides pure functions to attach detailed "reached_*" decision path information
when the replay harness is run with attribution instrumentation enabled.
It does NOT modify any hard gate logic or behavior.
"""

from typing import Dict, Any, Optional
import pandas as pd


def attach_attribution_fields(
    per_candle_context: Dict[str, Any],
    df: pd.DataFrame,
    side: Optional[str] = None,
    rejection_reason: Optional[str] = None,
    attribution_mode: bool = False,
) -> Dict[str, Any]:
    """
    Pure attachment function. Call this from the replay harness (per_candle_replay.py)
    after a StateNative decision (or non-decision) when attribution_mode is active.

    Returns the original per_candle_context with additional diagnostic fields attached
    (never mutates in place).

    All fields are for offline analysis only. They do not affect signal generation,
    confidence, sizing, or any downstream logic.
    """
    if not attribution_mode:
        return per_candle_context

    ctx = dict(per_candle_context)  # shallow copy
    ctx["attribution_mode"] = True

    # Core fields we can always attach from existing context
    mq = ctx.get("market_quality_score", 0.0)
    hyp_long = ctx.get("hypothetical_long", {}) or {}
    hyp_short = ctx.get("hypothetical_short", {}) or {}
    long_rr = hyp_long.get("rr", 0) or 0
    short_rr = hyp_short.get("rr", 0) or 0
    max_hyp = max(long_rr, short_rr)
    regime = str(ctx.get("regime", "")).lower()
    quality_components = ctx.get("quality_components", {}) or {}

    ctx["reached_mq"] = mq >= 0.48
    ctx["reached_raw_hyp"] = max_hyp >= 1.7
    ctx["raw_max_hyp_rr"] = max_hyp

    # Placeholder for effective_hyp (will be filled by caller if it has the logic)
    # The caller (replay harness wrapper) can overwrite these after the actual decision path runs.
    ctx["reached_effective_hyp"] = None
    ctx["effective_min_hyp_used"] = None
    ctx["hyp_bias_applied"] = None

    ctx["reached_df_length_guard"] = len(df) >= 22 if len(df) > 0 else False
    ctx["computation_window_bars"] = len(df)

    # Confirmation details (populated by caller based on which path was taken)
    ctx["reached_confirmation"] = {
        "confirmed": None,
        "confirmation_path": None,          # "core_trending" | "core_ranging" | "ranging"
        "ema_value": None,
        "position_in_range": None,
        "liq_rescue_triggered": None,
        "liq_value": quality_components.get("liquidity"),
        "improving_rescue_used": None,
    }

    # Trajectory (populated by caller)
    ctx["reached_trajectory_effects"] = {
        "is_deteriorating": None,
        "is_improving": None,
        "stability": None,
    }

    ctx["reached_quality_multiplier"] = None

    # Final rejection reason (most important for analysis)
    ctx["rejection_reason"] = rejection_reason or "unknown"

    # Lightweight confirmation window stats (only when we have enough df)
    if len(df) >= 5:
        recent = df.tail(10)
        ctx["confirmation_window_high"] = float(recent["high"].max())
        ctx["confirmation_window_low"] = float(recent["low"].min())
        if "close" in df.columns and len(df) >= 10:
            ema = df["close"].ewm(span=10, adjust=False).mean().iloc[-1]
            ctx["confirmation_ema"] = float(ema)
        else:
            ctx["confirmation_ema"] = None
    else:
        ctx["confirmation_window_high"] = None
        ctx["confirmation_window_low"] = None
        ctx["confirmation_ema"] = None

    return ctx


def compute_position_in_range(df: pd.DataFrame, lookback: int = 10) -> Optional[float]:
    """Helper that the replay harness can call when in attribution mode for ranging bars."""
    if len(df) < 2:
        return None
    recent = df.tail(lookback)
    high = recent["high"].max()
    low = recent["low"].min()
    close = float(df["close"].iloc[-1])
    range_size = high - low
    if range_size < 1e-9:
        return None
    return (close - low) / range_size


# Example usage inside per_candle_replay (illustrative only — not active until flag is wired):
#
# if attribution_mode:
#     per_candle_context = attach_attribution_fields(
#         per_candle_context, df, side=chosen_side, rejection_reason=reason, attribution_mode=True
#     )
#     if regime in ("bear_chop", "low_vol_ranging"):
#         pos = compute_position_in_range(df)
#         per_candle_context["reached_confirmation"]["position_in_range"] = pos
#
# The actual wiring of the flag and the call sites will be added in the next minimal diff
# (target <80 additional LOC in replay harness + this helper).