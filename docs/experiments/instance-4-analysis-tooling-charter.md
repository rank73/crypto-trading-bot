# Instance 4 Charter: Analysis Tooling & Comparators (A+B Paper Diagnostic Phase)

**Role**: Parallel support instance — Analysis Acceleration Track  
**Date**: 2026-05-30  
**Status**: Starting  
**Primary Contact**: Main instance (Instance 1) running paper collection + analysis

---

## Objective

Build high-quality, reusable analysis tooling and comparison infrastructure focused on the A+B experiments (`experiment_ab_*.jsonl` format).

The goal is to dramatically accelerate the central analysis phase once the primary instance finishes collecting paper data. This includes:

- Clean joining between live paper experiment events and the historical "shadow ground truth" reference datasets (produced by Instance 2).
- Reusable summarizers, comparators, and exporters tailored to Experiment A (Exit Diagnostics) and Experiment B (Conviction Filter).
- Baseline statistics and context from historical reference data so the main analysis team has immediate grounding ("is this conviction value unusual in recent conditions?").

---

## Scope (Strict)

### Allowed
- Purely additive tooling and scripts (new files under `scripts/`, `tools/`, or similar).
- Readers, joiners, summarizers, and comparators that consume:
  - `experiment_ab_*.jsonl` files (live paper events)
  - Historical reference Parquet/JSONL datasets (from Instance 2 or future generations)
- Lightweight visualization helpers (matplotlib, seaborn, or small Streamlit/Gradio views) focused only on the two experiment types.
- Documentation and READMEs that make the outputs easy for the primary analysis phase to use.

### Explicitly Forbidden
- Any modification to `strategy_manager.py`, `risk_manager.py`, `main.py`, `experiment_logger.py`, or `shadow.py`.
- Changes to live paper behavior, logging schemas, or experiment configuration.
- Broad changes to `execution_helpers.py` (reserved for Instance 3's narrow robustness charter).
- Creating new experiment types or altering the A+B collection path.

---

## Specific Tasks (Prioritized)

1. **Core Join Infrastructure**
   - Build robust, reusable functions to align `experiment_ab_*.jsonl` events with historical reference data by timestamp (with configurable tolerance).
   - Support joining on regime where possible.
   - Handle the different schemas gracefully (live events are often aggregated or sampled; reference data is denser).

2. **Baseline Statistics from Reference Data**
   - Generate clean, regime-aware baseline distributions from the historical reference datasets (conviction, liquidation_risk_proxy, expected_move_*, atr_vol_state, etc.).
   - Output in both human-readable form and machine-consumable format (e.g., JSON or Parquet summaries).

3. **Reusable Summarizers & Comparators for A+B**
   - Extend/improve the existing `analyze_ab_experiment_logs.py` patterns.
   - Build dedicated comparators such as:
     - "For each paper signal in Experiment B, what was the historical shadow conviction and market context on that slice?"
     - "For Experiment A events, compare shadow-recommended exits (from reference) vs actual paper exits."
   - Focus on producing clear, analysis-ready tables and aggregates.

4. **Documentation & Usability**
   - Create or expand READMEs explaining how to use the new tooling with both live paper logs and historical reference data.
   - Provide example workflows for the primary analysis phase.

---

## Deliverables

- New or improved scripts under `scripts/` (e.g., `compare_reference_to_paper.py`, `build_reference_baselines.py`, enhanced analyzers).
- Reusable modules (e.g., under `tools/analysis/` or a dedicated package) for joining and comparison.
- Baseline statistical summaries derived from the current historical reference dataset.
- Clear documentation (READMEs + inline) so the main instance can pick up and use the outputs immediately.

---

## Success Criteria

- The primary analysis instance has ready-to-use tools that meaningfully speed up comparison between live paper A+B data and the historical shadow reference.
- All outputs are designed to be consumable without further heavy modification.
- Zero interference with live paper collection or the narrow robustness work (Instance 3).
- Documentation is sufficient for another person (or future Grok session) to continue or use the tooling.

---

## Coordination

- This work is explicitly listed as **Track C (Analysis Tooling)** in `docs/experiments/parallel-work-charters.md`.
- All tooling should be built to work with both the current historical reference data (Instance 2) and whatever live `experiment_ab_*.jsonl` files Instance 1 produces.
- Announce major deliverables in the parallel-work-charters.md or via TITUS_LOG so the primary instance knows what is available.

---

## References

- `docs/experiments/parallel-work-charters.md` (especially Track C)
- `docs/experiments/experiment-1-combined-exit-conviction-paper.md`
- `data/shadow_reference/` (historical Batch 2 reference datasets from Instance 2)
- Existing `scripts/analyze_ab_experiment_logs.py` (starting point / patterns to improve)
- `trading_bot/observability.py` and related logging (for understanding live event structure)

---

**Start when ready.** This track has high leverage for accelerating the central analysis phase while remaining completely non-interfering with the live collection and narrow robustness efforts.