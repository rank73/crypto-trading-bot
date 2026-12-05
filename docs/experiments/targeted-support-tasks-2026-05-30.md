# Targeted Support Tasks for Other Instances (High-Value, Diagnosis-Accelerating)

**Date**: 2026-05-30  
**Context**: Instance 1 is leading the primary diagnosis of raw signal starvation in the current low-volatility regime. We now have solid quantitative evidence (tiny move sizes at crossovers, MA/RSI particularly suppressed, Stochastic/MACD more robust).

The two other instances should be given **narrow, high-ROI, time-boxed tasks** that directly feed the primary diagnosis and the decision on the next paper collection window. No open-ended exploration.

---

## Task 1: "What Would It Take" Quantification Across the Strategy Suite (Highest Immediate ROI)

**Assigned to**: One available instance (preferably the one comfortable with the strategy runners)

**Objective**: Produce the exact parameter levels needed in the *current* low-vol regime to generate meaningful raw signal volume for diagnostic purposes.

**Strict Scope**:
- Focus on the five main strategies used in paper: MA Crossover, RSI, MACD, Stochastic, StochRSI.
- For each strategy, determine the parameter settings (min_crossover_pct, oversold/overbought levels, etc.) required on the most recent data to hit target raw signal counts (targets: ~20, ~50, and ~100 signals per 5000–8000 candle window).
- Prioritize MA Crossover and RSI (currently the weakest).
- Quantify the trade-off: how much "quality" (average conviction, move size at signal, etc.) is likely sacrificed at those aggressive levels.
- Do **not** propose permanent strategy changes — only temporary collection-window settings.

**Deliverables** (due in 1 session or less):
- Clear table or section in `docs/experiments/what-would-it-take-collection-parameters.md`
- Recommended "Maximum Visibility Collection Window" parameter set for the next focused paper run.

**Why this is high value right now**: This is the single most actionable output for Instance 1 to decide the parameters of the next paper collection window. It turns diagnosis into immediate executable settings.

---

## Task 2: Regime Contrast Using Instance 2 Reference Data (High Value for Context)

**Assigned to**: The instance that produced the Batch 2 historical reference data (or the one best positioned to run additional backtests)

**Objective**: Compare Batch 2 shadow behavior (expected moves, conviction, exit quality) in the current low-vol regime vs any higher-volatility/higher-signal historical regimes.

**Strict Scope**:
- Use the existing reference dataset (`data/shadow_reference/...`) as the primary source.
- If needed, run a small number of additional targeted backtests on other historical windows known to have higher volatility or better signal output.
- Produce statistics on:
  - Distribution of `exit_expected_move_1x_atr`, `exit_expected_move_2x_atr`
  - Composite conviction scores
  - Recommended exit quality / risk-reward
  - In low_vol_ranging vs medium/high vol regimes
- Keep the output concise (key tables + 1-2 page summary).

**Deliverables**:
- `docs/experiments/historical-regime-contrast-shadow-behavior.md`
- Any supporting extracts from the reference data.

**Why this is high value right now**: It gives Instance 1 critical context on whether the current low-signal environment is unusual, and what "normal" shadow outputs look like when there is more market movement. Excellent grounding for future analysis once more paper events arrive.

---

## Coordination Rules

- Both tasks are deliberately narrow and output-oriented.
- All work must be additive and non-interfering with live paper collection.
- Deliverables should live in `docs/experiments/`.
- Instance 1 will integrate the outputs into the main diagnosis and collection planning.

**These two tasks replace any previous broader charters for the other instances.** They are designed to provide maximum acceleration to the primary diagnosis track with minimal ambiguity.

Last updated: 2026-05-30
