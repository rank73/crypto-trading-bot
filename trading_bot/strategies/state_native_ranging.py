#!/usr/bin/env python3
"""
StateNativeRanging — Complementary state-native component optimized for ranging / choppy good states.

This is the second state-native strategy, designed specifically for regimes where the per-candle
model indicates "good ranging" conditions (bull_chop, accumulation, certain low_vol_ranging states).

Philosophy:
- Ranging good states often have different edge characteristics than trending states.
- We look for mean-reversion, range breakouts, or liquidity-driven moves rather than strong momentum continuation.
- Heavier weighting on liquidity + low-volatility components of the state.
- More lenient on raw conviction if other quality dimensions are excellent.
- Uses the same rich per_candle_context as the primary driver.

This component is meant to be used alongside (or instead of) StateNativeCore depending on the current regime.
"""

import logging
from typing import Any, Dict, List, Optional

import pandas as pd

from .base import Strategy
from .state_native import get_confirmation_multiplier  # shared advisory helper (minimal, default-off)
from ..config import StrategyConfig
from ..models import Position, Signal
from ..risk_manager import RiskManager

logger = logging.getLogger(__name__)


class StateNativeRanging(Strategy):
    """
    State-native strategy specialized for ranging / choppy favorable regimes.

    See module docstring for design rationale.
    """

    def __init__(
        self,
        config: StrategyConfig,
        risk_manager: Optional[RiskManager] = None,
    ):
        super().__init__(config, warmup_signals=15)
        self.config = config
        self.risk_manager = risk_manager

        # Ranging-optimized parameters
        self.min_conviction = getattr(config, "state_native_ranging_min_conviction", 0.48)
        self.favorable_ranging_regimes = getattr(
            config,
            "state_native_ranging_favorable_regimes",
            ["bull_chop", "accumulation", "low_vol_ranging"],
        )
        self.min_hyp_rr = getattr(config, "state_native_ranging_min_hyp_rr", 1.7)
        self.confirmation_lookback = getattr(config, "state_native_ranging_lookback", 6)

        # Stronger emphasis on quality components for ranging
        self.liq_weight = getattr(config, "state_native_ranging_liq_weight", 0.4)
        self.low_vol_weight = getattr(config, "state_native_ranging_low_vol_weight", 0.35)

        self._recent_mq: list[float] = []
        self._max_history = 10

        # Philosophy Shift advisory confirmation (BASELINE-003; flag from StrategyConfig)
        # When True: hard vetoes in confirmation section become continuous 0.6-1.4 multipliers.
        # Default False path is 100% bit-identical to pre-change behavior.
        self.use_advisory_confirmation = bool(
            getattr(config, "use_advisory_confirmation", False)
            or getattr(config, "state_native_use_advisory_confirmation", False)
        )

        logger.info(
            f"StateNativeRanging initialized (ranging specialist) — "
            f"min_conviction={self.min_conviction}, min_hyp_rr={self.min_hyp_rr}"
        )

    def get_name(self) -> str:
        return "StateNativeRanging"

    def get_config(self) -> StrategyConfig:
        return self.config

    async def generate_signals(
        self,
        df: pd.DataFrame,
        symbol: str,
        current_positions: dict[str, Position],
        risk_manager: RiskManager,
        per_candle_context: Optional[Dict[str, Any]] = None,
    ) -> List[Signal]:
        from ..models import Signal as SignalModel

        if per_candle_context is None:
            return []

        signals: List[Signal] = []

        try:
            mq = per_candle_context.get("market_quality_score")
            if mq is None or mq < self.min_conviction:
                return []

            regime = str(per_candle_context.get("regime", "")).lower()
            if regime not in [r.lower() for r in self.favorable_ranging_regimes]:
                return []

            # Track recent conviction
            self._recent_mq.append(mq)
            if len(self._recent_mq) > self._max_history:
                self._recent_mq.pop(0)

            quality_components = per_candle_context.get("quality_components", {}) or {}
            hyp_long = per_candle_context.get("hypothetical_long", {}) or {}
            hyp_short = per_candle_context.get("hypothetical_short", {}) or {}

            long_rr = hyp_long.get("rr", 0)
            short_rr = hyp_short.get("rr", 0)

            # In ranging regimes we are slightly more agnostic on direction but still require decent hyp RR
            if max(long_rr, short_rr) < self.min_hyp_rr:
                return []

            # Prefer the side with better hyp RR (common in ranging)
            if long_rr >= short_rr:
                side = "long"
                chosen_rr = long_rr
            else:
                side = "short"
                chosen_rr = short_rr

            # Ranging-specific confirmation: look for range behavior or liquidity signals
            if len(df) < self.confirmation_lookback + 2:
                return []

            recent = df.tail(self.confirmation_lookback)
            high = recent["high"].max()
            low = recent["low"].min()
            close = float(df["close"].iloc[-1])

            range_size = high - low
            if range_size < 1e-6:
                return []

            # Simple range position
            position_in_range = (close - low) / range_size

            # For longs we like being near the bottom of the recent range in good ranging state
            # For shorts near the top
            confirmed = False
            if side == "long" and position_in_range < 0.45:
                confirmed = True
            elif side == "short" and position_in_range > 0.55:
                confirmed = True

            # Bonus if liquidity component is strong (very important in ranging)
            if not confirmed:
                liq = quality_components.get("liquidity", 0.5)
                if liq > 0.65:
                    confirmed = True

            # === Philosophy Shift: Advisory confirmation (BASELINE-003) ===
            # When flag on: replace hard veto with continuous 0.6-1.4 multiplier.
            # Uses the same range_position + liq signals that used to produce binary kills.
            if not confirmed:
                if getattr(self, "use_advisory_confirmation", False):
                    confirmation_mult = get_confirmation_multiplier(
                        regime_category="ranging",
                        side=side,
                        close=close,
                        ema=0.0,  # not used in ranging branch
                        range_position=position_in_range,
                        quality_components=quality_components,
                        traj=locals().get("traj", {}),
                        mq=mq,
                    )
                    # proceed (soft path)
                else:
                    return []
            else:
                confirmation_mult = 1.0

            # Ranging-optimized confidence
            base_conf = max(0.4, min(1.0, (mq - 0.35) * (chosen_rr / 1.8)))

            # Apply advisory confirmation multiplier when active
            if getattr(self, "use_advisory_confirmation", False):
                base_conf *= confirmation_mult

            # Reward good liquidity + reasonable volatility in ranging
            liq = quality_components.get("liquidity", 0.5)
            vol = quality_components.get("volatility", 0.5)
            base_conf *= (0.8 + liq * self.liq_weight + (1 - vol) * self.low_vol_weight)

            # Slight penalty if conviction has been falling sharply
            if len(self._recent_mq) >= 4:
                if self._recent_mq[-1] < self._recent_mq[0] - 0.08:
                    base_conf *= 0.92

            base_conf = max(0.35, min(1.0, base_conf))

            current_price = float(close)

            size = 0.0
            if self.risk_manager:
                try:
                    size = self.risk_manager.calculate_position_size(symbol, current_price) or 0.0
                except Exception:
                    size = 0.0
            if size <= 0:
                size = 0.01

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
                f"[{self.get_name()}] {symbol} {side} (ranging specialist) | "
                f"mq={mq:.3f} regime={regime} hyp_rr={chosen_rr:.2f} conf={base_conf:.3f}"
            )

        except Exception as e:
            logger.debug(f"StateNativeRanging error on {symbol}: {e}")
            return []

        return signals
