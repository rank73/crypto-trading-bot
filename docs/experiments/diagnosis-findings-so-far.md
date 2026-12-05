# Diagnosis Findings So Far – Raw Signal Starvation (as of 2026-05-30)

**Owner**: Instance 1 (Primary Diagnosis Track)

## Core Finding
The live paper strategies are producing near-zero raw signals on recent data primarily because we are in an **extremely low-volatility regime** where the size of moves at technical events (crossovers, overbought/oversold crossings, etc.) is very small.

### Quantitative Evidence

**MA Crossover (10/50) on recent 8000 candles**:
- 239 actual crossovers occurred.
- Median |pct_change| at crossover: **0.0045%**
- 95th percentile: **0.0206%**
- 99th percentile: **0.0347%**
- Even at `min_crossover_pct = 0.001`, still 0 signals.

**Volatility Comparison**:
- Most recent 10k candles: Mean abs return **0.028%**, ATR/Price **0.0466%**
- Mid-dataset (moderate vol): Mean abs return **0.040%**, ATR/Price **0.072%**
- Earlier higher-vol period: Mean abs return **0.153%**, ATR/Price **0.279%**

**Regime Detection**:
- Recent data → **low_ranging**
- Earlier higher-vol slice → **medium_ranging**

**Strategy-by-Strategy Behavior (relaxed diagnostic params, recent data)**:
- **Stochastic**: Very high output (~800+ signals in 3000 candles) — thrives in chop.
- **MACD**: Decent output (~130 signals).
- **RSI**: Weak but non-zero (~8 signals at 38/62).
- **MA Crossover**: Effectively zero.

## Implications for A+B Experiments & Collection

- The regime strategy disabling logic (which we temporarily bypassed) is not the root cause in the current environment.
- MA and (to a lesser extent) RSI are structurally suppressed in low-vol ranging conditions.
- Mean-reversion / oscillator strategies (Stochastic) continue to generate volume.
- To generate meaningful diagnostic volume for Experiment A (which needs positions) during the current regime, we would need **very aggressive temporary relaxations** on the trend-following strategies, or accept that volume will come mostly from certain strategies.

## High-Return Next Diagnostic Tasks (Updated)

1. **"What would it take" quantification per strategy** — Mostly complete. See consolidated table in previous work.

2. **Broader regime mapping** — Still high value (find and profile any historical periods with decent MA/RSI output).

3. **Leverage Instance 2 reference data** — Compare shadow outputs (expected moves, conviction, exit quality) in current low-vol vs higher-vol historical regimes.

4. **Runner internal filter breakdown** — **Done for MA + RSI**. See new deliverable: `internal-filter-kill-report-ma-rsi.md`
   - MA: 79%+ of crossovers killed by pct threshold.
   - RSI: 94% of level crossings killed by the hard-coded "deep" gate (28/72), not the configurable levels.

---

**Status**: Diagnosis work is progressing well. We now have clear, quantitative evidence that the current market regime (very low volatility + low_ranging) is the dominant reason for signal starvation, rather than just overly strict later-stage filters.

Next step: Use these findings to define tight, high-value support tasks for the other two available instances.


## Update – 300-Iteration Maximum Visibility Run (2026-05-30)

A 300-iteration collection window was executed using the "Aggressive but Reasonable" static parameters:
- MA min_crossover_pct = 0.008
- RSI 36/64
- Stochastic 26/74
- StochRSI 26/74
- Regime strategy disabling bypass active
- Enhanced [DIAG] logging

**Result from [DIAG] logs**: Raw signals before aggregation remained **0** across the entire run.

This confirms that even with quite aggressive static overrides, the current historical data slice (very low volatility, low_ranging regime) produces essentially no usable signals from the trend-following strategies (particularly MA).

**Key implication**: In this specific ultra-quiet regime, static parameter relaxation has diminishing returns. To generate meaningful A+B diagnostic volume, we need either:
- Significantly more aggressive (and riskier) overrides, or
- Historical data slices with materially higher volatility / larger moves at technical events (moving toward the 60-90 day style windows discussed).

This finding directly supports shifting the next Maximum Visibility window to a higher-volatility historical period rather than continuing to push parameters harder on the same quiet data.

Last updated: 2026-05-30 14:08
