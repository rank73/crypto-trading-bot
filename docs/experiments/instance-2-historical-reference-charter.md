# Instance 2 Charter: Historical Reference Dataset Generation

**Role**: Parallel support instance for A+B Paper Diagnostic Phase  
**Date**: 2026-05-30  
**Status**: Ready to start  
**Primary Contact**: Main instance running paper collection + analysis

---

## Objective

Generate high-quality historical "shadow ground truth" reference data using the current Batch 2 logic on the exact recent time periods that the main instance will use for live paper collection runs.

This reference dataset will later allow direct, apples-to-apples comparison between:
- What the shadow logic *would have* recommended on historical slices, and
- What it *actually* recommended during real paper runs (from the `experiment_ab_*.jsonl` files).

---

## Background

The main instance is executing Option 1: sustained paper data collection + focused analysis of the A+B experiments (Exit Diagnostics + Conviction Filter).

One of the biggest limitations in analysis is the lack of a clean historical baseline using the *current* shadow/Batch 2 implementations. Generating this reference data in parallel removes a major bottleneck when the main instance finishes collection windows.

---

## Scope (Strict)

### Allowed
- Use the vectorized backtester (with `backtest_detailed_export: true` where helpful).
- Direct calls to the canonical Batch 2 functions in `execution_helpers.py`:
  - `compute_batch2_exit_context`
  - `compute_batch2_market_context`
  - `compute_batch2_composite_conviction`
- Work on recent historical data (especially the last 30–60 days, focusing on windows the main instance will actually paper-trade).
- Produce structured output (Parquet, JSON, or extended detailed export) that is easy to join with future experiment logs.

### Explicitly Forbidden
- Any modification to `strategy_manager.py`, `risk_manager.py`, `main.py`, or `experiment_logger.py`.
- Changes to `shadow.py` (except trivial comment/docs fixes).
- Broad changes to `execution_helpers.py` outside the three Batch 2 functions listed above.
- Creating new experiment types or altering live paper behavior.

---

## Specific Tasks

1. Identify or confirm 3–6 recent, regime-diverse time windows (e.g., 4–8 hour or 1-day slices) that are representative of current market conditions.

2. For each window, generate Batch 2 context data including at minimum:
   - Exit context (recommended SL/TP, expected moves, ATR-based levels, regime adjustments)
   - Market context (volatility proxies, bias indicators)
   - Composite conviction scores + components
   - Regime labels used

3. Store the data in a clean, queryable format (recommended: Parquet with clear schema + metadata).

4. Document the exact date ranges covered and any notable regime characteristics.

5. Produce a short README or notes file explaining how the data can be joined/compared against live `experiment_ab_*.jsonl` events later.

---

## Deliverables

- `data/shadow_reference/` (or similar) containing the generated datasets.
- A short `README.md` or `NOTES.md` in the same folder describing:
  - Date ranges covered
  - How the data was generated
  - Schema summary
  - How it should be used for future analysis

---

## Success Criteria

- At least 3–5 well-documented recent windows with complete Batch 2 context.
- Data is structured and easy for the main instance to consume during the analysis phase.
- Zero interference with the main paper collection run.

---

## Coordination

- Check `docs/experiments/parallel-work-charters.md` for overall ground rules.
- When you select specific date ranges, add them to this file (or the main charters doc) so the primary instance knows what reference data will be available.
- The main instance will share its planned paper collection windows as they are decided.

---

## References

- `docs/experiments/parallel-work-charters.md`
- `docs/experiments/experiment-1-combined-exit-conviction-paper.md`
- `trading_bot/execution_helpers.py` (Batch 2 functions)
- `trading_bot/shadow.py` (for understanding how paper calls these functions)

---

**Start when ready.** This work is fully independent and will significantly increase the analytical power of the data the main instance is currently collecting.

---

## Execution Log (Instance 2)

**Completed**: 2026-05-30

**Windows Generated** (8 slices total for broader coverage):
- 2026-03-25 → 2026-03-28 (new)
- 2026-04-01 → 2026-04-04 (new)
- 2026-04-10 → 2026-04-13 (new)
- 2026-04-20 → 2026-04-23
- 2026-04-28 → 2026-05-01
- 2026-05-05 → 2026-05-08
- 2026-05-10 → 2026-05-13
- 2026-05-14 → 2026-05-17 (most recent)

**Output**:
- Main dataset (late April–mid May): `batch2_historical_reference_2026-04-20_to_2026-05-17.parquet` (1,434 records)
- Extended dataset (late March–mid May): `batch2_historical_reference_extended.parquet` (**2,295 total records**)
- JSONL versions available alongside
- README: `data/shadow_reference/README.md` (significantly expanded)
- Baseline Report: `Baseline_Report.md` + `reference_baselines_detailed.json`

**Additional Deliverables**:
- `scripts/reference_data_stats.py` + `reference_baselines_detailed.json` + `Baseline_Report.md` — Rich, analyst-ready baseline statistics and quantiles.
- `scripts/reference_utils.py` — Lightweight reusable utilities.
- `scripts/demo_enrich_paper_with_reference.py` + `template_enrich_paper_collection.py` — Easy-to-use enrichment templates.
- **Task 2 Deliverable**: `docs/experiments/historical-regime-contrast-shadow-behavior.md` — Regime contrast of Batch 2 shadow behavior (expected moves, conviction, exit quality) using the reference data. Includes honest caveats on small sample sizes in non-low-vol regimes.

**Notes**:
- Sampled every 15 bars for efficiency.
- Heavy skew toward `low_vol_ranging` (the current dominant regime).
- All data generated using canonical `compute_batch2_*` functions as of 2026-05-30.
- Dataset + tooling now ready for Instance 1 to consume during primary diagnosis.

---

## Phase 2 Execution (2026-05-30 evening) – Task 1: Deep Historical Regime Contrast

**Assigned via**: `docs/experiments/targeted-support-tasks-phase2-2026-05-30.md` Task 1 (Highest Value)

**Work Completed**:
- Generated targeted high-signal reference for a known higher-vol/higher-signal historical window (Feb 25-28 2026) using current functions + detector:
  - `data/shadow_reference/batch2_reference_high_signal_feb2026.parquet` (382 records, full schema including conviction_components)
- Performed side-by-side quantitative contrast vs the extended recent reference (2,295 recs):
  - Expected move (1x ATR) median: 38.61 (recent LVR) vs 60.55 (Feb LVR) → **+57% expansion** in higher-vol window
  - Similar for 2x moves; liquidation risk proxy +75%; absolute ATR value +57%
  - Conviction mildly compressed (0.57 → 0.54 median) due to high_vol_penalty_atr_state activation
  - Key observation: even under identical `low_vol_ranging` labels, absolute ATR level (not just regime label) drives large swings in shadow expected-move output
- Fully rewrote/expanded the deliverable report: `docs/experiments/historical-regime-contrast-shadow-behavior.md`
  - Rich quantile tables by period + regime subset
  - Clear decision-oriented answer to the compression/expansion question
  - Recommendations for Maximum Visibility collection window

**Status**: Task 1 complete. High-value isolated artifact + analyst-ready report delivered without touching any Instance 1 or 3 domains.

**Updated coordination docs** (this charter, briefing, parallel-work-charters, main todo).
