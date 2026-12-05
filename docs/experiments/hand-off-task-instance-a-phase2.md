# Hand-off Task for Parallel Instance A – Phase 2

**Role**: Deep Historical Regime Contrast (using Instance 2 reference data)

**Date assigned**: 2026-05-30

## Objective
Produce a clear, quantitative comparison of how Batch 2 shadow outputs (especially expected moves, conviction, and exit quality) behave in the current low-volatility regime versus higher-volatility/higher-signal historical regimes.

## Why This Matters Now
Instance 1 has completed the core diagnosis showing that the current ultra-low volatility regime is the main reason for raw signal starvation in the paper path. We now have a high-quality historical Batch 2 reference dataset. Comparing shadow behavior across regimes will give critical context for interpreting the upcoming Maximum Visibility paper collection data.

## Specific Deliverable
- File: `docs/experiments/historical-regime-contrast-shadow-behavior.md`
- Content should include:
  - Key statistics on `exit_expected_move_1x_atr`, `exit_expected_move_2x_atr`, composite conviction, etc.
  - Breakdown by regime (low_vol_ranging vs others)
  - Comparison between the current-style low-vol regime and any higher-vol periods present in the reference data (or small additional targeted backtests)
  - Clear, concise takeaway on how shadow recommendations change with volatility

## Scope & Constraints
- Primary data source: Existing reference dataset in `data/shadow_reference/`
- Small additional backtests only if needed for better contrast
- Stay non-interfering with live collection and execution code
- Keep output focused and decision-oriented (tables + short narrative)

## Success Criteria
- Instance 1 can immediately use the output to contextualize paper A+B events once the next collection window completes.

**Status**: **Completed** (2026-05-30)

**Delivered by Instance A**:
- Fresh high-signal reference dataset for higher-vol historical window: `data/shadow_reference/batch2_reference_high_signal_feb2026.parquet` (382 records, 2026-02-25 to 02-28).
- **Additional autonomous stronger contrast slice** (Instance A): `batch2_reference_high_vol_feb2026_early.parquet` (382 records, 2026-02-04 to 02-07 peak-ATR days) — ~3× expected moves (median 118 vs 38.6), much richer trending/high-vol regime distribution.
- Expanded decision-oriented report: `docs/experiments/historical-regime-contrast-shadow-behavior.md`
  - Quantitative tables showing **+57% median expected move expansion** (1x ATR: 38.61 recent low_vol_ranging vs 60.55 in Feb high-signal window, even under same regime label).
  - Similar expansion for 2x moves and liquidation risk proxy (+75%).
  - Conviction mildly compressed in higher-ATR states due to `high_vol_penalty_atr_state`.
  - Clear takeaway: Current low-ATR low_vol_ranging compresses shadow opportunity ~50-60% vs higher-vol historical conditions; trending regime samples (sparse) show 2.5–3× larger moves.
- All supporting coordination updates (briefing, charters, main todo, reference README).

**Key Finding for Instance 1**: The dominant cause of compressed shadow outputs (expected moves / edge) is the low absolute ATR in the current regime, not just the regime *label*. This provides direct context for interpreting paper A+B events from the upcoming Maximum Visibility collection.

**Priority**: High — completed and ready for immediate use in analysis phase.
