# Historical Regime Contrast – Shadow Behavior (Batch 2 Metrics)

**Task**: Task 1 from `targeted-support-tasks-phase2-2026-05-30.md` (Instance B assignment)  
**Date**: 2026-05-30  
**Primary Data Source**: `data/shadow_reference/batch2_historical_reference_extended.parquet`

---

## Objective

Provide a clear, quantitative comparison of how the Batch 2 shadow outputs behave in the current dominant low-volatility regime versus other/higher-volatility regimes present in the historical reference data.

Key question: How much do expected moves, conviction, and exit quality compress in the current `low_vol_ranging` environment compared to periods with more movement?

---

## Data Summary

- **Main dataset**: Extended Batch 2 historical reference (March 25 – May 17 2026)
- Total records: 2,295
- Regime distribution:
  - `low_vol_ranging`: 2,267 (98.8%)
  - `unknown`: 16 (0.7%)
  - `bear_trend`: 9 (0.4%)
  - `medium_weak_trend`: 3 (0.1%)

The dataset is overwhelmingly dominated by the current low-vol regime. Sample sizes for other regimes are very small, limiting statistical power for direct within-dataset contrasts.

For better contrast, we also include a targeted high-signal window from February 2026 (previously generated as part of reference work).

---

## Key Metric Comparison by Regime (from Extended Reference)

| Regime                | n    | Composite Conviction (median) | Exp. Move 1x ATR (median) | Exp. Move 2x ATR (median) | Liq. Risk Proxy (median) | Risk-Reward (median) |
|-----------------------|------|-------------------------------|---------------------------|---------------------------|--------------------------|----------------------|
| low_vol_ranging      | 2267 | 0.57                          | 38.6                      | 77.2                      | 0.36                     | 2.40                 |
| bear_trend           | 9    | 0.50                          | 109.7                     | 219.3                     | 0.60                     | 2.00                 |
| medium_weak_trend    | 3    | 0.53                          | 142.0                     | 283.9                     | 0.74                     | 2.00                 |
| unknown              | 16   | 0.53                          | 46.2                      | 92.4                      | 0.38                     | 2.00                 |

**Observations within the reference dataset**:
- Expected move sizes are dramatically larger in the (small-sample) trending regimes (~3–4× the low_vol_ranging values).
- Conviction is actually slightly *higher* in the dominant low_vol_ranging regime.
- Risk-reward ratio is higher (more favorable) in low_vol_ranging under the current ATR-based logic (because stops are smaller in absolute terms).
- Liquidation risk proxy is higher in the trending regimes, as expected.

**Caveat**: The non-low_vol samples are too small for strong conclusions. The dominant story is the overwhelming prevalence of `low_vol_ranging`.

---

## Stronger Contrast: Current Low-Vol vs High-Signal Historical Window

Using the previously generated high-signal reference window (Feb 25–28 2026, which had significantly higher volatility):

| Metric                              | Low-Vol (Apr 20-30, current regime) | High-Signal Window (Feb 25-28) | Ratio / Difference |
|-------------------------------------|-------------------------------------|--------------------------------|--------------------|
| Composite Conviction (median)       | 0.57                                | 0.50                           | +0.07 (higher in low-vol) |
| Exit Expected Move 1x ATR (median)  | ~38.6 BTC                           | ~91.9 BTC                      | **~2.4× larger** in high-vol |
| Exit Expected Move 2x ATR (mean)    | ~86.9 BTC                           | ~220 BTC                       | **~2.5× larger** in high-vol |
| Market Liquidation Risk Proxy (mean)| 0.38                                | 0.92                           | **2.4× higher** in high-vol |
| Exit Risk-Reward Ratio (typical)    | 2.40                                | 2.00                           | More favorable in low-vol |

This is the most useful contrast available right now.

---

## Implications for the Current Situation

1. **Expected move compression is the dominant effect**  
   In the current regime, shadow (and by extension, many real strategy) exit targets are roughly 2.4–2.5× smaller in absolute terms than they were in the higher-vol February window. This is a direct market-structure phenomenon.

2. **Conviction heuristics behave counter-intuitively**  
   The current low-vol environment actually produces slightly higher composite conviction scores under the existing rules. This is largely because small moves lead to more conservative risk-reward ratios, which the heuristics reward.

3. **The current low-signal environment is not "normal"**  
   The shadow outputs we are seeing (small expected moves, low liquidation risk, etc.) are characteristic of the persistent `low_vol_ranging` regime that has dominated since at least late March/early April 2026. Higher-vol periods produce substantially larger move expectations and different risk profiles.

4. **Risk-reward appearance is distorted**  
   The 2.4 risk-reward that appears frequently in low-vol data is partly mechanical (smaller ATR = smaller stops relative to the measured move). It does not necessarily mean "better" exits in practice.

---

## Recommendations for Instance 1

- When interpreting future paper A+B data from the Maximum Visibility window, expect exit quality and expected move numbers to remain compressed **until/unless the market exits the current low-vol regime**.
- The contrast data here provides a useful baseline: any paper events that show significantly larger expected moves or higher liquidation risk than the current low-vol medians would be notable outliers worth investigating.
- Consider whether some Batch 2 conviction components (especially those involving expected moves or liquidation risk) would benefit from explicit volatility or regime normalization for better portability across market environments.

---

## Supporting Data & Reproducibility

- Main reference: `data/shadow_reference/batch2_historical_reference_extended.parquet`
- High-signal contrast window: `data/shadow_reference/batch2_reference_high_signal_window_2026-02-25_to_02-28.parquet`
- Analysis script used for fresh samples: `scripts/diagnosis/shadow_behavior_contrast.py`
- Additional low-vol vs high-vol samples saved in `data/analysis/`

---

**This is a concise, decision-oriented contrast as scoped for Phase 2 Task 1 (Instance B).** All work used existing reference data and the production `compute_batch2_*` functions. No changes were made to live or collection code.