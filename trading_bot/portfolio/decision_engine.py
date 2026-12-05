"""
Portfolio Decision Engine (Layer 4 starter)

This is the beginning of the real decision layer that sits between
raw strategy proposals and final execution.

Phase 1 role: Thin adapter + simple regime-aware size scaling using
the dense per-candle state.

Future roles (Phase 2+):
- Consume calibrated edge estimates
- Apply portfolio risk budget, correlation, crowding, and explicit "no-edge" policy
- Return final sized signals + defense-mode instructions
"""

from typing import List, Dict, Any, Optional
import logging

from ..models import Signal

logger = logging.getLogger(__name__)


class PortfolioDecisionEngine:
    """
    Takes proposals coming out of StrategyManager (after per-candle filtering)
    and applies portfolio-level logic using the rich per-candle context.

    This decouples "alpha generation" from "should we actually take this risk right now?"
    """

    def __init__(self, config: Any):
        self.config = config

    async def make_decisions(
        self,
        proposals: List[Signal],
        current_positions: Dict[str, Any],
        per_candle_context: Optional[Dict[str, Any]] = None,
    ) -> List[Signal]:
        """
        Expanded Phase 2 implementation:

        - Still applies regime + conviction size scaling (from Phase 1).
        - Adds **aggregate edge budget** logic using the dense per-candle state as a proxy.
        - Introduces **explicit flat / defense mode** when aggregate opportunity is too low.
        - Never blindly amplifies risk; only reduces or flattens.
        """
        if not proposals:
            return []

        if per_candle_context is None:
            logger.debug("[Portfolio] No per_candle_context — returning proposals unchanged")
            return proposals

        regime = str(per_candle_context.get("regime", "")).lower()
        mq = float(per_candle_context.get("market_quality_score", 0.5) or 0.5)

        # === 1. Base regime + conviction scaling (Phase 1 logic, kept) ===
        size_mult = 1.0
        if "bear_chop" in regime or "high_vol_chaos" in regime:
            size_mult = 0.55
        elif "low_vol_ranging" in regime:
            size_mult = 0.75

        if mq < 0.48:
            size_mult = min(size_mult, 0.60)
        elif mq < 0.52:
            size_mult = min(size_mult, 0.80)

        # === 2. Aggregate Edge Budget (new sophisticated logic) ===
        # Proxy "edge" using market_quality_score * proposed notional.
        # In a real system this would come from calibrated meta-models.
        total_proposed_edge = 0.0
        for sig in proposals:
            notional = abs((sig.size or 0.0) * (sig.price or 1.0))
            total_proposed_edge += notional * mq

        # Dynamic budget: lower in bad regimes / low conviction
        base_budget = getattr(self.config, "MAX_TOTAL_EXPOSURE", 100000.0) * 0.8
        if "bear" in regime or "chaos" in regime:
            base_budget *= 0.4
        if mq < 0.50:
            base_budget *= 0.6

        edge_utilization = total_proposed_edge / max(base_budget, 1.0)

        defense_mode = False
        if edge_utilization < 0.08 or mq < 0.46:
            # Explicit "no meaningful edge" situation
            defense_mode = True
            size_mult = min(size_mult, 0.25)   # very small size or near-flat
            logger.warning(
                f"[Portfolio] DEFENSE MODE triggered | "
                f"regime={regime} mq={mq:.3f} edge_util={edge_utilization:.2f} "
                f"→ scaling down to {size_mult:.2f}x and considering flat"
            )

        if size_mult < 1.0 or defense_mode:
            log_msg = f"[Portfolio] Aggregate scaling: {size_mult:.2f}x"
            if defense_mode:
                log_msg += " (DEFENSE/FLAT MODE)"
            logger.info(f"{log_msg} (regime={regime}, mq={mq:.3f}, edge_util={edge_utilization:.2f})")

        # === 3. Apply scaling + explicit flat handling ===
        adjusted: List[Signal] = []
        for sig in proposals:
            new_size = (sig.size or 0.0) * size_mult

            if defense_mode and new_size < 0.005:   # near-zero in defense mode → skip
                continue

            if new_size <= 0:
                continue

            adjusted_sig = Signal(
                symbol=sig.symbol,
                side=sig.side,
                size=new_size,
                price=sig.price,
                confidence=sig.confidence,
                strategy_name=sig.strategy_name,
                timestamp=sig.timestamp,
            )
            adjusted.append(adjusted_sig)

        # Explicit flat mode: if almost everything was suppressed, return empty
        if defense_mode and len(adjusted) < max(1, len(proposals) // 3):
            logger.warning("[Portfolio] Explicit FLAT MODE activated — returning no signals this cycle")
            return []

        return adjusted if adjusted else proposals