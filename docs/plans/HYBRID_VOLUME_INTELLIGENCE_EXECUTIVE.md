# Hybrid Volume + Intelligence Layer — Executive One-Pager

**Date**: 2026-06-01 | **Status**: Active Direction

## Core Thesis (Hybrid Philosophy)
- **Legacy Core** = High-volume engine (permissive multi-strategy with regime-adaptive params).
- **Intelligence Layer** = Rich per-candle state + HMM used for **soft** scoring, sizing, and selection — **never** new hard bouncers.
- Process: Generate “way too many trades” → Label richly → Characterize damage → Prune intelligently → Apply soft intelligence.

## Current Achievements (as of 2026-06-01)
- Fixed regime mapping bugs and hidden throttles that were silently killing volume in bear_chop / low_vol_ranging.
- Delivered strong volume baselines:
  - 60d: **89 trades** (74 in bear_chop + low_vol_ranging)
  - 180d: **411 trades** (278 in bear_chop + low_vol_ranging)
- First targeted prune created (`max_volume_pruned.yaml` — removes stochastic from low_vol_ranging).
- Intelligence Layer skeleton live (`intelligence_layer.py`).
- Combined analysis shows clear signal: Stochastic is the dominant damage source inside low_vol_ranging.

## 5-Phase Roadmap
1. **Foundation & Characterization** (now) — Solidify baselines, expand analysis, run 180d pruned variant.
2. **Targeted Pruning Experiments** — Systematic ablation of cheap rules; produce “Pruned Volume Baseline”.
3. **Intelligence Layer Development** — Wire soft scorer into backtester; compare Raw vs Pruned vs Pruned+Layer.
4. **Full Loop Validation** — Hit the hard 60-day metric (≥25 trades/60d with bad-regime participation, SL ≤52%, positive expectancy).
5. **Operationalize & Govern** — Clean harness, philosophy guardrails, no new hard gates without soft evidence.

## Immediate Next Actions (Prioritized)
**Today / Tomorrow**
- Expand combined analysis (R-multiples, hold times, heatmaps).
- Launch 180d `max_volume_pruned` run.

**This Week**
- Wire basic Intelligence Layer into backtester with config toggle.
- Run first Layer vs Pruned A/B on 60d.

**Next 7–10 Days**
- Define 2–3 more pruning rules from data.
- Small ablation matrix.
- Update plan with Phase 1 status.

## Success Metric (Hard)
≥25 trades / 60d window with meaningful bear_chop + low_vol_ranging participation, SL rate ≤52%, and positive expectancy on 90d+.

## Guardrails
- Volume generation modes must always remain runnable.
- Prefer soft adjustments over hard filters.
- Every new gate or rule requires evidence that soft alternatives failed on real labeled data.

**Full plan**: `docs/plans/HYBRID_VOLUME_INTELLIGENCE_PLAN.md`

## Long-Horizon Opportunity (June 2026 Update)

We have **over 6 years of 1-minute BTCUSDT data** (2020–2026), available as both yearly CSVs and a main historical parquet.

**Why this is a game-changer for the Intelligence Layer:**

- Current empirical tables are based on one ~60-day 2026 slice → high risk of regime-specific overfitting.
- With 5+ years we can build robust, cross-regime empirical tables covering:
  - Multiple bull runs
  - The 2022 bear market
  - 2024-2026 chop and trend periods
  - High-volatility events

**Recommended next research thrust:**
- Generate dense rich per-candle state (HMM + Batch 2 quality components + hypothetical RR) across 2024-2026 or full available history.
- Produce large-scale "historical volume simulations" or full enriched outcome datasets.
- Build high-quality, generalizable (hmm_label + strategy + quality_bucket) → soft multiplier tables.
- This will give the Intelligence Layer real statistical power and make it far more trustworthy when we eventually move it into paper (via Shadow mode) and live.

The infrastructure we built today (RichStateLookup, enrichment script, empirical table builder, data-driven Intelligence Layer) is already designed to scale to this multi-year regime.

This is the highest-leverage research direction available right now.

## 2026-06-02 Status (Real Batch2 + 2025 Expansion)
- Batch2 unification + canonical revisit complete.
- 60d rich real Batch2 generated and used in Layer run.
- 2025 volume: Jan+Feb-Mar (90 trades total enriched with real rich).
- Tables: 574 trades, 23 buckets (full_real_2025_expanded), configs point there + real rich.
- 90d Layer: 60 trades 46.7% WR 53.3% SL.
- Analysis: stochastic dominant in low_vol SLs (pruning/negative empirical target); Layer improves SL/WR vs raw.
- 60d with real rich run (same metrics pending quality-split tables).

Strong progress on data and real features foundation. Next: quality buckets in tables, larger 2025, full matrix.
