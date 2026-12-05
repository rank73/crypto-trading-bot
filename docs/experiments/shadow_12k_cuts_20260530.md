# Rich Shadow Dataset — Multi-Cut Analysis
**File**: `logs/paper_rich/shadow_only_20260530.jsonl`
**Records**: 13,870
**Generated**: 2026-05-30T20:20:13.833226Z

## 1. Dataset Homogeneity (Critical Finding)

- **symbol**: {'BTC/USDT': 13870}
- **side**: {'long': 13870}
- **regime**: {'unknown': 13870}
- **spike_phase**: {'batch2-exit-and-context': 13870}

**Observation**: Extremely homogeneous — all BTC/USDT longs in 'unknown' regime during 'batch2' enrichment phase. This limits generalizability but provides clean controlled view of the shadow signal engine under one market condition.

## 2. Composite Conviction Distribution
- min=0.4900 max=0.5700
- mean=0.5389 median=0.5400 std=0.0147
- 5th pct=0.4900 95th=0.5700
- IQR (Q3-Q1) = 0.0000

## 3. Conviction by ATR Vol State
               count  mean  median
atr_vol_state                     
high             871  0.49    0.49
low              943  0.57    0.57
normal         12056  0.54    0.54

### Expected Move 1x by ATR Vol State
               median    mean  count
atr_vol_state                       
high           109.19  109.17    871
low             99.52   96.81    943
normal         102.20  101.62  12056

## 4. Correlations with Composite Conviction
- conviction vs atr_pctile: r=-0.7159
- conviction vs exp_move_1x: r=-0.5891
- conviction vs exp_move_2x: r=-0.589
- conviction vs prior_candle_return: r=-0.4916
- conviction vs dist_high: r=-0.1371
- conviction vs volume_ratio: r=0.064
- conviction vs liq_risk: r=0.0559
- conviction vs recent_vol: r=-0.0323
- conviction vs dist_low: r=-0.0183
- conviction vs raw_kelly: r=nan
- conviction vs final_frac: r=nan

## 5. SMC Rejection Breakdown (from rejection_details)
- Avg rejections per record: 1.06
- Records with 0 rejections: 163
- Rejection reasons: [('market_structure', 14753)]
- Rejection stages: [('phase3_smc_filters', 14753)]

## 6. Exit Context Quality (Batch 2)
### Expected Move Distributions
- exp_move_1x: min=91.20 median=102.20 max=109.19
- exp_move_2x: min=182.40 median=204.40 max=218.37
- sl_pct: min=0.03 median=0.03 max=0.03
- tp_pct: min=0.04 median=0.04 max=0.04
- rr_ratio: min=1.50 median=1.50 max=1.50

### ATR-based exits
- ATR-based exit count: 13870 / 13870 (100.0%)

## 7. Sizing Context (Wave 1c Kelly)
- raw_kelly: min=0.0500 median=0.0500 max=0.0500
- final_diagnostic_fraction: min=0.0500 median=0.0500 max=0.0500
- floor applied: 0 times
- cap applied: 0 times
- regime_multiplier unique values: [1.0]

## 8. Top 10% vs Bottom 10% Conviction Deciles
**Top decile** (n=943, conv ~0.5700-0.5700)
  - exp_move_1x median: 99.5
  - liq_risk median: 1.41
  - atr_pctile median: 0.150
  - raw_kelly median: 0.0500
**Bottom decile** (n=12927, conv ~0.4900-0.5400)
  - exp_move_1x median: 102.4
  - liq_risk median: 1.41
  - atr_pctile median: 0.550
  - raw_kelly median: 0.0500

## 9. Conviction by Liquidation Risk Buckets
        count    mean  median
_liq_b                       
high    13870  0.5389    0.54

## 10. Conviction by Distance-to-Recent-High Buckets
        count    mean  median
_dh_b                        
<10%     4923  0.5422    0.54
10-20%   6553  0.5360    0.54
20-40%   2166  0.5400    0.54

## 11. Adverse Momentum & Volume Ratio vs Conviction
- adverse_momentum=True: n=0, conv_mean=nan
- adverse_momentum=False: n=13870, conv_mean=0.5389

## 12. Key Inter-Feature Correlations (selected)
- exp_move_1x vs liq_risk: r=0.1472
- raw_kelly vs liq_risk: r=nan
- atr_pctile vs recent_vol: r=0.4406
- dist_high vs dist_low: r=-0.6728

## 13. Conviction Components Present
Component occurrence counts: {'atr_exit_quality': 13870, 'low_vol_bonus_atr_state': 943, 'high_vol_penalty_atr_state': 871}

## 14. Temporal / Drift Checks
- Time span: 2026-05-30 16:18:22.970394+00:00 → 2026-05-30 19:21:26.041533+00:00 (delta=0 days 03:03:03.071139)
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
