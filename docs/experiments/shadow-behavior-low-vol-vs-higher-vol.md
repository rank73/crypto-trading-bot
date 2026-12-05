# Shadow Behavior: Low-Vol Regime vs Higher-Vol Regimes

**Task**: Optional Task 3 from `targeted-support-tasks-2026-05-30-v2.md`  
**Date**: 2026-05-30  
**Source**: Batch 2 reference data + targeted computation on historical slices

---

## Objective

Provide quick context on how the Batch 2 shadow outputs (expected moves, composite conviction, exit quality / risk-reward, liquidation risk) behave in the current dominant low-volatility regime versus periods with higher volatility and better historical signal output.

This helps answer: "Is the current shadow behavior (small expected moves, etc.) unusual, or is it what we should expect in this market environment?"

---

## Data Sources

- **Low-vol / current regime**: April 20–30 2026 slice (representative of the persistent `low_vol_ranging` conditions seen in live paper as of late May). 316 shadow samples computed.
- **Higher-vol contrast**: February 1–10 2026 (included several high daily range days >7–18%). 287 shadow samples computed using the same `compute_batch2_*` functions.

Both slices used the production vectorized shadow logic with no additional filters.

---

## Key Contrast Table

| Metric                              | Low-Vol (Apr 20-30, current regime) | Higher-Vol (Feb 1-10) | Difference / Interpretation |
|-------------------------------------|-------------------------------------|-----------------------|-----------------------------|
| **Composite Conviction** (mean / median) | 0.56 / 0.57                        | 0.50 / 0.50          | Slightly *higher* conviction in low-vol (more conservative signals survive the heuristics) |
| **Composite Conviction** (p90)      | 0.61                               | 0.53                 | Tighter distribution in low-vol |
| **Exit Expected Move 1x ATR** (mean / median) | 43.5 / 38.8 BTC                    | 110.1 / 91.9 BTC     | **~2.5x larger** in higher-vol |
| **Exit Expected Move 2x ATR** (mean) | 86.9 BTC                           | 220.2 BTC            | **~2.5x larger** in higher-vol |
| **Exit Risk-Reward Ratio** (typical) | 2.40                               | 2.00                 | More favorable RR in low-vol (because stops are relatively tighter vs small moves) |
| **Market Liquidation Risk Proxy** (mean) | 0.38                               | 0.92                 | **>2x higher** risk in higher-vol periods (as expected) |

---

## Main Observations

1. **Expected moves scale strongly with volatility**  
   In the current low-vol regime, 1x ATR expected moves are typically 35–50 BTC on BTCUSDT. In the higher-vol February window they were commonly 90–150+ BTC. This is the most direct explanation for why shadow (and real) exits feel "small" right now.

2. **Conviction is not dramatically different**  
   Surprisingly, the low-vol regime actually shows *slightly higher* average composite conviction. This is likely because the heuristics reward the more conservative risk-reward profiles that appear when moves are small.

3. **Risk-reward looks better in low-vol on paper**  
   The typical risk-reward in the low-vol reference is stuck around 2.4 (because ATR-based stops are small in absolute terms). In higher-vol periods it drops toward 2.0. This is an artifact of the current ATR-based exit logic.

4. **Liquidation risk proxy behaves as expected**  
   Much higher in the volatile February window. This is one of the cleaner signals in the current Batch 2 feature set.

---

## Implications for Primary Diagnosis

- The small expected moves and "quiet" shadow exits we are seeing in live paper right now are **largely what the model produces in the current low-vol regime**. They are not (primarily) an artifact of broken code or overly tight filters in the shadow layer.

- When the market returns to higher-volatility or trending conditions, we should expect the shadow (and potentially real strategy) outputs to look significantly more "normal" in terms of move size and liquidation risk — even with the same strategy parameters.

- This supports the view that the current signal starvation + quiet shadow behavior is heavily **market-regime driven** rather than purely a strategy design failure.

- Conviction and risk-reward heuristics may need regime-aware scaling if we want them to remain useful signals across volatility regimes.

---

## Recommendations

- When designing the next collection window parameters (see the "Maximum Visibility" recommendations), expect that even with much higher raw signal counts, the **shadow exit quality and expected move numbers will remain small** until volatility expands.

- Consider adding a simple volatility normalization (or regime multiplier) to some of the Batch 2 conviction components if we want them to be more portable across market environments.

- The contrast data here can serve as a useful baseline when we eventually get paper events from a higher-vol period.

---

## Supporting Data

- Low-vol samples: `data/analysis/shadow_low_vol_sample.parquet`
- Higher-vol samples: `data/analysis/shadow_high_vol_sample.parquet`
- Generated via `scripts/diagnosis/shadow_behavior_contrast.py`

---

**This is a quick, narrow contrast as requested for Task 3. All work used existing compute functions and historical data — no changes to live or diagnostic collection code.**