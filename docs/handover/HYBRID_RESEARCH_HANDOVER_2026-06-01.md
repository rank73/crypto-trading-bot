# Handover Document: Hybrid Volume + Rich Per-Candle Intelligence Layer Research

**Date**: 2026-06-01  
**Prepared by**: Grok (lead research agent)  
**Audience**: New Grok instance, subagent team, or human team taking over the research thread  
**Project Root**: `.`

---

## 1. Executive Snapshot (Current State as of 2026-06-01)

### Core Achievement Today
We have successfully transitioned from a **hand-tuned heuristic Intelligence Layer** (fragile, regime-specific, painful to iterate) to the foundation of a **data-driven, empirical Intelligence Layer** powered by rich per-candle state generated across multiple market regimes using 5+ years of 1m historical data.

### Key Numbers
- **Rich per-candle state now available** across:
  - Full 2025 (H1 + H2 via two separate generations)
  - 2024 Mar–Aug (high-vol/interesting regime slice with good `high_vol_chaos` coverage)
  - Prior 2026 ~60d slice (original volume baseline window)
- **Merged multi-period rich corpus**: ~157k+ records (2025 H1 + 2026) + additional 2025 H2 + 2024 data ready for inclusion.
- **Empirical tables**: First multi-period aggregated tables built from enriched volume baselines (16 buckets from 124 rich-labeled trades; significantly better than single-slice 13-bucket version).
- **Intelligence Layer**: Refactored to prefer loading and using empirical tables for soft confidence/size adjustments, with reliability weighting and graceful fallbacks. No longer primarily hand-crafted heuristics.
- **Volume baselines achieved** (legacy multi-strategy core with fixes):
  - 60d: 89 trades (74 in bear_chop + low_vol_ranging)
  - 180d: 411 trades (278 in bear_chop + low_vol_ranging)
- First pruning experiment (`max_volume_pruned`) showed clear quality lift with moderate volume trade-off.

### Strategic Position
We are now in a **much stronger position** to build a generalizable, cross-regime soft Intelligence Layer that can eventually run in Shadow mode during paper trading and be promoted to influence real decisions. The "volume first, then intelligently dial back using rich state" philosophy has working infrastructure and growing data behind it.

---

## 2. Historical Background & Problem Statement

### The Long Painful Arc (Pre-2026-06)
- **Core chronic problem**: Extremely low trade frequency (especially in `bear_chop` and `low_vol_ranging` — the regimes that dominate recent bearish data).
- **Previous approach**: Heavy investment in rich per-candle StateNative machinery (market_quality_score, hypothetical RR, trajectory, quality components, confirmation, etc.) + increasingly sophisticated hard gates, whitelists, conviction filters, and regime restrictions inside `state_native*.py`.
- **Result**: Near-zero signals/trades in the exact regimes we needed participation in. Complexity increased dramatically while volume stayed near zero or got worse.
- **Key diagnostics** (Lessons 7–11 era, May 2026):
  - Downstream tweaks (SL widening, confidence floors, ATR, modest blacklist softening, Phase 3 SMC ablations) were largely neutral or marginal.
  - The binding constraint was **upstream in legacy strategy signal generation inside difficult regimes**.
  - Cheap entry-quality proxies (adverse momentum, prior return, volume) failed to explain most losing trades.
  - Stochastic was a dominant loser generator in `low_vol_ranging` and `bear_chop`.
- **Philosophy frustration**: Repeated statements from the user that "we are increasing complexity and getting nowhere" and that blind random picks might outperform the current system.

### The Critical Pivot (Late May 2026 onward)
- Explicit directive: **"Make way too many trades and then dial back"** using the rich tooling we had built.
- **Hybrid Philosophy** (user's clear articulation):
  - **Core Engine** = Legacy / Multi-Strategy system (for natural frequency and volume).
  - **Intelligence Layer** = Rich per-candle state + HMM + quality components used for **soft scoring, adaptation, and risk** — **not** as additional hard bouncers or vetoes.
- This required a deliberate shift away from further hardening gates on the rich state and toward using the legacy core to generate volume, then letting rich state act as intelligence on top of it.

---

## 3. Major Accomplishments — The Breakthrough Work (Especially 2026-06-01)

### 3.1 Diagnosis & Fixes to the Volume Engine
- Identified and fixed **regime mapping bugs** in `vectorized_runner.py` and strategy runners (stale `map_regime_to_config_key` that sent bear_chop to `low_ranging` etc.). This meant regime-adaptive parameters had never been properly applying to the regimes that mattered.
- Fixed hidden throttles: `max_concurrent_positions` not respecting high values from volume configs; cooldown/confidence key mismatches in `initialize_regime_configs`.
- Created reproducible **high-volume permissive configurations** (`max_volume.yaml` and variants) that reliably produce hundreds of trades with strong participation in historically difficult regimes.

### 3.2 First Pruning Experiment
- Created `max_volume_pruned.yaml` (hard removal of stochastic + stochrsi from `low_vol_ranging` only).
- Early 60d results showed volume largely preserved while PnL and win rate improved vs raw — validating the core "volume first, then prune" hypothesis.

### 3.3 Rich Per-Candle State Infrastructure Scaled to Historical Data
- Created `RichStateLookup` utility for fast timestamp-based access to rich artifacts.
- Built `generate_rich_state_from_yearly_csv.py` adapter (with improvements for HMM context and robustness) so we can use the full set of yearly 1m CSVs (2020–2026).
- Generated rich per-candle state (HMM + Batch 2) across multiple periods:
  - 2026 ~60d volume baseline window
  - Full 2025 (H1 + H2)
  - 2024 Mar–Aug (selected for regime diversity + high_vol_chaos)
- Created enrichment script (`enrich_volume_baseline_with_rich_state.py`) that joins legacy trade outcomes with rich features at entry time.
- Created table builder (`build_empirical_intelligence_tables.py`) and merger tools.

### 3.4 Intelligence Layer Transformation (The Philosophical Win)
- Completely refactored `intelligence_layer.py` away from manual heuristics toward a clean architecture that consumes rich per-candle state or (preferably) empirical tables derived from it.
- Added support for loading multi-period empirical tables.
- Implemented a reliability-aware empirical scorer (sample-size weighting, win-rate blending, low-n guards).
- The layer now produces only soft outputs (adjusted confidence, size multiplier, reason) and is designed to be data-driven.

### 3.5 Parallel Agent Execution (2026-06-01)
- **Data Expansion Specialist**: Successfully generated the additional 2025 H2 and 2024 data, improved the adapter, performed inspections, and documented findings.
- **Empirical Intelligence Builder**: Merged available rich periods, extended the table builder, performed cross-year analysis, updated the Intelligence Layer with a clean empirical path, and produced a summary report.

---

## 4. Current Snapshot (What Exists Right Now)

### Data
- Multiple rich per-candle state parquets across 2024–2026 with consistent schema (strong on HMM/regime; Batch2 features still largely stubbed).
- Enriched trade datasets (legacy volume baselines + rich features attached).
- Initial multi-period empirical tables (HMM + strategy focused).

### Code
- `RichStateLookup` utility.
- Enrichment, table-building, and merger scripts.
- Intelligence Layer ready to load tables and produce soft decisions.
- Backtester wiring that can pass rich state and apply the layer.
- Adapter for long-history generation from yearly CSVs (improved).

### Known State of "Richness"
- **Strong**: HMM labels, regime, basic structure for hypothetical RR.
- **Weak / Stubbed**: `market_quality_score`, `quality_components`, real (non-null) hypothetical RR values, trajectory, confirmation, etc. (See `trading_bot/execution_helpers.py` stub implementations with comments noting real code lives elsewhere.)

### Philosophy & Governance
- Clear separation maintained: Legacy core = volume engine; Rich state = soft intelligence.
- Artifacts, scripts, and layer all designed to support "generate volume → label richly → learn from outcomes → soft adjustments."

---

## 5. Roadmap Ahead (Recommended Priorities)

### Near-Term (Next 1–3 Days of Research)
1. **Incorporate all available rich periods** (2024 + full 2025 + 2026) into the strongest possible empirical tables.
2. **Validate the new tables** by running 60d/180d volume baselines with the Intelligence Layer pointing at the multi-year tables. Measure lift vs previous versions.
3. **Address the Batch2 stub gap** (highest-leverage technical blocker). Real implementations of `compute_batch2_*` functions would unlock market_quality, quality components, and meaningful hypothetical RR — the actual "rich" signals the layer was designed around.

### Medium-Term
- Run more volume baselines on the new historical periods and enrich them.
- Build richer table keys (incorporating any newly un-stubbed features).
- Design versioning, loading, and monitoring for empirical tables (critical for paper/live transition).
- Begin Shadow mode integration testing (the existing `ENABLE_SHADOW_MODE` + `ShadowRunner` infrastructure is the perfect safe on-ramp).

### Long-Term / Paper → Live Path
- Run the legacy core + rich Intelligence Layer (tables-driven) in Shadow mode on real paper data for an extended period.
- Compare layer recommendations vs actual outcomes in real market conditions.
- Gradually promote soft decisions (size multipliers, mild confidence modulation) while keeping hard execution untouched until confidence is high.
- Maintain the ability to fall back to pure legacy or pure pruned modes at any time.

### Philosophical Guardrails (Do Not Lose These)
- Never add new hard gates on rich features without first proving a soft version is insufficient on real labeled data.
- Always preserve the ability to generate high-volume baselines for comparison.
- The Intelligence Layer must remain advisory/soft for the foreseeable future.

---

## 6. Guidance for the Next Instance / Team

- **Start here**: Read this document + `docs/plans/HYBRID_VOLUME_INTELLIGENCE_EXECUTIVE.md` + the latest report from the Empirical Intelligence Builder subagent.
- **Key artifacts to inspect first**:
  - Latest empirical tables (multi-year version when available).
  - `intelligence_layer.py` (current state of the scorer and table loading).
  - The various rich parquets under `logs/rich_historical/` and `logs/rich_volume_baseline_*`.
  - The enrichment and table-building scripts.
- **Biggest open technical lever**: Un-stubbing the Batch2 quality computations.
- **Biggest open research lever**: Generating and enriching volume baselines on the newly available 2024/2025 rich data so the tables have more outcome labels.
- **Mindset**: We have escaped the "increase complexity, get nowhere" loop by returning to volume generation + data-driven soft intelligence. Protect that separation.

---

**End of Handover Document**

This captures the historical context, the breakthrough work of today, the current technical and philosophical state, and a clear forward path. The research is in a significantly healthier position than it was even 24 hours ago.

Good luck to the next team or instance. The data and infrastructure are now in place to make the Intelligence Layer genuinely powerful rather than another source of incremental pain.
