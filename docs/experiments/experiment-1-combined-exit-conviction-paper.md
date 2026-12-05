# Experiment 1: Combined Shadow Exit Diagnostics + Conviction Filter (Paper Only)

**Date**: 2026-05-29  
**Status**: Scoping  
**Type**: Paper-only, low risk, high learning

## Goal

Run two related experiments in parallel during paper trading to generate real data on:

1. How the new Batch 2 exit logic (especially expected moves and regime-adjusted levels) compares to current RiskManager exits.
2. Whether the current shadow conviction heuristic can meaningfully improve signal selection when used as a conservative filter.

## Scope

**Paper mode only.**  
No changes to live trading behavior.  
Everything behind clear feature flags or config toggles.

### Part A – Shadow Exit Comparison (Diagnostic Logging Only)
- For every open paper position, on every price update:
  - Run the shadow’s `_compute_exit_context` (or a lightweight version) using current data.
  - Log side-by-side:
    - Current real exit levels (SL, TP, trailing)
    - What the shadow would recommend (including `expected_move_1x_atr`, `expected_move_2x_atr`, recommended SL/TP)
- Do **not** change any actual stop or take-profit levels.

### Part B – Shadow Conviction as Optional Paper Filter
- After `StrategyManager` produces aggregated signals:
  - Run a lightweight version of the shadow conviction calculation.
  - If `composite_conviction` is below a configurable conservative threshold (e.g. 0.45), either:
    - Drop the signal entirely, or
    - Mark it as “low shadow conviction” for later analysis.
- Log what was filtered and the conviction breakdown.

## Implementation Approach (Minimal)

1. **Configuration**
   - Add two new paper-only flags in config:
     - `PAPER_SHADOW_EXIT_DIAGNOSTICS` (default: false during first run)
     - `PAPER_SHADOW_CONVICTION_FILTER` (default: false, with threshold)

2. **Code Changes (very targeted)**
   - In `RiskManager.check_and_apply_exits` and `update_trailing_stop`: Add optional shadow exit context call + rich logging when flag is enabled.
   - In `StrategyManager.generate_all_signals` (after aggregation, before final return): Add optional conviction calculation + filtering when flag is enabled.
   - Reuse existing `log_rich_paper_signals` hook for all new data.

3. **Observability**
   - All new data goes through the existing rich observability system.
   - This allows us to use the same analysis tools we’ve already built.

## Success Criteria (to be confirmed)

After running for a meaningful period (e.g. 30–60 paper trades or 2–4 weeks):

**For Part A**:
- We have clear data showing how often and by how much shadow exits differ from current exits.
- We can see patterns by regime and volatility state.

**For Part B**:
- We can measure the impact of the conviction filter on:
  - Number of trades taken
  - Win rate / expectancy
  - Regime distribution of taken vs filtered signals

## Risk Level

- **Very Low** for Part A (logging only)
- **Low** for Part B (paper-only filter, conservative threshold, easy to disable)

## Guardrails

- Both experiments start **disabled** by default.
- Clear config flags with comments.
- All changes are easily reversible.
- Heavy logging so we can debug quickly.

## Proposed First Run

- Run Part A + Part B together with conservative settings.
- Start with logging + very light filtering (or filtering disabled initially).
- Review after 2–3 weeks of paper data.

## Next Actions (if approved)

1. Confirm exact success criteria and thresholds with user.
2. Implement minimal code changes behind flags.
3. Add required logging to the rich observability hook.
4. Run and collect data.
5. Schedule a short review session after first data window.

---
This experiment is designed to generate real learning with minimal risk and minimal process overhead.

---

## Parallel Work Coordination (May 30, 2026+)

While the primary instance focuses on sustained paper data collection and analysis using the stabilized A+B path, the following non-interfering tracks are suitable for other Grok instances:

- **Historical Reference Data**: Generate Batch 2 shadow contexts (exit, market, conviction) on the exact recent time windows used for paper collection. Pure backtester / execution_helpers work.
- **Narrow Robustness (Batch 2 only)**: Stress-test and harden `compute_batch2_exit_context`, `compute_batch2_market_context`, and `compute_batch2_composite_conviction` specifically for the degraded inputs the paper experiments actually send (tiny synthetic windows, unknown regime, partial contexts).
- **Analysis Tooling**: Build better readers, summaries, and comparators for the `experiment_ab_*.jsonl` format. Can be used immediately on data as it arrives.

See `docs/experiments/parallel-work-charters.md` for detailed charters and constraints.

Primary instance will share collection windows when known. All parallel output should be designed to feed the central analysis phase.
