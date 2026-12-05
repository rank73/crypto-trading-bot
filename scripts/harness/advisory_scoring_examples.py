#!/usr/bin/env python3
"""
Advisory Scoring Examples — Derived from 17k post-whitelist attribution parquet analysis
(Orchestrator + data subagent 019e831c-8dfe-7fe3-aceb-ef819c04933f, 2026-06-01)

Purpose: Drop-in diagnostic functions for BASELINE-003 Arm A (post-advisory StateNative)
and hybrid weak-advisory legacy. All outputs are continuous scores (0.5–1.5 range recommended)
to multiply into confidence / state_edge_score. No hard returns.

Data anchors (exact from the 8,155 good hostile bars in 20260301-04-30 every-5):
- 100% ranging_penalty = -0.06 (universal in bear_chop/low_vol_ranging)
- 100% good_risk_reward = +0.1 when hyp_rr ~2.4
- Confirmation logic is the dominant remaining killer (0% liquidity rescue observed)
- Low vol + low_vol_bonus pattern is a cheap positive signal for ranging bias

Usage in StateNative or diagnostic wrapper:
    from scripts.harness.advisory_scoring_examples import (
        confirmation_quality, hyp_alignment_score, state_edge_score
    )
    conf *= confirmation_quality(...) * hyp_alignment_score(...) * ...
"""

from typing import Dict, Any, Optional
import math

def confirmation_quality(
    regime: str,
    mq: float,
    price: float,
    ema: float,
    range_position: Optional[float] = None,  # for ranging-category (0-1)
    atr: Optional[float] = None
) -> float:
    """
    Continuous confirmation score (replaces hard veto at state_native.py:342 / ranging:154).
    Returns multiplier ~0.7–1.3.
    """
    if "ranging" in regime.lower() or "chop" in regime.lower():
        if range_position is not None:
            # Center of range is best; edges worse (inspired by observed 0% liq rescue)
            dist_from_edge = min(range_position, 1.0 - range_position)
            score = 0.7 + (dist_from_edge * 1.2)  # 0.7 at edge → 1.3 at perfect center
        else:
            score = 1.0
    else:
        # Trending: ema alignment (simple % distance, clamped)
        if ema and price and ema != 0:
            alignment = (price - ema) / (atr or abs(price * 0.01))  # rough ATR-normalized
            score = 1.0 + max(-0.3, min(0.3, alignment * 0.5))
        else:
            score = 1.0

    # Mild mq boost (higher conviction states get slight confirmation credit)
    score *= (0.95 + (mq - 0.48) * 0.8) if mq > 0.48 else 0.9
    return max(0.65, min(1.35, round(score, 3)))


def hyp_alignment_score(
    hyp_rr: float,
    regime_category: str = "ranging",
    is_deteriorating: bool = False
) -> float:
    """
    Continuous hyp alignment (replaces hard veto at 292 + deteriorating bump at 269).
    Returns ~0.75–1.25 multiplier.
    """
    if hyp_rr <= 0:
        return 0.75

    # Base from observed good bars (rr~2.4 was common in good hostile)
    base = 1.0 + (hyp_rr - 1.9) * 0.12
    base = max(0.8, min(1.3, base))

    if is_deteriorating:
        base *= 0.92  # softer than the old +0.12 hard bump to min_hyp

    if regime_category == "ranging":
        base *= 0.97  # slight ranging caution, matching data patterns

    return round(base, 3)


def state_edge_score(
    mq: float,
    hyp_rr: float,
    confirmation_q: float,
    ranging_penalty: float = -0.06,
    good_risk_reward: float = 0.10,
    low_vol_bonus: float = 0.0,
    regime: str = "bear_chop",
    is_deteriorating: bool = False
) -> float:
    """
    Composite advisory state edge score for confidence / allocation bias.
    Designed for the observed patterns in the 17k good hostile bars.
    Returns ~0.6–1.4 multiplier.
    """
    score = 1.0

    # Core (mq + hyp) — the parts that were already "good" in 95.9% of the window
    score *= (0.6 + (mq - 0.45) * 2.0)          # mq contribution
    score *= (0.75 + (hyp_rr - 1.5) * 0.15)     # hyp contribution

    # Quality components (direct from parquet)
    score += ranging_penalty * 0.8               # the universal hostile drag
    score += good_risk_reward * 1.5
    score += low_vol_bonus * 2.0

    # Confirmation (now the #1 lever per data subagent)
    score *= confirmation_q

    # Regime bias (advisory version of whitelist)
    if regime in ("bear_chop", "low_vol_ranging"):
        score *= 0.83
    elif "bull" in regime or "accumulation" in regime:
        score *= 1.12

    # Trajectory (soft)
    if is_deteriorating:
        score *= 0.91

    return max(0.55, min(1.45, round(score, 3)))


if __name__ == "__main__":
    # Example usage on a typical good hostile bar from the 17k analysis
    example = {
        "mq": 0.55,
        "hyp_rr": 2.4,
        "confirmation_q": confirmation_quality("bear_chop", 0.55, 66800, 66700, range_position=0.35),
        "ranging_penalty": -0.06,
        "good_risk_reward": 0.10,
        "low_vol_bonus": 0.03,
        "regime": "bear_chop",
        "is_deteriorating": False
    }
    print("Example state_edge_score for good hostile bar:", state_edge_score(**example))
    print("Confirmation quality alone:", example["confirmation_q"])
