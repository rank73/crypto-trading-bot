# Root-Cause Pipeline Filter Analysis – Feb 9k High-Signal Window (2026-05-30)

**Date**: 2026-05-30 (post-run, immediate follow-up to comparative Health Check)  
**Datasets**:
- Reference (pre-pipeline opportunity): `data/shadow_reference/batch2_reference_high_signal_window_2026-02-25_to_02-28.parquet` (574 records, Batch 2 computed on historical slices for the target calendar window)
- Collected (post-pipeline shadow output): `logs/paper_rich/shadow_only_feb9k_20260530.jsonl` (22,978 records from the 9k-step max-visibility replay)
**Author**: Grok (analysis track, root-cause focus)
**Purpose**: Quantify *why* the deliberately chosen high-signal Feb window failed to produce richer, more diverse shadow diagnostics than the prior low-vol 12k run. Identify the dominant homogenizing layer(s) with concrete numbers.

---

## Executive Summary (The Core Finding)

The signal generation + hard quality gate stack (especially **Phase 3 SMC `market_structure` rejection at `phase3_smc_filters`**) is an extremely strong filter that collapses output diversity even when the underlying market data contains substantial high-vol / high-move opportunity.

- Reference data for the exact Feb 25–28 window shows **balanced ATR vol states** (high: 19%, normal: 44%, low: 37%) and a conviction range of 0.45–0.57 (median 0.50).
- The collected shadow output from the full paper/replay pipeline on the same window is **heavily skewed** (high: 3.8%, normal: 52%, low: 44%) with only **three discrete conviction values** and 99.3% of records carrying an SMC market_structure rejection.
- Only **163 records (0.7%)** survived with zero rejections; those 163 are 100% "normal" vol state and locked at exactly conviction 0.54.
- **Dominant homogenizer**: The `phase3_smc_filters` + `market_structure` gate (and/or the strategy set that feeds it) is the primary selection bias. It is active and dominant *even under the aggressive max-visibility collection parameters*.

This is not a "wrong window" problem. It is a pipeline filter problem. Calendar contrast in the raw data is being almost completely damped before it reaches the shadow enrichment and A+B diagnostic paths.

---

## 1. Direct Distribution Comparison (Reference vs Collected)

| Dimension                  | Reference (Feb window, pre-filter) | Collected Shadow (post pipeline) | Selection Effect |
|----------------------------|------------------------------------|----------------------------------|------------------|
| Record count               | 574                                | 22,978                           | ~40× more dense emission |
| atr_vol_state: high        | 111 (19.3%)                        | 871 (3.8%)                       | **Strongly anti-selected** (5× under-representation) |
| atr_vol_state: normal      | 252 (43.9%)                        | 12,056 (52.4%)                   | Mild over-representation |
| atr_vol_state: low         | 211 (36.8%)                        | 10,051 (43.7%)                   | Over-represented |
| composite_conviction       | 0.45 – 0.57 (median 0.500)         | Exactly {0.49, 0.54, 0.57} (median 0.54) | Severe compression to 3 discrete values |
| Expected move 1x (shadow: _atr) | 18.7 – 205.3 (median 62.1)     | 74.5 – 109.2 (median 98.1)       | Different scale (raw vs ATR-normalized); shadow range narrow |
| Liquidation risk           | 0.28 – 1.34 (median 0.64)          | Not directly compared (shadow median ~1.4 in cuts) | — |
| Regime labels              | 100% "unknown"                     | 100% "unknown"                   | No diversity either side |
| Clean (0-rejection) records| N/A (reference has no gate info)   | 163 (0.7%)                       | Tiny surviving set |

**Key quantitative signal**: The pipeline lets through almost none of the "high" ATR vol state bars that the reference shows were present in volume during the window. The output is dominated by the low/normal vol subset that the current strategies + gates happen to accept.

---

## 2. Rejection Breakdown (The Smoking Gun)

From `rejection_details` on the 22,978 collected records:

- Records carrying at least one rejection: **22,815 (99.3%)**
- Records with **zero rejections**: **163 (0.7%)**
- All 25,478 rejection entries: `reason=market_structure`, `stage=phase3_smc_filters`

Even the 163 "clean" survivors are completely homogeneous:
- 100% `atr_vol_state = "normal"`
- 100% `composite_conviction = 0.54` (exactly)
- Median `exp_move_1x_atr` = 105.1 (slightly higher than the overall shadow median of 98.1, as expected for the least-penalized slice)

**Interpretation**: The Phase 3 SMC market_structure filter is not a light polish — it is the dominant gate. The base strategies may propose candidates, but the hard `market_structure` rejection removes the vast majority before (or during) the rich shadow Batch 2 enrichment that feeds A+B analysis. The tiny clean set is still low-diversity because the strategies themselves are only firing in a narrow slice of conditions under the current regime labeler + other gates.

---

## 3. Why the "High-Signal" Window Produced Low-Diversity Output

The original bet (documented in `next-collection-windows-decision.md` and Instance 2 contrast work) was:

> "Feb 25–28 reference data shows ~57%–3× larger expected moves + more high-vol samples → the replay collection on that slice will surface richer conviction spread, more regime labels, more exit diagnostic contrast."

**What actually happened**:
- The reference contrast is real (on raw bars).
- The *collection* only ever sees the output of `StrategyManager.generate_all_signals(historical_df=...)` + cooldown + hard gates (including the post-April 2026 Phase 3 SMC `market_structure` + MA/RSI/momentum/etc.) + conviction formula.
- That filter stack is sufficiently restrictive that it preferentially emits from the lower-vol subset of the window, producing a shadow dataset whose vol-state and conviction characteristics look more like the recent low-vol May data than the "high-signal" reference.

Additional contributing factors visible in the data:
- 100% regime = "unknown" on both sides (the HMM or regime labeler is not surfacing the trending/high-vol_chaos labels that Instance 2 saw in the reference work for this window? Or the replay path uses a different regime path).
- Fixed exits (2.0×/3.5×) and static 5% diagnostic sizing on 100% of records (no regime multiplier variation exercised).
- Conviction formula itself produces only 3 values once the ATR vol_state + `atr_exit_quality` (~0.04) terms dominate.

---

## 4. Implications for Experiment A+B and Collection Strategy

1. **Further calendar-window bets have sharply diminishing returns** while the current hard gate stack (especially phase3_smc_filters + market_structure) remains the primary filter. The 9k run was the correct test of the hypothesis; the negative result is informative, not a failure of execution.

2. **The rich `paper_signals` / shadow artifact is now well-understood**: It reliably surfaces what the current pipeline *does* emit. It is a good tool for characterizing the shadow engine and for volume-based analysis, but a poor proxy for the original slim A+B events (which still require real positions + real exits).

3. **The 163 clean records are a potential diagnostic goldmine** if we want to relax or instrument just around the market_structure gate for a targeted collection. But 163 records is still tiny for statistical power on A/B divergence.

4. **For "good" contrast data for Experiments A and B**, we almost certainly need to move to live paper runs with real positions open (so the RiskManager exit paths and conviction_filter_b decision points actually fire and log the structured `exit_diagnostics_a` / `conviction_filter_b` events). Pure historical replay, no matter how long or on how rich a window, largely bypasses those paths by design.

---

## 5. Recommended Immediate Next Actions (No New Multi-Hour Replays Yet)

- **Short diagnostic spike (1–2 hours)**: Temporarily relax or add bypass instrumentation *only* around `phase3_smc_filters` / `market_structure` (behind a collection-only flag) and re-run a short slice of the same Feb reference data. Measure how much the vol-state / conviction distributions expand when that single gate is softened. This directly tests "is this the heaviest filter?"

- **Component-level reference analysis**: Extend `scripts/analyze_shadow_rich_cuts.py` or `scripts/compare_reference_to_paper.py` with a "reference vs survivors" mode that works purely on the existing parquets + jsonl without needing replay runs. Make this the default cheap pre-flight check before any future collection window decision.

- **Re-evaluate slim event capture**: Decide whether to (a) add lightweight replay-path logging for conviction_filter_b and exit_diagnostics_a (so historical data can still feed A+B), or (b) accept that the next real A+B volume requires live paper with positions.

- **Update the A+B data generation strategy** in `paper-live-integration-todo.md` and `docs/experiments/experiment-1-analysis-plan.md` to de-emphasize "pick richer historical window + long replay" until the filter diagnosis above is acted on.

---

## 6. Limitations of This Analysis

- Timestamp alignment between the 574 reference records and the 22,978 shadow records was not feasible from the current artifacts (shadow event_time reflects collection wall time; historical bar time lives inside runner df processing but is not promoted to top-level in the rich log for these runs). Marginal distribution comparison is still valid and sufficient for the selection-bias conclusion.
- The reference generation parameters (exactly which bars get Batch 2 computed, any internal sampling) are not identical to the 1m sliding windows the replay fed to StrategyManager. This adds some noise but does not overturn the order-of-magnitude filter effect observed.
- "Unknown" regime on 100% of both datasets limits what we can say about regime-adaptive gates.

---

**Status**: This memo + the prior Health Check + cuts report constitute a complete post-mortem on why Window 1 did not deliver the expected contrast. The evidence points clearly at the hard gate stack (led by Phase 3 SMC market_structure) as the dominant homogenizer.

**Related**:
- `experiment-1-health-check-feb9k-20260530.md`
- `shadow_feb9k_highsignal_cuts_20260530.md`
- `a-b-methodological-diagnosis-2026-05-30.md`
- `paper-live-integration-todo.md` (update with this finding required)

**Sign-off**: Grok (analysis + primary synthesis) — 2026-05-30
