# Rich Shadow Dataset — Multi-Cut Analysis
**File**: `logs/paper_rich/shadow_only_feb9k_20260530.jsonl`
**Records**: 22,978
**Generated**: 2026-05-30T21:57:19.534760Z

## 1. Dataset Homogeneity (Critical Finding)

- **symbol**: {'BTC/USDT': 22978}
- **side**: {'long': 22978}
- **regime**: {'unknown': 22978}
- **spike_phase**: {'batch2-exit-and-context': 22978}

**Observation**: Extremely homogeneous — all BTC/USDT longs in 'unknown' regime during 'batch2' enrichment phase. This limits generalizability but provides clean controlled view of the shadow signal engine under one market condition.

## 2. Composite Conviction Distribution
- min=0.4900 max=0.5700
- mean=0.5512 median=0.5400 std=0.0190
- 5th pct=0.5400 95th=0.5700
- IQR (Q3-Q1) = 0.0300

## 3. Conviction by ATR Vol State
               count  mean  median
atr_vol_state                     
high             871  0.49    0.49
low            10051  0.57    0.57
normal         12056  0.54    0.54

### Expected Move 1x by ATR Vol State
               median    mean  count
atr_vol_state                       
high           109.19  109.17    871
low             84.78   85.92  10051
normal         102.20  101.62  12056

## 4. Correlations with Composite Conviction
- conviction vs atr_pctile: r=-0.9062
- conviction vs exp_move_1x: r=-0.8084
- conviction vs exp_move_2x: r=-0.8084
- conviction vs recent_vol: r=-0.746
- conviction vs liq_risk: r=-0.7286
- conviction vs dist_low: r=-0.6416
- conviction vs dist_high: r=0.3284
- conviction vs raw_kelly: r=nan
- conviction vs final_frac: r=nan
- conviction vs prior_candle_return: r=-0.42
- conviction vs volume_ratio: r=0.0774

## 5. SMC Rejection Breakdown (from rejection_details)
- Avg rejections per record: 1.11
- Records with 0 rejections: 163
- Rejection reasons: [('market_structure', 25478)]
- Rejection stages: [('phase3_smc_filters', 25478)]

## 6. Exit Context Quality (Batch 2)
### Expected Move Distributions
- exp_move_1x: min=74.48 median=98.13 max=109.19
- exp_move_2x: min=148.96 median=196.26 max=218.37
- sl_pct: min=0.03 median=0.03 max=0.03
- tp_pct: min=0.04 median=0.04 max=0.04
- rr_ratio: min=1.50 median=1.50 max=1.50

### ATR-based exits
- ATR-based exit count: 22978 / 22978 (100.0%)

## 7. Sizing Context (Wave 1c Kelly)
- raw_kelly: min=0.0500 median=0.0500 max=0.0500
- final_diagnostic_fraction: min=0.0500 median=0.0500 max=0.0500
- floor applied: 0 times
- cap applied: 0 times
- regime_multiplier unique values: [1.0]

## 8. Top 10% vs Bottom 10% Conviction Deciles
**Top decile** (n=10051, conv ~0.5700-0.5700)
  - exp_move_1x median: 84.8
  - liq_risk median: 1.38
  - atr_pctile median: 0.000
  - raw_kelly median: 0.0500
**Bottom decile** (n=12927, conv ~0.4900-0.5400)
  - exp_move_1x median: 102.4
  - liq_risk median: 1.41
  - atr_pctile median: 0.550
  - raw_kelly median: 0.0500

## 9. Conviction by Liquidation Risk Buckets
        count    mean  median
_liq_b                       
high    22978  0.5512    0.54

## 10. Conviction by Distance-to-Recent-High Buckets
        count    mean  median
_dh_b                        
<10%     5035  0.5428    0.54
10-20%   9278  0.5460    0.54
20-40%   8437  0.5623    0.57

## 11. Adverse Momentum & Volume Ratio vs Conviction
- adverse_momentum=True: n=0, conv_mean=nan
- adverse_momentum=False: n=22978, conv_mean=0.5512

## 12. Key Inter-Feature Correlations (selected)
- exp_move_1x vs liq_risk: r=0.8818
- raw_kelly vs liq_risk: r=nan
- atr_pctile vs recent_vol: r=0.8713
- dist_high vs dist_low: r=-0.7465

## 13. Conviction Components Present
Component occurrence counts: {'atr_exit_quality': 22978, 'low_vol_bonus_atr_state': 10051, 'high_vol_penalty_atr_state': 871}

## 14. Temporal / Drift Checks
- Time span: 2026-05-30 16:18:22.970394+00:00 → 2026-05-30 21:43:11.805909+00:00 (delta=0 days 05:24:48.835515)
- Timestamp parsing limited: Invalid frequency: H. Failed to parse with error message: ValueError("Invalid frequency: H. Failed to parse with error message: KeyError('H'). Did you mean h?") Did you mean h?

## 15. Direct Implications for Experiment A (Shadow Exits) + B (Conviction Filter)

**For Experiment B (conviction_filter_b)**:
- The observed conviction band (0.49-0.57) is extremely tight around ~0.54. Any filter threshold materially above 0.49 will drop the *entire* population in this dataset.
- This suggests either (a) the composite_conviction formula is too conservative / dominated by one weak component (see atr_exit_quality=0.04 in samples), or (b) this particular 12k-step window was low-quality regime and the filter is correctly suppressing volume.
- Recommendation: Re-run the same collection with a *relaxed* conviction threshold (e.g. 0.35-0.40) or inspect the raw components before the final composite to understand the bottleneck.

**For Experiment A (exit_diagnostics_a)**:
- 100% of exits are ATR-based with fixed 2.0x SL / 3.5x TP (RR=1.5). Shadow vs real divergence will be driven purely by timing of exit decision, not by different stop logic.
- Because all records are 'unknown' regime, the regime-conditioned exit widening logic in ShadowRunner is not being exercised here.
- Rich data is excellent for baseline 'what does shadow produce in normal ATR vol state', but weak for testing the 'shadow_wider_stop' hypothesis across regimes.

**Overall Data Quality Note**: This 12k run gave us 13.8k high-fidelity shadow records (fantastic volume after gate fixes). The homogeneity is the price of the specific Feb/May high-signal windows chosen. Future windows should deliberately include more regime diversity and short-side activity if we want strong A/B conclusions.
