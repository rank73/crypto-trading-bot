#!/usr/bin/env python3
"""
State-Native Strategy Component (First Proper Implementation)

This is the first strategy component *designed from the ground up* around the
continuous per-candle state model (post 2026-05-31 pivot), rather than taking
legacy indicator logic and bolting state awareness on top.

## Design Goals

1. **per_candle_context is the primary driver**, not a filter.
   - Traditional OHLCV is used mainly for precise entry timing *within* good state.
   - The dense state (regime, market_quality_score, hypothetical exits, etc.)
     determines *whether* we should trade and *in which direction*.

2. **Favor quality over quantity**.
   - The model has repeatedly shown that most bars are not tradable under high
     standards (high-Feb 2026 analysis, April windows, etc.). This component
     embraces that reality and only fires when multiple state conditions align.

3. **State-native concepts used directly**:
   - Regime as strong directional and style bias.
   - market_quality_score (conviction) as a hard gate + contributor to confidence.
   - Hypothetical long/short RR as alignment/edge confirmation.
   - (Future) quality_components, atr_vol_state, regime stability for richer logic.

4. **Fits the existing architecture**:
   - Produces standard `Signal` objects.
   - Works with StrategyManager, RiskManager, and the rich replay simulator.
   - Fully compatible with per_candle_context forwarding.

## V1 Logic (Pragmatic First Cut)

**Hard Gates (all must pass):**
- market_quality_score >= min_conviction (default 0.52)
- Current regime is in the favorable set (configurable whitelist, defaults avoid
  bear_chop and low_vol_ranging unless overridden).
- The proposed side has hypothetical RR >= min_hyp_rr (default 1.9)

**Direction Determination:**
- Start with regime bias (bullish regimes → long bias, bearish → short bias).
- Refine using which hypothetical (long vs short) has the stronger RR.
- Only propose the side that has both regime support *and* strong hyp RR.

**Lightweight Confirmation (inside good state):**
- Use a short lookback on the provided df window to require basic price action
  alignment (e.g. for longs: close > short EMA or recent higher high).
- This prevents firing on every good-state bar and gives some timing.

**Confidence:**
- Derived directly from state quality:
  confidence ≈ clamp( (mq - 0.40) * (hyp_rr / 2.0) , 0.4, 1.0 )

This produces far fewer signals than legacy strategies, but the ones it produces
should be higher quality because the *state itself* had to be favorable.

## Configuration (via StrategyConfig / get_diagnostic_strategy_config)

- min_conviction: float = 0.52
- favorable_regimes: list[str]
- min_hyp_rr: float = 1.9
- confirmation_ema_period: int = 8
- state_native_require_improving: bool = False
- state_native_trend_lookback: int = 6

## Current Capabilities (as of latest iteration)

- **Regime-specific sub-logic**: Different scoring, hyp RR thresholds, and confirmation styles for "trending" vs "ranging" favorable regimes.
- **State trajectory features**: Rolling history of conviction + regime. Computes slope (momentum), stability, and explicit "is_improving" / "is_deteriorating" flags. Can optionally require improving state.
- **Quality components weighting**: Regime-aware blending of volatility, liquidity, trend_strength, etc. into the final confidence.
- **Composite confidence**: Function of raw conviction, hyp RR, regime alignment, trajectory, stability, and quality components.
- **ATR vol state awareness** (light): Available in context for future extensions.

This version is significantly more sophisticated while remaining fast and defensive.

This component is intended as a clean foundation that can be extended or used
as a reference for other state-native strategies.

## Quick Usage (in rich replay)

```bash
python scripts/per_candle_replay.py \
    --data data/historical/BTCUSDT_1m.parquet \
    --start 2026-02-04 --end 2026-02-28 \
    --sample-every 5 \
    --run-strategies \
    --simulate-trades
```

The strategy is automatically included in the diagnostic manager used by the replay.
It will typically produce far fewer signals than the legacy set, which is the
intended behavior for a strict state-native component.
"""

import logging
from typing import Any, Dict, List, Optional

import pandas as pd

from .base import Strategy
from ..config import StrategyConfig
from ..models import Position, Signal
from ..risk_manager import RiskManager

logger = logging.getLogger(__name__)


def get_confirmation_multiplier(
    regime_category: str,
    side: str,
    close: float,
    ema: float,
    range_position: Optional[float] = None,
    quality_components: Optional[Dict] = None,
    traj: Optional[Dict] = None,
    mq: float = 0.5,
) -> float:
    """Minimal advisory confirmation multiplier (0.6-1.4) for flag-gated replacement of hard veto.

    Reuses/extends the confirmation_quality() logic and formulas from
    scripts/harness/advisory_scoring_examples.py (range dist_from_edge, ema alignment pct,
    mq factor) + incorporates the original hard-path ideas (trajectory leniency rescue,
    liquidity bonus) as *soft continuous factors only*. No new hard thresholds or vetoes.

    Called only when use_advisory_confirmation=True on the config. Default-off path is
    bit-for-bit identical to pre-change code.

    Available to both StateNativeCore and StateNativeRanging (via import in latter).
    """
    qc = quality_components or {}
    tr = traj or {}
    if range_position is not None:
        # Ranging / chop style (extends confirmation_quality range branch)
        rp = max(0.0, min(1.0, range_position))
        dist_from_edge = min(rp, 1.0 - rp)
        score = 0.72 + (dist_from_edge * 1.16)  # 0.72 at edges -> ~1.30 at center (0.5)
    else:
        # Trending (or Core's ranging-category ema path); soft version of close>ema / close>=ema*0.995
        if ema and ema != 0:
            align = (close - ema) / (abs(ema) * 0.012 + 1e-8)
            if side == "long":
                score = 1.0 + max(-0.28, min(0.32, align * 0.55))
            else:
                score = 1.0 + max(-0.32, min(0.28, -align * 0.55))
        else:
            score = 1.0
    # mq factor (direct reuse/extension of confirmation_quality)
    score *= (0.96 + (mq - 0.48) * 0.65) if mq > 0.48 else 0.93
    # Trajectory leniency as soft boost (was: hard rescue only if !confirmed + is_improving + mq>=0.56)
    if tr.get("is_improving"):
        score *= 1.07
    if tr.get("is_deteriorating"):
        score *= 0.95
    # Liquidity bonus (soft version of ranging hard "if liq>0.65: rescue" + quality weighting)
    liq = qc.get("liquidity", 0.5)
    if liq > 0.62:
        score *= 1.03 + min(0.12, (liq - 0.62) * 0.4)
    return max(0.60, min(1.40, round(score, 3)))


class StateNativeCore(Strategy):
    """
    First proper state-native strategy component.

    See module docstring for full design rationale.
    """

    def __init__(
        self,
        config: StrategyConfig,
        risk_manager: Optional[RiskManager] = None,
    ):
        super().__init__(config, warmup_signals=20)  # modest warmup for EMA
        self.config = config
        self.risk_manager = risk_manager

        # State-native parameters (with sensible defaults for diagnostic use)
        self.min_conviction = getattr(config, "state_native_min_conviction", 0.52)
        self.favorable_regimes = getattr(
            config,
            "state_native_favorable_regimes",
            ["bull_trend", "strong_trend", "accumulation", "bull_chop"],
        )
        self.min_hyp_rr = getattr(config, "state_native_min_hyp_rr", 1.9)
        self.confirmation_ema_period = getattr(config, "state_native_ema_period", 8)
        self.watchlist = getattr(config, "watchlist", ["BTC/USDT"])
        self.timeframe = getattr(config, "timeframe", "1m")

        # New sophisticated parameters
        self.require_improving_state = getattr(config, "state_native_require_improving", False)
        self.trend_lookback = getattr(config, "state_native_trend_lookback", 6)

        # Leniency controls (for testing / regime-specific relaxation)
        self.conviction_leniency = getattr(config, "state_native_conviction_leniency", 1.0)   # 1.0 = strict, 0.9 = 10% easier
        self.hyp_rr_leniency = getattr(config, "state_native_hyp_rr_leniency", 1.0)           # lower = more lenient on hyp RR

        # Dynamic sizing parameters
        self.use_conviction_sizing = getattr(config, "state_native_use_conviction_sizing", True)
        self.min_size_multiplier = getattr(config, "state_native_min_size_mult", 0.4)
        self.max_size_multiplier = getattr(config, "state_native_max_size_mult", 2.0)

        # Simple rolling state history for trajectory features
        self._recent_state: list[dict] = []
        self._max_history = 20

        # Philosophy Shift advisory confirmation (BASELINE-003; flag from StrategyConfig)
        # When True: hard vetoes in confirmation section become continuous 0.6-1.4 multipliers.
        # Default False path is 100% bit-identical to pre-change behavior.
        self.use_advisory_confirmation = bool(
            getattr(config, "use_advisory_confirmation", False)
            or getattr(config, "state_native_use_advisory_confirmation", False)
        )

        logger.info(
            f"StateNativeCore initialized: min_conviction={self.min_conviction}, "
            f"favorable_regimes={self.favorable_regimes}, min_hyp_rr={self.min_hyp_rr}"
        )

    def get_name(self) -> str:
        return "StateNativeCore"

    def get_config(self) -> StrategyConfig:
        return self.config

    def _categorize_regime(self, regime: str) -> str:
        """Classify regime into high-level buckets for sub-logic."""
        r = regime.lower()
        if any(x in r for x in ["bull_trend", "strong_trend", "bear_trend"]):
            return "trending"
        if any(x in r for x in ["bull_chop", "accumulation", "low_vol_ranging"]):
            return "ranging"
        if "chop" in r or "ranging" in r:
            return "ranging"
        return "other"

    def _compute_trajectory_features(self) -> dict:
        """Compute state trajectory metrics from recent history."""
        if len(self._recent_state) < 4:
            return {"mq_slope": 0.0, "is_improving": False, "is_deteriorating": False, "stability": 0.5}

        recent_mqs = [s["mq"] for s in self._recent_state[-self.trend_lookback:]]
        n = len(recent_mqs)

        # Simple linear slope (momentum of conviction)
        x = list(range(n))
        mean_x = sum(x) / n
        mean_y = sum(recent_mqs) / n
        numerator = sum((xi - mean_x) * (yi - mean_y) for xi, yi in zip(x, recent_mqs))
        denominator = sum((xi - mean_x) ** 2 for xi in x) or 1.0
        slope = numerator / denominator

        # Volatility of conviction (stability)
        mean = sum(recent_mqs) / n
        variance = sum((m - mean) ** 2 for m in recent_mqs) / n
        stability = max(0.0, 1.0 - (variance * 20))  # scaled

        is_improving = slope > 0.015
        is_deteriorating = slope < -0.015

        return {
            "mq_slope": round(slope, 4),
            "is_improving": is_improving,
            "is_deteriorating": is_deteriorating,
            "stability": round(stability, 3),
        }

    async def generate_signals(
        self,
        df: pd.DataFrame,
        symbol: str,
        current_positions: dict[str, Position],
        risk_manager: RiskManager,
        per_candle_context: Optional[Dict[str, Any]] = None,
    ) -> List[Signal]:
        """
        Generate signals driven primarily by per_candle_context with sophisticated
        regime-specific, trajectory-aware, and quality-component logic.
        """
        from ..models import Signal as SignalModel

        if per_candle_context is None:
            return []

        signals: List[Signal] = []

        try:
            # === 1. Core state extraction ===
            mq = per_candle_context.get("market_quality_score")
            effective_min_conviction = self.min_conviction * self.conviction_leniency
            if mq is None or mq < effective_min_conviction:
                return []

            regime = str(per_candle_context.get("regime", "")).lower()
            if regime not in [r.lower() for r in self.favorable_regimes]:
                return []

            # Update history
            self._recent_state.append({"mq": mq, "regime": regime})
            if len(self._recent_state) > self._max_history:
                self._recent_state.pop(0)

            # Richer state
            quality_components = per_candle_context.get("quality_components", {}) or {}
            atr_vol_state = per_candle_context.get("atr_vol_state", "normal")

            hyp_long = per_candle_context.get("hypothetical_long", {}) or {}
            hyp_short = per_candle_context.get("hypothetical_short", {}) or {}
            long_rr = hyp_long.get("rr", 0)
            short_rr = hyp_short.get("rr", 0)

            # === 2. Trajectory features ===
            traj = self._compute_trajectory_features()

            # Optional hard requirement for improving state
            if self.require_improving_state and not traj["is_improving"]:
                return []

            # === 3. Regime-specific sub-logic ===
            regime_category = self._categorize_regime(regime)

            # Adjust hyp RR requirement based on regime + trajectory
            effective_min_hyp = self.min_hyp_rr
            if regime_category == "trending":
                effective_min_hyp = self.min_hyp_rr * 0.95 * self.hyp_rr_leniency
            elif regime_category == "ranging":
                effective_min_hyp = self.min_hyp_rr * 1.05 * self.hyp_rr_leniency
            else:
                effective_min_hyp = self.min_hyp_rr * self.hyp_rr_leniency

            if traj["is_deteriorating"]:
                effective_min_hyp += 0.12  # demand stronger edge when state is worsening

            # === 4. Direction with regime-specific scoring ===
            regime_bullish = any(k in regime for k in ["bull", "strong", "accum"])
            regime_bearish = "bear" in regime and "bull" not in regime

            long_score = long_rr
            short_score = short_rr

            if regime_category == "trending":
                # Favor continuation
                if regime_bullish:
                    long_score *= 1.15
                if regime_bearish:
                    short_score *= 1.15
            elif regime_category == "ranging":
                # Slight mean-reversion bias in good ranging states
                if regime_bullish:
                    long_score *= 0.95
                if regime_bearish:
                    short_score *= 0.95

            if long_score < effective_min_hyp and short_score < effective_min_hyp:
                return []

            if long_score >= short_score and long_score >= effective_min_hyp:
                side = "long"
                chosen_rr = long_rr
            else:
                side = "short"
                chosen_rr = short_rr

            # === 5. Quality components weighting (regime-aware) ===
            quality_multiplier = 1.0
            if quality_components:
                trend_str = quality_components.get("trend_strength", 0.5)
                liq = quality_components.get("liquidity", 0.5)
                vol = quality_components.get("volatility", 0.5)

                if regime_category == "trending":
                    quality_multiplier = 0.9 + (trend_str * 0.25)
                elif regime_category == "ranging":
                    quality_multiplier = 0.9 + (liq * 0.2) + ((1 - vol) * 0.15)

                quality_multiplier = max(0.85, min(1.25, quality_multiplier))

            # === 6. Regime-specific confirmation ===
            if len(df) < self.confirmation_ema_period + 2:
                return []

            close = df["close"].iloc[-1]
            ema = df["close"].ewm(span=self.confirmation_ema_period, adjust=False).mean().iloc[-1]

            confirmed = False
            if regime_category == "trending":
                # Stronger momentum requirement
                if side == "long" and close > ema:
                    confirmed = True
                elif side == "short" and close < ema:
                    confirmed = True
            else:
                # More lenient in good ranging states
                if side == "long" and close >= ema * 0.995:
                    confirmed = True
                elif side == "short" and close <= ema * 1.005:
                    confirmed = True

            # Trajectory leniency
            if not confirmed and traj["is_improving"] and mq >= 0.56:
                confirmed = True

            # === Philosophy Shift: Advisory confirmation (BASELINE-003) ===
            # When flag on: replace hard veto with continuous 0.6-1.4 multiplier.
            # The multiplier re-uses exactly the same signals (ema, traj, mq, quality/liquidity)
            # that used to produce binary kills. No new hard thresholds.
            if not confirmed:
                if getattr(self, "use_advisory_confirmation", False):
                    confirmation_mult = get_confirmation_multiplier(
                        regime_category=regime_category,
                        side=side,
                        close=close,
                        ema=ema,
                        range_position=None,  # Core uses ema path
                        quality_components=quality_components,
                        traj=traj,
                        mq=mq,
                    )
                    # proceed with soft multiplier (will scale base_conf below)
                else:
                    return []
            else:
                confirmation_mult = 1.0

            # === 7. Sophisticated confidence calculation ===
            base_conf = max(0.35, min(1.0, (mq - 0.38) * (chosen_rr / 1.9)))

            # Apply advisory confirmation multiplier when active (1.0 = no change in hard path)
            if getattr(self, "use_advisory_confirmation", False):
                base_conf *= confirmation_mult

            # Regime alignment
            if (side == "long" and regime_bullish) or (side == "short" and regime_bearish):
                base_conf *= 1.10

            # Trajectory
            if traj["is_improving"]:
                base_conf *= 1.08
            if traj["is_deteriorating"]:
                base_conf *= 0.92

            # Quality components
            base_conf *= quality_multiplier

            # Stability bonus
            base_conf *= (0.85 + traj["stability"] * 0.3)

            base_conf = max(0.35, min(1.0, base_conf))

            current_price = float(close)

            # === Conviction-based dynamic sizing (sophisticated feature) ===
            base_size = 0.0
            if self.risk_manager:
                try:
                    base_size = self.risk_manager.calculate_position_size(symbol, current_price) or 0.0
                except Exception:
                    base_size = 0.0

            if base_size <= 0:
                base_size = 0.01

            if self.use_conviction_sizing:
                # Composite state strength for sizing
                state_strength = (mq / 0.6) * (chosen_rr / 2.0)
                if traj.get("is_improving"):
                    state_strength *= 1.12
                if traj.get("is_deteriorating"):
                    state_strength *= 0.75
                if quality_multiplier > 1.0:
                    state_strength *= quality_multiplier

                size_mult = max(self.min_size_multiplier, min(self.max_size_multiplier, state_strength))
                size = base_size * size_mult
            else:
                size = base_size

            sig = SignalModel(
                symbol=symbol,
                side=side,
                size=size,
                price=current_price,
                confidence=round(base_conf, 4),
                strategy_name=self.get_name(),
                timestamp=per_candle_context.get("timestamp"),
            )

            signals.append(sig)

            logger.debug(
                f"[{self.get_name()}] {symbol} {side} | "
                f"mq={mq:.3f} regime={regime}({regime_category}) "
                f"hyp_rr={chosen_rr:.2f} slope={traj['mq_slope']:.3f} "
                f"conf={base_conf:.3f}"
            )

        except Exception as e:
            logger.debug(f"StateNativeCore error on {symbol}: {e}")
            return []

        return signals