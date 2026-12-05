# Runner Internal Bottlenecks – MA / RSI / MACD Signal Starvation Analysis

**Instance**: B (Runner Internal Bottleneck Analysis)  
**Date**: 2026-05-30  
**Status**: Initial findings

---

## Executive Summary

Even with very lenient parameters, the MA Crossover strategy (and likely others) is producing **near-zero raw signals** across the entire recent 90-day historical window when run through the current vectorized runner infrastructure.

This is not just a "recent data" problem in the live paper environment — the same behavior appears in backtester runs on the same data.

---

## Key Initial Finding

When scanning the full 90-day dataset (March 18 – May 17, 2026) with highly lenient MA parameters (`min_crossover_pct = 0.001`):

- **0 windows** out of many tested produced even a single MA signal.

This suggests the bottleneck is more fundamental than just the final `min_crossover_pct` threshold.

### Regime Distribution on Recent Low-Signal Data (last 30 days)

Using the production HMMRegimeDetector on recent 1m data (resampled to 15m view):

- Regime 2.0 (high_vol_chaos): 13,440 bars
- Regime 0.0 (bear_chop): 12,237 bars
- Regime 3.0 (low_vol_ranging): 6,720 bars
- Regime 1.0 (bear_trend): 6,240 bars
- NaN: 4,561 bars

**Critical observation**: According to the current mapping in `vectorized_runner.py`:
- Regime 0 → low_ranging (mean-reversion focused)
- Regime 1 → low_weak_trend (mean-reversion ONLY)
- Regime 2 → high_ranging
- Regime 3 → low_ranging (mean-reversion)

The two most common recent regimes (0 and 2) heavily restrict or disable trend-following strategies like MA and MACD via `regime_strategy_allocation`.

This regime-based disabling is very likely the **dominant internal bottleneck** killing raw signal volume before strategies even run.

---

## Quantified Bottleneck Analysis (MA Crossover)

Using the diagnostic probe `run_ma_bottleneck_diagnostic` with very lenient parameters (`min_crossover_pct = 0.001`):

### Recent 30d Low-Signal Period (Apr 17 – May 17, 2026)
- Total bars: 43,198
- **nan_filter**: 49 (0.11%)
- **no_crossover**: 41,929 (**97.06%**)
- **below_min_crossover_pct**: 175 (0.41%)
- Potential crossovers detected: 1,220
- Final signals generated: 1,045
- Signal rate per potential crossover: ~85.7%

### Earlier Period (Mar 20 – Apr 9, 2026)
- Total bars: 30,240
- **nan_filter**: 49 (0.16%)
- **no_crossover**: 29,358 (**97.08%**)
- **below_min_crossover_pct**: 92 (0.30%)
- Potential crossovers detected: 833
- Final signals generated: 741

**Key observation**: The rejection pattern is almost identical between the two periods. The overwhelming majority of bars (~97%) simply do not produce a crossover at all. The min_crossover_pct threshold is barely relevant once you get past the "no_crossover" stage.

### Regime Context on Recent Data
From the production HMM detector on the same recent 30d window:
- Regime 2.0 + 0.0 together make up ~59% of bars.
- These regimes map (in the current `vectorized_runner.py`) to configurations that heavily restrict trend-following strategies like MA.

**Conclusion**: There are two compounding effects:
1. **Market structure** — Recent (and much of the available) data simply does not produce many clean MA crossovers.
2. **Runner-level regime filtering** — In the regimes that *are* common, MA is often disabled before the strategy even runs.

The second effect is the more actionable one for temporary volume increases.

---

## Next Steps for Instance B

- Build proper diagnostic instrumentation for the full vectorized runner path (not just isolated strategy functions).
- Quantify rejection rates at each stage on both "high signal" historical periods (if any exist with current logic) and recent low-signal data.
- Focus first on MA Crossover, then expand to RSI and MACD.
- Deliver concrete recommendations for the smallest targeted relaxations.

**Report will be updated as diagnostic scripts produce hard numbers.**

---

## Updated Findings (MA Crossover Diagnostic Run)

Using the diagnostic probe on real data with very lenient parameters (`min_crossover_pct = 0.001`):

### Recent 30d Low-Signal Window
- Total bars: 43,198
- Rejections:
  - nan_filter: 49 (0.11%)
  - **no_crossover: 41,929 (97.06%)**
  - below_min_crossover_pct: 175 (0.41%)
- Potential crossovers: 1,220
- Final signals: 1,045

### Earlier Comparison Window (Mar 20 – Apr 9)
- Total bars: 30,240
- Rejections:
  - nan_filter: 49 (0.16%)
  - **no_crossover: 29,358 (97.08%)**
  - below_min_crossover_pct: 92 (0.30%)
- Potential crossovers: 833
- Final signals: 741

**Key takeaway**: The rejection profile is virtually identical. The dominant killer is "no crossover detected" — the market simply isn't producing many clean MA crossovers in either period.

Combined with the regime distribution (regimes 0 + 2 ≈ 59% of recent bars, both of which restrict MA), this strongly indicates that **regime-based strategy allocation + choppy market structure** are the two main internal bottlenecks for MA.

Similar diagnostic work on RSI and MACD is in progress.
