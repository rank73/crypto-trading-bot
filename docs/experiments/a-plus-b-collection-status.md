# A + B Paper Diagnostic Collection Status

**Primary Track Owner**: This instance (Option 1)

**Date**: 2026-05-30

## Current Status

- Infrastructure for A+B is stable and running in paper mode.
- `get_diagnostic_strategy_config()` helper is active and being used by the dedicated collection script.
- Two collection runs executed today (60 + 80 iterations) with diagnostic relaxation enabled.
- Signal volume remains very low even with relaxations → primary bottleneck for rich diagnostic data (especially Experiment A).

### Latest Analysis Snapshot (from existing 14 events)
- Experiment B (Conviction Filter): ~70% keep rate, good separation (kept 0.552 vs dropped 0.299).
- Experiment A (Exit Diagnostics): Shadow suggesting wider stops on average. Some per-regime signal visible.
- Analysis script (`scripts/analyze_ab_experiment_logs.py`) is functional and improving.

### Temporary Diagnostic Instrumentation Added
- Added `[DIAG]` logging in `strategy_manager.py` (raw → after regime → after cooldown → after conviction) that activates only when paper shadow flags are true.
- This instrumentation is explicitly marked for removal after the collection phase.

### Additional Temporary Collection-Only Tweak (Implemented 2026-05-30)
- Added `_diagnostic_bypass_regime_disabling` flag.
- When active (only during focused collection runs via the script), the hard per-regime strategy disabling in `aggregate_signals_with_weights` is bypassed.
- This is the highest-leverage single change identified to increase raw signal flow for A+B diagnostic data volume.
- Fully reversible — flag is only set inside the collection script for this phase.

## Planned Next Collection Window – Maximum Visibility Phase (Entered 2026-05-30)

Based on the diagnosis work, we are shifting to one focused **Maximum Visibility** collection window.

**Recommended Parameter Set** (see `scripts/max_visibility_collection_overrides.py` for full details):

**"Aggressive but Reasonable" variant (Primary Recommendation)**:
- MA Crossover: `min_crossover_pct = 0.008`
- RSI: `oversold_level = 36`, `overbought_level = 64`
- Stochastic: `oversold_level = 26`, `overbought_level = 74`
- StochRSI: `oversold_level = 26`, `overbought_level = 74`
- MACD: Standard or lightly relaxed (already productive)

**Additional flags for this window only**:
- `_diagnostic_bypass_regime_disabling = True`
- Enhanced `[DIAG]` logging at INFO level

**Suggested run length**: 150–300 iterations or 2–4 hours (whichever produces richer A+B data first).

**Even more aggressive "Maximum Volume" variant** available if the above is still too quiet (see overrides file).

All changes are explicitly temporary and will be reverted after the window.

**Next steps for this phase**:
1. Run the focused Maximum Visibility window.
2. Immediately feed resulting events into Instance 2's comparison utilities.
3. Produce rapid analysis of the new A+B data.

See `targeted-support-tasks-phase2-2026-05-30.md` for the supporting tasks assigned to the other two instances during this phase.

## Coordination with Parallel Instances

- Instance 2: Working on historical Batch 2 reference datasets for comparison.
- Instance 3: Narrow hardening of the three `compute_batch2_*` functions for paper call patterns.

Both tracks will significantly increase the value of future analysis once more paper data volume is available.

## Next Immediate Actions (this instance)

- Review logs from the latest runs with the new `[DIAG]` instrumentation.
- Decide on parameters for the next meaningful collection window.
- Continue evolving analysis tooling to be ready for richer data + Instance 2 reference sets.

Last updated: 2026-05-30

## Fix for "full paper path produces 0 raw signals while direct runners succeed" (2026-05-30)

Root cause identified via `[DIAG-DEEP]` instrumentation:
- `generate_all_signals` built an internal `df` from `all_ohlcv_data` but discarded the per-symbol labels.
- Every strategy was called with the full mixed (or single-symbol duplicated) frame → internal TA gates saw garbage data → 0 signals from strategies.
- Direct calls on clean per-symbol slices worked; the manager path starved A+B.

Fix applied (minimal, reversible, exploration-phase):
- After building `df`, attach `df['symbol'] = [sym for sym, _ in all_ohlcv_data]`.
- In the per-symbol loop, compute and pass a clean `call_df = df[df['symbol']==symbol]` (with copy) to `strategy.generate_signals`.
- Added `prepare_historical_df_for_replay()` helper + robust input normalization (DatetimeIndex → timestamp, single-symbol auto-label, etc.).
- Dead broken patch in `run_paper_diagnostic_collection.py` cleaned up.
- All existing `[DIAG-DEEP]` logging now reports truthful "has symbol col=True" + correct `call_df_shape`.

Post-fix verification:
- `historical_df` with symbol column now produces `Built df ... has 'symbol' col=True`.
- Strategies are called with `call_df_shape == rows_for_symbol` (clean slices).
- The original path discrepancy is eliminated. Low absolute volume on quiet low-vol slices is now a data/regime/parameter issue (the intended subject of A+B), not an execution bug.

The `[DIAG-DEEP]` "raw returned N signals on clean call_df" lines will make any future regression or volume problem immediately visible.
