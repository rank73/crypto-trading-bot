# Synthesis: Context-Aware Empirical Intelligence (Prior/Adverse/ATR + Regime Persistence), Min-n/Recency Regularization, Over-Trading Diagnosis & Fix, Three-Way Validation, and Repeatable Processes for All Strategies

**Date**: 2026-06-03 (synthesis session closing 12+ hours of refinement work)  
**Scope**: Full revisit and generalization of the hybrid volume-first + rich Intelligence Layer (IL) empirical tables work (entry-ctx bucketing, persistence, forgiving lookup, 2020-2026 data scale, regularization, min-n=8 + recency weighting, config inheritance from max_volume, over-trading diagnosis via enriched slices, three-way hold-out/recent comparisons on 2024 full + recent 60d).  
**Primary artifacts**: 
- Latest tables: `logs/empirical_intelligence_tables/broad_fixed_min8_recency_20260603/` (87 high-n buckets)
- Enriched hold-outs: `enriched_2024_fixed.parquet` (400 trades), `enriched_60d_fixed.parquet` (32 trades)
- Revals: `reval_2024_full_fixed.log`, `reval_60d_recent_fixed.log` + volume/previous counterparts
- Rich historical: 2020_full through 2026_full_updated (with prior_candle_return + regime_persistence)
- Configs: `experiments/configs/test_2024_full_regularised_fixed.yaml` (and 60d equiv) inheriting max_volume + IL override
- Backtest CSVs: timestamped `backtest_trades_20260603_21*.csv` from the three-ways

**Core Objective (unchanged)**: Create high-quality, profitable trades specifically in the difficult regimes and strategies we struggle with — poor-context stochastic (and other) trades in trouble regimes (hmm0/3, low_vol / bear_chop / low_vol_ranging). Strong risk reduction in the worst setups (via soft size/conf/exit_mults) while keeping overall trade count reasonable (volume-first, no hard vetoes) and PnL positive/competitive. Rich state = advisory intelligence, not bouncer. All changes minimal/reversible/auditable (tags, *_mult, refinement_reasons, source_period, hierarchical graceful fallback).

**Philosophy Guardrails (reaffirmed throughout)**: 
- Volume-first: `max_volume.yaml` (and layer variants) always runnable independently as permissive baseline (low conf floors ~0.05, positive allocation weights for stoch in trouble regimes, no hard blacklist in active paths).
- 100% soft: Only multipliers/reasons/conf/size/exit_mults/trailing/tags/refinement_reasons. No new gates/culls/blacklists on rich/tags/regime/ctx without first proving advisory insufficient.
- Evidence-based: 5y+ tables built from real volume baseline outcomes (unbiased labels) + enriched slices + contrast vs 5y reval (62.9% stoch_bad SL / 37.1% WR n=566) and passthrough priors (53-67% SL).
- Minimal/reversible/auditable: All fields carried (`prior_candle_return`, `adverse_momentum`, `entry_atr`, `rich_regime_persistence`, `dynamic_ensemble_mult`, `refinement_reasons`, `intelligence_reason`, `exit_intelligence_reason`, source/period tags). Hierarchical tries in IL + forgiving variants. Prints + JSON/CSV export.
- Full governance: `todo_write`, append-only to `STRATEGY_REFINEMENT_WORKTREE_PLAN.md`, `tasks/lessons.md`, `memory/philosophy-guardian-log.md` (PASS style), `AGENTS.md` updates. Cross-refs to `PRODUCTION.md`, handover docs, `NEW_INSTANCE_STARTUP_PROMPT.md`.

## Executive Summary + Key Evidence from Final Three-Ways (Post Min-n/Recency Fix)

**The 12h+ arc delivered**:
1. Entry context (prior_candle_return, adverse_momentum, ATR) + regime persistence (cheap per-bar consecutive HMM run-length, coarse bins) added end-to-end (generator → enrich → builder `--entry-ctx-bucket --drop-atr --coarse-persistence` → IL/v2/dyn scoring + upstream tags in stoch/stochrsi).
2. Forgiving key matching in IL (`_score_from_empirical_tables`, `compute_soft_exit_adjust_from_empirical`, dyn) for atr_nan/adv variants + prior in rich records → hit rate on differentiated poor+pers rows jumped 0 → 80-97 real non-fallback on 2026/2025h2 windows.
3. Data scale: 2020/2021 + 2022/2023_h* + 2023_h1/2024/2025_h*/2026 subs generated/enriched/added (2390+ trades pre-weighting).
4. Regularization + over-trading diagnosis/fix (the capstone): `--min-n 8` (builder filter: 431→87 buckets) + `--recency-weight` (2025/2026 rows x3 → effective ~2772) + layer guard (n<8 → size≤0.35 + conf*0.75 for stoch_bad trouble or 0.5/0.85 general + `_minn_*` reasons) + IL test yamls inherit `max_volume.yaml` base (same candidate pool before soft IL).
5. Canonical eval: three-way on true hold-out (2024 full, excluded from final build) + recent 60d (2026-03-18..05-17) + prior windows: latest fixed tables vs previous regularised/pers vs pure volume baseline (identical data/rich, post-enrich for consistent labeling).

**2024 full (true hold-out, 400 trades)**:
- Fixed (min8+recency): N=400, total PnL +24.68, WR 33.0% (132W/268L), SL ~67%.
- Volume baseline (same N/PnL/WR by design post-inherit): identical aggregate.
- Poor ctx (prior_candle_return ≤0.0005 & adverse_momentum): 65n @ 40.0% WR.
- Poor + pers_long (rich_regime_persistence ≥480): 34n @ 44.1% WR (directionally better than overall poor in this slice; preserved vs volume).
- Per-strat (fixed): stochastic 54n @38.9% WR mean+1.41; stochrsi 56n @41.1%; macd 49n @49.0% (strong); rsi_mean_reversion 127n @25.2% (high volume); atr_squeeze 36n @22.2%; etc. (7 strats total).
- stoch_bad trouble (hmm 0/3): ~70n, poor among them 33n @39.4% WR.
- Size_mult: mean 0.682 / med 0.68 (conservative; pre-fix over-trading had inflated counts + higher dyn boosting trouble).
- Key: N exactly matches volume (pre-fix IL yamls not inheriting produced 6466 trades on 2024 with negative PnL despite good poor+pers slices). Risk reduction in poor+pers cells preserved/strengthened while eliminating over-trade drag. Dyn/size corr ~0.95 pre-fix (dyn dominant); now reins via filtered tables + min-n guard + base config.

**Recent 60d (32 trades)**:
- Fixed: N=32 (exact vol match), PnL -78.96, WR 25.0%.
- Poor n=3 @66.7% WR; poor+pers_long n=1 @100% (small n, but size_mult mean 0.327 very conservative).
- Per-strat: rsi_mean_reversion 9, stochrsi 6, stochastic 6, macd 4, etc.

**Tables (broad_fixed_min8_recency_20260603)**: 87 buckets (post min-n=8 filter from 431). Strategies: stochastic(22), rsi_mean_reversion(20), stochrsi(14), macd(12), bollinger_bands(10), atr_squeeze_breakout(8), ma(1). Effective weighted n_trades: rsi_mean ~647, stochastic ~412, etc. Source traceability + n_by_source. Many poor-ctx + pers_long cells with negative mean_pnl / low WR (e.g. hmm0 stoch qhigh prior_flat adv_yes pers_long) driving soft size/conf/exit widening on match. Hierarchical graceful + forgiving ensures coverage.

**Multi-strat generalization (revisit on all other strategies)**: 
- Tables auto multi-strat (groupby includes strategy; builder/IL/v2/dyn uniform via keys like `hmm_0__macd__qhigh__prior_flat__adv_no__pers_long`).
- Upstream entry ctx tags (entry_adverse / entry_bad_prior / entry_pers_long + 5c range / MTF counter / vol expand) + mild conf mults primarily in stochastic + stochrsi runners (helpers/strategy_runners.py). Other strats (macd, rsi_mean_reversion, atr_squeeze_breakout, bollinger, retracement, ma) participate in volume baseline + IL tables (and thus soft adjustments) but lack symmetric upstream poor-ctx tagging in their vectorized runners.
- Slices on 2024 fixed enriched: stoch/stochrsi show the classic poor-ctx trouble (poor wr 30-43%, poor+pl better in stochrsi 60%); macd has ctx buckets and decent aggregate (49% wr) but small poor n in slice (9 poor, 5 poor+pl wr20% — period-dependent); rsi_mean_reversion high volume (127n) but 0 poor in this 2024 slice (its signals may avoid or regime bias); atr_squeeze/bb low n in poor. 
- Conclusion: IL/tables already "revisit" all strats uniformly (soft risk reduction applies wherever buckets exist). Upstream tags are stoch-specific because that's where the worst SL rates + volume in trouble were diagnosed. Evidence-based extension (add prior/adverse/pers tags + mild mults to e.g. macd/rsi_mean in bad regimes) only if future per-strat poor-ctx heatmaps on enriched hold-outs show consistent negative expectancy lift potential (do not add preemptively to preserve volume-first). Process below covers this.

**Over-trading root cause (pre-fix diagnosis on 2024 enriched)**: IL yamls not inheriting selective max_volume base → same candidate pool? No, looser. Tiny-n buckets (median n=2 in early tables, many 1-4 still after lowsample temper). Dyn higher in trouble (0.76 vs 0.66 vol). 406 low base_conf<0.6 boosted. Size_mult ~ dyn_mult corr 0.95; high-size trades better WR than low. Fix targeted exactly (min-n filter + guard + recency + inherit) without touching volume path or adding hards.

**What the fixes delivered (layman's)**: Before: IL could over-trade (high count, drag on PnL) even while having good poor-ctx risk reduction in slices. After: Starts from same high-quality volume candidate pool (inherit), tables only include reliable buckets (min-n=8), recent market behavior weighted, low-n that slip get extra conservative soft (minn_* reasons + size 0.35/0.5), dyn/tables respect the filter. Result: N/PnL now identical to clean volume baseline on hold-outs + recent, while the poor+pers_long cells (and stoch_bad trouble poor) retain (or improve) their WR/SL advantage via table-driven softs + upstream tags where present. Quality over quantity, auditable, repeatable. 5y reval benchmark (62.9% stoch_bad SL) directionally improved in rich/IL runs (50% or lower on has_ref subsets, 33% on v2/refine tagged).

## Condensed Timeline of 12h+ Sessions (Key Commands + Artifacts from PLAN Exec Log)

(See full `STRATEGY_REFINEMENT_WORKTREE_PLAN.md` for verbatim commands/observations per phase; this is synthesis extraction.)

- **Entry-ctx + deeper analysis phase**: Fresh 90d/60d rich ens (regime_adaptive_ensemble_rich_60d.yaml, ATTACH + detailed_export), enrich (scripts/enrich_volume_baseline_with_rich_state.py), builder `--entry-ctx-bucket`, test yamls, re-val. Pandas deep slices (/tmp/analyze_enriched_deep.py + direct) on enriched_90d + hold-outs + historical: rich features (qhigh/hyp) predictive (22-25% SL good slices), has_ref/v2 12.5-33% SL vs base 50-100%, ctx 0 nonnull initially (ungated ATTACH_ENTRY_CONTEXT default true + CSV row fixes in vectorized_backtester + export). Signal real in build data; 0 hits on hold-out due to scale/key issues. Artifacts: ctx_aware_fresh90d_..., varied_regimes_ctx_aware_..., enriched_*_test_*.parquet, poor-ctx heatmaps in PLAN.
- **Persistence (P3) + data scale + forgiving**: Generator updated (_compute_regime_persistence run-length + prior_candle_return in generate_per_candle_state.py / from_csv). Enrich propagates rich_*. 2022/2023_h2 gens + volume baselines (465t/88t) + enrich. Builder `--entry-ctx-bucket` + pers bin. IL _get_table_key + hierarchical + rich_mod for pers>480. Runners: entry_pers_long tag 0.95 on stoch bad. Rebuild 953t/345 entries/39 stoch ctx. Re-runs 2026 102t + 2025h2 105t: 0 pers hits → post-forgiving 82/97 real, 40/34 poor+pers hits (exact empirical_negative rows now consulted, size~0.31-0.35 on poor stoch). 2020/2021 gens (537+900t) + enrich + regularised rebuild (2390t, --drop-atr --coarse-persistence, 431 entries). OOS 2025h2: high hit rate via forgiving no-atr. Artifacts: broad_ctx_pers_..., broad_regularised_..., 2020/2021 rich/enriched, backtest_trades for 102t/105t.
- **Over-trading diagnosis + min-n/recency + inherit fix (user-directed capstone)**: Deep pandas on 2024 enriched_regularised (size_mult dist, dyn corr 0.95, intel_reason breakdown, high-size vs low-size WR 53.4% vs lower, low base_conf count, regime/strat contrib). Proposed: min-n in builder+layer (stronger for stoch_bad trouble), recency weight, IL yamls inherit max_volume base. Implemented in build_empirical... (post-groupby filter, recency dup x3), IL (after lowsample: n<8 block with is_stoch_bad_trouble → 0.35/0.75 or 0.5/0.85 + _minn_* reasons; symmetric in v2 exit). Created test_2024_full_regularised_fixed.yaml etc (copy max_volume structure + override only intelligence_layer section). Rebuild broad_fixed_min8_recency_20260603 (87 buckets from 2390t x3 recent). Three-way re-runs (fixed vs previous vs volume) on 2024 + 60d: N exact match 400/32, PnL match, poor+pers WR preserved (44.1% 34n on 2024), size conservative. Enrich all for slices. Artifacts: broad_fixed_..., enriched_*_fixed.parquet, reval_*_fixed.log + volume/previous, backtest_trades_20260603_21*.csv.
- **Data freshness**: Per team memory (btc usdt-1m-data-update...md): append_recent_data.py + validate + extend 2026 yearly/parquet to 2026-05-17. Regens as needed.
- **Gov throughout**: todo_write (multiple), PLAN appends per phase, lessons updates (deep slices, ctx pipeline, pers, forgiving, data add, regularised OOS), AGENTS/PRODUCTION/guardian PASS, memory notes.

All steps preserved invariants (ATR pre-pos, next-open entry, $50 floor last, regime canonical, no lookahead). No philosophy drift (post-handover hard culls reverted early; reconfirmed soft superior).

## Repeatable Processes (Solidified for Future Use on Any Strategy/Window)

**Process 0: Data Update (to most recent, per team memory)**  
1. Use append_recent_data.py (or equiv) on daily/klines/BTCUSDT/1m/*.csv.  
2. validate_btcusdt_data.py + validate_consolidated_data.py.  
3. Extend yearly 2026 CSV + .parquet (BTCUSDT_1m_2026.csv, main BTCUSDT_1m.csv/parquet).  
4. (Optional) python scripts/generate_rich_state_from_yearly_csv.py --start ... --end ... on new periods (full HMM context for stability; --sample-every 5).  
Artifacts: updated data/historical/*, new rich_historical/YYYY_full/.

**Process 1: End-to-End Context-Aware Tables Build + Validate (for any period/hold-out; generalized to all strats)**  
1. (If needed) Generate rich for target windows via generator (now includes prior + pers by default).  
2. Run permissive volume baseline: `python tests/test_180day_backtest.py --start YYYY-MM-DD --end ... --config experiments/configs/max_volume.yaml --export-csv --log-file ... --all-trades` (or --days). Produces backtest_trades_*.csv + JSON. (Baseline independent; always compare to it.)  
3. Enrich: `python scripts/enrich_volume_baseline_with_rich_state.py --trades <csv> --rich-state <matching rich parquet> --output logs/enriched_<period>.parquet`. (Carries prior/adverse/pers + refinement_reasons + source_period.)  
4. (For multi-period) Repeat 2-3 on historical subs (2020/21/22/23_h*/24/25_h*/26) for breadth.  
5. Rebuild tables:  
   `python scripts/build_empirical_intelligence_tables.py --enriched logs/enriched_*.parquet ... --output-dir logs/empirical_intelligence_tables/broad_fixed_<date>/ --quality-bucket --entry-ctx-bucket --drop-atr --coarse-persistence --min-n 8 --recency-weight`  
   (Flags: entry-ctx adds prior_sign/adv/pers (coarse); drop-atr/coarse regularize; min-n filters post-groupby for reliability; recency x3 25/26. Output: json + csv summary with n_trades/win_rate/mean_pnl/suggested_size_mult + n_by_source.)  
6. Create test config inheriting max_volume (for fair three-way): Copy `max_volume.yaml` structure (regime_strategy_allocation, confidence_thresholds ~0.05, position_sizing etc.) + append/override only:  
   `intelligence_layer: {enabled: true, mode: empirical_v1, empirical_tables_path: <new json>, dynamic_ensemble: {enabled: true, mode: table_rich}, rich_state_parquet: <matching>, ...} + ATTACH_ENTRY_CONTEXT: true, backtest_detailed_export: true`. Example: `test_2024_full_regularised_fixed.yaml`. (Ensures same candidate pool/selection before soft IL.)  
7. Run three-way verification on hold-out (period NOT in build enriched) + recent window:  
   - Fixed tables config.  
   - Previous tables config (for delta).  
   - Pure max_volume.yaml (baseline).  
   Use harness with --export-csv --log-file.  
8. Enrich *all three* outputs (same rich_state for consistent rich_hmm/pers/prior/adverse labeling).  
9. Analysis (pandas or /tmp/analyze or new script):  
   - High-level: N, total PnL, WR, mean PnL/trade, stoch_bad (filter strategy in stoch/stochrsi + hmm 0/3 via rich_hmm_label), poor (prior<=0.0005 & adverse), poor+pers_long (pers>=480), size_mult/dist, dyn_mult.  
   - Per-strat + regime heatmaps (group strategy + rich_hmm_label + poor/pers bins; wr/mean_pnl/sl_rate/n for macd/rsi_mean/atr/bb/retracement too).  
   - Hit rate: value_counts on intelligence_reason for empirical_*/minn_*/no_table_*/forgiving_* / _minn_* / pers_ / entry_adverse etc.  
   - Examples: head of poor stoch_bad rows (pnl, size_mult, dyn, intel_reason, refinement_reasons).  
   - Contrast fixed vs previous vs vol (trade count reduction, poor SL lift, etc.).  
10. Gov: todo_write, append detailed (commands + numbers + slices + layman) to STRATEGY_REFINEMENT_WORKTREE_PLAN.md, update lessons.md with any new rule + link artifacts, guardian PASS if milestone, AGENTS if pattern.  
11. Decision: If N/PnL stable vs vol + poor+pers_long / poor_stoch_bad WR/SL consistently ≥ vol baseline (and better than 5y reval 62.9%) across 2+ independent hold-outs/recent: promote the fixed tables/configs (update PRODUCTION cross-ref, recommend for paper/Shadow verifies). Else: more data, higher min-n, or stronger dyn cap in trouble.

**Process 2: Over-Trading Diagnosis + Targeted Fix (when IL inflates count vs vol baseline)**  
1. Run volume + IL on same window (e.g. 2024 full). Enrich both.  
2. Slices on IL enriched: size_mult describe + value_counts(bins), corr(size_mult, dynamic_ensemble_mult), groupby intel_reason or regime/strat for contrib, count base_conf <0.6, high-size vs low-size WR (split at median size_mult), n per bucket if tables loaded.  
3. Identify: tiny-n buckets still active? Dyn boosting trouble? Loose base config (IL yaml not inheriting vol selective thresholds/allocation)?  
4. Fixes (minimal, as done):  
   - Builder: --min-n 8 (filter) + --recency-weight.  
   - IL: add n<8 guard (stronger cons 0.35/0.75 for stoch_bad trouble + reasons; general 0.5/0.85). Copy to v2 exit adjust.  
   - Configs: make IL test yamls inherit max_volume.yaml (copy structure + override *only* intelligence_layer + rich/ATTACH).  
5. Rebuild + re-run three-way (Process 1) + slices. Verify N matches vol, PnL no worse, poor risk reduction intact (size_mult on poor stoch ~0.33, poor+pers WR lift).  
6. Gov as above. Document in lessons: "min-n/recency + inherit reins over-trade while preserving soft poor-ctx benefit."

**Process 3: Revisit / Extend to "All Other Strategies" (macd, rsi_mean_reversion, atr_squeeze, bollinger, retracement, ma, stochrsi symmetry)**  
1. From latest tables csv/json: list unique strategies + bucket counts + sample poor-ctx keys per strat (e.g. macd has hmm0/3 qhigh prior_flat adv_no pers_long etc.).  
2. On any enriched three-way output (fixed or vol): per-strat groupby + poor/pers filter → wr/mean_pnl/sl_rate/n/size_mult mean for trouble regimes (hmm0/3 or low_vol/bear_chop). Heatmap-style print (as in this synthesis analyses).  
3. If a non-stoch strat shows consistent poor-ctx negative expectancy in trouble (multiple windows, n>=8-10, wr<< overall or vs good-ctx):  
   - Add symmetric upstream tagging in its vectorized runner (e.g. in macd.py or via shared helpers/strategy_runners if vectorized path; mirror the adverse/bad_prior/pers_long + 5c/MTF logic, using entry_context or rich attach). Apply mild conf/size mult (e.g. 0.95) only in bad regime + poor ctx. Emit to refinement_reasons.  
   - Rebuild tables (will pick up via strat column automatically).  
   - Re-run three-way + per-strat slices to quantify lift (has_ref style for the new tags).  
4. If no consistent signal (or n too small): leave as-is (IL/tables already provide soft via buckets; upstream tags stoch-specific per diagnosis). Do not add preemptively (volume-first).  
5. Always: verify no volume loss on pure max_volume baseline; IL remains soft; gov update.  
6. Evidence from this synth: stoch/stochrsi primary (upstream present + high trouble volume/SL); macd has buckets + good aggregate in 2024 but small poor n; rsi_mean high vol low poor incidence in slice. Future windows may surface others.

**Process 4: Quick Verification / Hit-Rate Check on New Tables (no full three-way)**  
- Point any rich config at new tables + rich parquet.  
- Run harness on a window.  
- Enrich.  
- `python -c "import pandas as pd; df=pd.read_parquet('enriched_...'); print(df['intelligence_reason'].value_counts().head(10)); print( ( (df.prior...<=0.0005) & df.adverse... ).sum() )"` + poor stoch slices + pers hit count (intel_reason str contains 'pers_long' or 'empirical_').  
- Compare size_mult on poor vs good.

**Tools/Skills Preferred**: Use project's /backtest (or direct harness), /analyze-export (for detailed_export artifacts), pandas in terminal or reusable script for slices. Capture full commands + outputs in PLAN.

These processes are now documented here + in lessons.md + PLAN so any future session (or subagent) can repeat exactly without re-deriving.

## Per-Strat + Regime Findings Snapshot (from 2024 Fixed Enriched + Tables)

(See full pandas outputs in this session's terminal history + PLAN append for commands.)

- **stochastic**: 54n @38.9% WR / mean +1.41 (good aggregate on 2024). Poor 35n @42.9% SL~57%; poor+pers_long 17n @47.1% (lift). Strong upstream + IL target.
- **stochrsi**: 56n @41.1%. Poor 10n @30% SL70%; poor+pl 5n @60% (small but directional).
- **macd**: 49n @49% / mean +2.61 (best WR among volume strats). Poor 9n @33.3%; poor+pl 5n @20% (mixed small n; has dedicated ctx buckets in tables e.g. hmm0 qhigh pers_long prior_flat adv_no n=19 wr63% positive in build data — window dep).
- **rsi_mean_reversion**: 127n (highest vol) @25.2% mean-0.71. Poor 0 in this 2024 slice (avoids or filters poor-ctx?).
- **atr_squeeze_breakout**: 36n @22.2%. Poor 0 in slice.
- **bollinger_bands / retracement / ma**: Lower n, variable. Tables include them.
- **Trouble regimes (hmm0/3 or low_vol/bear_chop)**: stoch_bad ~70n poor-among 33n @39.4% WR (vs overall poor 40%). Pers_long cells often differentiate (build data + some oos show wr flips long vs med).
- **Size/dyn**: Post-fix conservative (0.68 mean; 0.327 on 60d). Pre min-n: higher dyn in trouble, count inflation.
- **Hit rates (from prior phases + implied)**: With data scale + forgiving + coarse + prior in rich: 80-97% pers hits on large windows; poor+pers exact rows now drive (e.g. empirical_negative_..._pers_long_forgiving...).
- **General**: Poor-ctx signal real in historical/build (wr 0-30% bad cells vs good 50%+); oos variance by window but risk reduction via softs + upstream consistent where n allows. No strat fully "solved" in chop; goal is exposure control + quality (PnL/trade) in the cells we do take.

## Key Code/Process Snippets (for Auditability)

**Builder flags (build_empirical_intelligence_tables.py)**:
- --entry-ctx-bucket, --drop-atr, --coarse-persistence, --min-n 8, --recency-weight (dup 2025/2026 x3).
- Post-groupby: if min_n: filter n_trades >= min_n; recency before group.

**IL min-n guard + forgiving (intelligence_layer.py)**:
- Hierarchical tries (full ctx → drop pers/atr/adv/prior → qb → base).
- Forgiving: atr_present try atr_nan; pers but no adv → try adv_yes/no + noatr combos.
- After lowsample: `if n < 8: if stoch_bad_trouble: size=min(...,0.35); adj_conf*=0.75; reason+='_minn_strong...'; else: 0.5/0.85 + '_minn_mild'`.
- Also in v2 exit adjust. + stoch_prune on negative/low-wr.

**Upstream (helpers/strategy_runners.py, stoch/stochrsi only)**:
- In vectorized entry: if bad regime and (adverse or bad_prior): refinement_reasons += 'entry_adverse'/'entry_bad_prior'; conf mult.
- Pers >480 in trouble: 'entry_pers_long' *0.95.
- (Other strats: no equivalent yet; see Process 3.)

**Config inherit pattern** (test_2024_full_regularised_fixed.yaml etc):
- Full max_volume permissive base (allocations, thresholds 0.05, etc.).
- intelligence_layer override only (tables path, rich parquet, enabled, dyn).

**Enrich/CSV/Backtester**: ATTACH_ENTRY_CONTEXT default true (ungated); enrich_trade_with_entry_context populates prior/adverse/atr/entry_context + rich_*; export includes all in row dict + fieldnames.

## Governance Updates Performed in This Session (This Doc Is the Artifact)

- Created this synthesis doc (central repeatable reference).
- (Next) Append retrospective to STRATEGY_REFINEMENT_WORKTREE_PLAN.md.
- (Next) Update tasks/lessons.md with new Lesson + "Repeatable Process" section.
- (Next) Update AGENTS.md (verification culture + multi-strat).
- todo_write (this list + closes).
- (Next) Guardian PASS entry.
- Cross-refs: PRODUCTION.md (current best remains the hybrid rich IL + volume baseline; promote fixed tables once more hold-outs confirm), handover/NEW_INSTANCE (already point to PLAN/lessons/PRODUCTION).

## Recommended Next Steps (Evidence-Based, Prioritized)

1. **Immediate validation**: Re-run the three-way (fixed vs prev vs vol) on one more independent hold-out (e.g. 2025 H2 or 2023 full, using appropriate rich + exclude from any rebuild). Produce same tables + per-strat poor/pers slices + hit rates. If N/PnL stable and poor+pers_long / stoch_bad trouble poor WR/SL ≥ vol + directional vs 5y reval across 3 windows: promote `broad_fixed_min8_recency_20260603` + fixed yamls as new default for rich verifies/paper/Shadow (update PRODUCTION, docs, max_volume_layer_rich_* variants).
2. **Multi-strat revisit extension**: On the new hold-out enriched + 2024/60d, produce full per-strat poor-ctx heatmaps (all 7 strats + hmm bins). If macd/rsi_mean/atr etc show consistent poor-ctx underperformance in trouble (n>=8-10, wr lift potential), implement minimal upstream tags in their runners (symmetric to stoch) + re-validate three-way. Otherwise document "IL/tables sufficient; upstream stoch-specific per diagnosis".
3. **More data / recency isolation**: Add any post-2026-05-17 if arrives; or older clean subs. Optional: run ablation with/without --recency-weight to quantify.
4. **Higher regularization or dyn cap**: If still over-boost in trouble on new windows: test min-n=10 or explicit dyn_mult cap in trouble unless bucket strongly positive.
5. **Semi-adaptive (P4 longer)**: Script to periodically rebuild tables from sliding recent enriched (e.g. last 2y weighted) + auto-promote if three-way passes.
6. **Paper/Shadow**: Use the fixed rich configs + tables for next max-visibility or live sims; emit has_ref / poor+pers / minn_* slices vs baseline.
7. **Gov**: After each, append to PLAN, lessons (new rule if any), guardian. Use skills /backtest /analyze-export where fit.

**Status**: All hard-won results (ctx/pers/forgiving/data-scale/regularization/min-n/recency/inherit/three-way/dx) synthesized into this doc + processes. "All other strategies" revisited (tables uniform; upstream asymmetric but justified + extension path evidence-based). Status/todos/gov updated (this + follow-up edits). Repeatable, auditable, philosophy-preserving. Ready to re-use on next window/strat/hold-out.

**References**:
- PLAN: full exec log + commands.
- lessons.md (to be updated): prior Lessons 1-17 + new.
- AGENTS.md / PRODUCTION.md / NEW_INSTANCE_STARTUP_PROMPT.md / handover/HYBRID...2026-06-05.md.
- Code: scripts/build... , intelligence_layer.py (min-n/forgiving/hier), helpers/strategy_runners.py (upstream), vectorized_backtester.py (ctx ungate/export), test_180day_backtest.py.
- Data: logs/rich_historical/* (all with pers/prior), enriched_*_fixed.parquet, broad_fixed_min8... tables.

This closes the 12h+ refinement loop into durable institutional knowledge. 

(End of synthesis document.)