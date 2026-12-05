# METHODOLOGY_STRATEGY_IMPROVEMENT.md

**Purpose**: Practical, living reference for applying the validated volume-first + soft empirical Intelligence Layer (IL) approach to improve strategy performance in poor regimes. Use this when extending the work beyond the initial stoch/stochrsi focus to MACD, RSI mean-reversion, ATR squeeze, Bollinger bands, retracement, MA, etc.

This is not a rigid spec. It is a working guide that can (and should) be updated as we learn more.

## What We Achieved

We built and validated a hybrid system:

- Start with a high-volume, permissive baseline (max_volume.yaml and variants). This generates the candidate pool without hard gates on regimes or rich features.
- Layer on a soft empirical Intelligence Layer (IL) built from rich per-candle state (HMM regime, market quality, hyp RR, trajectory, etc.) + tables derived from real volume baseline outcomes.
- The IL applies **soft** adjustments only: position size multipliers, confidence multipliers, exit (SL/TP) multipliers, tags in refinement_reasons, and intelligence_reason for audit.

Key result after three-window validation (2024 full 400 trades, 2025 H2 111 trades, 2023 full 247 trades):

- Exact N / total PnL / WR match to the pure volume baseline on hold-outs.
- Consistent, appropriate conservatism in poor contexts: ~10-16% of trades flagged as poor (prior_candle_return ≤0.0005 & adverse_momentum), with win rate equal or better than overall, and meaningfully lower size_mult (typically 0.61–0.71 vs ~0.69–0.70 overall).
- Poor + pers_long cells and stoch_bad trouble often show directional improvement via table-driven softs.
- has_ref (upstream or layer refinement reasons, or meaningful dyn_mult deviation) frequently shows strong win-rate lift in paper/Shadow conditions.

This approach delivers risk reduction where it is needed most without sacrificing the overall edge or trade count of the volume engine. It is repeatable, auditable, and evidence-based.

## Core Philosophy & Principles (Non-Negotiable)

- **Volume baseline is sacred and independent**. The IL must never change which trades the volume path would have taken. Always use config inheritance: copy the full max_volume (or max_volume_layer) structure, then override *only* the `intelligence_layer` section (plus ATTACH_ENTRY_CONTEXT and backtest_detailed_export when doing rich work).

- **IL is 100% soft and advisory**. Only multipliers, reasons, tags, and refinement_reasons. No new hard vetoes, blacklists, or culls on rich state, regimes, ctx, or persistence without first proving (via controlled rich-artifact experiment + slices) that a soft version is insufficient.

- **Evidence-based only**. Build tables from real volume baseline outcomes (unbiased labels). Validate with three-way (fixed IL vs previous vs pure volume) on hold-outs that were excluded from the build + recent windows. Use per-strat poor-ctx heatmaps before deciding to add upstream logic to additional strategies.

- **Full audit trail**. Every trade must carry prior_candle_return, adverse_momentum, rich_regime_persistence, intelligence_reason, refinement_reasons, intelligence_size_multiplier, dynamic_ensemble_mult, etc. Use --export-csv + enrich on everything.

- **Maintain invariants**. $50 floor, next-open entry, no lookahead, canonical regime names, ATR pre-position, etc.

- **Governance is part of the work**. todo_write, append to STRATEGY_REFINEMENT_WORKTREE_PLAN.md, update lessons.md, use the project skills (backtest, analyze-export, ablation-study), guardian review when appropriate.

## Repeatable Process (High-Level)

The validated flow is documented in detail as Processes 0–4 in the June 2026 syntheses. Here is the pragmatic version:

**Process 0 – Data**
- Keep data current (append_recent_data.py + validate + extend yearly parquet).
- (Optional but recommended for stability) Generate rich state for the window/period with full HMM context: `python scripts/generate_rich_state_from_yearly_csv.py --start ... --end ... --sample-every 5`.

**Process 1 – Build + Three-Way Validate (for a window or strategy)**
1. Run permissive volume baseline on the target window using `max_volume.yaml` (or layer variant) + `--export-csv`.
2. Enrich the resulting trades CSV with the matching rich state parquet (carries prior, adverse, pers, rich_hmm, refinement_reasons, source tags).
3. For table building: repeat across multiple periods (2020–2026 subs) for breadth.
4. Rebuild tables:
   ```
   python scripts/build_empirical_intelligence_tables.py \
     --enriched logs/enriched_*.parquet \
     --output-dir logs/empirical_intelligence_tables/broad_fixed_<date>/ \
     --quality-bucket --entry-ctx-bucket --drop-atr --coarse-persistence \
     --min-n 8 --recency-weight
   ```
5. Create an inherit-style test config: copy `max_volume.yaml` structure, then append/override only the `intelligence_layer` block pointing at the new tables + appropriate rich parquet + `dynamic_ensemble: {enabled: true, mode: table_rich}`. Set ATTACH_ENTRY_CONTEXT and backtest_detailed_export true for rich work.
6. Run three-way on a true hold-out (period excluded from the enriched used for the tables) + a recent window:
   - Pure max_volume (baseline)
   - The new fixed IL inherit config
   - (Optional) previous tables config for delta
7. Enrich *all three* outputs with the same rich state for apples-to-apples comparison.
8. Analyze (pandas + slices; use analyze-export skill on detailed JSONs):
   - High-level: N, PnL, WR must match volume baseline.
   - Poor (prior <= 0.0005 & adverse), poor+pers_long (>=480), stoch_bad trouble.
   - Per-strategy + regime heatmaps (wr, mean_pnl, sl_rate, n, size_mult) — include all strategies in the tables.
   - intelligence_reason hit rates and examples of poor stoch_bad rows.
   - size_mult on poor vs overall.
9. Gov: todo_write + detailed append to PLAN + lessons update if new rule.

**Process 2 – Over-Trading Diagnosis & Fix**
When the IL version produces significantly more trades than the volume baseline on the same window:
- Slice the enriched IL output on size_mult distribution, dyn_mult correlation, intel_reason, low base_conf count, high-size vs low-size WR.
- Typical fixes: raise min-n in builder, add/strengthen n<8 guard in IL (stronger for stoch_bad trouble), enforce inherit in test yamls, add recency weighting.
- Re-validate with three-way. Goal is N/PnL parity while keeping the poor-ctx size conservatism.

**Process 3 – Extending to Other Strategies**
- The tables are already multi-strategy (keys include strategy, e.g. `hmm_0__macd__...`).
- Run the full Process 1 analysis and produce per-strat poor-ctx / trouble heatmaps on the enriched three-way outputs.
- Only add symmetric upstream poor-ctx tagging (entry_adverse / bad_prior / pers_long + mild mults) in a strategy's vectorized runner if you see *consistent* negative expectancy in trouble regimes across multiple windows with n >= 8–10 and clear lift potential.
- Otherwise, let the IL/tables provide whatever soft treatment the buckets support. Do not add preemptively.

**Process 4 – Quick Checks**
- Point a rich IL config at a window, run the harness, enrich, then quick pandas on intelligence_reason, poor count, pers hits, size on poor vs good.

## Key Lessons & Guardrails

- **min-n 8 + recency x3 (2025/2026) + n<8 guards in IL** (0.35/0.75 size/conf for stoch_bad trouble or 0.5/0.85 general + `_minn_*` reasons) + strict inherit was the combination that eliminated over-trading while preserving (and sometimes improving) poor-ctx behavior.
- Upstream tags were kept stoch/stochrsi-specific after heatmaps on 2024 + 2025 H2 + 2023 showed the classic poor-ctx trouble concentrated there. Other strategies (MACD, RSI mean-reversion, ATR squeeze, etc.) participate in the tables and get soft IL treatment where buckets exist. Only extend upstream if future heatmaps give clear, consistent justification.
- Always do at least 2–3 independent-ish hold-outs with full three-way + enriched + per-strat heatmaps before promoting tables or adding upstream logic.
- has_ref (refinement or meaningful dyn deviation) has repeatedly shown strong win-rate lift in paper/Shadow (e.g. 85%+ vs overall ~25% in one tough 60d slice).
- 5y reval benchmark (62.9% stoch_bad SL on volume outcomes) is a useful directional target; rich/IL runs have shown lower SL on has_ref / v2 / refined subsets.
- Natural trade count per window varies. Report what the volume baseline actually produces; don't force windows just to hit arbitrary n targets.
- Paper/Shadow work should use the promoted fixed IL configs + rich detailed_export + analyze-export skill for regime × exit quality, poor-context vs baseline, has_ref/poor+pers/minn effects, and intelligence_reason breakdowns.

## Applying This to Other Strategies Going Forward

1. Treat the current promoted tables + fixed configs as the starting point.
2. Run volume baseline + enrich on windows where the target strategy is active.
3. Include the strategy in any table rebuilds (it will be picked up automatically via the strategy column).
4. Produce the per-strat poor / pers / trouble heatmaps on the enriched three-way outputs.
5. Decide on upstream tags only on evidence (see Process 3).
6. Use the semi-adaptive script (below) to make the mechanics faster.
7. Always compare back to the pure volume baseline on the same data/rich.

The goal for each additional strategy is the same: keep the volume count and PnL, add sensible conservatism (via soft IL + possible light upstream) exactly where the data shows poor-context trouble.

## Using scripts/semi_adaptive_rebuild.py

This script (in `scripts/`) was built to orchestrate the repetitive parts of Processes 0–4.

Basic usage:
- `python scripts/semi_adaptive_rebuild.py --list-steps`
- `python scripts/semi_adaptive_rebuild.py --window 2023_full --steps volume,enrich,build,config,il_run,enrich_il,analyze --dry-run`
- Add `--execute` to actually run (use `--dry-run` first).
- It has presets for common windows (with correct rich + data-file) and supports `--min-n`, `--recency`, custom start/end/days.

See `docs/SEMI_ADAPTIVE_REBUILD_SEQUENCE.md` for the full command patterns it encodes. After new data arrives, this is usually the fastest way to refresh tables + run validation.

## Moving Toward Paper Trading and Live

- Use the promoted "fixed" inherit configs (the `test_*_fixed.yaml` files) + the current broad_fixed_min8_recency tables for paper/Shadow runs.
- Run with `backtest_detailed_export: true` so you can feed the artifacts into the analyze-export skill.
- After rich runs, always produce the key slices: regime × exit_reason, poor-context behavior vs the simultaneous volume baseline, has_ref / poor+pers / minn_* effects, and intelligence_reason breakdowns.
- When the IL path is performing well on paper/Shadow (N close to volume, poor risk reduction visible, has_ref lift present), it becomes a candidate for live consideration — but the volume path must remain fully permissive and independent.
- Continue to enforce all backtester invariants and full audit fields even in live-like settings.

## Key Current Artifacts (as of June 2026)

- **Promoted tables**: `logs/empirical_intelligence_tables/broad_fixed_min8_recency_20260603/` (87 buckets after min-n=8 + recency; multi-strat; json + csv summary)
- **Base volume configs**: `experiments/configs/max_volume.yaml` and the `max_volume_layer*.yaml` variants
- **Promoted inherit configs** (use these for IL work):
  - `experiments/configs/test_2023_full_regularised_fixed.yaml`
  - `experiments/configs/test_2025h2_full_regularised_fixed.yaml`
  - `experiments/configs/test_2024_full_regularised_fixed.yaml`
  - `experiments/configs/test_recent_60d_fixed_il.yaml`
  (and similar for other windows as they are validated)
- **Orchestration script**: `scripts/semi_adaptive_rebuild.py`
- **Core scripts**: `scripts/enrich_volume_baseline_with_rich_state.py`, `scripts/build_empirical_intelligence_tables.py`, `scripts/generate_rich_state_from_yearly_csv.py`, `tests/test_180day_backtest.py`
- **Governance & history**: `STRATEGY_REFINEMENT_WORKTREE_PLAN.md`, `tasks/lessons.md` (Lessons 18–20), the three SYNTHESIS_*_2026-06.md files, `AGENTS.md`, `PRODUCTION.md`
- **Analysis helpers**: Use the analyze-export skill for detailed backtest JSONs; pandas on enriched parquets for IL/ctx-specific slices (past session /tmp/analyze_* scripts are good templates).

Update this document whenever the methodology is extended, a new lesson is learned, or the promoted artifacts change.

## Extension Pilot Example (MACD, 2026-06)
As a concrete application of Process 3 ("Extending to Other Strategies") + Lessons 18-20 + per-strat heatmap discipline (AGENTS IL-specific), a MACD pilot was executed on the 3 validated hold-out windows (2024 full 400t, 2025 H2 111t, 2023 full 247t) using the promoted broad_fixed_min8_recency_20260603 tables + fixed inherit configs + existing enriched three-way outputs (from volume baselines vs fixed IL).

**Per-strat poor-ctx heatmaps (all 7 strats; poor = prior_candle_return <=0.0005 & adverse_momentum; also poor+pers_long, bad_regime=hmm0/3 or low_vol_ranging/bear_chop, hmm/qb/source slices)**:
- Consistent pattern: stoch/stochrsi dominate poor volume and bad-regime trouble (e.g. 2024 stoch poor 35n wr~54%, bad-regime poor 25n).
- **MACD**: small poor n across (9/4/4/1 in recent_60d); wr mixed/lower in poor/bad in slices (e.g. 2024 9n wr33.3% bad 7n wr28.6%; 2025h2 4n wr25%; 2023 4n wr50%; recent 1n). n <8-10 threshold per window.
- rsi_mean_reversion / atr_squeeze_breakout / bollinger_bands: 0 or <<8 poor incidence (rsi_mr high vol e.g. 127n 2024 but 0 poor; atr/bollinger low n in poor).
- poor+pers_long present where data allows (2024 34n wr50%; 2023 4n); poor wr often >= overall (as validated in 3-win parity + risk red).
- Size on poor cons (~0.61-0.71 vs overall ~0.69-0.70 in prior validated slices).

**Decision (exact Process 3 / Lesson 19 threshold)**: n<8-10 consistent for MACD poor-ctx + no clear lift potential across the windows (small n, mixed wr, period dep; 9/4/4/1). rsi/atr/bollinger even smaller/0. **"IL/tables sufficient; no upstream per evidence"**. (Tables already cover MACD uniformly via strat keys + 12 buckets; dyn ensemble available for bad-regime soft allocation as feature. 5y slices had directional promise for macd in some bad but 3-win per-strat poor-ctx power + natural n did not meet extension bar.)

**Repro / artifacts (light structure execution)**: Dry-run semi_adaptive_rebuild.py --window recent_60d --steps volume,enrich,config,il_run,enrich_il,analyze --min-n 8 --recency --dry-run (volume with independent max_volume.yaml + promoted fixed IL inherit); pandas analysis on logs/enriched_2024_fixed.parquet + 2025h2/2023/recent fixed (or full pilot via semi + temp high-wt macd_pilot config in bad + enrich + same heatmaps). Compare to vol baseline same enriched + 5y reval 62.9% stoch_bad SL. See STRATEGY_REFINEMENT_WORKTREE_PLAN.md (Phase 1 MACD Pilot Execution section) for cmds/slices/decision + Guardian PASS. Gov: todo EXTEND_*, PLAN RPT + "Philosophy Guardian: PASS", no code change (no preemptive upstream). Lighter team (Orch + Guardian + Executor + Heatmap Analyst) used.

This pilot confirms the repeatable process: always run the full per-strat heatmaps on enriched three-ways (reuse or fresh) before any runner extension. Update this doc + lessons if new Rule from future windows/data.

## Probability-Based Extension (New Direction, 2026-06)
As the next evolution after 3-window validation, MACD pilot, and 90d/180d attribution

**Long-window (180d) plain vs full bells example (2026-06):** A direct head-to-head was executed with fresh max_volume plain baseline (108 trades, no IL) vs full config loading the short-pers targeted self-ref tables + table_rich dynamic ensemble (101 trades). Volume retention 93.5%, aggregate size_mult mean 0.771 and dyn_mult 0.893 in the detailed export (conservative IL effects active), WR improved 28.7%→40.6% in the period. Rich coverage limited empirical path on ~7.5% (passthrough reasons), but table-driven dyn and IL advisory layer demonstrably engaged without killing the permissive volume baseline. SBP-specific extra size reduction was neutral on the occurring low-P candidates (P >=0.45 in their buckets per tables + blend). See STRATEGY_REFINEMENT_WORKTREE_PLAN.md "180d Comparison: Plain Vol Baseline vs Full Bells..." section for full commands, metrics table, Guardian PASS, and repeatable process. This provides a real long-window retention + IL contribution data point for the probability/self-ref methodology. (which showed strong has_ref lift, macd as relative opp in tough periods, stoch as primary leak in poor/bad, and IL size/dyn value), introduce explicit probability-driven decision making.

**Ethos (non-negotiable, per directive)**: Mostly soft/continuous (multipliers, preference, soft acceptance — no heavy hard filters or edge-case rules). Probability-driven using rich per-candle (prior_candle_return, adverse_momentum, ATR/entry_atr, volume context, regime_persistence, hmm_label, market_quality_score, hyp_rr, trajectory, quality_components, etc.) + HMM regime to estimate P(success). Self-referential/empirical: historical trade outcomes (from volume baselines + enrich) continuously improve P estimates via lookup tables (build directly on broad_fixed_min8_recency_20260603 + build_empirical_intelligence_tables.py; no heavy ML). More selective (esp. stochastic in difficult regimes: hmm 0/3 + low_vol_ranging/bear_chop + poor ctx) — only with conviction when historical P supports positive outcome. Balance risk reduction with profitability improvement. Maintain philosophy: volume baseline independent/permissive; IL advisory/soft; evidence-based (holdout 3-way/attribution on fresh enriched, Guardian blessing).

**Builds on Existing (no restart)**:
- Rich pipeline (generate_rich... + enrich...): full per-candle features + outcomes (pnl>0 as win).
- Empirical tables: already (hmm, strategy, qb, prior_sign, adverse, pers, ...) -> win_rate, mean_pnl, n, suggested_size_mult (reliability-weighted, min-n, recency, source, fallbacks). Current _score_from_empirical_tables + rich mods + dyn_ensemble + v2 exits already use this for soft.
- Runners (stoch): upstream proxies + conf_mults in bad regimes (tunable via regime_adaptive_params); comments call for "table-driven ... soft in bad (from refined tables bins)".
- IL: graceful passthrough, empirical scoring, auto_refine, dyn (regime + rich + tables for relative weighting).
- Data/gov: 3-win/90d/180d enriched + attribution slices (poor, has_ref via refinement_reasons, size_mult, intel_reason, dyn_ens, regime); semi_adaptive; analyze-export/backtest skills; todos/lessons/PLAN/METHODOLOGY/Guardian/AGENTS (heatmaps/attribution before changes).

**1. Probability Generation (Empirical Lookup Tables)**
Extend current tables (or add parallel "prob" view in builder):
- Bucket key (reuse/extend): (rich_hmm_label, strategy, quality_bucket/mq_bin, prior_sign, adverse_flag, persistence_bucket/pers_long, atr_level/coarse, + stoch-specific proxies like mq/hyp/trajectory/vol_z if useful).
- From aggregated enriched volume baselines (unbiased labels):
  - P_success = (wins + 0.5) / (n + 1)   # smoothed win_rate; or raw if n>=min_n=8
  - Also E_pnl, reliability = n/(n+8), edge (P*win - (1-P)*loss).
- Storch focus initial: low-P buckets in difficult (hmm0/3 + poor + low_mq + pers_long + bad prior/adverse). Tables already surface stoch ~0.25-0.35 WR in many such cells.
- Self-referential/continuous: After new volume baseline + enrich, append to master enriched; rebuild/extend tables (extend semi_adaptive or add "update_prob_tables" step; incremental counts + occasional full). Recency weight + source tracking (already) for drift.
- Output: Extend table JSON/CSV with "success_prob", "reliability", "edge". Load in IL same as empirical_tables.

**2. Soft Usage (Advisory Only)**
In IL (extend _score_from_empirical_tables or add _compute_success_probability):
- P = lookup (or fallback to coarser/global per regime/strat).
- Attach: intelligence_success_prob = P, intelligence_prob_reason = f"empirical_P_{key}_n{n}_wr{win_rate}"
- Soft (initial stoch in bad):
  - If stoch + bad_regime + P < 0.35 (tunable from holdouts): size_mult *= max(0.4, P/0.5); adj_conf *= (0.7 + 0.6*P); reason += f"_low_prob_stoch_P{P:.2f}"
  - High P or good regime/other: mild boost (size/conf *= 0.9 + 0.2*P) or use as preference in dyn_ensemble.
- Sizing: size_mult = table_suggested * (0.5 + 1.0 * P) or soft calibrated Kelly(P, edge).
- Ensemble: feed P/edge to compute_dynamic_ensemble_weights (boost high-P strats in regime).
- Exits/v2: entry P for severity (low P -> more conservative exit_mult).
- Runners (stoch): pass P from IL; modulate upstream proxies/conf_mults (stronger if low P) or soft conviction.
- Always: passthrough fallback; full audit fields/reasons in enriched/exports/Shadow. Never hard veto.

Effect: stoch more selective in low-P historical trouble (reduces leak per attribution) while high-P sub-buckets get full/boosted. Others analogous if data shows P variation.

**3. Phased Rollout**
- **Phase 1 (Basic Scoring, 1-2w, minimal)**: Builder emits success_prob. IL attaches + uses for extra soft size/conf down on stoch bad if low P. No runner change. Validate offline on current 90d/180d/3-win enriched (simulate P-filter vs current IL; deltas in stoch bad/poor n/PnL/WR/SL, volume >90%). Governance: P-sliced attribution + 3-way; Guardian review.
- **Phase 2 (Self-Ref + Broader, 2-4w)**: After new enriched, auto-rebuild (semi_adaptive extension). Use P in dyn_ensemble as prior; v2 severity; conviction sizing. Expand to all strats (P-thresholds/multipliers in bad per attribution). Add live P vs table monitoring. Experiments: A/B paper on same windows.
- **Phase 3 (Full Selectivity + Learning)**: Soft conviction gate in stoch (or IL) for very low P in difficult + poor (low conf/preference). Online bucket updates (running counts or small store + flush). P into future skip_prob output. Full suite (stoch most selective; macd/others conviction where high P). Rolling holdout validation + 5y reval style.

**4. Impact on Stoch vs Others**
- Stoch: Stronger soft prune in low-P bad/poor (current ~30-40% WR cells get extra downweight; high-P preserved). Extends upstream + IL without hard rules.
- Others: Similar if attribution shows P variation (e.g. macd already positive in 180d tough — may increase selective participation in high-P sub-buckets). Overall more "conviction" allocation via dyn + P.

**Tech (Empirical/Lookup, Reasonable Compute)**
- Extend current tables (add success_prob etc. to json/csv). Builder does the work (aggregation + min_n/recency/source). IL: O(1) lookup + arithmetic (same cost as now).
- Data: Enriched volume baselines (current pipeline exact). Consistent features (current generator/enrich). Start with existing 3-win/90/180d (~hundreds trades; stoch dozens in bad).
- Calibration: win_rate (smoothed + blend); validate predicted vs observed on holdouts (add to attribution).
- For paper/live: Negligible (lookup per signal). Rebuild infrequent.

**Risks, Data, Governance**
- Risks: Sparsity (min_n/coarse/blend/fallback — current); drift (recency/source + monitoring); over-select (soft + volume compare); miscal (holdout validation).
- Data: Enriched baselines + rich. Current sufficient for Phase 1; grow for self-ref.
- Governance: Evidence (holdout 3-way/attribution with P-slices + calibration; 5y reval Phase 3); updates (this plan in PLAN; new "Probability Extension" process in METHODOLOGY; lessons; AGENTS IL); Guardian (review on thresholds/changes); todos/PLAN appends with results/deltas/"PASS"; skills for validation.

**Immediate Minimal Experiments (High Signal, Low Effort/Risk)**
1. Pandas offline (1-2h, existing data): On enriched_90d_promoted_* or 180d/3-win. For stoch in bad + poor: compute bucket P(win). Simulate Phase 1 filter (if P<0.35: size*=(P/0.4)). Deltas vs current IL (n/PnL/WR/SL in stoch bad/poor; volume retention). If good lift + retention >85-90%, green for prototype.
2. Builder/IL minimal (read-only, <1d): Post-process table to add success_prob. In IL, for stoch+bad lookup P, attach, extra soft if low P + reason. Run on recent 90d promoted, enrich, P-sliced attribution.
3. If offline promising: dry semi + quick 90d with prototype; Guardian review.

**Governance Updates (this session)**:
- PLAN: Full plan section appended (above; all elements + experiments + risks/gov).
- METHODOLOGY: New "Probability-Based Extension" section added (below; repeatable process + lessons from attribution; update guidance).
- Todos: This planning tracked + closed (plan-prob-*); execution todos added on start.
- Guardian: Review/PASS to be appended (plan satisfies soft/empirical/evidence/build-on-existing/volume-first; no preemp).
- Philosophy: Aligned (soft/continuous/empirical/self-ref/selective for stoch while extensible; build on tables/rich/HMM/IL/dyn; evidence first).

(Orch synthesized after exploration of IL/tables/runners/rich + attribution/3-win/MACD state + living docs. Light team + gov used. Phase 1 prototype executed per order.)

---

## Phase 1 Conservative Prototype (Executed 2026-06, per guardrails)
Lightweight implementation of the probability extension, strictly following conservative start:

- Only extra soft down-weight (size_mult *= 0.75, adj_conf *=0.85) for stochastic in bad+poor when bucket win_rate (P) < 0.42.
- Bad = hmm_label in (0,3) or regime low_vol_ranging/bear_chop; poor from rich/entry_context (prior_candle_return <=0.0005 & adverse_momentum).
- Uses existing table win_rate as the historical P.
- Minimal change: inserted ~15 lines inside _score_from_empirical_tables (after existing stoch_prune), plus attachment of intelligence_success_prob in apply out, plus export field for future artifacts.
- No table changes, no runner changes, no hard filters, all other logic (including prior min-n, soft_prune, auto_refine, dyn) untouched and still applied first.
- Validation: offline sims on 90d/180d promoted enriched (with exact 0.42 threshold) + fresh 90d re-run with prototype active (n=42 match, PnL consistent, no breakage). 180d data would trigger on its 21 low-P (0.381) stoch bad+poor trades (~4% volume hit, negligible PnL delta as their contrib was already low).
- Governance: tracked in todos; export updated to carry the P field; full audit via _phase1_conservative_low_p_stoch_wr... reason tag + intelligence_success_prob.
- Philosophy Guardian: PASS (conservative, only on clearly low P in target group, soft, evidence from sims+fresh run, volume-first as other paths unchanged).

This is the "read-only where possible" starting point. Future phases (self-ref rebuild, broader application) only after additional validation and approval.

Repro for Phase 1: the fresh 90d artifacts (backtest_..._phase1_prototype_il_..., enriched_90d_phase1_prototype_il.parquet); the logic is in intelligence_layer.py (search for "_phase1_conservative").

---

## Probability-Based Extension (New Direction, 2026-06)
[Full text of the plan section from PLAN.md is incorporated here by reference for the living methodology doc; see STRATEGY_REFINEMENT_WORKTREE_PLAN.md for the complete structured plan, phases, tech, risks, immediate experiments, and governance notes. This section serves as the concise repeatable process summary + lessons template.]

**Repeatable Process (builds on 0-4 + attribution)**:
1. Data: Volume baseline (independent max_volume) + enrich (rich features + outcomes).
2. Generate P: Extend build_empirical... (or post-process) on aggregated enriched to compute bucketed success_prob (smoothed win_rate + reliability/edge) using rich per-candle + HMM + historical outcomes.
3. Soft integrate: In IL (extend scorer), attach P + use for modulated size/conf (extra down for low-P stoch bad), dyn_ensemble prior, entry conviction, exit bias. In stoch runner: modulate proxies if low P. Always soft + reasons/audit.
4. Self-ref: After new enriched, append + rebuild/extend tables (recency/source); periodic for live/paper accumulation.
5. Validate/roll: Offline sim on holdout enriched (P-filter vs current IL); 3-way backtest; attribution with P-slices + calibration. Phase per above.
6. Gov: Update PLAN/METHODOLOGY/lessons with results; Guardian review/PASS on changes; evidence from holdouts/attribution.

**Key Lessons from Attribution (apply here)**:
- has_ref (refinement_reasons or dyn deviation) shows repeatable lift (wr/mean, esp 180d) — use P to amplify conviction on high-ref subsets.
- Poor contexts: IL often preserves/improves (wr/sl benefit in 90d; less negative in 180d) — P can add selectivity layer.
- Stoch leak in poor/bad (high n/SL ~63-67% in samples) vs macd positive in 180d — P for stoch in low historical buckets directly targets this without preemp.
- Size/dyn conservatism working (lower size on ref/poor, allocation shift) — P as additional soft prior enhances this.
- Parity to volume holds; natural n varies — P must be soft (volume retention target in validation).
- 180d more informative than 90d for leaks/opps (larger n); always compare to simultaneous vol baseline; report attach % and per-source.

Update this doc + PLAN/lessons/AGENTS on each phase/results. Use light team (Orch/Guardian/Executor/Analyst) + skills (backtest/analyze-export) for validation/rollout. Philosophy: volume loud, IL soft/advisory (now with explicit P as intelligence), evidence/attribution first, build on existing, mostly soft/continuous, self-improving.

Keep the volume baseline loud and the IL soft. Evidence first, always. Probability as conviction, not gatekeeper.

---

**Concise Summary of the Plan**

The plan evolves the IL (already empirical win_rate tables from rich+outcomes for soft scoring) to explicit P(success) estimates for more selective, conviction-driven decisions — especially stoch in low-P bad regimes (hmm0/3 + poor) — while staying soft, empirical (extend current lookup tables), self-referential (periodic rebuild from accumulating enriched), and building on rich pipeline, broad_fixed tables, HMM, dyn_ensemble, upstream stoch, and attribution data.

- Generation: Bucketed historical P(win) = smoothed win_rate from enriched volume baselines (rich features + outcome). Self-ref via rebuild after new data.
- Soft use: In IL/runner, P modulates size/conf (extra downweight low-P stoch bad), feeds ensemble, biases exits/conviction. Multipliers + reasons only.
- Phased: 1 (basic P scoring + stoch bad soft; offline validate on current 90/180d/3-win enriched). 2 (self-ref updates + broader + dyn). 3 (full selectivity + online learning).
- Impact: Storch more selective in trouble (targets leak per attribution) while high-P volume preserved; others gain analogous selectivity/conviction.
- Tech: Lookup extension (cheap, current infra); data = enriched baselines; calibration on holdouts.
- Risks/Mit/Gov: Sparsity/drift (min_n/recency/monitoring — existing); over-select (soft + volume compare); evidence (holdout 3-way/attribution + P-slices); updates to PLAN (full section), METHODOLOGY (new section + repeatable process + lessons), todos/lessons/Guardian/AGENTS.
- Immediate: Pandas offline sim on existing enriched (stoch bad P, simulate filter, deltas). Minimal IL prototype. Guardian review.

All per ethos (soft/continuous/empirical/self-ref/selective/build-on-existing/evidence/volume-first/IL-advisory). Light team + gov used. Ready for low-effort validation then Phase 1.

**What would you like to do next?** (e.g. "run the offline P-validation pandas on 90d/180d enriched and report deltas for stoch bad/poor", "implement Phase 1 prototype in IL + test on recent 90d with promoted", "extend the plan/experiments to other strats or v2 first", "update more governance or run a fresh small-window validation", or other direction.)
As follow-on to the MACD pilot and 3-win validation, focused PnL attribution was run on fresh 90d (2026-02-16..05-17) and 180d (~2025-11-18..2026-05-17) using promoted tables + fixed IL configs vs independent max_volume baseline. Enriched outputs (entry ctx, regime, poor, has_ref via refinement_reasons, size_mult, intel_reason, dyn_ens) enabled slices. (See PLAN attribution section for full tables/cmds/artifacts; n=42-47 for 90d, 124-130 for 180d; % sums are aggregate trade return contrib.)

**Key findings (repeatable for future windows)**:
- **Parity holds**: IL n close to vol baseline (42 vs 47 90d; 124 vs 130 180d); overall sums similar (90d ~+1.25-1.30%; 180d ~-0.15 to -0.35%).
- **By strategy**: 90d all non-stoch/legacy positive or small (stochrsi/rsi_mr/atr/ma +0.15-0.35; stoch/macd +0.10). 180d: macd +0.30 / ma +0.20 / atr +0.10 (opps, esp macd in tough period); stoch -0.50 / rsi_mr -0.30 / stochrsi -0.15 (leaks).
- **By regime**: Positive contrib from bear_chop / low_vol_ranging / bear_trend in IL (e.g. 180d low_vol +0.45).
- **Poor vs normal**: 90d IL poor wr 69.2% / sl 38.5% (better sl than normal 69%); 180d poor less negative overall (-0.05 vs normal -0.30) despite higher sl.
- **IL contrib (has_ref / size)**: Strong has_ref lift - 90d has_ref sum +0.75 (wr 76.9%) vs no_ref +0.50 (wr 65.5%), size 0.76 (conservative); 180d has_ref +0.25 vs no_ref -0.60 (big +0.85 delta), size 0.87 vs 0.98. Size_mult conservatism on ref/poor working (lower exposure, preserved/better wr/mean).
- **Leaks**: Stoch dominant in 180d (-0.50, high poor_n=23, low_vol/bear_chop); rsi_mr/stochrsi negative. In poor: higher sl in 180d (67.6%).
- **Opps**: has_ref subsets (esp 180d lift); macd positive in 180d (consistent with prior 5y/3-win "promise"); ma/atr small positive/low poor; IL/dyn helping in bear/low_vol regimes without volume loss.

**Lessons / guardrails for extension**:
- has_ref (refinement_reasons or meaningful dyn deviation) repeatedly shows value (wr/mean lift, size conservatism) - prioritize in paper/Shadow validation and potential live signals.
- Poor contexts: IL often preserves or improves outcomes (wr/sl); size adjustments effective.
- Non-stoch (macd/ma/atr): can be opps in 180d/tough periods where stoch leaks - supports "IL/tables sufficient" + dyn allocation over upstream for them (no preemp justified).
- 180d more informative than 90d for leaks/opps (larger n); always compare IL vs simultaneous vol baseline; report natural n and attach %.
- Dyn_ensemble + tables provide soft in bad regimes (positive regime contrib); monitor for promotion if sustained has_ref lift + parity.
- Update this doc + PLAN/lessons with new windows; use for 5y reval or live sims.

Repro: run harness with promoted fixed IL / max_volume + --export-csv + detailed; enrich with period rich; pandas groupby strategy/regime/poor/has_ref + sums/means/wr/sl as above. Use light team (Executor for runs, Analyst for slices).

This reinforces the philosophy: volume baseline loud/independent; IL soft/advisory via has_ref/size/dyn (evidence of value); heatmaps/attribution for decisions; no hard gates.

Keep the volume baseline loud and the IL soft. Evidence first, always.
## Phase 2: Self-Referential Table Updates (Executed 2026-06, real example)

**Decision**: Accept Phase 1 conservative prototype (eff_P < 0.45 with n<8 blend to 0.40 for stoch bad+poor only; soft size*0.75/adj_conf*0.85; observed on Jan-Apr 2026 fuller-rich sub with 92% attach, sbp n=19, size 0.878→0.688, group observed P=0.368) as "good enough for now". Shift to making the P (win_rate in the empirical tables) self-referential.

**Why this fits the ethos and prior work**: 
- The tables already are historical P(success | rich_hmm + strategy + quality + entry_ctx (prior/adverse/pers) + outcomes).
- Phase 1 used those P (with conservative eff_P guard). Now instead of tweaking the 0.45 or blend, let the underlying win_rate update from new data.
- Volume baseline stays the independent permissive source of unbiased labels/outcomes.
- IL (scoring, dyn_ensemble, size/conf, success_prob attach, Phase 1 hook) automatically benefits from better P.
- Soft, evidence, lookup, no heavy ML, recency + min-n + source traceability already in builder.
- Extensible: same process works for any strat that shows P variation in poor/bad ctx.

**Repeatable Phase 2 process** (builds on Processes 0-4, attribution, Phase 1):
1. After a paper/live period, scheduled window, or data append: run volume baseline (max_volume.yaml, --export-csv) on the new dates/window (independent, permissive).
2. Enrich the resulting trades with the matching rich_state_parquet for that period (enrich_volume_baseline_with_rich_state.py --source-period --source-year). This gives outcomes + full rich ctx (prior, adverse, pers, mq, hyp, hmm, etc.).
3. Collect the cumulative list of enriched parquets (all prior historical + the new one(s)).
4. Rebuild:
   ```
   python scripts/build_empirical_intelligence_tables.py \
     --enriched <prior1.parquet> --enriched <prior2.parquet> ... --enriched <new_enriched.parquet> \
     --output-dir logs/empirical_intelligence_tables/broad_fixed_min8_recency_selfref_<date>/ \
     --min-n 8 --recency-weight --quality-bucket --entry-ctx-bucket --drop-atr --coarse-persistence
   ```
   (Same flags as the promoted broad_fixed for consistency. Builder aggregates, recomputes win_rate/mean_pnl/n/suggested_size_mult per bucket with source + recency, applies min-n.)
5. (Optional but recommended) Update a promoted or dated fixed inherit config's intelligence_layer.empirical_tables_path to the new dir. IL will use the refreshed P immediately.
6. Validate: re-run attribution or 3-way on a holdout/recent window with the new tables; produce P-sliced views (observed win_rate vs table P for stoch bad/poor and other key buckets); check deltas, retention, has_ref, parity. Append to PLAN + this doc.
7. Guardian review + explicit PASS (with conditions) before treating the new tables as the active promoted for paper/live. Keep old table dirs for rollback.
8. Continuous: after closed paper/live trades, enrich them (entry rich ctx at decision time + final pnl) and feed into the next cumulative rebuild. This makes P truly self-referential from usage data.

**First real execution (2026-06-06, this campaign)**:
- Used the 5 recent enriched with rich+outcome (90d promoted, 180d promoted, 2026janapr_phase1 102t/27 stoch_bad, 90d phase1, 2024 400t).
- Base 710 trades + recency (recent x3) = 1330 effective.
- Sources tracked (2026janapr 102, 180d variants, 2024 400, 90d 42s).
- Output: broad_fixed_min8_recency_selfref_phase2_20260606/ (42 buckets after min-n=8; 10 stoch bad).
- CLI robustness: builder now reliably accepts multiple --enriched (action append + flatten) so the documented "repeated or space-sep" usage works.
- Old promoted (20260603, 87 rows, 9 stoch bad) had low P in trouble cells e.g. hmm3 qhigh prior_neg adv_yes pers_long 0.268 n=41; pers_nan 0.200 n=40; prior_pos adv_no 0.000 n=12. These were the basis for Phase 1.
- New self-ref: stoch bad examples include hmm3 qhigh prior_neg adv_yes pers_med 0.191 n=68 (delta -0.242 vs matched old ~0.433 on similar key); pers_short 0.125 n=8 (new low signal from the recent data). Some buckets rose (recent outcomes in the fed set were better for those exact ctx).
- Key self-ref signal: the pers_med prior_neg+adv_yes stoch bad cell (a recurring poor-ctx trouble pattern) had its P pulled down by the inclusion of the recent low-performing Phase 1 outcomes + recency weighting. Future runs with these (or successor) tables will see lower base P → lower intelligence_success_prob / eff_P → the existing soft Phase 1 (or pure table) down-weight applies more readily exactly where the data now supports it. No manual 0.42/0.45 tweak.
- 42 rows (more than some partial prior attempts) with proper source mix and recency; process proven on the exact data that had the low observed P during Phase 1 observation.

**Lessons from the execution**:
- Feeding the Phase 1 enriched (the runs that used the old P to decide sizing) back into the tables is valid self-ref: the actual realized pnl for those trades updates the historical P for similar rich ctx. If future periods continue to show poor outcomes in the same buckets, P will drop further, increasing selectivity automatically.
- Overlap on fine entry-ctx keys is partial when the enriched set is limited to a few windows (original promoted 87 rows came from broader collection); as the library of volume+enriched grows, more buckets will have robust n and the P will be more granular and current.
- Recency + min-n + source already provide the drift/sparsity controls; no new machinery needed.
- The same tables update benefits all strategies and the dyn_ensemble (P can serve as conviction prior).
- Governance: always validate before promote; append real numbers/deltas; Guardian explicit on each table promotion.

**How it connects to prior**:
- Builds on the probability plan (phases, soft use, risks, gov), the offline P-val (P low in 180d sbp actionable), Phase 1 prototype + refinement (the eff_P logic and guardrails stay; they just read better P now), the attribution (identified stoch leak in poor/bad as the target; has_ref/size value to preserve), and the MACD "IL/tables sufficient" discipline (self-ref P gives the tables more power before considering any upstream).
- Volume baseline remains the source of truth for labels. IL stays advisory/soft.

Update this section with each rebuild (new windows, P deltas on key stoch bad/poor, validation results, any new lessons). Use the light Orch/Guardian/Executor/Analyst structure + todo phase2-* + PLAN RPT + "Philosophy Guardian: PASS".

Keep the volume baseline loud and the IL soft. Evidence first, always. Self-referential P lets the selectivity improve with data.


## Phase 2 Data Expansion for Higher-Quality Self-Referential P (Executed 2026-06, larger historical accumulation)

**Context**: First Phase 2 self-ref rebuild (recent Phase1 + promoted enriched, 710 base trades) produced useful P updates (e.g. key stoch bad poor ctx pers_med prior_neg adv_yes dropped 0.433→0.191) but many fine buckets remained low-n / noisy. Per the principle that probability-based self-improving systems benefit from scale, the next focus is systematic data accumulation for more reliable win_rate / intelligence_success_prob estimates, without further Phase 1 threshold or logic tweaks.

**Plan elements** (repeatable, minimal extension of existing infrastructure):

- **Additional datasets**: All suitable enriched parquets (rich ctx columns present + outcomes, n>=40, source-tagged where available) from full historical windows and recent validated runs:
  - 2020/2021 pers_full (537t + 900t; surprisingly have the prior/adverse/hmm/strategy/rich cols).
  - 2022 full real (487t).
  - 2023 full fixed IL (247t).
  - 2024 phase1 / fixed (400t).
  - 2025 H1 bad-regime + H2 fixed IL (133t + 111t).
  - Recent Phase2 set + promoted/il (180d 124t, 90d variants 42t, 2026 jan/apr + full 102t each).
  - Curate to ~10-12 primary (avoid gross dups; total base 3000+). Rich historical/ and data/historical/ CSVs remain available for any truly missing windows (run new volume + enrich then add).

- **Meaningful scale before next major**: 2000-4000+ base trades (recency-weighted effective higher). Achieved 3227 base / 4539 recency-weighted in first large run → 144 buckets surviving min-n=8 (vs 42 in small Phase2), stoch bad sum n ~555 (vs ~180), individual poor-ctx cells reaching n=94+ (e.g. the tracked pers_med).

- **Process for accumulation and rebuilding**:
  - New data arrives via the usual: volume baseline (max_volume, independent) on window with matching rich_state → enrich script (adds prior/adverse/pers/mq/hyp/hmm + source tag + outcome).
  - Append the new enriched parquet to the cumulative list (maintained in PLAN + METHODOLOGY docs, or a simple text file).
  - Rebuild (direct on builder for multi; same broad_fixed flags):
    python scripts/build_empirical_intelligence_tables.py --enriched [full list of 10-15 paths] --output-dir logs/empirical_intelligence_tables/broad_fixed_min8_recency_large_historical_YYYYMMDD/ --min-n 8 --recency-weight ...
  - Version outputs (large_historical_... dirs). Tables include win_rate (P), n, mean_pnl, n_by_source.
  - semi_adaptive continues to handle per-window volume/enrich/il_run (great for fresh enriched). Large rebuild is the "collect historical list + multi-enrich builder" step (light scripting or manual for now; can add large_rebuild helper to semi later without complexity).
  - Always use recency-weight + source tracking.
  - IL / Phase 1 logic unchanged — just consumes better P from the tables.

- **Risks & mitigations** (same ethos):
  - Remaining sparsity: min-n + regularisation flags + IL fallbacks; scale helps many more cells qualify.
  - Drift (old 2020-22 vs now): recency x3 on recent + per-source audit in tables + future attribution P-vs-realized checks.
  - List maintenance / overlaps: curate once, document; source tags visible.
  - No over-engineering: no new weighting schemes, no ML, no hard gates — just more evidence in the lookup tables.

**Execution example (2026-06-07)**: Inventory identified 11-13 suitable; ran 12 (2020+2021+2022+2023+2024+2025h1+h2+recent 90/180/2026) → 3227 base, 4539 recency, 144 buckets, dir broad_fixed_min8_recency_large_historical_20260607/. Analyst: stoch bad coverage 18 buckets / 555 n (vs 9-10 / ~180 previously); tracked poor cell (hmm3 qhigh prior_neg adv_yes pers_med) n=30 (prom) → 68 (small) → 94 (large), P stabilized ~0.266. Top stoch bad cells now n=36-147. Clear reliability gain from scale while preserving every prior principle.

Update this subsection + PLAN with each large accumulation (new datasets added, scale achieved, P/n improvements on stoch bad/poor ctx, validation notes, Guardian sign-off).

Keep the volume baseline loud and the IL soft. Evidence (now at larger scale) first, always. Self-referential P becomes more trustworthy with data volume.


## Validation of Large Historical Self-Ref Tables (Jan-Apr 2026 + light 90d, 2026-06)

**Context**: After the 3,227-base (4,539 recency) large tables build, performed lightweight harness + enrich + pandas validation on recent high-rich windows (primary Jan-Apr 2026 sub-window with dedicated pers rich, n=102 match to prior Phase1 runs; secondary 90d).

**Key findings (repeatable for future table versions)**:
- Volume retention: Jan-Apr exact n=102==102, rich attach 92% (excellent). sbp group (stoch bad+poor) exactly 15==15.
- P / selectivity effect: Large tables updated the recurring trouble cell (hmm3 qhigh prior_neg adv_yes pers_med) to wr~0.27 n94. When IL hit matching rich states on sbp trades, reasons embedded "empirical_negative_..._n94_wr0.27_..._soft_prune_stoch_bad" (vs prior "n30_wr0.43"). Result: intelligence_size_multiplier on sbp mean 0.536 (large) vs 0.592 (prev tables) — more conservative soft sizing from the self-ref lower P, without volume loss.
- Audit & soft nature: Effects visible in intelligence_reason (exact bucket + wr + n from the tables) + size_multiplier. success_prob column often NaN on these fine-ctx sbp rows (passthrough/no-exact-match paths common even at 144 buckets); practical impact carried in size + reasons. Phase1 refined tags 0/15 (same as prior; specific entries still above eff_P thresh).
- 90d secondary: Lower n (32 vs 42) and attach due to base config/rich differences; less conclusive but consistent direction where attach existed.
- Stability: Larger data produced usable lower P for a key poor stoch bad ctx and measurable downstream soft effect. Some fine poor-ctx stoch still hit "no_table" or forgiving paths — reinforces reliance on IL's soft mechanisms (min-n, forgiving, dyn, upstream synergy) rather than expecting 100% empirical hits.
- No promotion: Validation only. Large tables dir left as-is; temps in /tmp only.

**Lesson for methodology**: Scale improves coverage and P stability for stoch bad/poor (visible wr0.27 n94 vs prior n30), leading to appropriately stronger soft selectivity where the data now supports it. Fine-ctx passthrough remains; this is expected and handled softly by the existing IL. Future large rebuilds should continue to be validated this way (n/attach parity on sbp group + reason audit + size_mult delta on matched poor stoch bad) before any promotion consideration. Update PLAN with each such validation.

Keep volume loud, IL soft, evidence (now including large-table P effects) first.


## Next Phase Approach (post large-tables validation, 2026-06)

**Prioritization (from evaluation)**: 
- Primary: Deeper Analysis on the existing validation enriched artifacts (Jan-Apr large + prev) and the large tables themselves. Focus: dyn_ensemble (P influence on weighting in bad regimes), has_ref + updated P synergy, predicted table P vs realized outcomes on stoch bad+poor, overall P quality/stability (n growth, calibration per poor ctx).
- Secondary (analysis-informed): Targeted data expansion only for gaps identified (e.g. specific poor ctx still low-n or mis-calibrated). Use 2026_full_updated rich + 2026 data slices for later months; append + one rebuild.
- Promotion path: Strictly deferred. Any future candidate promotion requires the deeper analysis, targeted expansion if needed, multiple rigorous holdouts (full vol baseline comparisons, P-realized metrics, dyn/has_ref quantification), and explicit Guardian sign-off. No config or promoted changes yet.

**Immediate low-effort support (executable now)**: Pandas on the Jan-Apr large enriched (and prev baseline) + large csv:
- sbp masks (stoch & bad/hmm 0/3 & poor/prior+adverse).
- Dyn: dynamic_ensemble_mult / reason dist on stoch in bad vs others; correlation with low success_prob or specific wr from reasons.
- has_ref signals: count refinement_reasons or intelligence_reason hits for layer/dyn/refine/upstream; outcome deltas (pnl/size) for tagged vs untagged sbp.
- P vs realized: parse wr/n from intelligence_reason (e.g. "wr0.27_n94") for empirical hits; compare to actual % positive pnl_pct and mean pnl on those trades/buckets.
- Tables snapshot: all stoch bad/poor (n, win_rate, mean_pnl) from the large csv; flag low-n or high-variance cells.
- This produces the evidence to scope any expansion and satisfies "evidence first" before promotion talk.

**Risks considered**: Small sbp samples limit stats (use qualitative reasons + bucket-level); dyn may be passthrough in validation configs (note context); expansion only if analysis shows clear gaps (avoid unfocused work); promotion gated hard.

This keeps the self-referential probability work practical, evidence-driven, and true to soft/empirical/IL-advisory/volume-independent principles. Update this note + PLAN after the deeper analysis and any subsequent steps.

