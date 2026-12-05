# Candle-First / Continuous Per-Candle State Model — Lightweight Architecture Note (2026-05-31)

**Status**: Active primary diagnostic and integration model after the explicit pivot declared in the Per-Candle State Model Pivot Charter.

This note is a concise "what we actually built" summary for future sessions and hand-offs. It is deliberately short and pragmatic.

## Core Idea (the pivot)

Treat **every processed candle/bar as a first-class, rich diagnostic event**, independent of whether any strategy generated a tradable signal.

Old model (pre-pivot): signal-gated sparse events (`exit_diagnostics_a`, `conviction_filter_b`). Rich context only existed at the moments the gate stack happened to let something through. Severe selection bias and low density.

New model: dense, continuous `candle_state` records emitted on a regular cadence (every bar or sampled). Each record carries:
- Timestamp + price
- HMM regime (full-history precompute + asof lookup for quality)
- `market_quality_score` + `quality_components` (conviction)
- `hypothetical_long` + `hypothetical_short` (SL/TP/RR/method) computed via canonical Batch 2 functions
- `atr_vol_state`, entry/rejection/sizing context, etc.

This is the universal payload (`per_candle_context: Optional[Dict]`) that flows through the system.

## Key Components (vertical slice)

1. **Historical Emitter** — `scripts/generate_per_candle_state.py`
   - Full-history HMM precompute for realistic regime labels (fixes the "unknown" problem on short windows).
   - Calls the same `predict_regime_per_candle` + Batch 2 exit/market/conviction functions used elsewhere.
   - Produces `data/per_candle_reference/*.parquet` + the rich replay runner consumes the same logic.

2. **Live Emitter** — `trading_bot/shadow.py` (ShadowRunner)
   - `_emit_candle_state_record()` called on every tick (dual emission: legacy "shadow" + clean "shadow_candle_state").
   - Zero coupling to risk/execution. Stores `latest_candle_state`.
   - TradeEngine exposes `get_latest_per_candle_state()`.

3. **Strategy Layer Consumption** — `trading_bot/strategy_manager.py` + `models.py`
   - `Strategy.generate_signals(..., per_candle_context=...)` is now part of the abstract base.
   - `generate_all_signals` forwards the dict to every registered strategy.
   - Modern filtering: `USE_PER_CANDLE_STATE_FOR_FILTERING` + `PER_CANDLE_MIN_CONVICTION_THRESHOLD` (dense, bar-by-bar replacement for legacy slim conviction filter).
   - Example implementation: `trading_bot/strategies/rsi.py` (confidence boost in high-mq + strong hyp RR states; down-weight in low-vol ranging / low conviction).

4. **Risk Layer Consumption** — `trading_bot/risk_manager.py`
   - Light awareness block on every `check_and_apply_exits` (hyp drift logging, current hyp R:R, price vs hyp TP).
   - `_log_hypothetical_rr_at_exit()` called at hard SL/TP/trailing hits (realized vs hyp risk unit + soft TP candidate events).
   - First dynamic hook: `PER_CANDLE_USE_HYPOTHETICALS_FOR_SOFT_RISK` flag (paper-only). Conservative example of using hyp TP overrun for tightening suggestions.

5. **Analysis Consumers**
   - `scripts/per_candle_replay.py` — the "rich historical replay with strategies on top". Interleaves dense state computation + real `StrategyManager` calls. Self-documenting per-run dirs + README + end-of-run state-aware stats.
   - `scripts/analyze_per_candle_pivot_value.py` — primary living demonstration. Auto-discovers replays + reference. Shows density, regime coverage, hyp RR distributions, **multi-bucket "would-be-suppressed by low conviction" counts**, full context + hyp attachment rates, and explicit outcome-joining stubs.
   - Future: real `join_candle_states_to_fills` + grouped attribution (PnL, hyp TP hit rate, etc. by regime / mq bucket / hyp RR).

6. **Configuration & Safety**
   - All consumption behind strong feature flags (`enable_shadow_mode` is the master switch for emission).
   - Paper-only by default for any behavior-influencing use.
   - Legacy A+B paths explicitly marked LEGACY/DEPRECATED with pointers to the evaluation memo and new path.
   - Defensive everywhere (broad try/except, graceful fallbacks, no production impact without explicit promotion).

## Why This Wins (the 5-10x+ leverage)

- Uniform regime coverage instead of heavy skew toward whatever survived the gate stack.
- Hypothetical long + short exit proposals visible on *every* bar (the raw material for dynamic risk, outcome studies, and "what would the exit have been" analysis).
- Strategies and Risk can finally become *state-aware* consumers instead of blind signal generators.
- Perfect alignment with the historical Batch 2 + HMM re-grounding work (same canonical functions).
- Enables the next vertical: actual outcome joining → first true "state-conditioned performance" reports.
- Fast iteration path preserved (`--run-strategies` replay for strategy changes) while the rich path exists for deep diagnosis.

## Current Status (end of 2026-05-31 autonomous burst)

- Full end-to-end working and exercised on real data (e.g. 2026-04-20 1-day sampled replay: 285 dense records, 3 strategy signals, 100% full context attachment after hardening, all signals surfaced in the new low-conviction + hyp RR stats).
- RSI strategy is a concrete, copy-pasteable example of consumption.
- RiskManager has the first non-zero behavior hook (soft-risk flag).
- Collection script (`run_paper_diagnostic_collection.py`) and `per_candle_replay.py` both default to / strongly document the modern path.
- Living analysis consumer + self-documenting artifacts.

**Not yet done (next slices)**: deeper dynamic risk prototypes (actual trailing/TP movement using hyps), full outcome joining on real paper fills, broader strategy instrumentation, retirement of remaining legacy A+B scaffolding once consumption is proven in longer runs, multi-symbol replay polish.

## References (living documents)

- `docs/experiments/hand-off-brief-per-candle-state-pivot-2026-05-31.md` (primary directive + schema)
- `docs/experiments/per-candle-old-code-suitability-evaluation-2026-05-31.md` (what to keep vs retire)
- `tasks/paper-live-integration-todo.md` (detailed campaign tracking)
- `docs/per-candle-paper-testing-guide-2026-05-31.md` (how to run + analyze)
- `scripts/per_candle_replay.py`, `analyze_per_candle_pivot_value.py`, `generate_per_candle_state.py`

**Governance**: Usefulness and pragmatic paper-testing value are the only retention criteria. The dense state + strategies/risk as real consumers is the destination. Everything else is scaffolding.

This note can be regenerated or extended as the model matures.