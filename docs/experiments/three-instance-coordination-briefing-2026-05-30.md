# Three-Instance (Now Four) Coordination Briefing
**Date**: 2026-05-30 (evening update)  
**Purpose**: Single source of truth for what all active instances are working on in the A+B Paper Diagnostic phase.

---

## Current Active Instances & Division of Labor

| Instance | Primary Focus | Status | Key Deliverables So Far | Next Recommended Focus |
|----------|---------------|--------|-------------------------|------------------------|
| **Instance 1 (Primary)** | Paper data collection + central analysis (Option 1) | Active | - Dedicated collection script<br>- Diagnostic instrumentation in strategy_manager<br>- Initial analysis script (`analyze_ab_experiment_logs.py`)<br>- Status & planning docs | 1. Review new [DIAG] logs from latest runs<br>2. Decide on next collection window (longer run vs stronger temp relaxation)<br>3. Begin joining with Instance 2 reference data |
| **Instance 2** | Historical Batch 2 Reference Datasets + Phase 2 Regime Contrast | Complete + Phase 2 Task 1 Delivered | Core: 2,295 records extended recent + **new high-signal Feb 2026 reference** (382 recs). Full baselines + utils. **Phase 2 Task 1**: Deep regime/ATR contrast report (`historical-regime-contrast-shadow-behavior.md`) showing ~57% expected-move expansion in higher-vol window vs recent low-vol. | Dataset + contrast analysis ready for Instance 1. New Feb high-signal parquet available for higher-vol comparisons. |
| **Instance 3** | Narrow Robustness (only the 3 active Batch 2 functions) | **Completed** | Hardening + tests for `compute_batch2_exit_context`, `market_context`, `composite_conviction` focused on paper call patterns (tiny DFs, unknown regime, etc.) | Monitor for any follow-up requests from Instance 1 once more paper data is analyzed |
| **Instance 4** | Analysis Tooling & Comparators | Starting | Charter created. Focus on reusable joiners/comparators between live `experiment_ab` events and Instance 2 historical reference data | Build `compare_reference_to_paper.py` (timestamp alignment + enrichment) and richer summarizers |

---

## Are We Up to Date?

**Yes** — as of this evening (Phase 2 update):

- All charters, briefings, and `parallel-work-charters.md` + main todo kept in sync.
- Instance 2 has completed **Phase 2 Task 1** (Deep Historical Regime Contrast) on top of prior reference dataset work: new high-signal Feb reference + expanded analysis report quantifying 57% expected-move expansion and conviction dynamics.
- **Instance A** has completed its Phase 2 hand-off (identical scope to the above contrast work): hand-off marked complete with full artifacts and findings.
- Instance 3 has marked its work complete in the todo and charters.
- Instance 4 charter exists and is scoped cleanly.
- Instance 1 (this session) has added visibility instrumentation and analysis tooling.

**Minor observation**: The live paper signal volume is still the main limiter on how much high-value diagnostic data Instance 1 is generating. This is the current bottleneck for the whole effort.

---

## Recommended Alignment for the Next 24–48 Hours

**Instance 1 (Primary)** should continue owning:
- Planning and executing the focused **Maximum Visibility** collection window (see `max_visibility_collection_overrides.py` and updated status in `a-plus-b-collection-status.md`).
- Integrating the Phase 2 support tasks from the other instances (see `targeted-support-tasks-phase2-2026-05-30.md`).
- Beginning serious comparison work using Instance 2 reference data + the new utilities.

**Other Instance A** (Deep Regime Contrast):
- See dedicated hand-off: `docs/experiments/hand-off-task-instance-a-phase2.md`
- **Status**: Completed 2026-05-30.
- Deliverables: `batch2_reference_high_signal_feb2026.parquet` (382 recs) + expanded `historical-regime-contrast-shadow-behavior.md` with +57% expected-move expansion finding between recent low-vol and higher-vol Feb window (even inside `low_vol_ranging`).
- Ready for Instance 1 to use when contextualizing upcoming Maximum Visibility paper data.

**Other Instance B** (Analysis Pipelines):
- See dedicated hand-off: `docs/experiments/hand-off-task-instance-b-phase2.md`
- Focus: Building the practical enrichment and comparison tooling so Instance 1 can analyze paper events against the reference data very quickly.

Both tasks are narrow, high-ROI, and designed to accelerate the primary track during the Maximum Visibility collection window phase.

---

## Open Questions for the Group

1. Does anyone need a re-scoped charter or new constraints?
2. Should we add a lightweight daily stand-up format (e.g., one paragraph update in this file or TITUS_LOG each day)?
3. Is there appetite for a short "what we learned so far" synthesis once Instance 1 has reviewed the latest collection + DIAG logs?

---

**This document is intended to be the single place the group refers to when asking "what is everyone working on right now?"**

Last updated: 2026-05-30

---

## Instance B Progress (Runner Internal Bottleneck Analysis)

**Initial Finding (2026-05-30)**:
- Even with extremely lenient parameters, MA Crossover produces **zero signals** across large recent windows when run through the current vectorized infrastructure.
- HMM regime distribution on the last 30 days of data:
  - Regime 2.0 (high_vol_chaos): ~31%
  - Regime 0.0 (bear_chop): ~28%
  - These two regimes together dominate.
- Per the mapping in `vectorized_runner.py`, regimes 0 and 2 map to configurations that heavily restrict or disable trend-following strategies (MA, MACD, etc.) via `regime_strategy_allocation`.

**Conclusion so far**: The primary internal bottleneck appears to be **regime-based strategy disabling** at the runner level, not (or not only) the per-strategy thresholds inside MA/RSI/MACD functions.

Diagnostic scripts are being built in `scripts/diagnosis/` to quantify this precisely.

See `docs/experiments/runner-internal-bottlenecks.md` for details. (evening)

---

## Instance B Latest Update (2026-05-30)

**MA Bottleneck Diagnostic Run** (lenient parameters):
- Recent 30d: **97.06%** of bars rejected at "no_crossover" stage.
- Earlier period: **97.08%** rejected at same stage.
- The min_crossover_pct threshold is barely relevant — the market simply isn't producing clean MA crossovers.

---

## Phase 2 Instance 2 Delivery (2026-05-30 evening)

**Task 1 Complete**: "Deep Historical Regime Contrast Using Instance 2 Reference Data"

- Generated `data/shadow_reference/batch2_reference_high_signal_feb2026.parquet` (382 records, full current Batch 2 schema for Feb 25-28 higher-vol window).
- As Instance A (parallel hand-off for identical scope): autonomously added even stronger contrast slice `batch2_reference_high_vol_feb2026_early.parquet` (early Feb peak-ATR days) showing ~3× expected moves (median 118) + rich trending regime mix.
- Expanded `docs/experiments/historical-regime-contrast-shadow-behavior.md` with the core +57% (and now stronger 3×) findings.
- All coordination docs (this briefing, Instance 2 charter, parallel-work-charters, main todo) updated.
- Zero interference with Instance 1 collection or Instance 3 robustness work.

This gives Instance 1 concrete ground-truth numbers on how much the current regime compresses shadow outputs (expected moves / edge) relative to higher-signal historical conditions.

**Combined with regime data**: Regimes 0 + 2 (which restrict MA) dominate recent conditions (~59%).

**Current working hypothesis for Instance 1**: The biggest lever for increasing raw signal volume is relaxing regime-based strategy disabling in the vectorized runner for the dominant current regimes.

See `docs/experiments/runner-internal-bottlenecks.md` for full quantified breakdown.

---

## Instance 2 Update (Task 2 – Regime Contrast) — 2026-05-30

**Task 2 Completed**:
- Deliverable: `docs/experiments/historical-regime-contrast-shadow-behavior.md`
- Used the extended reference dataset (2,295 records).
- Compared low_vol_ranging (dominant) vs bear_trend / medium_weak_trend samples.
- Key observation: Expected moves 2.5–3.3× larger in higher-vol/trending regimes (small sample caveat noted).
- Supporting utilities and baselines now available for Instance 1.

**Current Status**: Instance 2 reference work is in excellent shape for the primary diagnosis phase.
