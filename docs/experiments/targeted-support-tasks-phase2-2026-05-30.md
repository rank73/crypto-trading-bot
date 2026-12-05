# Targeted Support Tasks – Phase 2 (Post-Diagnosis, Pre-Max Visibility Window)

**Date**: 2026-05-30 (evening)  
**Context**: The primary diagnosis track has matured. We have clear evidence that the current ultra-low volatility regime is the dominant cause of raw signal starvation (especially for MA and RSI). Instance 2 has delivered a high-quality historical Batch 2 reference dataset + utilities. Instance 3 has completed its narrow robustness charter.

We are now entering the next phase:
- Prepare for one focused **Maximum Visibility** paper collection window.
- Deeply exploit the historical reference data.
- Build the comparison/analysis pipelines so insights can be generated quickly once more paper volume arrives.

The other two instances should now be given **narrow, high-ROI, output-focused tasks** for this phase.

---

## Task 1: Deep Historical Regime Contrast Using Instance 2 Reference Data (Highest Value)

**Assigned to**: The instance best positioned to work with the reference dataset (likely the original Instance 2 owner or the one with strong backtester/analysis skills).

**Objective**: Produce a clear, quantitative comparison of Batch 2 shadow behavior (expected moves, conviction, exit quality, etc.) in the current low-volatility regime versus higher-volatility/higher-signal historical regimes.

**Strict Scope**:
- Primary data source: The existing Batch 2 historical reference dataset (`data/shadow_reference/`).
- If needed, run a small number of targeted additional backtests on other historical windows known to have better signal output or higher volatility.
- Focus on:
  - Distribution of `exit_expected_move_1x_atr` and `exit_expected_move_2x_atr`
  - Composite conviction scores
  - Recommended exit quality / risk-reward characteristics
  - Any other high-signal Batch 2 fields
- Break down by regime (low_vol_ranging vs medium/high vol regimes, etc.).
- Keep the output concise and decision-oriented.

**Deliverables** (aim for 1–2 sessions):
- `docs/experiments/historical-regime-contrast-shadow-behavior.md`
- Supporting tables or extracts from the reference data.
- Clear answer to: “How does shadow output (especially expected moves and conviction) compress or expand between the current low-vol regime and higher-vol historical regimes?”

**Why this is high value right now**:
- Directly informs whether the current low-signal environment is unusual.
- Provides critical context for interpreting any future paper A+B events.
- Feeds the analysis phase immediately.

---

## Task 2: Build Comparison & Enrichment Pipelines (Highest Practical ROI for Speed)

**Assigned to**: The instance focused on analysis tooling / infrastructure (aligns with previous Instance 4 charter work).

**Objective**: Build the actual reusable tools that allow Instance 1 to rapidly turn paper experiment events + historical reference data into analysis-ready insights.

**Strict Scope**:
- Build on the lightweight utilities already started (`reference_utils.py`, `enrich_events_with_reference()`, baseline stats, etc.).
- Focus on:
  - Robust timestamp alignment / enrichment between paper events and the reference dataset.
  - Clean comparators (e.g., “paper conviction vs historical baseline by regime”).
  - Simple exporters or views that combine live paper A+B events with historical shadow contexts.
  - Any lightweight statistical summaries that make the reference data immediately usable.
- Keep everything lightweight and non-intrusive.

**Deliverables**:
- Updated / expanded utilities in `scripts/` (especially anything under `reference_utils.py` or new comparison scripts).
- A short “How to Use” guide or notebook example showing end-to-end enrichment + basic comparison.
- Any quick-win dashboards or summary outputs that can be run on the first rich paper collection window.

**Why this is high value right now**:
- When Instance 1 runs the Maximum Visibility collection window, we want to be able to generate insights in hours, not days.
- This removes friction between data generation and analysis.

---

## Coordination Notes

- Both tasks are deliberately scoped to produce concrete artifacts that directly accelerate the primary track.
- All work must remain non-interfering (no changes to live execution paths or collection scripts unless explicitly requested by Instance 1).
- Primary outputs should live in `docs/experiments/` with clear links back to the reference data in `data/shadow_reference/`.
- Instance 1 will integrate these outputs when planning and executing the next collection window and the subsequent analysis phase.

**These two tasks represent the current highest-leverage use of the other two instances** while Instance 1 drives the Maximum Visibility collection window and begins serious comparison work.

---

## Optional / Stretch (only if capacity)

- One instance could begin preparing the exact parameter set and script overrides for the “Maximum Visibility” collection window (based on the “What Would It Take” quantification already done). This would be Task 2 in the previous wave, now potentially re-assigned if helpful.

Last updated: 2026-05-30
