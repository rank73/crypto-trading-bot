# Experiment 1 Health Check – 9k-step Feb High-Signal Window (2026-05-30)

**Date Produced**: 2026-05-30  
**Dataset**: `paper_signals_20260530.jsonl` (57 MB, 22,978 shadow records) from completed 9k-step replay on Feb 25–28 2026 high-signal slice  
**Analysis Lead**: Grok (analysis track + primary synthesis)  
**Data Quality Note**: 100% of records received full Batch 2 / Wave 1 enrichment. All signals BTC/USDT long only. Run completed in 5,295 seconds (~1h 28m) at steady 1.7 steps/s.

## 1. Executive Summary (3–5 bullets)

- **Volume**: Excellent (22,978 shadow records — ~66% more than the prior 12k low-vol run). The post-gate-fix shadow engine is now producing healthy signal volume in replay.
- **Expected outcome not realized**: Despite deliberate choice of a "high-signal" Feb window (based on Instance 2 reference data showing +57% larger expected moves), the actual shadow signals showed **slightly smaller** median expected moves (98.1 vs ~102) and a higher proportion of low-vol bonus signals than the previous low-vol collection.
- **Conviction still extremely compressed**: Only 3 discrete values (0.54 normal 52.5%, 0.57 low-vol bonus 43.7%, 0.49 high-vol penalty 3.8%). Same fundamental limitation as the 12k run.
- **Homogeneity unchanged**: 100% BTC/USDT long, 100% "unknown" regime, 100% fixed 2.0×/3.5× ATR exits. No regime or side diversity materialized.
- **Verdict + Recommendation**: Higher volume is real progress. However, the current shadow signal generation + quality gates appear to be the dominant bottleneck, not calendar window selection. The hoped-for contrast for Experiment A (exit diagnostics) and B (conviction filter) did not appear in this slice. Next collection should either (a) target different symbols/shorts, (b) use a different Feb sub-slice, or (c) move to live paper collection with real positions to exercise the slim A+B event paths.

## 2. Tier 1 Answers (Concise)

### 1. Conviction Filter (B)
- **Effective drop rate at 0.45 threshold**: 0% (entire population 0.49–0.57).
- **Key distribution finding**: Even more skewed toward the low-vol bonus (0.57) than the 12k run (10,051 vs 943 records). The "high-signal" window ironically produced more low-vol signals under the current detector.
- **Strongest correlations** (stronger than 12k run):
  - vs `atr_pctile`: r=–0.906 (extremely dominant)
  - vs `exp_move_1x`: r=–0.808
  - vs `recent_vol` and `liq_risk`: also very high negative correlations.
- Early outcome signal: N/A (pure replay, no slim B events or realized P&L).

### 2. Shadow vs Real Exits (A)
- **Divergence rate**: Still zero `exit_diagnostics_a` events (same root cause as 12k run — logging lives in live RiskManager exit path).
- **Exit logic observed**: Identical fixed ATR multipliers (no regime-conditioned widening exercised).
- **Context quality**: High-fidelity Batch 2 enrichment on every shadow signal. Good baseline data, but limited diversity for testing ShadowRunner hypotheses.

## 3. Key Tables (embedded)

**Conviction Value Frequencies — Direct Comparison**

| Value | 12k Low-Vol (May) | %     | 9k Feb "High-Signal" | %     | Change |
|-------|-------------------|-------|----------------------|-------|--------|
| 0.54  | 12,056            | 87.0% | 12,056               | 52.5% | –34.5 pp |
| 0.57  | 943               | 6.8%  | 10,051               | 43.7% | **+36.9 pp** |
| 0.49  | 871               | 6.3%  | 871                  | 3.8%  | –2.5 pp |

**Expected Move 1x — Direct Comparison**

| Metric               | 12k Low-Vol | 9k Feb High-Signal | Delta     |
|----------------------|-------------|--------------------|-----------|
| Median 1x            | ~102        | 98.1               | –3.9      |
| 10th–90th range      | —           | 79.9 – 105.3       | Narrow    |
| High-vol (109+)      | Present     | Same max (109.19)  | Similar   |

**Other Unchanged Limitations**
- 100% `market_structure` rejections at `phase3_smc_filters`
- 100% fixed 2.0× SL / 3.5× TP (RR 1.5)
- Sizing locked at exactly 5% diagnostic Kelly (regime multiplier always 1.0)
- Zero adverse momentum triggers, zero short signals

## 4. Recommendations (Actionable)

**Immediate (next 24–48h)**:
- Accept that this particular 9k-step Feb slice did not provide the expected contrast.
- Inspect the raw `conviction_components` (especially `atr_exit_quality`) and the historical 1m slices actually fed to the replay — the signal engine may be filtering too aggressively regardless of calendar window.
- Consider a targeted re-run on a different sub-slice of the same Feb reference data or on a different symbol if available.

**Medium-term (next collection decisions)**:
- The current approach of "pick high-signal calendar window + pure historical replay" has clear limits for Experiment A+B.
- Stronger options: (1) Add short-side collection, (2) Move to live paper with real positions to finally exercise `exit_diagnostics_a` and `conviction_filter_b` slim events, (3) Use the new shadow-only tooling to do targeted component-level ablation on the reference parquet files instead of full replays.

**Decision Gate**:
- **Continue** with rich shadow analysis as the primary diagnostic (it is working well for volume and basic characterization).
- **Do not** treat calendar window selection as the main lever for richer A+B data until we understand why the Feb slice under-performed the reference contrast.
- Consider deprioritizing further long pure-replay collections in favor of live paper or component-level historical analysis.

## 5. Open Questions & Risks

- Why did the specific 9k-step slice within Feb 25–28 produce *more* low-vol signals and slightly smaller expected moves than the 12k May slice?
- Is the regime detector or the signal quality gates (post-2026-04-26 hard gates) the primary filter preventing diversity?
- When will we finally generate meaningful volumes of the slim `conviction_filter_b` and `exit_diagnostics_a` events (currently ~0 in pure replay)?

---

**Sign-off**: Grok (analysis + primary tracks)  
**Date**: 2026-05-30

**Accompanying artifacts**:
- `docs/experiments/shadow_feb9k_highsignal_cuts_20260530.md` (full 15-cut report)
- `logs/paper_rich/shadow_only_feb9k_20260530.jsonl` (clean 22,978-record extract)
- `scripts/analyze_shadow_rich_cuts.py` (reusable analyzer, used for both windows)
- Updated `tasks/paper-live-integration-todo.md` (new section below)