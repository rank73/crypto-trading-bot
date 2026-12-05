# Immediate Gaps Between Current Code and the Proposed Professional Architecture

**Companion to**: `professional-day-trading-architecture-on-dense-state-2026-06.md`

This document maps the high-level layers to **specific files and call sites** in the current codebase so we can execute precisely.

---

## Gap 1: Dense State Is Not a First-Class Input to the Live Decision Engine (Layer 0 → Layer 2/4)

**Current Location**:
- `trading_bot/signal_processor.py:70-75` — `generate_all_signals(...)` is called with only 4 arguments. No `per_candle_context`.
- `trading_bot/engine.py:196-199` — calls `signal_processor.get_strategy_signals()` on a timer; state is only attached *after* via ShadowRunner.
- Contrast with replay: `scripts/per_candle_replay.py:283-290` correctly passes `per_candle_context`.

**Impact**:
- State-native strategies (and any upgraded legacy ones) receive `None` for `per_candle_context` in live/paper.
- The rich `latest_candle_state` is only used for post-signal logging/soft-risk, not for the primary decision.

**Target Fix (Phase 1)**:
1. Thread `per_candle_context` through `SignalProcessor.get_strategy_signals()` → `StrategyManager.generate_all_signals(..., per_candle_context=...)`.
2. In the live path, pull the latest state from `self.shadow_runner.latest_candle_state` (or a dedicated state service) **before** calling the strategy layer.
3. Ensure ShadowRunner (or a lightweight live emitter) runs on a schedule that guarantees fresh state is available for the next decision cycle.

---

## Gap 2: No Explicit Portfolio / Risk Decision Layer (Missing Layer 4)

**Current Location**:
- Sizing and "should we trade" logic is scattered inside individual strategies (`calculate_position_size`, conviction multipliers in `state_native.py`) and then lightly re-checked in `ExecutionEngine.execute_signals` (confidence filter) and `RiskManager.check_risk_limits`.
- `RiskManager` has good pieces (`should_exit_on_state_degradation`, soft-risk nudges) but they are downstream of signal generation.

**Impact**:
- State-native conviction-based sizing is computed but often ignored or overridden.
- No single place that can say: "Aggregate edge is low in this regime → reduce all sizes 70% or go flat."

**Target Fix**:
- Introduce a small `PortfolioDecisionEngine` (new file or inside `risk_manager.py` / new `portfolio/` package).
- It receives: list of calibrated proposals + current positions + latest dense state.
- It returns final (sized, possibly zeroed) signals + any explicit "defense mode" flags.
- Move dynamic sizing logic here (or at least have it consume the conviction scores from state-native proposals).

---

## Gap 3: Conviction / Edge Is Not Calibrated Against Outcomes (Missing Layer 3)

**Current Location**:
- `market_quality_score` and strategy `confidence` are produced but never systematically measured against realized PnL in similar states.
- The rich replay artifacts (`strategy_signals.parquet` + `simulated_trades.parquet` with full `per_candle_context`) contain exactly the data needed for this, but there is no dedicated calibration service or notebook.

**Impact**:
- We cannot yet answer: "When StateNative fires at mq=0.58 in bull_trend, what is the realized edge distribution?"

**Target Fix (Medium Term)**:
- Add a `CalibrationService` that consumes the per-run artifacts (or live trade outcomes tagged with entry state).
- Start simple: binning + win-rate / avg PnL by mq bucket × regime.
- Feed the results back as multipliers into Layer 4.

---

## Gap 4: Live Path Lags Replay in Observability & State Fidelity

**Evidence**:
- In `engine.py:220-230`, the ShadowRunner is triggered **after** signals and only via `create_task`.
- The per-candle state exposed to Risk/Execution is always "latest" (potentially slightly stale relative to the bar that generated the signal).
- Replay has perfect as-of state attachment on every step.

**Target**:
- Make state emission synchronous or strongly ordered relative to the decision cycle in paper/live (or at least log divergence).
- Add a runtime assertion / metric: "% of live signals that had a fresh per_candle_context attached at generation time."

---

## Gap 5: "No Edge" Policy Is Implicit and Inconsistent

**Current Behavior**:
- State-native: hard 0 (good filter, bad when it is the only engine).
- Legacy: fires anyway → low quality trades (as seen in the Feb legacy comparison run: 12 signals, 3 losing trades in bear_chop at mq=0.47).

**Target**:
- Explicit policy in the new Layer 4:
  - If aggregate calibrated edge across all proposals < threshold for current regime → output "defense" signals (reduce size, or explicit flat instructions).
  - This policy is versioned, logged, and A/B testable.

---

## Recommended First Three Concrete Code Changes

1. **Minimal live state wiring** (1-2 days):
   - Edit `signal_processor.py` to accept and forward `per_candle_context`.
   - Edit the call site in `engine.py` (around line 196) to fetch `latest_per_candle_state` before the strategy call.
   - This single change makes the existing StateNative* and upgraded legacy strategies actually functional in paper trading.

2. **Create skeleton for Layer 4**:
   - New file: `trading_bot/portfolio/decision_engine.py`
   - Initial implementation: pass-through + simple regime-aware size multiplier using the dense state.
   - Wire it between StrategyManager output and ExecutionEngine.

3. **Add calibration instrumentation**:
   - Ensure every signal and every simulated/real trade in the rich artifacts carries the **exact** `per_candle_context` at decision time (already mostly true in replay).
   - Add a first calibration report script that consumes the Feb legacy run + state-native runs and produces "edge by mq × regime" tables.

---

This document turns the high-level architecture into a prioritized, file-level execution plan. The dense state work is the foundation — we are mostly missing the layers that sit *on top* of it and the wiring that makes it the primary input in the live path.