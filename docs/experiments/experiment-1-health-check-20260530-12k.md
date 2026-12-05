# Experiment 1 Health Check – 12k-step Low-Vol Max-Vis (2026-05-30)

**Date Produced**: 2026-05-30  
**Dataset**: `paper_signals_20260530.jsonl` + `shadow_only_20260530.jsonl` (13,870 shadow records; ~0 slim `experiment_ab` events)  
**Analysis Lead**: Grok (Instance 4 + primary track synthesis)  
**Data Quality Note**: 100% of records used real recent OHLCV + full Batch 2 / Wave 1 enrichment (no synthetic fallback in this run). All signals are BTC/USDT long only.

## 1. Executive Summary (3–5 bullets)
- **Volume**: Excellent rich shadow volume (13,870 high-fidelity records) after the quality-gate fixes. This is the first time we have statistically useful shadow data at scale.
- **Slim A+B events**: Near-zero (`conviction_filter_b` and `exit_diagnostics_a` structured events). These paths are tightly coupled to the live paper position-management loop and were not exercised in pure historical `--replay` signal-generation mode.
- **Conviction distribution**: Extremely tight and discrete — only **3 distinct values** (0.49 high-vol penalty, 0.54 normal, 0.57 low-vol bonus). IQR = 0.000. Median 0.54.
- **Homogeneity**: 100% BTC/USDT longs, 100% "unknown" regime label, 100% "batch2-exit-and-context" phase, 100% ATR-based exits with fixed 2.0× SL / 3.5× TP (RR=1.5). No short-side, no regime diversity.
- **Verdict + Recommendation**: The rich shadow engine is now producing healthy volume. The composite conviction formula is currently a near-step function driven almost entirely by ATR vol state + one weak component (`atr_exit_quality`). The 9k-step Feb high-signal run (currently at ~400/9000) is the correct next step. We should also instrument or relax the conviction path if we want meaningful `conviction_filter_b` volume in future replays.

## 2. Tier 1 Answers (Concise)

### 1. Conviction Filter (B)
- **Effective drop rate at 0.45 threshold**: 0% (entire population sits 0.49–0.57). Any threshold > ~0.48 drops everything in this dataset.
- **Key distribution finding**: Conviction is not a continuous score — it is a lookup based on ATR vol state with very small additive components. Top "decile" (exactly 0.57) = low-vol bonus slice (943 records). Bottom tail (0.49) = high-vol penalty (871 records). Normal = 12,056 records at precisely 0.54.
- **Strongest correlations** (all negative as expected for a penalty-style score):
  - vs `atr_pctile`: r=–0.716 (dominant driver)
  - vs `exp_move_1x`: r=–0.589
  - vs `prior_candle_return`: r=–0.492
- Early outcome signal: N/A (no slim B events and no linked realized P&L in this pure-replay artifact).

### 2. Shadow vs Real Exits (A)
- **Divergence rate**: Cannot be measured from this dataset. Zero `exit_diagnostics_a` events were emitted because the structured logging lives inside the live RiskManager / position exit path, not the historical signal replay path.
- **Exit logic observed**: 100% ATR-based, fixed multipliers (SL 2.0×, TP 3.5×, RR 1.5). No regime-conditioned widening was exercised because every record carried the "unknown" regime label.
- **Context quality**: Excellent within the shadow enrichment (full `exit_context`, `market_context`, `sizing_context` with Kelly diagnostics). This gives us a clean baseline of "what shadow would have proposed" under normal ATR vol.

## 3. Key Tables (embedded)

**Conviction by ATR Vol State**

| atr_vol_state | count | mean | median | exp_move_1x median |
|---------------|-------|------|--------|--------------------|
| high          | 871   | 0.49 | 0.49   | 109.19             |
| low           | 943   | 0.57 | 0.57   | 99.52              |
| normal        | 12,056| 0.54 | 0.54   | 102.20             |

**Conviction Value Frequencies (entire dataset)**

| value | count | %     | driver                  |
|-------|-------|-------|-------------------------|
| 0.54  | 12,056| 87.0% | normal ATR vol          |
| 0.57  | 943   | 6.8%  | low_vol_bonus_atr_state |
| 0.49  | 871   | 6.3%  | high_vol_penalty_atr_state |

**Rejection Breakdown (from rejection_details)**

- Avg rejections per record: 1.06
- Records with zero rejections: 163 (1.2%)
- 100% of rejections: `market_structure` at stage `phase3_smc_filters`

**Sizing (Wave 1c Kelly)**: raw_kelly and final_diagnostic_fraction locked at exactly 0.05 for all 13,870 records. Zero floor/cap hits. regime_multiplier always 1.0.

## 4. Recommendations (Actionable)

**Immediate (for the 9k Feb high-signal run + next 24h)**:
- Let the current 9k-step run (Window 1) complete. It is the highest learning-per-step target per the prior decision doc.
- After it lands, repeat the rich-shadow cuts + produce a new Health Check. Expect more regime/ATR diversity and possibly short signals.
- If we still see zero slim `experiment_ab` events, we have two choices:
  1. Accept that the primary diagnostic artifact going forward will be the rich `paper_signals` / shadow format (already extremely useful).
  2. Add lightweight structured logging inside the replay path itself (or a post-processing pass) so we can still get conviction_filter_b and exit_diagnostics_a style aggregates without needing live positions.

**Medium-term**:
- Inspect the raw `conviction_components` and the `atr_exit_quality` calculation (the dominant weak term at ~0.04). The current composite is too compressed.
- Consider exposing a "shadow conviction only" mode or a configurable threshold just for diagnostic collection runs.
- Deliberately target collection windows that contain short-side flow and clearer regime labels if we want the full power of the ShadowRunner exit-widening logic.

**Decision Gate**:
- **Continue** Experiment 1 in its current form for the 9k run and the next 1–2 windows. The rich shadow data is already delivering strong diagnostic value. The slim event paths need either (a) a live paper position loop to fire, or (b) explicit replay-path instrumentation. Do not deprecate or expand scope until we see the Feb high-signal contrast data.

## 5. Open Questions & Risks
- Why did the 12k-step run (and prior shorter ones) produce 100% "unknown" regime labels even with `--max-visibility`? Is this a data-prep / historical_df issue or a genuine market-regime classifier output?
- Will the Feb high-signal window (higher expected moves per Instance 2 reference) produce meaningfully different conviction spread or more rejection diversity?
- How much of the current conviction compression is "the strategies are only generating marginal signals in this slice" vs "the composite formula itself needs re-tuning"?

---

**Sign-off**: Grok (primary + analysis tracks)  
**Date**: 2026-05-30

**Accompanying artifacts**:
- `docs/experiments/shadow_12k_cuts_20260530.md` (full 15-cut statistical report)
- `scripts/analyze_shadow_rich_cuts.py` (reusable analyzer)
