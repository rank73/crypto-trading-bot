# High-Value Support Tasks for Other Instances (v2 – Tailored to Current Diagnosis)

**Date**: 2026-05-30  
**Context**: We have strong evidence that the dominant cause of near-zero raw signals in the current paper regime is **extremely low volatility / tiny move sizes** at technical events. MA and RSI are particularly suppressed; Stochastic and MACD are much more robust.

The two other available instances can now be given **very focused, high-ROI tasks** that directly accelerate the primary diagnosis and the decision on the next collection window.

---

## Task for Instance A – "What Would It Take" Quantification (Highest Immediate ROI)

**Objective**: Produce concrete, data-driven parameter recommendations for a focused "maximum visibility" collection window in the current low-vol regime.

**Work**:
- For each major strategy (MA, RSI, MACD, Stochastic, StochRSI), calculate the exact parameter levels (min_crossover_pct, oversold/overbought levels, etc.) required in the most recent data to generate target signal volumes (e.g., 20, 50, 100+ raw signals per 5000–8000 candles).
- Prioritize MA and RSI (the currently weakest).
- Also quantify the expected impact on signal quality / conviction if those aggressive levels are used.
- Output a clear table: "To get X signals from Strategy Y in the current regime, set parameter Z to value W."

**Deliverables**:
- `docs/experiments/what-would-it-take-collection-parameters.md`
- Any supporting data.

**Why high return**: This is the most direct input for deciding the parameters of the next paper collection window. It turns the diagnosis into actionable collection settings.

---

## Task for Instance B – Historical Regime Contrast + Shadow Behavior (Using Instance 2 Data)

**Objective**: Characterize how the market and shadow logic behaved in higher-volatility / higher-signal historical regimes vs the current low-vol regime, using the reference data already produced.

**Work**:
- Using the Batch 2 historical reference dataset (and any extended data), compare:
  - Volatility / ATR / move size statistics in periods with higher raw signal output vs the current regime.
  - Distribution of Batch 2 outputs (expected_move_1x_atr, composite_conviction, recommended exit quality, etc.) across different volatility regimes.
- Produce a short report answering: "In higher-vol / higher-signal regimes historically, how did the shadow logic behave differently from the current low-vol environment?"

**Deliverables**:
- `docs/experiments/historical-regime-contrast-shadow-behavior.md`
- Key statistics and any charts/data extracts.

**Why high return**: Gives us context on whether the current low signal environment is unusual, and what the shadow logic "normally" produces when there is more market movement. Excellent grounding for analysis once we have more paper events.

---

## Coordination

- Both tasks are narrowly scoped and designed to produce immediate value for Instance 1's diagnosis and collection planning.
- All outputs should live in `docs/experiments/`.
- These tasks can run fully in parallel with Instance 1 continuing deeper diagnosis and preparing the next collection window.

Last updated: 2026-05-30
