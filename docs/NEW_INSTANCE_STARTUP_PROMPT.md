# NEW_INSTANCE_STARTUP_PROMPT.md

> **SUPERSEDED (2026-07-23)** — Do **not** use this file as primary bootstrap.
>
> | Use instead | Path |
> |-------------|------|
> | **Agent rules (current)** | Root `AGENTS.md` — Champion Decision Mining |
> | **Startup prompt** | `docs/NEW_INSTANCE_CHAMPION_DECISION_MINING.md` |
> | **Plan** | `docs/plans/CHAMPION_DECISION_MINING_PLAN.md` |
> | **Economic SOT** | `docs/decisions/CHAMPION_PROGRAM_SPINE.md` |
> | **Branch** | `champion/soak` |
>
> Body below is **historical** (2026-06 hybrid / refinement PLAN world).

**Crisp Bootstrap for New Grok Build Instance (Current as of 2026-06 session)** — **STALE**

This is the primary quick-reference bootstrap. The living source of truth for evidence, history, and process is `STRATEGY_REFINEMENT_WORKTREE_PLAN.md` (read the "Formalized Process: Generalizing 04.06.26..." section first, then most recent dated sections). Update this prompt + the PLAN with crisp new evidence as work evolves. Always follow AGENTS.md (use `todo_write`, `enter_plan_mode` for non-trivial/ambiguity/high-verify-cost work, spawn subagents for body of work/parallel like historic stoch/HMM03, update all docs/artifacts on evidence).

## Formalized Process Summary (Full Details + 6-Phase Loop in PLAN "Formalized Process" Section)

**Task/Goal**: Systematically visit and improve all weakly performing regime × strategy cells (4 regimes × 5 strats matrix) by generalizing the successful 04.06.26 low_vol_ranging + stochastic (HMM03) work. Primary current targets (from latest 180d richer run + analyzer): high_vol_chaos.stochastic (main drag: 17t regime -9.76 23.5% WR; stoch 10t -7.89 20% WR, 0 has_ref on losers in dev inspection); bear_trend.macd (canceler: 4t -10.50 0% WR inside bear_trend); secondary bear_chop macd/atr/stochrsi and any new flagged by analyzer.

**Philosophy/Principles (Non-Negotiable, from original + reference integration)**:
- Volume sacred: `max_volume.yaml` (and legacy_baseline) untouched and always side-by-side runnable. Start "maximum trades" (permissive/generative rap for target low-n cell) then "dial it back" (soft only).
- Soft-only/advisory: Mild conf/size/exit_* mults + `refinement_reasons` tags only. No hard gates without exhaustive soft evidence + guardian.
- Evidence-first + full audit: harness `--export-csv` + immediate enrich (RichStateLookup on fixed rich_state_2026_...parquet) + pandas/analyzer slices (bad regimes, per-strat, has_ref, size_mult, SL%, tag counts, PnL contrib vs simultaneous sacred baseline). Every signal/trade carries `refinement_reasons`, `has_ref`, `intelligence_size_multiplier`, `exit_sl_mult`/`exit_tp_mult`, `layer_*`, etc.
- Temporal hygiene for purer results: Custom data from BTC/USDT history (long rich_state). Dev slices (e.g. pre-2026-04-01) for diagnosis/deriving numbers; held-out later slices (Apr+) + 90d/60d/180d cross for verify. No peeking at test data for thresholds.
- Bucketing + tagging for ruleset refinement: Generate (volume boost) → tag at birth (upstream_* + custom like wild_chaos_stoch, very_neg_prior, poor_momentum) → bucket by rich features (prior bins, mq bins, pers bins, hmm, date dev/test, adverse) → per-bucket analysis (n/WR/SL/pnl for tagged vs untagged) → refine (bucket-specific mults/conditions in tags/rap/IL quality tiers). Tags + buckets become the observable "ruleset".
- AI drives all (runs, enrich, analyze, diagnosis, edits, docs). Use git history (511cf83 for original stoch proxies/territory deltas; recent for generalization + volume + guards). Subagents for body of work/parallel. Minimal/reversible/auditable. Net PnL + retention ultimate gates. Update PLAN/todos/handover/lessons/NEW on every cycle.

**Process (Repeatable 6-Phase Loop — See Full in PLAN)**:
0. Discovery: Paired sacred (max_volume) + richer harness on window. Enrich. `analyze_weak_cells.py --suggest-next`. Bucket dev slice for flagged cells. Prioritize (high_vol_chaos.stoch primary).
1. Volume Boost (if low n): Rap generative for exact regime/strat (e.g. high_vol_chaos.stochastic bad_regime_deltas +8/-8; bear_trend.macd min_crossover 0.0015). Re-run/enrich.
2. Diagnosis (dev slice only): Filter cell + losers in enriched (entry_time < "2026-04-01"). Bucket stats (prior/mq/pers bins etc.). Identify bad buckets (e.g. high_vol stoch losers prior p25~-0.0053, mq=0.5, high pers; tags often empty).
3. Soft Dials: In runners.py (relevant strat func, LONG/SHORT): local proxies (rng/prior/vol_z) + if bad bucket: conf *= rap_mult + append specific tag (e.g. upstream_wild_chaos_stoch + high_vol_stoch_very_neg_prior if prior < -0.004; poor_momentum for bear_trend macd). Accumulate tags. Attach exit_mults from rap. 
   In yamls (paper_richer_iter1.yaml + regime_adaptive_ensemble_rich_60d.yaml under regime_adaptive_params.regime.strat): full rap (boosted deltas, proxy_th, conf_mults base+bucket, size, poor_ctx, quality tiers, exit_sympathy, tags). Heavy comments with dev-slice numbers, git refs, hold-out note, "soft only".
4. Bucketing/Ruleset Refinement: Post-run, bucket tagged+untagged (dev + full). Per-bucket compare. Refine (stronger/weaker per bucket in tags/rap/IL; quality tiers: has tag + bad bucket (low mq/poor prior) → high_quality vs tier_2). IL/empirical consumes (build with --quality-bucket).
5. Verify: Re-harness (full + held-out slice). Enrich + analyzer (cell d_pnl/d_wr/d_sl/impact, hasr_rich, size_rich for target vs vol; full REGIME + x-STRAT tables). Confirm low_vol protection (no regression, strong WR/PnL). Cross 90d/60d.
6. Doc/Iterate: Append PLAN/todo/handover/lessons/NEW with evidence (dev stats, d_pnl, tags, before/after). Mark cell if success (positive cell deltas + has_ref rise on held-out, regime improvement in bad, volume sacred). Next cell or refine. Git.

**Expected Results & Success**:
- Cell: positive d_pnl vs sacred vol, WR/SL lift, has_ref rising from 0 on previous untagged losers in target, size_m control.
- Regime: directional improvement in bad regimes (high_vol_chaos, bear_chop, bear_trend) toward neutral/positive (cell lifts key; small n limits headline).
- Overall: richer WR/PnL up or competitive, more balanced regimes, low_vol dominant/strong/protected.
- Process: full audit, evidence in artifacts, reversible, volume >=95% in good cells, hold-out holds, documented.
- Not success if aggregates "not moving" while has_ref 0 on key cells or skipped volume boost/hold-out/bucketing.

**Testing/Verification**:
- Paired sacred vs richer on 2026-01-01..06-06 (and 90d/60d sub) + explicit dev (pre-2026-04-01)/held-out (Apr+) slice reporting.
- Harness: `python tests/test_180day_backtest.py --start-date 2026-01-01 --end-date 2026-06-06 --data-file data/historical/BTCUSDT_1m_2026.csv --config experiments/configs/paper_richer_iter1.yaml --export-csv --log-file logs/...`
- Enrich both (use `scripts/enrich_volume_baseline_with_rich_state.py --trades logs/backtest_trades_*.csv --rich-state logs/rich_historical_large_fixed/rich_state_2026_2025-01-01_2026-06-06_every2.parquet --output logs/enriched_...parquet`).
- Analyze: `python scripts/analyze_weak_cells.py --vol-enriched [sacred enriched] --rich-enriched [richer] --output logs/analyze_... --suggest-next`.
- Bucketing/diagnosis: pandas filter dev slice, groupby bins (prior/mq/pers), value_counts tags, per-cell stats.
- Invariants: sacred volume parity in good regimes; no hard gates; everything tagged/audited; three-ways + cross windows.
- AGENTS: harness/enrich/analyzer as gold (high-vis has_ref on bad subsets); paper/Shadow for wiring only (skew noted in reference).

**Current State (Latest 180d re-run post volume boosts + customs; 117t richer +181 43.6% WR)**
- Regimes: low_vol_ranging 69t 50.7% +192.41 (strong, protected); bear_trend 17t 41.2% -0.31; bear_chop 14t 35.7% -1.35 (improving directionally); high_vol_chaos 17t 23.5% -9.76 (primary drag).
- Key: high_vol_chaos stoch 10t 20% -7.89 (0 has_ref on 8 losers in dev pre latest); bear_trend macd 4t 0% -10.50 (canceler inside bear_trend).
- Dev bucketing (pre-Apr, high_vol stoch losers): prior p25~-0.0053 mean~-0.0034, mq exactly 0.5, high pers (mean~934); tags empty pre base/very_neg.
- Completed (per process): rap volume (high_vol_chaos.stochastic bad_regime_deltas +8/-8; bear_trend.macd min_crossover_pct 0.0015); runner customs (high_vol stoch wild_chaos_stoch + base_sympathy 0.86 + very_neg_prior if prior < -0.004 *0.92 + tag; bear_trend macd poor_momentum); IL/runners guards (bad_context only for chop/high_vol/wild; rap low_vol fallback); temporal hygiene (dev for stats/derivation, held-out verify); reference (prior Grok crisp state June 2026) integrated in plan (invariants, workflows, high_vol gap as target, bucketing/empirical cycles, AGENTS, 3-window/hold-out, fixes); analyzer reports (180d_re_run_meaningful, phaseC_custom with cell d_pnl + for targeted e.g. bear_chop macd +10, high_vol stoch +3.5 pre latest, low_vol strong).
- Overall has_ref ~63% (high in low_vol/bear_chop where tags fire); low_vol carrying weight.

**Artifacts (Latest)**
- Enriched: logs/enriched_richer_180d_re_20260614.parquet (117t), sacred counterpart, phaseC/180d reports.
- Configs: experiments/configs/paper_richer_iter1.yaml (volume boosts + rap for targets; ensemble symmetry), regime_adaptive_ensemble_rich_60d.yaml, max_volume.yaml (sacred).
- Code: trading_bot/strategies/helpers/strategy_runners.py (custom proxies + guards + bucket-aware), intelligence_layer.py (has_upstream extension).
- Reports/Plan: STRATEGY_REFINEMENT_WORKTREE_PLAN.md (formalized process + volume prereq + temporal hygiene + bucketing + reference integration + dev stats), tasks/paper-live-integration-todo.md, logs/180d_re_run_meaningful, current_state_suggest.md, phaseC_*, handover, lessons.
- Git: history for original (511cf83 stoch upstream proxies/territory) + generalization (volume, customs, guards, hold-out).

**Reference from Prior Grok Instance (June 2026 Crisp State)**
See PLAN "Reference Integration" subsection. Integrated for thoroughness: stoch IL soft protections (#1-4 + light for rsi/ma), invariants (volume sacred, soft-only, full audit, evidence-first harness/enrich/slices as gold; paper for wiring only due to skew), known high_vol_chaos gap (poor stoch family, low has_ref — now primary target with our volume + bucket customs), AGENTS (plan_mode, todo_write, subagents, update docs), bucketing/quality tiers/empirical refinement cycles (per-bucket on mq/hyp/prior + upstream tags), 3-window hold-out/recent slices for purity, autonomous review fixes (rich data, execution size/anti-mart), workflows, philosophy. Our work generalizes the pattern to high_vol etc. with volume prereq + hold-out + explicit dev bucketing (matching reference's quality buckets/per-bucket stats/has_ref on bad subsets).

**How to Continue (Exact Commands + Pattern)**
- Read this + PLAN formalized process + reference integration + recent dated.
- Run harness (sacred for baseline + richer): `python tests/test_180day_backtest.py --start-date 2026-01-01 --end-date 2026-06-06 --data-file data/historical/BTCUSDT_1m_2026.csv --config experiments/configs/paper_richer_iter1.yaml --export-csv --log-file logs/2026_richer_$(date +%Y%m%d_%H%M).json` (and same for max_volume.yaml sacred).
- Enrich (both): `python scripts/enrich_volume_baseline_with_rich_state.py --trades logs/backtest_trades_*.csv --rich-state logs/rich_historical_large_fixed/rich_state_2026_2025-01-01_2026-06-06_every2.parquet --output logs/enriched_new.parquet`.
- Analyze weak cells: `python scripts/analyze_weak_cells.py --vol-enriched [sacred enriched] --rich-enriched [richer enriched] --output logs/analyze_new --suggest-next`.
- For target cell (e.g. high_vol_chaos.stochastic or bear_trend.macd or bear_chop macd): In enriched, filter dev slice (`entry_time < "2026-04-01"`), bucket losers (prior/mq/pers bins, value_counts tags/has_ref), if low n/has_ref or poor stats (e.g. negative prior + mq=0.5 + high pers for high_vol stoch), boost rap if needed (generative first), design custom upstream in runners.py (local prior/rng/vol_z + if bad bucket: conf *= rap + append tag like upstream_wild_chaos_stoch or very_neg_prior), update rap in both yamls (permissive + dials + bucket-specific + quality tiers), re-verify held-out slice + cross 90d.
- Bucket for ruleset refinement (per prior/mq/pers + tag presence; quality: has tag + bad bucket → high_quality vs tier_2).
- Update PLAN/todo/handover/lessons/this prompt with evidence (dev stats, d_pnl deltas, tags, before/after, git refs). Commit/push.
- Use subagents for parallel (e.g. bucketing multiple remaining cells, doc sync, sub-window run).
- Side-by-side sacred max_volume always. Use /backtest /analyze-export /ablation-study skills. Git for history.

**Current Scope**: Paper + safe bounded sim (no real keys/authenticated testnet/live until explicit user direction). All per volume sacred/soft/evidence/audit/AGENTS.

Update this prompt + PLAN with new evidence. New instance ready to drive next cycle on remaining weak cells using full methodology.

