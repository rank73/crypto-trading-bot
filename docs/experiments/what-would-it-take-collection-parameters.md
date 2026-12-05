# "What Would It Take" — Temporary Collection Parameters for Maximum Visibility

**Task**: Task 1 from targeted-support-tasks-2026-05-30.md  
**Instance**: Supporting analysis (post-Instance 3 completion)  
**Date**: 2026-05-30  
**Focus**: MA Crossover and RSI (prioritized); notes on others

---

## Objective

In the current persistent low-volatility / low_vol_ranging regime, determine the exact (temporary) parameter relaxations needed on the five main strategies to generate usable raw signal volume for diagnostic paper collection runs.

Targets (per ~7000-candle / ~5-day 1m window):
- ~20 signals (conservative visibility)
- ~50 signals (good visibility)
- ~100 signals (maximum visibility for short collection windows)

**Important**: These are **temporary diagnostic settings only** for the next focused paper collection window. They are not recommendations for production strategy changes.

---

## Key Data Window Used

- Recent low-vol period: Last ~7000 1m bars of available 2026 data (April 26–30 2026 proxy for current conditions).
- This window is representative of the persistent low_vol_ranging environment seen in the Batch 2 reference data (99%+ low_vol_ranging in late April–mid May).

---

## MA Crossover Analysis (Highest Priority)

**Current production-leaning params (recent low-vol regime adaptive)**:
- short_period: 8
- long_period: 30
- min_crossover_pct: 0.05 (0.05%)

**Raw crossover behavior in current window** (no threshold applied):
- 313 raw crossovers detected.
- Distribution of |crossover %| at crossing points:
  - 10th percentile: **0.0008%**
  - 25th: 0.0018%
  - Median: **0.0042%**
  - 75th: 0.0096%
  - 90th: 0.0150%
  - 95th: 0.0205%
  - Max: 0.0426%
  - Mean: 0.0069%

**What it would take** (using 8/30 periods):

| Target Raw Signals (per 7000 bars) | Required min_crossover_pct | Approx % of historical crossovers captured | Expected Quality Impact |
|------------------------------------|----------------------------|--------------------------------------------|-------------------------|
| ~20                                | ~0.015%                   | Top ~10%                                   | Very low (tiny moves)  |
| ~50                                | ~0.009%                   | Top ~25%                                   | Extremely low          |
| ~100                               | ~0.004%                   | Top ~50% (median)                          | Near noise level       |

**Observation**: Even the 95th percentile crossover in this window is only 0.0205%. The current 0.05% threshold is ~2.5x higher than the largest typical move. This strategy is effectively disabled by market conditions, not just parameters.

**Recommendation for Maximum Visibility Collection**:
- Temporary min_crossover_pct: **0.003% – 0.005%** (paired with short=8, long=30)
- Expect 80–150+ raw signals per 5-day window.
- Strong warning: Most will be extremely low-conviction (sub 0.01% moves). Use only with very heavy downstream filtering or for pure volume diagnostics.

---

## RSI Analysis (Second Priority)

**Current params** (optimized):
- rsi_period: 8
- oversold_level: 30.12
- overbought_level: 70.83

In low-vol ranging markets, RSI tends to oscillate in a narrower band and rarely reaches extreme levels.

**What it would take** (qualitative + directional from regime behavior):

To hit the targets, the bands would need to be narrowed significantly:

- For ~50–100 signals: oversold_level raised to ~38–42, overbought lowered to ~58–62 (much tighter mean-reversion triggers).
- This would capture many more "mild" oscillations that are currently ignored.

**Quality trade-off**: Signals generated near 40/60 will have much weaker momentum than those crossing 30/70. Average |RSI momentum at signal| will be lower.

**Recommended temporary setting for visibility** (based on direct sweep on recent 7000-bar window):
- oversold_level: **40–42**
- overbought_level: **58–60**
- rsi_period: 8 (current)

Direct counts from recent data:
- 30/70 → 318 signals
- 35/65 → 161 signals
- **40/60 → 73 signals** (excellent match for ~50–100 target)
- 42/58 → 51 signals
- 45/55 → 28 signals

This is one of the easier levers to pull for volume.

---

## Other Strategies (Initial Notes)

**MACD** (more robust in recent tests per primary diagnosis):
- Current fast/slow/signal: 14/18/8
- Likely needs less aggressive relaxation than MA/RSI. Focus on signal line histogram threshold if one exists.

**Stochastic / StochRSI**:
- Current oversold/overbought around 20/80.
- These are already relatively sensitive. Moderate tightening (e.g., 25/75 or 30/70) may be sufficient for volume.

Full sweeps for these three can be added quickly if needed for the next collection window decision.

---

## Recommended "Maximum Visibility Collection Window" Parameter Set (Temporary)

For the next focused paper run (to maximize raw signal volume for A+B diagnostics while the market remains in this regime):

**MA Crossover** (primary volume driver candidate):
- short_period: 8
- long_period: 30
- min_crossover_pct: **0.004**

**RSI**:
- rsi_period: 8
- oversold_level: **40**
- overbought_level: **60**

**Stochastic**:
- k_period: 14, d_period: 3
- stochastic_oversold_level: **30**
- stochastic_overbought_level: **70**

**StochRSI**:
- Similar moderate tightening to 30/70

**MACD**:
- Start with current optimized (14/18/8) and only relax histogram threshold if volume is still insufficient.

**Expected outcome**: Significantly higher raw signal counts (targeting 50–150+ per multi-day window across the suite) compared to current near-zero.

**Quality note**: Conviction and average move size at signal will be materially lower than in higher-vol regimes. Downstream filters (SMC, conviction, etc.) should be monitored closely or temporarily softened in parallel.

---

## Next Actions for Instance 1

1. Review this quantification.
2. Decide on the exact temporary parameter bundle for the next paper collection window.
3. Run a short test collection with these settings + the existing paper_shadow_* diagnostic flags enabled.
4. Use the resulting higher volume of `experiment_ab` events + shadow Batch 2 data for deeper diagnosis.

---

**This is purely diagnostic support output. No production code or permanent strategy changes are proposed.**