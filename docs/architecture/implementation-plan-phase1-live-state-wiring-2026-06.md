# Implementation Plan: Phase 1 — Live Per-Candle State Wiring

**Related Documents**:
- `professional-day-trading-architecture-on-dense-state-2026-06.md`
- `gaps-to-world-class-2026-06.md`

**Priority**: Highest leverage, lowest risk. Unblocks everything downstream.

**Estimated Effort**: 1–3 days (mostly careful threading + testing in replay + paper)

**Goal**: Make the dense per-candle state a first-class, timely input to the live/paper decision path so that `StateNativeCore`, `StateNativeRanging`, and upgraded legacy strategies actually receive rich context on every decision cycle (just like they do in the rich replay).

---

## 1. Current State (Exact Call Sites)

### Problem Locations

1. `trading_bot/signal_processor.py:70-75`
   ```python
   signals = await self.strategy_manager.generate_all_signals(
       self.connector,
       current_positions,
       self.risk_manager,
       config
   )
   ```
   - No `per_candle_context` passed.
   - No `historical_df` (used in replay for context).

2. `trading_bot/engine.py:196-199`
   ```python
   signals = await asyncio.wait_for(
       self.signal_processor.get_strategy_signals(),
       ...
   )
   ```
   - State is only captured **after** this call (line 230):
     ```python
     self.latest_per_candle_state = getattr(self.shadow_runner, "latest_candle_state", None)
     ```
   - Shadow tick is launched even later (line 224, as `create_task`).

3. `trading_bot/strategy_manager.py:170` already has the parameter:
   ```python
   per_candle_context: Optional[Dict[str, Any]] = None
   ```
   It correctly forwards it to individual `strategy.generate_signals(...)`.

**Conclusion**: The rich path exists in the method signatures and in the replay. The live path simply never supplies the data.

---

## 2. Phase 1 Scope (Minimal, High-Impact, Safe)

We will **not** change strategy logic, RiskManager, or ExecutionEngine yet.

We will only ensure the data flows:

**In the live/paper path**:
- Engine fetches (or ensures) fresh per-candle state **before** asking for signals.
- Passes it down through SignalProcessor → StrategyManager → individual strategies.
- Strategies that already know how to use it (StateNative*, upgraded RSI/MA/MACD/etc.) will now behave correctly in paper/live.

---

## 3. Detailed Implementation Steps + Diffs

### Step 3.1: Update SignalProcessor to accept and forward context

**File**: `trading_bot/signal_processor.py`

**Change 1**: Update method signature and internal call.

```diff
-    async def get_strategy_signals(self) -> Optional[List[Signal]]:
+    async def get_strategy_signals(
+        self,
+        per_candle_context: Optional[Dict[str, Any]] = None
+    ) -> Optional[List[Signal]]:
         ...
         if self.strategy_manager:
             ...
             signals = await self.strategy_manager.generate_all_signals(
                 self.connector,
                 current_positions,
                 self.risk_manager,
                 config,
+                per_candle_context=per_candle_context,
             )
```

Also update the single-strategy branch similarly (for completeness).

Add import at top if needed:
```python
from typing import Any, Dict, Optional
```

### Step 3.2: Update TradeEngine run loop to fetch state first

**File**: `trading_bot/engine.py`

**Change**: Reorder the loop so state is fresh before calling the signal processor.

Around line 194:

```diff
                 # Run strategy to get signals
                 try:
+                    # Fetch fresh dense state BEFORE asking for signals (critical for Phase 1)
+                    fresh_state = None
+                    if getattr(self, "shadow_runner", None) is not None:
+                        # Ensure shadow has run recently (it is cheap when cached)
+                        try:
+                            await self.shadow_runner.tick()   # safe to call; defensive inside
+                        except Exception:
+                            pass
+                        fresh_state = getattr(self.shadow_runner, "latest_candle_state", None)
+
                     signals = await asyncio.wait_for(
-                        self.signal_processor.get_strategy_signals(),
+                        self.signal_processor.get_strategy_signals(per_candle_context=fresh_state),
                         timeout=self.OPERATION_TIMEOUT
                     )
```

Then simplify the later state exposure (it can stay for backward compat with RiskManager etc.).

Also update the single-strategy path if used.

### Step 3.3: Minor update to StrategyManager (defensive)

The method already accepts the parameter. Add a small log when it is used in live mode (optional but helpful for debugging).

In `generate_all_signals`, near the top:

```python
if per_candle_context is not None:
    logger.debug(f"[PerCandle] generate_all_signals received rich context (mq={per_candle_context.get('market_quality_score')})")
```

---

## 4. New File Skeleton: Portfolio Decision Engine (Layer 4 Starter)

Even in Phase 1 we can lay the foundation.

**Create**: `trading_bot/portfolio/decision_engine.py`

```python
"""
Portfolio Decision Engine (Layer 4 starter)

This module will eventually become the single place that turns
calibrated alpha proposals + dense per-candle state into final
sized orders (or explicit "defense/flat" instructions).

Phase 1 version: thin pass-through + simple regime-aware size multiplier.
"""

from typing import List, Dict, Any, Optional
from ..models import Signal
import logging

logger = logging.getLogger(__name__)


class PortfolioDecisionEngine:
    """
    Takes proposals that have already been filtered/aggregated by StrategyManager
    and applies portfolio-level logic using the rich per-candle state.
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
        Phase 1 implementation:
        - Pass-through (no aggressive changes yet)
        - Simple regime-aware size scaling using the dense state
        """
        if not proposals:
            return []

        if per_candle_context is None:
            logger.debug("[Portfolio] No per_candle_context — returning proposals unchanged (Phase 1)")
            return proposals

        regime = str(per_candle_context.get("regime", "")).lower()
        mq = per_candle_context.get("market_quality_score", 0.5)

        # Very conservative Phase 1 multiplier
        size_mult = 1.0
        if "bear_chop" in regime or "high_vol_chaos" in regime:
            size_mult = 0.6
        elif mq < 0.48:
            size_mult = 0.7

        adjusted = []
        for sig in proposals:
            new_sig = Signal(
                symbol=sig.symbol,
                side=sig.side,
                size=sig.size * size_mult,
                price=sig.price,
                confidence=sig.confidence,
                strategy_name=sig.strategy_name,
                timestamp=sig.timestamp,
            )
            adjusted.append(new_sig)

        if size_mult != 1.0:
            logger.info(f"[Portfolio] Applied regime/mq size multiplier {size_mult:.2f} "
                        f"(regime={regime}, mq={mq:.3f}) to {len(adjusted)} proposals")

        return adjusted
```

**Wiring sketch** (to be done in Phase 1.5 or Phase 2):
- In `engine.py` or a new thin coordinator, after getting signals from SignalProcessor:
  ```python
  decisions = await self.portfolio_decision_engine.make_decisions(
      signals, current_positions, fresh_state
  )
  await self.execution.execute_signals(decisions)
  ```

---

## 5. Verification & Rollback Plan

### Verification Steps (run after changes)

1. **Replay regression** (must still work perfectly):
   ```bash
   python scripts/per_candle_replay.py \
       --data data/historical/BTCUSDT_1m.parquet \
       --start 2026-04-20 --end 2026-04-21 \
       --sample-every 5 --run-strategies --simulate-trades
   ```
   - Confirm it still passes rich context and produces same (or better) behavior.

2. **Targeted analyzer on a state-native experiment run**:
   ```bash
   python scripts/analyze_per_candle_pivot_value.py --replay-dir data/per_candle_replays/20260204_to_20260228_every5_relax-core-090
   ```

3. **Paper diagnostic collection** (with `ENABLE_SHADOW_MODE: true`):
   - Run for 200–500 iterations.
   - Check that `strategy_signals*.jsonl` now contain richer `per_candle_context` when StateNative or upgraded strategies are active.
   - Use the analyzer to confirm state attachment rate > 90%.

4. **Manual smoke test**:
   - In a short paper run, temporarily force a StateNative strategy.
   - Verify it no longer silently returns [] because context was missing.

### Rollback

All changes are additive or behind the existing `per_candle_context` optional parameter.
- Revert the two call-site edits → system returns to previous (broken but stable) behavior.
- New `PortfolioDecisionEngine` is not wired yet in Phase 1, so zero risk.

---

## 6. Phase 1 Success Criteria

- In a live/paper run with Shadow enabled, strategies that expect `per_candle_context` (StateNative*, upgraded RSI/MA/etc.) now receive non-None context on >90% of decision cycles.
- No increase in errors or timeouts in the engine loop.
- Replay behavior is unchanged or improved.
- First version of `PortfolioDecisionEngine` skeleton exists and can be wired in the next micro-iteration.

---

## 7. Actual Progress (as of this session)

**Completed in this implementation pass:**

1. **signal_processor.py**
   - Added `per_candle_context` parameter to `get_strategy_signals()`.
   - Forwarded it to both the `StrategyManager` and single-strategy paths.
   - Updated imports.

2. **engine.py**
   - Moved fresh state capture (`shadow_runner.tick()` + `latest_candle_state`) **before** the call to `get_strategy_signals()`.
   - Passed the fresh context down.
   - Updated the post-signal state exposure to prefer the context used for the current decision cycle.

3. **New file created**: `trading_bot/portfolio/decision_engine.py`
   - Full Phase 1 skeleton with conservative regime + conviction size scaling using the dense state.
   - Package initialized (`trading_bot/portfolio/__init__.py`).

4. All changed + new files pass `py_compile`.

**Next immediate micro-steps recommended:**
- Test the wiring end-to-end with a short paper collection run (`run_paper_diagnostic_collection.py` with shadow enabled).
- Wire the new `PortfolioDecisionEngine` into `engine.py` (very small change — instantiate in `__init__` and call after getting signals).
- Add a small debug log in `StrategyManager.generate_all_signals` when rich context is received.

---

This plan turns the high-level recommendation into an executable, low-risk, high-visibility first step that directly addresses the largest architectural gap identified in the review. 

Once this is merged and validated in paper, Phase 2 (actual Portfolio Decision Engine logic + calibration instrumentation) becomes much safer and more valuable.