# Internal Filter Kill Report – MA Crossover & RSI (Recent Low-Vol Regime)

**Date**: 2026-05-30  
**Data**: Last 5,000–8,000 1m candles (current ultra-low volatility regime)  
**Owner**: Instance 1 (Diagnosis Track)

---

## Summary

In the current extremely low-volatility, choppy regime, two strategies (MA Crossover and RSI) are heavily suppressed by **internal hard-coded or strict gates** inside their vectorized runners, not just by the configurable parameters we expose for diagnostic collection.

### MA Crossover (10/50)

**Key Gate**: `if pct_change >= min_crossover_pct`

**Findings on recent 8000 candles**:
- 239 actual crossovers occurred after valid_mask.
- At the current diagnostic relaxation (`min_crossover_pct = 0.01%`):
  - Only **50** (20.9%) would pass the threshold.
  - **189** (79.1%) are killed purely by this gate.
- Even at extremely relaxed `0.001%`:
  - Only ~86% of crosses pass.
- Median |pct_change| at actual crossovers: **0.0045%**
- 95th percentile: **0.0206%**

**Conclusion**: The strategy's own crossover strength requirement is the dominant killer in low-vol conditions. The current regime produces crossovers, but the moves are too small for the logic.

---

### RSI (Default logic, tested at diagnostic levels 38/62)

**Key Internal Gates** (harder than the configurable oversold/overbought levels):
- Long: `if prev_rsi > 28: continue` (must come from quite deep oversold)
- Long: `if rsi_momentum < 1.5: continue`
- Short: `if prev_rsi < 72: continue`
- Short: `if rsi_momentum > -1.5: continue`

**Findings on recent 8000 candles** (at configurable 38/62):
- 821 level crossings at the 38/62 levels.
- **771** (93.9%) killed by the "must come from deep" gate (28/72 requirement).
- Momentum gate killed 0 in this sample (the deep gate is the dominant filter).

**Conclusion**: The hard-coded "deep" requirement (28/72) is far stricter than the relaxed diagnostic levels we pass in. In low-vol chop, RSI rarely reaches those deep levels, so most crossings are filtered internally before a signal is emitted.

---

## Strategic Implication

For the current low-vol regime:
- MA needs extremely aggressive `min_crossover_pct` (~0.01% or lower) to generate volume.
- RSI needs either much deeper configurable levels or removal/relaxation of the internal 28/72 gate to generate volume.
- Mean-reversion strategies (Stochastic, StochRSI) and MACD are not suffering the same internal suppression.

This explains a large part of the raw signal starvation we are seeing in paper runs, even after the regime strategy disabling bypass and other collection-only tweaks.

---

## Recommended Next Use

- Feed directly into the "What Would It Take" and collection parameter tasks for the other instances.
- Use as justification for any future temporary runner-level relaxations during diagnostic collection windows.
- Document as evidence that the problem is not (primarily) later-stage filters or the diagnostic helper, but internal runner design tuned for higher-vol environments.

Last updated: 2026-05-30
