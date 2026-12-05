# MA + RSI Internal Filter Kill Report

**Instance**: 2 (supporting primary diagnosis)  
**Date**: 2026-05-30  
**Data**: Last ~45 days of BTCUSDT 1m (early April – mid May 2026)

---

## MA Crossover – % of Raw Crossovers Killed by `min_crossover_pct` Threshold

On recent data (~64,800 candles):

**Total raw crossovers detected** (using extremely lenient `min_crossover_pct = 0.0001%`): **1,816**

| Threshold | % of Raw Crossovers Killed | Signals Surviving |
|-----------|----------------------------|-------------------|
| 0.001%    | ~0% (baseline)             | 1,816             |
| 0.005%    | ~14%                       | ~1,560            |
| 0.01%     | 14.1%                      | 1,560             |
| 0.03%     | 35.6%                      | 1,170             |
| 0.05%     | 52.4%                      | 865               |
| 0.10%     | 77.7%                      | 405               |
| 0.30%     | 97.9%                      | 38                |
| 0.50%     | 99.7%                      | ~6                |

**Key Observation**: 
- Even at a very relaxed 0.05% threshold, over half of all actual crossovers are killed.
- At the more "normal" 0.1% level, nearly 78% are killed.
- The 0.3%+ levels used in normal operation kill almost everything.

This explains why MA is currently producing near-zero volume.

---

## RSI – Known Internal Suppression Points (Code Inspection)

On the same recent ~45-day window, the RSI runner generated **897 signals**.

From direct code review of `run_rsi_strategy_vectorized`, the following internal filters suppress potential crossings even when price action produces an oversold/overbought level cross:

**For LONG (oversold bounce)**:
- `if prev_rsi > 28: continue` (extremely tight — only allows bounces that start very close to the level)
- `if rsi_momentum < 1.5: continue`

**For SHORT (overbought reversal)**:
- `if prev_rsi < 72: continue` (symmetric tight filter)
- `if rsi_momentum > -1.5: continue`

These are in addition to:
- Regime adaptation inside the runner
- The standard oversold/overbought level crossing requirement

**Assessment**: RSI has meaningful internal strength/momentum filters that are likely killing a non-trivial portion of potential signals in the current choppy environment. Full per-filter kill counts would require deeper instrumentation of the RSI runner (similar to what was done for MA above).

---

## Recommendations for Next Collection Window

For **MA Crossover**:
- To get meaningful volume in the current regime, `min_crossover_pct` needs to be relaxed to the **0.03% – 0.05%** range (this still kills 36–52% of crossovers but is dramatically more permissive than 0.1%+).
- 0.01% would be very aggressive but would still only pass ~86% of actual crossovers.

For **RSI**:
- The internal momentum filters (`rsi_momentum` thresholds) and the tight "prev_rsi very close to level" checks are likely the main suppressors.
- Temporary relaxation of the momentum requirement (e.g., lowering from 1.5 to 0.8–1.0) would likely unlock significant additional volume.

**Note**: These are temporary diagnostic settings only. They should be reverted after the focused collection window.

---

**Next for this instance**: Expand the same style of per-filter kill analysis to MACD and Stochastic if requested, or hand off to Instance 1 for integration into the next collection parameters.

---

## MACD – Internal Quality Gate Kill Rates (Recent ~45 days)

**Total bars analyzed**: 64,798

**Rejection breakdown** before signal generation:

| Rejection Reason                     | Count    | % of Total Bars | Notes |
|--------------------------------------|----------|------------------|-------|
| nan_or_none                          | 18       | 0.03%            | Negligible |
| **weak_histogram_momentum** (< 0.00005) | **32,444** | **50.07%**     | **Dominant internal filter** |
| **both_negative_weak**               | **7,637** | **11.79%**     | Significant |
| below_min_magnitude (0.002)          | 4        | 0.01%            | Almost never triggers |

**Final signals generated**: **24,686**

**Key takeaway**: MACD is by far the most prolific raw signal generator among the four major strategies in the current regime. The two histogram quality gates do real work, but they still allow very high volume compared to MA.

---

## Stochastic – Internal Filter Behavior (Recent ~45 days)

**Total bars analyzed**: 64,798

- Territory crossovers (both %K/%D in extreme zone on previous bar): **12,255**
- Signals actually generated: **12,255**
- Additional suppression beyond the territory requirement: **0.0%**

**Assessment**: Once the base "both lines in oversold/overbought on prior bar + crossover" condition is met, the current Stochastic implementation generates the signal with essentially no further hard internal filters. It is one of the most permissive strategies in the current environment.

---

## Summary Ranking – Raw Signal Robustness in Current Low-Vol Regime

| Strategy       | Relative Volume | Primary Internal Killers                          | Verdict |
|----------------|-----------------|---------------------------------------------------|---------|
| **MACD**       | Very High       | Histogram momentum (~50%), both negative (~12%)   | Most robust |
| **Stochastic** | High            | Territory requirement (base filter)               | Very permissive once triggered |
| **RSI**        | Medium          | Momentum + tight prev_rsi proximity filters       | Moderate suppression |
| **MA Crossover** | Extremely Low | Lack of clean crossovers (~97% of bars) + regime allocation | Most suppressed |

---

## Recommendations for Next Collection Window (Updated with MACD/Stoch data)

- **MA**: Must relax `min_crossover_pct` significantly (0.03–0.05% range) to get any real volume.
- **RSI**: Focus on relaxing the `rsi_momentum` thresholds (1.5 → ~0.8–1.0) and/or the tight "prev_rsi very close to level" checks.
- **MACD**: Already highly productive. Minor relaxation of `histogram_momentum` threshold could increase volume further with low risk.
- **Stochastic**: Already one of the best volume generators. Little need for aggressive relaxation unless maximum volume is the goal.

**Overall recommendation**: Prioritize aggressive (but temporary) relaxation on **MA** and **RSI**. MACD and Stochastic can stay closer to current settings or receive only light tuning.

**Note**: All suggestions are for diagnostic collection windows only and should be reverted afterward.