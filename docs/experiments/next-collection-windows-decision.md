# Next Collection Windows – Decision

**Date**: 2026-05-30  
**Source**: `next-collection-windows-proposal.md` (follow-up after current 12k-step max-visibility run)  
**Context**: We have strong historical Batch 2 reference data (including two high-vol Feb windows) and clear evidence from the regime contrast work that expected-move / shadow output quality is dramatically higher outside the current low-ATR low_vol_ranging regime.

## Decision

**Run Window 1 first.**

**Recommended configuration**:
- **Window**: Feb 25–28 2026 high-signal period (primary) + early Feb 4–7 peak-ATR slice (secondary / back-to-back if time allows).
- **Length**: **9,000 steps** (midpoint of the 8–10k proposal range).
- **Mode**: Full `--max-visibility` aggressive parameters + `_diagnostic_bypass_regime_disabling`.
- **Why first**: Highest learning-per-step by a wide margin. The reference data already exists and shows 57%–3× larger expected moves and far richer regime variety than anything in the recent low-vol data.

## Window Comparison & Recommended Step Counts

| Priority | Window | Target Period(s) | Recommended Steps | Expected Edge over Current Low-Vol Runs | Reference Data Available |
|----------|--------|------------------|-------------------|-----------------------------------------|--------------------------|
| **1 (Do first)** | High-Signal Historical (Highest ROI) | Feb 25–28 2026 + early Feb 4–7 (peak ATR) | **9,000** | 1.6–3.0× larger median expected moves; more trending/high-vol_chaos labels; strongest chance of seeing conviction filter and shadow exits differentiate | Yes – two full Batch 2 parquets (`batch2_reference_high_signal_feb2026.parquet`, `batch2_reference_high_vol_feb2026_early.parquet`) |
| 2 | Elevated ATR (within current regime) | Recent slices in upper tail of low_vol_ranging ATR distribution | 7,000 | ~30–60% larger expected moves than bottom-decile current data; cheap to run | Partial (can be generated on demand) |
| 3 | Mixed / Transition (Robustness) | Any clear low_vol_ranging ↔ bear_trend / high_vol_chaos transition | 6,000 | Tests coherence of A+B logic across boundaries | Low (would require targeted generation) |

## Rationale for These Exact Counts
- 9,000 steps on Window 1 gives substantial A+B event volume while remaining practical for a focused overnight or weekend run.
- Lower counts on Windows 2/3 reflect diminishing returns once we have the high-signal contrast data.
- After the first high-signal run + rapid Health Check (see `experiment-1-analysis-plan.md` "Experiment 1 Health Check" template), we will have hard numbers to decide whether Window 2, Window 3, or a conviction-threshold variant of Window 1 is the best use of the next block of runtime.

## Parameter & Variant Guidance
- Primary parameter set: "Aggressive but Reasonable" from `recommended-max-visibility-collection-parameters.md` (or the even more relaxed max-volume variant in `scripts/max_visibility_collection_overrides.py` if raw signal volume is still disappointing).
- **Strongly recommended variant**: On the high-signal Feb window, run one leg at conviction threshold **0.50** (vs default ~0.42–0.45) to measure sensitivity. A second leg at 0.40 is optional for paper-only comparison.
- All changes are temporary collection-only flags.

## Immediate Execution Sequence
1. Complete current 12k-step low-vol max-visibility run.
2. Produce "Experiment 1 Health Check" memo (exact template in `experiment-1-analysis-plan.md`) within 60 minutes of completion.
3. Launch **Window 1** (9,000 steps on Feb high-signal slice(s)).
4. Produce new Health Check + Tier 1 analysis immediately on landing.
5. Decide Window 2 vs 3 (or parameter tweak on Window 1) based on the actual divergence numbers.

## Success Criteria (from proposal)
- At least one window produces significantly higher raw divergence in exit diagnostics and conviction scores than the current low-vol data.
- Clear evidence on whether A+B logic is more or less useful in higher-signal regimes.
- Enough data for a confident recommendation on the next phase of Experiment 1.

## Supporting Instance A / Historical Assets
- `data/shadow_reference/batch2_reference_high_signal_feb2026.parquet`
- `data/shadow_reference/batch2_reference_high_vol_feb2026_early.parquet` (strongest contrast: ~3× moves)
- `docs/experiments/historical-regime-contrast-shadow-behavior.md` (quantitative tables)
- `docs/experiments/hand-off-task-instance-a-phase2.md` (completed)

---

**Owner**: Primary track (Instance 1)  
**Review trigger**: Completion of current 12k-step run + its Health Check memo.

*This decision supersedes the open ranges in `next-collection-windows-proposal.md` and should be updated after the first high-signal Health Check.*