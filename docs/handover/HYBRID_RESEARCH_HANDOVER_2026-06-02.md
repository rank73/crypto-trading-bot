# Handover Document: Hybrid Volume + Rich Per-Candle Intelligence Layer Research

**Date**: 2026-06-02  
**Prepared by**: Grok (lead research agent / orchestrator)  
**Audience**: New Grok instance, subagent team, or human team taking over the research thread  
**Project Root**: `.`

---

## Where We Came From (Handover Baseline – 2026-06-01)

### Core Context from Prior Handover
The research thread had successfully pivoted to the **hybrid philosophy**:
- **Legacy multi-strategy core** as the volume engine (permissive configs like `max_volume.yaml` to generate "way too many trades").
- **Rich per-candle state** (HMM 4-state + Batch2 features: market_quality_score, hypothetical_rr, quality_components, trajectory, etc.) + empirical tables as a **soft Intelligence Layer** for confidence/size adjustments, regime-aware scoring, and risk — **never** as additional hard gates, whitelists, or vetoes.
- Key blocker at baseline: Batch2 logic was stubbed in `execution_helpers.py` (fixed 0.5/2.0/0.6 values + "stub" sources). Empirical tables were early/multi-period but limited (e.g., 17-23 entries from partial 2025 + 60d/180d). Order-of-operations and observability gaps meant layer decisions (rich hmm_label + qb at signal time) often did not align with final trade records (runner per_candle_regime labels, post-processing).

### Success Metrics Target (from original handover + ongoing)
- >=25 trades / 60d window with **meaningful participation from bear_chop + low_vol_ranging** (the dominant regimes).
- SL rate <=52% (with positive expectancy / profit factor >1 on 90d+).
- High-volume baselines always runnable and independent.
- Soft-only intelligence: evidence-based (tables from real enriched volume baselines), graceful fallbacks, no new hard filters on rich features without exhaustive soft attempts first.
- Full auditability: decision-time rich state (what layer actually used for buckets/scoring/prunes) visible in final trade records/exports for post-analysis.

### State at 2026-06-01 Baseline
- Volume baselines solid (60d ~28-89 trades depending on config slice; 180d hundreds; strong bear/low_vol participation in permissive mode).
- 2025 H1 volume started (Jan/Feb-Mar/Apr slices: ~108 trades total from permissive runs).
- Real Batch2 rich generated for 60d test window + some 2025 (every2/5 sampling).
- Early quality-bucket tables attempted but flawed (n=0 phantoms from wrong inputs; scorer lacked qb key support → always fallback).
- Soft prunes emerging for stoch low_vol (known drag from Lessons 7-11 + analysis: stoch dominant in low_vol SLs across years).
- Governance live (todos, guardian log, PROGRESS/ANALYSIS reports, lessons.md).

**Philosophy adherence at baseline**: Strong start on volume-first + soft Layer, but technical gaps (stubs, timing, observability) blocked full empirical power and auditability.

---

## What We Have Executed (The Path Taken)

### 1. Batch2 Unification & Canonicalization (Critical Technical Blocker Closed)
- Identified duplication: real logic in `shadow.py` (`_compute_exit_context`, `_compute_market_context`, `_compute_composite_conviction` with good_risk_reward, atr_vol, deltas, mq heuristics) vs stubs.
- Extracted to single source: `trading_bot/strategies/helpers/batch2_rich.py` (full heuristics, docstring referencing 17k artifacts, varying outputs 0.36-0.68 mq, ~2.0-2.86 hyp_rr, quality_components dict with bonuses/penalties).
- Updated callers: thin delegators in `execution_helpers.py` (public API unchanged); `shadow.py` now delegates (reduced ~260 LOC duplication).
- Canonical bump: `model_versions["batch2"] = "canonical_2026-06_unified"`.
- Verification: `test_batch2_paper_robustness.py` updated/passes; rich re-gens match reference deltas (no "stub"); re-runs confirm real varying features flow to Layer/tables.
- **Impact**: Real Batch2 now powers all rich state, enriched tables, and Layer (previously blocked empirical power).

### 2. 2025 Data Expansion (Biggest Research Lever – Major Milestone)
- Permissive volume baselines on BTCUSDT_1m_2025.csv:
  - Jan: ~16 trades.
  - Feb-Mar: 74 trades (enriched 74/74).
  - Apr: 18 trades (enriched 18/18; low activity but accepted).
  - **May**: 19 trades, **+55.79 PnL** (positive month! 21.1% WR / 78.9% SL; low_vol 12tr +73.99 from +49 TP win; bear negative). JSON `2025_vol_may_20260602_112020.json`, CSV `backtest_trades_20260602_112039.csv`.
- Real rich per-candle (Batch2 + HMM, every2 where possible; full-year context for stable HMM):
  - Feb-Mar, Apr, May 2025 rich parquets (e.g., 16k+ records for Feb-Mar).
  - 60d 2026 real batch2 rich (31k bars).
- Enrich: `enrich_volume_baseline_with_rich_state.py` (100% attach rate on May; attaches rich_hmm, rich_mq, etc. at entry_time).
- **Total for tables**: ~216 trades from 2025H1 + May + 60d real (previously ~197).

### 3. Quality-Bucketed Empirical Tables (Direct Response to Analysis Insight)
- Extended `build_empirical_intelligence_tables.py` (already had --quality-bucket; used on rich_mq deciles: qlow<0.45, qmed, qhigh>0.55).
- Rebuilt `full_real_2025_h1_quality` (5 enriched inputs): **21 entries** (populated; n sum 204, max 41), vs prior 23/216 non-quality or phantom 35 n=0.
- Key stats: stoch qhigh reinforced (n=41 wr=0.1707 from May addition); other high-n: hmm_3__stochastic__qhigh n=40 wr=0.4; negative for many low_vol stoch.
- Scorer support added (prior to this thread's start but extended): `_get_table_key` supports qb; `_score_from_empirical_tables` tries full key then base fallback + low-n guards; apply computes qb from rich mq and passes.
- Configs (`max_volume_layer_rich_60d.yaml`, pruned variant): point to quality path + 60d real rich parquet; comments updated to 216/204n/21.
- **Impact**: Tables now leverage real mq for finer soft adjustments (16->17->23->21 qb entries). Builder print fixed for quality case.

### 4. Intelligence Layer Hardening + Order-of-Operations Fix (High-Priority for Functioning System)
- **Core enhancements**: Empirical path preferred; rich heuristic fallback; batch apply.
- **Order-of-ops root cause addressed** (exact issue raised): Layer at signal time used rich (hmm_label, qb from mq) + resolved strategy (now includes "strategy_name"). But final trades used runner's per_candle_regime (HMM on df + map) for 'regime'/'hmm_regime_label'; intel fields not in export; rich gen vs runner timing/sampling differed (full-year vs slice; every2 vs other); layer pre-normalization (unknown strategy).
  - **Fix (minimal)**:
    - `intelligence_layer.py`: Inject `layer_hmm_label`, `layer_regime`, `layer_market_quality_score` (decision-time rich view) + intel fields. Strategy resolution now includes `strategy_name`. Consolidated stoch prunes (neg/low_wr + conditional always-for-stoch; single tags, no dups; no_table special-case reduced size for stoch).
    - `execution_helpers.py` (create_new_position_from_signal): Copy intel_* + layer_* from post-layer signal to trade dict (after regime/strategy set).
    - `tests/test_180day_backtest.py` (export_to_csv): Add fields to fieldnames + row (now in detailed csv; json via full trade).
  - **Result**: Trades/exports now carry **exact what layer used at decision** (layer_hmm/layer_regime vs final regime; intel_reason with bucket + prunes; size_mult). Mismatches visible (e.g., layer bear_chop/hmm0 for final low_vol trade; some no_table__unknown pre-fix now resolved to __stochastic__qhigh negative + prunes). Prunes fire (size 0.157-0.5 on bad; prints in logs).
- **Soft prunes for stoch low_vol** (known drag): Evidence-based (tables n=41 wr~0.17; runs 7/14-20 SLs stoch in low_vol). Extra size/conf reduction on top of table (0.65/0.85 etc). Always-for-stoch in empirical + low_wr check. Firing in runs (reasons tagged); size effect in records (though count unchanged – soft-only).
- Heuristic fallback preserved for no-tables/rich-absent.

### 5. Verification, A/B, and Analysis (Rigorous Harness Discipline)
- **Harness**: `tests/test_180day_backtest.py` ( --days/--start/--end/--data-file/--config/--export-csv; backtest_detailed_export; unrealized excluded; invariants per backtester-invariants.md).
- **60d A/B (permissive + real rich + quality tables)**:
  - Layer (expanded/May): 28 trades, 32.1% WR, -159.49, 67.9% SL. bear_chop 9@55.6% (+), low_vol 18@22.2% (stoch 7 SL). Layer applied 1631; 21 entries loaded.
  - Vol ref: 27 trades, 29.6% WR, -164.39, 70.4% SL. (Volume ~identical/preserved.)
  - Post-fix (order + prunes): Same 28tr; now layer fields in csv (e.g., layer_hmm 0/3, intel_reason with __stochastic__qhigh + prunes, size_mult 0.157 for bad); prunes fire; mismatches explicit.
- **90d (H1 tables/quality + real rich, partial coverage)**: 60 trades, 46.7% WR, -100.19, 53.3% SL. bear_chop 22@54.5% (+32.80), low_vol 32@37.5% (-147.39). Layer 2475; 21 entries. Post-fix: fields where rich available (early NaN/passthrough); prunes (e.g. hmm1 stoch); 20 low_vol stoch; reasons empirical + extra_prune_stoch (cleaner).
- **May vol baseline**: 19tr +55.79 (positive; low_vol contrib +73.99 from +49 win).
- **Analysis style** (emulate analyze-export skill): Regime x exit/strat tables (low_vol stoch dominant SL across runs); entry quality (proxies NaN in some but structure there); intelligence slices (applied counts, reasons, size effects); before/after (phantom n=0 vs real 21/204n; pre/post order fix); suggested soft rules (stoch low_vol qhigh negative from tables n=41).
- **Invariants held**: No forced closes in metrics; regime keys; exports; Layer load/apply logged; rich lookup windows match.
- **A/B insight**: More 2025 labels + real rich + qb tables + soft prunes = stronger evidence (bad buckets reinforced) + auditability, **but no trade count lift vs vol baseline** (soft Layer on permissive core; entry set upstream). SL% improved vs early (53% on 90d vs prior 60%+), but 60d still ~68% (low_vol drag). Positive May diversity good for tables.

### 6. Governance & Infrastructure
- **todos**: Live `todo_write` + sync to `tasks/todo.md` (hybrid pivot note, sub-tasks for unification/2025-vol/quality-buckets/analyze/order-fix/soft-rule). All quality + expansion + order-fix items closed.
- **Guardian log**: Multiple appends (unification canonical, 2025 labels, H1 real-rich, quality insight, order-of-ops analysis + fix, 90d results, coherence PASSes).
- **Reports**: `PROGRESS_REAL_BATCH2_2025_EXPANDED_20260602.md`, `ANALYSIS_2025_AND_90D_REAL_RICH_20260602.md` (extended with order analysis + 90d post-fix), `logs/PROGRESS_QUALITY_BUCKET_20260602.md`.
- **lessons.md**: Updated with quality-buckets + 2025 expansion lesson (stochastic negative empirical in low_vol across years; soft prune or volume reduction target; more data insufficient alone → upstream or stronger soft).
- **Other**: AGENTS.md obeyed; backtester-invariants referenced; philosophy-guardian checks (soft-only, volume-first, evidence first).

**Blockers closed**: Batch2 stubs; phantom n=0 tables; scorer qb support; strategy resolution in layer; decision info not in records; prune dup tags.
**Blockers still open / observations**: Stochastic low_vol drag persists (high SL count even post-prune; prunes reduce size but not entries in permissive – expected); timing/coverage (rich windows limit 90d+; runtime keys sometimes no match to historical buckets even post-fix – visible now via layer_*); observability improved but intel size not always propagating to recorded pos_size (layer advisory); 180d not freshly re-run with full fixes here (prior references higher volume); no consistent <=52% SL on 60d yet.

---

## Where We Are Now

### Current Metrics (Latest Runs with Fixes – Post May Expansion + Order Fix + Clean Prunes)
**60d (2026-03-18 to 2026-05-17 window, real rich 60d every2, quality tables 21 entries/204n)**:
- Layer (max_volume_layer_rich_60d.yaml): **28 trades**, 32.1% WR, **-159.49 PnL**, 67.9% SL.
  - Regime: bear_chop 9 (55.6% WR, +14.10), low_vol_ranging 18 (22.2% WR, -170.99), bear_trend 1 (0%, -2.60).
  - Layer: 21 entries loaded, Applied to 1631 signals. intel_reason now shows decision buckets (e.g., empirical_negative_hmm_0__stochastic__qhigh_n41_wr0.17... + prunes); layer_hmm 0/3 (mismatches final low_vol for some); size_mult reduced (0.157 on bad). Prunes fire (prints, tagged reasons).
- Vol ref (max_volume.yaml): **27 trades**, 29.6% WR, -164.39, 70.4% SL (volume preserved within noise).
- Post-May/expanded tables: n sum 204 (up +19); stoch qhigh n=41 wr=0.17 (reinforced).

**90d (2026-02-16 to 2026-05-17, same config/rich 60d partial coverage)**:
- Layer: **60 trades**, 46.7% WR, **-100.19 PnL**, 53.3% SL.
  - Regime: bear_chop 22 (54.5% WR, +32.80), bear_trend 6 (66.7%, +14.40), low_vol_ranging 32 (37.5% WR, -147.39).
  - Layer: 21 entries, Applied 2475. Fields present where rich covers (early NaN/"no_rich_state_passthrough"; later layer_hmm/layer_regime + empirical + _extra_prune_stoch). 20 low_vol stoch; prunes active (e.g., size 0.5 on bad). CSV `backtest_trades_20260602_120139.csv` has layer cols.

**May 2025 Vol Baseline** (permissive, no layer for labels): **19 trades**, **+55.79 PnL** (positive!), 21.1% WR, 78.9% SL. low_vol 12tr (33.3% WR, +73.99 from +49 TP); bear negative. Enriched 19/19. Good diversity for tables.

**Tables (full_real_2025_h1_quality, post-May)**: 21 entries, 204 n sum (216 total trades input), max n=41. Worst: stoch qhigh (n=41 wr=0.17), other stoch qmed low wr. Quality bucketing on real mq; low-n guards in scorer.

**180d**: Not freshly re-run in this thread (prior references ~hundreds trades in permissive; higher volume but SL% similar patterns). Recommended for next.

**Overall**: Volume/participation strong (bear_chop resilient positive; low_vol drag but included). SL improved on 90d (53%) vs early, but 60d ~68% (low_vol stoch 7-20 SLs). Prunes active + auditability now there (layer decision view in records). No new hard gates. May positive PnL nice.

### Philosophy Adherence
- **Volume-first**: Permissive baselines (max_volume.yaml etc.) always high-volume, runnable independently. Layer on top only.
- **Soft-only**: All adjustments confidence/size/reason (empirical or heuristic fallback). Prunes are extra *soft* multipliers, not filters/skips. No hard on mq/hyp/quality (evidence first via tables).
- **Evidence-based**: Tables from real enriched vol baselines (2025H1+May+60d real Batch2). Prunes from analysis (stoch low_vol across 2025/2026 runs + n=41 wr low in tables). Order fix from explicit diagnosis.
- **No new hard gates**: None added. Batch2 unification made real features available for soft use.
- **Auditability/observability**: Major win – layer_* + intel in trades/exports (60d/90d csvs now show decision hmm/regime/reason vs final). Enables seeing "incomplete info at decision" (e.g., layer bear_chop for low_vol trade; no_table vs empirical).

### Blockers Closed / Still Open
**Closed**:
- Batch2 stubs (real varying now).
- Phantom n=0 tables (real 21/204n).
- Scorer qb + strategy resolution.
- Decision info not in records (now injected/persisted; mismatches visible).
- Prune dup tags (consolidated).
- 2025 expansion (May vol + rich + enrich + tables done).

**Open / Observations**:
- **Stochastic low_vol drag**: Persists (dominant SL generator; prunes reduce size on bad buckets but trade count/SL% not lifted on 60d – soft nature + upstream signal gen in regime + table coverage/runtime mismatch for 2026 keys). Even "positive" buckets in tables can SL in practice.
- **Timing/coverage**: Mitigated (layer fields show exact decision vs final; rich windows limit 90d+ to partial). Runtime (hmm,qb) sometimes no exact historical bad bucket match (visible now).
- **Observability**: Improved (fields in export; size_mult in records for pruned). But layer size not always fully propagating to final pos_size (advisory path); intel reasons 'missing' pre-fix now resolved.
- **180d fresh with fixes**: Not run here (prior higher volume refs).
- **Metric target**: Volume/participation met or exceeded on 60d (28tr with bear/low_vol); SL 68%>52% on 60d (low_vol issue); 90d 53% SL closer. Positive May helps tables.

---

## Our Path Forward (Recommended Priorities)

### Immediate (Next 1-3 Sessions, High Leverage)
1. **Use new layer_* fields**: Update analysis scripts / `analyze-export` style to prefer `layer_hmm_label` / `intelligence_reason` / `layer_mq` (decision view) over final `regime` when slicing "why bad outcomes". Re-analyze 60d/90d orderfix artifacts for precise "mismatch rate" + prune effectiveness on actual decision buckets.
2. **Refine soft stoch low_vol rule**: Current (empirical + always-for-stoch in layer) fires where matched. Consider post-regime-label adjustment in backtester (when final regime known) or config downweight for stoch in low_vol when Layer enabled. A/B on 60d/90d (expect size effect visible; possible entry effect if conf threshold interacts).
3. **Expand data for power**: May was good (positive PnL, 19tr). If more 2025 (H2) or other slices available, run vol + rich (every2) + enrich + re-build tables (aim >300 n for finer qb). 180d quality run with current tables/fix (leverage prior volume refs).
4. **90d/60d re-analysis with fields**: Full slices on new csvs (regime x strat x layer_hmm x exit x intel_reason x size_mult). Note coverage (rich 60d limits 90d).

### Short-Term (1-2 Weeks)
- Full A/B matrix: raw vol vs pruned vs Layer (H1/quality + real rich) on 60d/90d/180d (invariants, regime/strat/exit/intel comparisons, analyze-export).
- Deeper entry-quality on artifacts (use new layer fields + any entry_context).
- Update lessons.md with "order-of-ops auditability win + stoch low_vol persists post-expansion/prunes (table coverage + upstream gen)".
- Shadow prep: Analyze ENABLE_SHADOW_MODE + ShadowRunner for safe advisory Layer (paper path first).

### Medium-Term
- Unify regime source if mismatch rate high (e.g., runner prefers rich if available for signal attach).
- 180d+ runs with full fixes + May+ tables.
- Promote soft Layer in paper (with monitoring of layer_* vs outcomes).
- If lift not materializing: upstream stoch signal gen fixes for low_vol_ranging (per Lessons).

**Philosophy guardrails for all**: Volume baselines first (permissive always runnable). Soft-only (no hard on rich without soft evidence + attempt). Evidence from real runs/tables. Minimal changes.

---

## Success Criteria Check

**Handover / Ongoing Target** (from 2026-06-01 baseline + thread):
- >=25 trades/60d with bear_chop + low_vol_ranging participation (including SL<=52%, positive expectancy on 90d+).
- High-volume baselines independent.
- Soft intelligence (tables + rich) driving adjustments; auditability of decisions.
- No new hard gates.

**Status (as of 2026-06-02, post all work)**:
- **Volume/participation**: Met/exceeded on 60d (28tr Layer with bear_chop 9@55.6% + low_vol 18@22.2%; vol ref 27tr similar). 90d 60tr with bear 22@54.5% (positive PnL) + low_vol 32@37.5%. May 19tr positive overall. Strong in permissive.
- **SL% / expectancy**: 60d Layer 67.9% SL (improved vs very early but >52%; low_vol 78% SL drag). 90d 53.3% SL (closer; bear positive). No consistent <=52% on 60d yet. PnL negative on 60d/90d but bear participation positive; May +55.79 good. Profit factor not >1 on these windows.
- **Soft + evidence**: Strong (21 qb entries from real 216tr enriched; prunes from tables/runs n=41 wr low; order fix makes decisions auditable via layer_* in records).
- **Auditability/observability**: Major progress (pre-fix intel missing; now layer_hmm/layer_regime/intel_reason/size_mult in 60d/90d exports; mismatches explicit, e.g. layer bear_chop for low_vol trade).
- **No hard gates**: Adhered (all soft; volume baselines untouched).
- **Overall**: Volume/participation + auditability + data foundation (2025 expanded, real Batch2, qb tables) strong. Metric lift on 60d SL% / low_vol quality not yet (as diagnosed: soft + labels alone insufficient for entry set; timing mitigated but coverage/runtime key issues visible). Success on "make intelligence auditable and operational" for the system. 90d SL closer to target.

**Verdict**: On track for philosophy/infra; metrics partial (volume good, quality/SL work remains on low_vol stoch). Path clear.

---

## Governance & Tracking

- **Todos**: `tasks/todo.md` + live `todo_write` (all quality/expansion/order-fix/soft/clean items completed; new for using layer fields + stoch rule refine).
- **Guardian Log**: `memory/philosophy-guardian-log.md` (appends for unification, 2025 labels, H1 real-rich, quality, order-of-ops analysis+fix, 90d results, multiple coherence PASSes – soft-only, volume-first, evidence).
- **Reports**: `logs/PROGRESS_QUALITY_BUCKET_20260602.md`, `logs/ANALYSIS_2025_AND_90D_REAL_RICH_20260602.md` (extended with order analysis + 90d), `logs/PROGRESS_REAL_BATCH2_2025_EXPANDED_20260602.md`.
- **Lessons**: `tasks/lessons.md` (Lesson on quality-buckets + 2025: stoch negative empirical low_vol; soft prune/volume target; more data insufficient → upstream or stronger soft + auditability).
- **Other**: AGENTS.md / handover style followed; backtester-invariants.md referenced in runs; philosophy checks throughout.

---

## Artifacts & Key Files

**Data**:
- Volume: `logs/2025_vol_may_20260602_112020.json` + `backtest_trades_20260602_112039.csv` (19tr +55.79); prior Jan/Feb-Mar/Apr.
- Rich: `logs/rich_2025_may_real/rich_state_2025_2025-05-01_2025-05-31_every2.parquet` (21k recs); `logs/rich_volume_baseline_60d_real_batch2/...` (31k); prior 2025/60d.
- Enriched: `logs/enriched_2025_may_real.parquet` (19/19); prior + `enriched_60d_real_batch2.parquet`.
- Tables: `logs/empirical_intelligence_tables/full_real_2025_h1_quality/empirical_intelligence_tables.json` (21 entries, 204 n) + .csv.

**Code**:
- `trading_bot/strategies/helpers/intelligence_layer.py` (qb support, layer_* injection, consolidated prunes, strategy_name).
- `trading_bot/execution_helpers.py` (batch2 delegators; trade copy of intel/layer keys).
- `tests/test_180day_backtest.py` (csv export fields).
- Scripts: `build_empirical...` (quality), `enrich...`, `generate_rich_state_from_yearly_csv.py`, `per_candle_replay.py`.

**Runs/Exports** (post-fix):
- 60d: `logs/60d_layer_orderfix_v2.json` + `backtest_trades_20260602_114615.csv` (28tr, layer fields, prunes, mismatches visible).
- 90d: `logs/90d_layer_orderfix_20260602_120122.json` + `backtest_trades_20260602_120139.csv` (60tr, partial fields, prunes).
- Prior: May vol, 60d/90d H1/quality, vol refs, etc.

**Reports/Logs**:
- `docs/handover/HYBRID_RESEARCH_HANDOVER_2026-06-01.md` (baseline).
- `memory/philosophy-guardian-log.md`, `logs/PROGRESS_...`, `logs/ANALYSIS_...`, `tasks/lessons.md`, `tasks/todo.md`.

**Configs**: `experiments/configs/max_volume_layer_rich_60d.yaml` (quality path + rich; comments 216/204n/21); pruned variant; `max_volume.yaml` (baseline).

---

## Overall State

**Strong position**: Hybrid operational. Real Batch2 + expanded 2025 labels + qb tables + Layer with decision auditability (layer_* + intel in records) + soft prunes. Volume baselines high/participatory (bear positive; low_vol included). Order-of-ops issue diagnosed and mitigated (decisions now visible vs final; mismatches explicit for analysis). Philosophy strictly followed. 60d/90d verified with fixes (prunes active, fields present, same volume as expected).

**Honest gaps**: No consistent metric lift on 60d SL% (68%>52%; low_vol stoch drag persists despite evidence/prunes – soft + labels insufficient for entry set; timing mitigated but runtime key coverage issues visible). 180d fresh with full stack pending. Observability better but layer size impact on final pos_size not always full (advisory).

**Ready for next builder**: Full infra for empirical soft intelligence + tools to analyze its decisions. Use the new fields. Focus on stoch low_vol (refine rule, upstream, or data). Run 180d/matrix. Maintain volume-first/soft.

This thread has delivered on making the Layer a functioning, auditable part of the system. Continue the path.

**End of Handover – 2026-06-02**
