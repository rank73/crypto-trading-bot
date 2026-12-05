# Experiment Write-Up Template

**Use this template for every controlled experiment.**  
Copy this file, rename it with a clear experiment ID (e.g. `2026-06-03_regime_whitelist_relaxation.md`), and fill it out.

---

## 1. Experiment Metadata

- **Experiment ID**: (e.g. `REGIME-001`, `FILTERS-003`)
- **Date Run**: 
- **Author(s)**:
- **Windows Tested**:
  - Window 1: `YYYY-MM-DD` to `YYYY-MM-DD` (description)
  - Window 2: ...
- **Replay Command(s) Used**:
  ```bash
  python scripts/per_candle_replay.py \
    --data data/historical/BTCUSDT_1m.parquet \
    --start ... --end ... \
    --sample-every ... \
    --run-strategies --simulate-trades \
    --state-native-mode ... \
    ...
  ```
- **Related Documents**:
  - Link to handover, lessons, previous experiments, etc.

---

## 2. Objective

What question are we trying to answer?

Example:
> Quantify how much of the near-zero trade frequency is caused by the strict regime whitelist in StateNativeCore/Ranging.

---

## 3. Configuration Changes

List exactly what was changed from the baseline.

| Setting / Component              | Baseline Value          | Experiment Value          | Rationale |
|----------------------------------|-------------------------|---------------------------|---------|
| Regime whitelist                 | Strict (Core defaults)  | Removed / Highly permissive | Test impact of regime gate |
| conviction-leniency              | 1.0                     | 0.70                      | ... |
| per_candle filters for entry     | Enabled                 | Disabled                  | ... |
| SMC Phase 3 filters              | On                      | Off                       | ... |

---

## 4. Results

### Trade Frequency

| Window                  | Baseline Trades | Experiment Trades | Change | Notes |
|-------------------------|-----------------|-------------------|--------|-------|
| [Window name]           | 0               | 47                | +47    | Mostly in previously avoided regimes |
| [Window name]           | 6               | 38                | +32    | ... |

### Regime Distribution of New Trades

- List the regimes where the additional trades appeared.
- Compare to the overall regime distribution in the window.

### Entry Quality at Time of Entry

For the new trades, report key per-candle state metrics at entry:
- Average `market_quality_score`
- Distribution of hypothetical RR
- Quality component breakdown (if available)
- How many would have passed the original strict gates?

### Risk & Outcome Metrics (if simulated trades exist)

- SL hit rate
- Average PnL
- Max adverse excursion
- Holding period distribution
- Contribution to overall drawdown

---

## 5. Analysis

- What does this experiment tell us about the current philosophy?
- Which gates had the biggest impact?
- Were the additional trades "low quality noise" or did they have reasonable characteristics?
- Did management (or lack of it) make a big difference in outcomes?

Be specific and evidence-based. Use numbers from the artifacts.

---

## 4.5 Philosophy Coherence Check (MANDATORY per Philosophy Guardian charter)

**Required in every experiment write-up for the June 2026 philosophy shift campaign.**

- Does this experiment treat rich per-candle state fields (market_quality_score / mq, hypothetical RR, quality_components, trajectory / is_improving / is_deteriorating, regime) as inputs to *scoring / advisory / dynamic risk adjustment* (correct, new philosophy) **or** as (continued or new) hard vetoes / floors / whitelists / "if X < threshold: reject" (old philosophy)?
- If any hard gate on rich fields was added, retained, or tested: What controlled rich-artifact evidence (side-by-side advisory/scoring version + /analyze-export slices on replay or backtester exports) first proved that a continuous/advisory version was insufficient to protect quality?
- Has the vectorized backtester (the research platform) seen equivalent logic? (If not, claims are provisional.)
- Explicit statement: "This change [does / does not] require Guardian blessing under force-simplification authority."

**Evidence requirement**: Link to specific CSV/JSON slices or analyzer output showing the advisory version's behavior on the exact "would have been rejected" population.

---

## 4.6 Quantified "Fields Produced vs Acted On" Gap Analysis (MANDATORY)

**Core deliverable for Phase 0 baselines and all relaxation experiments. Quantifies the exact cost of bouncers.**

For each window and each arm (state-native, hybrid legacy, etc.):

- Total dense bars / records in window.
- % of bars with "good state" (e.g. mq >= 0.48 AND hyp RR >= 1.7 AND not is_deteriorating AND reasonable quality_components).
- Breakdown of good-state bars by regime (especially % in bear_chop + low_vol_ranging vs "favorable" whitelist members).
- "Cost of the bouncer" (primary): Number / % of good-state bars that would have passed all *other* gates (mq, hyp, trajectory, confirmation) but were rejected *solely* by regime whitelist (or other hard rich-field gates). This is the direct measurement enabling force-simplification.
- For each arm: Signal volume, trade count, and % of trades/signals that landed in bear_chop + low_vol_ranging (must show "meaningful participation" for hard metric).
- Comparison: How the hybrid weak-advisory legacy arm's "acted on" volume differs from current hard-gated legacy and from state-native.
- Tables preferred. Link to the exact per_candle_state.parquet / analyzer dashboard / backtest CSV used.

**Purpose**: Provides the ruthlessly quantified foundation for any decision to make regime (or mq/hyp/trajectory) advisory-only. Vague "more signals" is insufficient.

---

## 6. Conclusions & Implications

- Direct answer to the objective.
- What this means for the philosophy shift.
- Surprises or contradictions with prior assumptions.

---

## 7. Recommended Next Steps

- Specific follow-up experiments.
- Code changes that should be explored.
- Areas that need deeper analysis.

---

## 8. Artifacts & Reproducibility

- Full paths to the replay output directories.
- Key commands used.
- Any custom scripts or config overrides created.

---

**End of Template**

When writing up, be ruthless about honesty. If the extra trades were bad, say so. If removing a filter had little effect, document it clearly. The goal is understanding, not justification.

**2026-05-31 Update (Guardian-mandated for all shift campaign outputs)**: Sections 4.5 (Philosophy Coherence) and 4.6 (Quantified Fields Produced vs Acted On Gap) are now **non-negotiable**. They directly implement the campaign plan and Guardian charter (force-simplification on rich-state bouncers only after quantified cost evidence from rich artifacts + vectorized backtester visibility). See memory/philosophy-guardian-log.md (2026-05-31 GUARDIAN-001 decision) and tasks/todo.md (same review block) for the 9 mandates on Phase 0 execution.