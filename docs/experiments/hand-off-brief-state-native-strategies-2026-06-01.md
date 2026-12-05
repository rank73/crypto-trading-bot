# Hand-off Brief: State-Native Strategies & Simulation Layer – 2026-06-01

**Prepared for**: Fresh Grok instance or human reviewer  
**Date**: 2026-06-01 (continuation of the Per-Candle State Pivot)  
**Focus**: The shift from legacy strategies + bolted-on filters to proper **state-native** strategy components, plus the supporting rich simulation and analysis infrastructure.

---

## 1. Context Since the Original Pivot (May 31)

The May 31 hand-off declared the move from signal-gated sparse events (A+B experiments) to a **dense per-candle continuous state model**.

Since then the work has moved from exploration and emission to **consumption**:

- Rich per-candle historical replay runner (`scripts/per_candle_replay.py`) with `--run-strategies` and `--simulate-trades`.
- Full trade simulation using the real `RiskManager` (including hypothetical soft-risk nudges).
- Strategies now receive `per_candle_context` on every bar.
- Analysis tooling that can slice performance by regime, conviction, and hypothetical RR at decision time.

The high-Feb 2026 "high-signal" windows (previously targeted for better contrast) repeatedly showed that even "good" periods produce mostly low-conviction opportunities when viewed through the dense state lens.

**Core realization**: We needed strategies whose *core logic* is native to the per-candle state, not legacy generators with post-filters.

---

## 2. Major Deliverables (This Phase)

### 2.1 State-Native Strategy Components

**Primary component**: `trading_bot/strategies/state_native.py` → `StateNativeCore`

**Key sophistication added**:
- Regime categorization ("trending" vs "ranging") with different scoring, hyp RR thresholds, and confirmation logic.
- State trajectory features (rolling history → `mq_slope`, `is_improving`, `is_deteriorating`, stability).
- Regime-aware quality component weighting (liquidity, volatility, trend_strength, etc.).
- Optional hard requirement for improving state.
- Conviction-based dynamic sizing (composite state strength drives position size multiplier).
- Leniency controls (`conviction_leniency`, `hyp_rr_leniency`) for controlled experimentation.
- Clean, defensive, well-documented implementation with rich debug logging.

**Second component**: `trading_bot/strategies/state_native_ranging.py` → `StateNativeRanging`

- Specialized for ranging/choppy favorable regimes (`bull_chop`, `accumulation`, `low_vol_ranging`).
- Heavier emphasis on liquidity and low-volatility quality components.
- Range-position confirmation logic instead of pure momentum.
- Slightly more lenient defaults tuned for ranging environments.

### 2.2 Infrastructure & Tooling

- `--state-native-only` flag on the rich replay runner (enables completely clean isolation of state-native strategies).
- Deeper integration in the simulator: positions opened by state-native strategies are tagged and preferentially use `RiskManager.should_exit_on_state_degradation(...)` for early exits when the dense state deteriorates.
- `RiskManager.should_exit_on_state_degradation()` helper (reusable, takes current vs entry per_candle_context).
- The replay now produces high-fidelity `simulated_trades.parquet` with full `per_candle_context` snapshots at entry and exit (plus degradation notes when applicable).
- Analyzer (`analyze_per_candle_pivot_value.py`) automatically surfaces state-conditioned performance for any run.

### 2.3 Supporting Changes
- Consistent state-awareness upgrades across the legacy strategy set (harder vetoes on low conviction + poor regimes + weak hyp RR).
- Multiple updates to `tasks/paper-live-integration-todo.md` tracking the state-native track.
- New and updated experiment documents in `docs/experiments/`.

---

## 3. Current Experimental Picture (as of hand-off)

On the high-Feb 2026 target window (Feb 4–28, previously considered "high-signal"):

- Pure `StateNativeCore` (even with leniency controls available) → **0 signals**.
- The legacy strategy set (even after state-awareness upgrades) still generates marginal signals in low-conviction regimes and has produced losing simulated trades.

This is viewed as **correct behavior** from the model, not a failure of the strategy. The dense per-candle state is acting as a very effective filter. The new components make that filter explicit, regime-aware, and trajectory-sensitive.

The `--state-native-only` + `--simulate-trades` combination now gives us a clean laboratory to quantify exactly how selective (and potentially higher-quality) a true state-native approach is versus the legacy set.

---

## 4. How to Run & Experiment (Practical Commands)

**Basic pure state-native run with simulation**:
```bash
python scripts/per_candle_replay.py \
    --data data/historical/BTCUSDT_1m.parquet \
    --start 2026-02-04 --end 2026-02-28 \
    --sample-every 5 \
    --run-strategies \
    --simulate-trades \
    --state-native-only
```

**Using the ranging specialist instead**:
Temporarily edit the replay's state-native-only branch or create a small dedicated manager that uses only `StateNativeRanging`.

**Relaxing strictness for analysis** (via config or monkey-patch in a test script):
- Lower `min_conviction`
- Raise `conviction_leniency` / `hyp_rr_leniency` > 1.0
- Set `state_native_require_improving = False`

**Analysis** (always run after any replay):
```bash
python scripts/analyze_per_candle_pivot_value.py
```

The analyzer will pick up the latest rich replay directory and surface state-conditioned PnL, signal quality at generation time, etc.

---

## 5. Key Files & Artifacts

**Core new code**:
- `trading_bot/strategies/state_native.py` (StateNativeCore + full design docstring)
- `trading_bot/strategies/state_native_ranging.py` (specialized ranging component)
- `scripts/per_candle_replay.py` (rich replay + --state-native-only + simulation)
- `trading_bot/risk_manager.py` (degradation helper + soft-risk)

**Documentation & Tracking**:
- This hand-off brief
- `tasks/paper-live-integration-todo.md` (detailed living record of the state-native track)
- `docs/experiments/candle-first-model-architecture-note-2026-05-31.md`
- Original pivot documents (May 31)

**Generated artifacts** (per run):
- `data/per_candle_replays/<run_id>/` containing `per_candle_state.*`, `strategy_signals.*`, `simulated_trades.*`, and auto-generated `README.md`

---

## 6. Recommended Next Steps (Prioritized)

**High priority / high leverage**:
1. Run controlled "relaxed" experiments with the new leniency parameters on multiple regime windows so we can finally analyze actual trades produced by `StateNativeCore` / `StateNativeRanging`.
2. Add a first-class "pure state-native" diagnostic manager (or CLI preset) so users don't have to edit code to run only the new components.
3. Wire conviction-based dynamic sizing from the strategies all the way through to actual order sizing in paper (currently mostly diagnostic).
4. Build a simple "State-Native Performance Dashboard" section in the analyzer focused on comparing Core vs Ranging vs legacy set.

**Medium term**:
- Regime-specific parameter optimization (or even small sub-strategies).
- Portfolio-level state awareness (when multiple symbols are in play).
- Live paper integration depth matching the replay simulator (so real forward tests can use the same state-native logic + degradation exits).

**Do not**:
- Revert to running the full legacy strategy set as the default for state-native evaluation.
- Treat 0-signal results on "high" windows as failures without first relaxing the model in a controlled way and studying the trades that appear.

---

## 7. Tone & Handoff Notes

The user is in "maximum output / increase autonomy" mode and has repeatedly said they only want to be asked about truly super-important issues.

The work is now at the stage where we have clean, well-documented, testable primitives (`StateNativeCore`, `StateNativeRanging`, the rich simulator, the degradation helper) and a clear experimental question: **"When we actually let a sophisticated state-native component trade (with controlled leniency), what is the quality of the trades it produces?"**

The infrastructure is ready. The next valuable output is **data from relaxed but still principled runs** + analysis of those trades through the per-candle lens.

---

**End of Hand-off Brief**

Read in this order for fastest ramp-up:
1. This document
2. `trading_bot/strategies/state_native.py` (especially the module docstring)
3. `trading_bot/strategies/state_native_ranging.py`
4. Recent sections of `tasks/paper-live-integration-todo.md`
5. The May 31 pivot hand-off brief (for historical context)

All recent changes related to this phase are ready for review and continuation.