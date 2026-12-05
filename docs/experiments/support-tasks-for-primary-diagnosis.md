# Support Tasks for Primary Diagnosis Track (Signal Starvation Analysis)

**Date**: 2026-05-30  
**Context**: Instance 1 is leading the deep diagnosis of why live paper strategies are producing near-zero raw signals on recent data (Priority #1).

The two other available instances can provide high-leverage parallel support without overlapping or interfering.

---

## Task for Instance A – Market Regime Characterization

**Objective**: Help explain *why* the current strategy suite generates almost no signals on recent data by comparing market characteristics across different periods.

**Specific Work**:
- Using the full historical dataset + the Batch 2 reference data produced earlier:
  - Identify multiple periods with **high raw signal output** for the main strategies (MA, RSI, MACD, etc.) in the vectorized backtester.
  - Identify periods with **very low / zero signal output** (similar to current conditions).
- For both sets of periods, compute and compare key market statistics:
  - Average true range (ATR) / volatility levels
  - Distribution of regime states (from HMM or other regime detection)
  - Average percentage move size over various lookbacks
  - Frequency and strength of trend vs ranging conditions
  - Any other factors that correlate with signal generation volume
- Produce a short report + supporting data (tables, charts, or structured JSON) answering:
  "What is different about the market environment in high-signal periods vs the current low-signal regime?"

**Deliverables**:
- `docs/experiments/signal-starvation-regime-analysis.md` (or similar)
- Any supporting data files in `data/analysis/`

**Value to Primary**: This will tell us whether the current low volume is a temporary market regime issue or a structural problem with the live strategy parameters/filters. It directly informs whether we should push harder on temporary relaxations or adjust the strategies themselves.

**Constraints**: Pure analysis work. Do not modify any execution code.

---

## Task for Instance B – Runner-Level Bottleneck Identification

**Objective**: Pinpoint the exact internal filters or calculations inside the strategy runners that are killing signals on recent data.

**Specific Work**:
- Take the vectorized runners (`trading_bot/strategies/helpers/strategy_runners.py` and related code in `execution_helpers.py`).
- Instrument or create diagnostic probes for the major strategies (start with MA Crossover, then RSI/MACD).
- On both "high signal" historical slices and recent low-signal data, log exactly where each potential signal gets rejected inside the runner:
  - Valid mask / NaN filtering
  - Percentage change / crossover strength thresholds
  - Band width or volatility filters
  - Regime adaptation logic inside the runners
  - Any other internal gates
- Produce per-strategy breakdowns: "In recent data, X% of potential signals died at stage Y because of Z."

**Deliverables**:
- Diagnostic scripts or notebooks (can live in `scripts/diagnosis/` or similar).
- A clear report: `docs/experiments/runner-internal-bottlenecks.md`
- Recommendations for the smallest, most targeted temporary relaxations that would increase volume in the current regime.

**Value to Primary**: This is the most direct way to know exactly which knobs to turn (and how far) during the next focused collection window.

**Constraints**: Stay within analysis/diagnostic code. Do not change production runner behavior.

---

## Coordination Notes

- Both tasks should be designed to feed directly into Instance 1's diagnosis work.
- Share findings in the `docs/experiments/` folder so they are easy for the primary track to consume.
- If either instance discovers something that suggests a code change (even temporary), surface it as a recommendation rather than making the change yourself.
- Primary instance will integrate findings and decide on the next collection window parameters.

Last updated: 2026-05-30
