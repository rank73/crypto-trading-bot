# Next Collection Windows Proposal (Post First Long Run)

**Date**: 2026-05-30  
**Context**: Current 12k-step max-visibility replay run is in progress. This document proposes the logical follow-up collection targets to maximize learning for Experiment 1 (A+B) and the broader integration effort.

## Guiding Principle

We currently have heavy coverage in the recent low-vol regime. To get high-signal A+B data quickly, we should deliberately target periods where the shadow produces richer, more differentiated outputs (larger expected moves, more regime variety, stronger conviction signal).

## Proposed Next 3 Collection Windows

### Window 1 – High-Signal Historical Period (Highest Priority)
- **Target**: Feb 25–28 2026 window (or the early Feb high-vol slice already generated in Instance 2).
- **Rationale**: This period showed ~57%+ larger expected moves and more trending regime samples compared to the current low-vol dominant data. It is the single best "contrast" dataset we have.
- **Suggested Run**: 8,000–10,000 steps, 500-candle windows, `--max-visibility`.
- **Expected Value**: Much richer divergence data for both Experiment A (exits) and B (conviction). Best chance of seeing the conviction filter and shadow exits actually move the needle.

### Window 2 – Recent Data with Elevated ATR (Even if Still Labeled Low Vol)
- **Target**: Recent slices where ATR is in the upper part of the current low_vol_ranging distribution.
- **Rationale**: From the regime contrast work, even within the same regime label, higher absolute ATR produces meaningfully larger expected moves. This is a cheap way to get "better" data from the current market regime without waiting for a full regime shift.
- **Suggested Run**: 6,000–8,000 steps.

### Window 3 – Mixed / Transition Period (for Robustness)
- **Target**: A window that includes clear transitions between low_vol_ranging ↔ bear_trend or high_vol_chaos (if available in the 2025–2026 data).
- **Rationale**: Tests whether our current A+B logic behaves coherently across regime boundaries — important for any future live use.
- **Suggested Run**: 5,000–7,000 steps.

## Recommended Sequence

1. **Window 1 first** (highest learning per step).
2. Run a quick health check on the data as soon as it lands (using the exact "Experiment 1 Health Check" memo format defined in `experiment-1-analysis-plan.md`).
3. Decide between Window 2 and Window 3 (or a parameter variation of Window 1) based on what the first high-signal run reveals.

## Parameter Variations to Consider

- One run with a slightly higher conviction threshold (e.g. 0.50) on a high-signal window to see sensitivity.
- One run with a lower threshold (0.40) for comparison (paper-only, obviously).

## Success Criteria for This Set of Runs

- At least one window that produces significantly higher raw divergence in both exit diagnostics and conviction scores than the current low-vol dominant data.
- Clear evidence on whether the current implementation of A+B is more or less useful in higher-signal regimes.
- Enough data to make a confident recommendation on the next phase of Experiment 1 (expand, refine, or pivot).

---

*This proposal should be updated after the current 12k-step run finishes and we have initial analysis results (see `experiment-1-analysis-plan.md` for the detailed Tier 1 analysis framework and required "Health Check" memo format).*

**Decision taken**: See `next-collection-windows-decision.md` for the finalized order, exact recommended step counts (Window 1 at 9,000 steps first), and execution sequence.
