# Proposal: First Controlled Integration Experiments (Post Batch 2)

**Date**: 2026-05-29
**Context**: After completion of Batch 2 (Exit Intelligence + Market Context) in the parallel shadow path.
**User Directive**: Option A — Finish Batch 2 + validation, then propose concrete next steps for integration.

## Goal

Move from "shadow as rich diagnostic observer" to "shadow as reference for controlled experiments in the real paper path", while maintaining very high safety.

## Why Now

- We have proven the shadow can compute high-quality exit context, market context, conviction, regime stability, and sizing diagnostics safely.
- Continuing to only enrich the shadow risks building a sophisticated parallel system without closing the loop on actual paper trading capability.
- The original plan's intent was to use the shadow as a development/validation tool, not as a permanent separate system.

## Proposed First Small Experiments (Low Risk, High Learning)

### Experiment 1: Shadow Exit Comparison Logging (Paper Only)
- In paper mode, run the shadow's `_compute_exit_context` (or a lightweight version) on every bar for open positions.
- Log side-by-side:
  - Real RiskManager exit levels (current SL/TP)
  - Shadow-recommended exit levels (ATR-based when available, regime-adjusted)
- Do **not** act on shadow exits yet.
- Goal: Quantify how often and by how much the shadow would differ from current exits. Surface in logs + rich artifacts.

**Risk**: Extremely low (logging only).
**Value**: Immediate visibility into whether the validated exit logic is meaningfully different/better.

### Experiment 2: Shadow Conviction as Optional Paper Filter
- Add a config flag (e.g., `PAPER_SHADOW_CONVICTION_FILTER`).
- When enabled in paper mode only: After StrategyManager produces signals, run a lightweight shadow conviction calculation.
- Drop or down-weight signals where shadow conviction is below a configurable threshold (e.g., 0.45).
- Log what was filtered and why.
- Goal: Test whether the conviction heuristic (which incorporates exit quality, regime stability, volatility state) can improve signal quality in practice.

**Risk**: Low (paper only, reversible via config, can start very conservative).
**Value**: First real use of shadow-derived intelligence in the decision pipeline.

### Experiment 3: Shadow Sizing Diagnostic Overlay (Diagnostic Only)
- When opening positions in paper, compute what the shadow's `_compute_sizing_context` would recommend for that signal.
- Store it in the position metadata or rich logs (do not change actual position size yet).
- Goal: Compare shadow-recommended size vs actual RiskManager size across regimes.

**Risk**: None (purely observational at first).

## Recommended Approach & Guardrails

- All experiments start in **paper mode only**.
- New behavior behind feature flags (easy to disable).
- Heavy use of the existing rich observability hook so we can analyze experiments with the same tools.
- Define clear "what success looks like" before starting each experiment (e.g., "shadow exits are >15% wider than current in high_vol_chaos 60% of the time").
- After each experiment, do a short review + decide whether to:
  a) Expand it,
  b) Refine it,
  c) Deprecate it, or
  d) Promote a version of it toward live (with even more gates).

## Suggested First Experiment to Run

**Experiment 1 (Exit Comparison Logging)** is recommended as the very first one because:
- It directly uses the most mature part of Batch 2 (exit context).
- It has zero chance of changing behavior.
- It will quickly generate rich comparative data.

## Open Questions for Discussion

- Which experiment should we tackle first?
- What thresholds or logging granularity feel right for the first trial?
- How long should we run the first experiment before reviewing?

## Next Step (if approved)

1. Pick the first experiment.
2. Implement it with minimal, well-isolated code changes behind a paper-only flag.
3. Run it during normal paper validation sessions.
4. Analyze results using the existing artifact + analysis tools.

---

This proposal keeps the safety culture while starting to close the gap between the rich shadow diagnostics and actual paper trading behavior.
