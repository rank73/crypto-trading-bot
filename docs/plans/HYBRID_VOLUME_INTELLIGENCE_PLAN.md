# Hybrid Volume + Intelligence Layer Integration Plan
**Date**: 2026-06-01  
**Status**: Draft for review  
**Owner**: Grok (with user direction)  
**Related**: Hybrid Philosophy (Legacy Core + Rich State as Soft Intelligence Layer), Volume-First then Prune methodology, Lessons 7-11, 60-day success metric

---

## 1. Executive Summary

After months of increasing complexity yielding near-zero activity in dominant regimes (bear_chop / low_vol_ranging), we have diagnosed and mitigated several root causes of the volume ceiling in the legacy multi-strategy core.

We have now established reliable **high-volume baselines** using a permissive legacy engine:
- 60-day window: 89 closed trades (74 in bear_chop + low_vol_ranging)
- 180-day window: 411 closed trades (278 in bear_chop + low_vol_ranging)

Combined with full rich per-candle labeling (`backtest_detailed_export: true`).

The core thesis of this plan is the **Hybrid Philosophy** previously articulated by the user:

> **Core Engine** = Legacy / Multi-Strategy system (for natural frequency and volume)  
> **Intelligence Layer** = Rich per-candle state + HMM + quality components (for soft scoring, regime-aware adaptation, risk management, and pruning — **not** hard bouncers)

This document provides a concrete, phased integration plan to move from "raw high volume" to "controlled, high-quality volume with soft intelligence" while preserving the ability to generate "way too many trades" for data-driven pruning.

---

## 2. Current State (June 2026)

### Achievements
- Fixed critical regime mapping bugs (vectorized_runner.py + strategy_runners.py) that prevented regime_adaptive_params from applying to the correct regimes.
- Identified and mitigated hidden throttles (concurrent positions config loading, cooldown/confidence key wiring).
- Created reproducible high-volume configurations:
  - `max_volume.yaml` — maximum permissive legacy
  - `max_volume_pruned.yaml` — first targeted hard prune (stochastic/stochrsi removed from low_vol_ranging)
- Produced rich labeled datasets (500+ trades across two windows with entry_context, regimes, strategies).
- Initial combined analysis completed (`logs/volume_baseline_combined_analysis.md`).
- Skeleton Intelligence Layer created (`trading_bot/strategies/helpers/intelligence_layer.py`).
- Experiment runner updated to support volume variants cleanly.

### Key Insights from Baselines
- Stochastic is the dominant volume generator **and** the dominant damage source inside `low_vol_ranging` (71-83% SL rates).
- `bear_chop` is more resilient.
- Cheap entry quality proxies (adverse momentum, prior return) remain weak even in permissive conditions.
- Volume can be generated; the challenge is now disciplined, state-informed pruning and soft selection.

---

## 3. Core Philosophy & Principles

1. **Volume First, Then Prune**  
   Generate high-volume permissive runs using the legacy core. Use rich labels to characterize damage. Selectively keep high-quality subsets.

2. **Hard Filters are a Last Resort**  
   Prefer soft adjustments (confidence modulation, dynamic sizing, regime-strategy preference scores) over hard blacklists, whitelists, or vetoes.

3. **Rich State as Intelligence, Not Another Gate**  
   HMM regime, market_quality_score, hypothetical RR, trajectory, entry_context, etc., should primarily drive scoring and adaptation, not new hard thresholds.

4. **Preserve the Ability to Make "Way Too Many Trades"**  
   The research platform must always be able to produce high-volume baselines for comparison.

5. **Data-Driven Governance**  
   Any new hard rule or gate must be justified by evidence that soft/intelligence versions were insufficient on real rich artifacts.

---

## 4. High-Level Architecture

```
Legacy Multi-Strategy Core (vectorized_runner + strategies)
          │
          ▼ (high volume, regime-aware params, all strategies enabled)
Rich Labeling (HMM per-candle + entry_context + quality fields via detailed_export)
          │
          ▼
Intelligence Layer (soft)
   - Regime + Strategy heuristics / models
   - Entry quality scoring
   - Dynamic confidence / size multipliers
   - Regime-strategy preference
          │
          ▼
Risk & Execution Layer (still mostly legacy)
          │
          ▼
Pruning / Selection (post-facto on labeled data or live soft filters)
```

---

## 5. Phased Roadmap

### Phase 1: Foundation & Characterization (Current – 1 week)
**Goal**: Solidify baselines and extract maximum insight from existing data.

- Expand combined analysis into a formal "Volume Baseline Report" with governance-ready tables (regime × strategy × exit_reason, R-multiple distributions, entry quality slices).
- Run `max_volume_pruned` on full 180d window.
- Update experiment harness (`run_hybrid_excursion.py`) with clear MV / MVP support and automated summary tables.
- Clean up and document current config variants and backtester changes.
- Deliverable: `docs/plans/HYBRID_VOLUME_INTELLIGENCE_PLAN.md` (this document) + updated analysis report + 180d pruned artifacts.

**Success Criteria**: 180d pruned results available + clear "damage profile" documented for low_vol_ranging.

### Phase 2: Targeted Pruning Experiments (1–2 weeks)
**Goal**: Systematically reduce damage while preserving volume.

- Define and test 3–5 additional cheap pruning rules (e.g., minimum swing for retracement, strategy-specific regime penalties, simple R-multiple gates at entry).
- Run ablation matrix on 60d + one 90d window.
- Measure against hard 60-day metric components (trade count in bad regimes, SL rate, expectancy).
- Produce "Pruned Volume Baseline" (target: 250–350 high-quality trades on 180d equivalent).

**Success Criteria**: Demonstrable improvement in expectancy/SL rate in low_vol_ranging with <30% volume loss vs raw max_volume.

### Phase 3: Intelligence Layer Development & Integration (2–4 weeks)
**Goal**: Move from hard prunes to soft, learned/adaptive behavior.

- Evolve `intelligence_layer.py`:
  - Add proper configuration surface.
  - Implement richer models (simple logistic regression or rules on regime + strategy + entry_context + any available quality fields).
  - Support live soft filtering vs pure post-hoc scoring.
- Wire the layer into `vectorized_backtester.py` and (optionally) paper trading path with a clean config flag (`intelligence_layer.enabled`).
- Create evaluation harness that compares:
  - Raw Max Volume
  - Pruned Volume
  - Pruned + Intelligence Layer
- Run controlled experiments on 60d/90d windows with full rich export.

**Success Criteria**: Intelligence Layer version shows better risk-adjusted metrics than hard-pruned version on held-out windows, while maintaining meaningful bad-regime participation.

### Phase 4: Full Loop Validation & Metric Closure (Ongoing)
**Goal**: Prove the end-to-end system meets the 60-day success criteria.

- Execute the complete pipeline (permissive legacy → rich labeling → pruning + soft intelligence) on multiple 60d and 90d windows.
- Produce formal reports against the hard metric:
  - ≥25 trades/60d with meaningful bear_chop + low_vol_ranging participation
  - SL rate ≤52%
  - Positive expectancy / PF >1.0 on 90d+
- Iterate until criteria are met or the approach is revised.

**Success Criteria**: Consistent achievement of the 60-day metric with controlled risk.

### Phase 5: Operationalization & Governance (Parallel from Phase 3)
- Make volume + pruning + intelligence variants first-class in the experiment runner and backtester.
- Add lightweight "Philosophy Coherence" checks (no new hard gates without soft alternative evidence).
- Integrate with existing Guardian / lessons process.
- Document patterns for future work (e.g., "how to add a new soft feature to the Intelligence Layer").

---

## 6. Key Deliverables & Artifacts

| Artifact | Location | Owner |
|----------|----------|-------|
| Combined Volume Baseline Report | `logs/volume_baseline_combined_analysis.md` + expanded version | Analysis |
| Pruned Volume Baselines | `logs/volume_baseline_pruned/` | Experiments |
| Intelligence Layer Module | `trading_bot/strategies/helpers/intelligence_layer.py` | Core |
| Experiment Runner Enhancements | `scripts/experiments/run_hybrid_excursion.py` | Harness |
| Backtester Integration | `trading_bot/vectorized_backtester.py` (toggle) | Integration |
| This Plan | `docs/plans/HYBRID_VOLUME_INTELLIGENCE_PLAN.md` | Planning |
| Updated Experiment Index | `docs/experiments/00_index.md` | Documentation |

---

## 7. Success Metrics

Primary (hard):
- Achievement of the documented 60-day metric on multiple windows.

Secondary (diagnostic):
- Volume in bear_chop + low_vol_ranging as % of total trades.
- SL rate and expectancy in low_vol_ranging.
- "Cost of pruning" (volume lost vs quality gained).
- Adoption of soft vs hard mechanisms over time.

---

## 8. Risks & Guardrails

- **Risk**: Re-introducing complexity too quickly via the Intelligence Layer.  
  **Guardrail**: Every new feature in the layer must have a corresponding ablation showing value on real labeled data.

- **Risk**: Treating the current pruning rules as permanent.  
  **Guardrail**: All hard prunes should have a documented soft equivalent target.

- **Risk**: Losing the ability to generate high-volume baselines.  
  **Guardrail**: Max-volume and lightly-pruned variants must always remain runnable and part of the comparison matrix.

---

## 9. Immediate Next Actions (Prioritized)

1. **Today / Tomorrow**
   - Expand the combined analysis report with additional slices (R-multiples, hold times, strategy-regime heatmaps).
   - Launch 180d `max_volume_pruned` run (background).

2. **This Week**
   - Wire basic `intelligence_layer.py` into the backtester with a config toggle.
   - Run first Intelligence Layer vs Pruned A/B on 60d data.

3. **Next 7–10 Days**
   - Define 2–3 additional pruning rules from the analysis.
   - Execute small ablation matrix.
   - Update this plan with Phase 1 completion status.

4. **Ongoing**
   - Maintain strict separation between "volume generation mode" and "production/research tuned mode".
   - Log all major decisions in `memory/philosophy-guardian-log.md` or equivalent.

---

**End of Plan**

This document should be treated as a living artifact. Update the phases and next actions after each major experiment cycle.

## 2026-06-02 Update (Post Unification + 2025 Expansion)
- Batch2 unification complete and canonical revisited (2026-06_unified).
- 60d rich re-generated with real Batch2.
- 60d/90d Layer validations with real rich + expanded tables run (60 trades on 90d, 28 on 60d with real rich).
- 2025 volume expanded: Jan + Feb-Mar (74 trades), all enriched with real rich.
- Tables: 574 trades / 23 buckets (full_real_2025_expanded), configs updated.
- Analyses confirm ongoing patterns (stochastic in low_vol SLs) while infrastructure for real features is live.

Phase 1/2 advancing strongly. Ready for larger slices and quality-bucket tables.
