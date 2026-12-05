# Targeted Support Tasks – Wave 2 (Updated 2026-05-30, based on latest diagnosis)

**Context**: The primary diagnosis has confirmed that in the current ultra-low volatility regime:
- MA Crossover crossovers exist but 79%+ are killed by the pct threshold (even at relaxed levels).
- Mean-reversion/oscillator strategies (Stochastic, StochRSI) are generating very high volume.
- MACD is reasonably robust.
- RSI is weak but not as dead as MA.

The other two instances are moving very efficiently. Here is the next wave of **narrow, high-ROI, output-focused tasks**.

---

## Task 1: MA + RSI Internal Filter Kill Report (Very High Value)

**Goal**: Give Instance 1 a precise, per-filter breakdown of exactly where potential signals die inside the MA and RSI runners on recent data.

**Specific Deliverable**:
- For MA Crossover on recent 8000+ candles:
  - % of actual crossovers killed by the `pct_change >= min_crossover_pct` gate at different thresholds (0.05%, 0.03%, 0.01%, 0.005%, 0.003%, 0.001%).
  - Any secondary filters that still kill signals even after the pct threshold is passed.
- For RSI on the same data:
  - How many potential overbought/oversold crossings are suppressed by internal filters (regime adaptation inside the runner, minimum strength requirements, etc.).
- Clean table + short explanation.

**Why this accelerates the primary diagnosis**: We now have the "what would it take" numbers. This task tells us *mechanically* why MA is so dead and whether RSI has similar internal bottlenecks. It directly informs the smallest useful relaxations.

**Suggested output file**: `docs/experiments/ma-rsi-internal-filter-breakdown.md`

---

## Task 2: Recommended "Maximum Visibility" Collection Window Parameters (Highest Practical ROI)

**Goal**: Turn all the quantification work into one concrete, ready-to-use set of overrides for the next focused paper collection run.

**Specific Deliverable**:
- A single recommended parameter set (for use in the collection script + `get_diagnostic_strategy_config`) that is expected to generate meaningful raw signal volume in the current regime while remaining as conservative as possible.
- Separate recommendations for:
  - "Aggressive but reasonable" version (for a solid data-gathering window)
  - "Maximum volume" version (for one very focused diagnostic push)
- Include which strategies should get the most aggressive treatment (MA + RSI) vs which are already productive (Stochastic, MACD, etc.).
- Clear "revert after this window" instructions.

**Why this is extremely high value right now**: Instance 1 needs this to run the next collection window with the highest chance of producing rich A+B data without going completely off the rails.

**Suggested output file**: `docs/experiments/recommended-max-visibility-collection-parameters.md`

---

## Optional Task 3 (if capacity remains): Shadow Output Contrast Using Instance 2 Data

**Goal**: Quick comparison of Batch 2 shadow behavior (expected moves, conviction, exit quality) in the current low-vol regime vs any higher-vol periods present in the reference dataset.

**Deliverable**: Short table + 1-page summary in `docs/experiments/shadow-behavior-low-vol-vs-higher-vol.md`

---

## Notes for the Other Instances

- These tasks are deliberately more narrow and output-oriented than the previous wave.
- They are designed to produce concrete artifacts that Instance 1 can use within the next 1–2 sessions for both deeper diagnosis and the next paper collection decision.
- All work should stay in `docs/experiments/` and reference the data in `data/shadow_reference/` where relevant.

Last updated: 2026-05-30
