# Running Paper Trading with Per-Candle Continuous State Diagnostics (2026-05-31)

This is the recommended workflow after the per-candle pivot.

## 1. Recommended Config (config.yaml)

```yaml
MODE: paper

enable_rich_observability: true
enable_shadow_mode: true          # This is now the main switch for dense diagnostics

# Legacy A+B slim events (optional, legacy)
# paper_shadow_exit_diagnostics: false
# paper_shadow_conviction_filter: false
```

The new `candle_state` records (with `hypothetical_long` + `hypothetical_short`, live HMM regime, continuous conviction, etc.) will be emitted automatically on every cycle.

## 2. Run Paper

### Simple one-off run
```bash
python main.py
```
(With `MODE: paper` and `enable_shadow_mode: true` in config.)

### Recommended for diagnostic collection / learning
```bash
python scripts/run_paper_diagnostic_collection.py --iterations 300 --max-visibility
```

Or with historical replay on a specific window:
```bash
python scripts/run_paper_diagnostic_collection.py --max-visibility --replay \
  --replay-steps 2000 --replay-window 500
```

## 3. After the Run — Analysis

```bash
# Primary tool for the new model
python scripts/analyze_per_candle_pivot_value.py

# Historical dense ground truth (for comparison)
ls data/per_candle_reference/

# Live + historical per-candle records land in
ls logs/paper_rich/
```

The analyzer will show:
- Density gains vs old signal-gated collection
- Regime coverage
- Hypothetical exit quality distributions (long vs short) + R:R at the exact bar strategies fired
- Conviction stability over time
- **NEW**: Auto "signals suppressed by low conviction" buckets (<0.45/0.48/0.50) — directly quantifies impact of `use_per_candle_state_for_filtering`
- **NEW**: Outcome-joining readiness stubs (contract for correlating dense states to real fills for per-regime / per-conviction PnL attribution)

## 4. What You Get Now (vs Pre-Pivot)

- A `candle_state` record roughly every bar (or every N bars) with full shadow context, **even when no strategy fires**.
- Explicit hypothetical long and short exit proposals on every observation.
- Live HMM regime + continuous market quality score.
- Direct apples-to-apples comparison with the historical reference generator.

## 5. Next Integration Steps (in progress / recently advanced)

- Light consumption of live per-candle conviction / regime inside StrategyManager (new flag `use_per_candle_state_for_filtering`).
  - When enabled, dense `market_quality_score` is used for bar-by-bar signal filtering (modern replacement for legacy slim conviction filter).
  - TradeEngine now exposes `get_latest_per_candle_state()` for risk/execution layers.
  - Threshold configurable via `per_candle_min_conviction_threshold` (default 0.48).
- RiskManager now has light per-candle state awareness (logs hypothetical exit drift vs real SL/TP + R:R at every bar; **at hard exit detection points** it additionally logs hypothetical RR vs realized move and soft-TP candidate events when price met/exceeded hyp TP). Foundation for dynamic/soft risk logic (future flag).
- Analyzer now auto-discovers rich replays and reports concrete state-aware stats (market quality at signal time, regime distribution, **multi-bucket low-conviction suppressed-signal counts with %**, full context + hypothetical attachment rates, long+short hyp RR at decision time).
- Example from 2026-04-20 verification run (285 dense records, 3 strategy signals after hardening): 3/3 signals carried full `per_candle_context` + both hypothetical exits; 100% were in the <0.50 low-conviction bucket (would have been suppressed under the filter); all had hyp RR exactly 2.0 at generation time.
- Replay runner now prints a quick state-aware summary at the end (multi-bucket low-conviction % + high-quality hyp RR count).
- Basic outcome-joining stub + narrative added to analyzer (explicit contract for the next vertical: join dense candle_state records ↔ actual fills for true state-conditioned performance).
- RSI strategy contains a working, copy-pasteable example of real per-candle consumption (confidence modulation from mq/regime/hyp RR).
- Better joining of candle_state records to actual fills and exits for "shadow vs reality" at bar granularity (via enriched replay artifacts).
- All core strategies are now state-aware and can use per-candle context during historical replay and (soon) live runs.
- Gradual replacement of the old slim A+B experiment paths with derived analysis on the dense stream + outcomes.

## 6. Safety Notes

- All per-candle emission is read-only and behind `enable_shadow_mode`.
- It has zero impact on order placement or risk decisions unless you explicitly start consuming the state (still behind additional flags).
- Follow the normal `PRODUCTION.md` / backtester invariants process before promoting any consumption logic that can affect behavior.

---

**Status**: This guide reflects the state after the 2026-05-31 per-candle pivot slices (historical emitter + live ShadowRunner emission + analysis consumer + regime fix + legacy A+B deprecation marking).

For the full context see:
- `docs/experiments/per-candle-state-model-pivot-charter-2026-05-31.md`
- `docs/experiments/per-candle-old-code-suitability-evaluation-2026-05-31.md`
- `docs/experiments/candle-first-model-architecture-note-2026-05-31.md` (concise architecture summary)
- `tasks/paper-live-integration-todo.md` (current state section)