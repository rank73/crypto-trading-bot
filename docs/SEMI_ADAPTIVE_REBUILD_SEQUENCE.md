# Semi-Adaptive Rebuild Sequence (Lightweight Sketch for Process 0-4 Repeat)

**Date**: 2026-06-04 (post 2025 H2 validation)
**Purpose**: Document the exact commands + skill invocations to repeat the full end-to-end (data update -> volume -> enrich -> (optional breadth) -> build with min-n/recency -> inherit config -> three-way on hold-out/recent -> enrich all -> analyze slices/heatmaps -> gov) without re-deriving. Can be turned into sh/py orchestrator later. Use skills where fit (backtest for recent, analyze-export for detailed JSON, ablation for levers).

Always: `cd . && ...`
Keep volume baseline fully permissive (max_volume.yaml or layer). All soft. Full audit (export-csv, enrich with source, carry fields).

## Process 0: Data Update (to most recent)
1. Follow team memory: `python scripts/append_recent_data.py` (or equiv on daily klines).
2. `python scripts/validate_btcusdt_data.py && python scripts/validate_consolidated_data.py`
3. Extend yearly: update BTCUSDT_1m_2026.csv + .parquet (use append logic).
4. (Opt) Generate rich for new periods: `python scripts/generate_rich_state_from_yearly_csv.py --start YYYY-MM-DD --end ... --sample-every 5` (full HMM context).
Artifacts: data/historical/* , logs/rich_historical/YYYY_full/...

## Process 1: End-to-End Tables Build + Three-Way Validate (any window/hold-out)
1. (If new data) Run Process 0.
2. Volume baseline (permissive, independent):
   - Recent (use backtest skill pattern): `python tests/test_180day_backtest.py --days 60 --config experiments/configs/max_volume.yaml --export-csv --log-file logs/backtest_60d_vol_$(date +%Y%m%d).json`
   - Historical (e.g. 2025 H2): `python tests/test_180day_backtest.py --start-date 2025-07-01 --end-date 2025-12-31 --config experiments/configs/max_volume.yaml --export-csv --log-file logs/backtest_2025h2_vol.json --data-file data/historical/BTCUSDT_1m_2025.csv`
   Note: --all-trades optional. Check invariants ($50 floor, no lookahead).
3. Enrich (use matching rich parquet for window):
   `python scripts/enrich_volume_baseline_with_rich_state.py --trades logs/backtest_trades_YYYYMMDD_HHMMSS.csv --rich-state logs/rich_historical/2025_h2/rich_state_...parquet --output logs/enriched_2025h2_vol.parquet --source-period 2025_h2 --source-year 2025`
   (For recent: find the rich used in config or latest 2026.)
4. (Breadth for build) Repeat 2-3 on historical subs (2020/21/22/23_h*/24/25_h*/26) for 5y+ scale.
5. Rebuild tables (if new data or for fresh):
   `python scripts/build_empirical_intelligence_tables.py --enriched logs/enriched_*.parquet --output-dir logs/empirical_intelligence_tables/broad_fixed_$(date +%Y%m%d)/ --quality-bucket --entry-ctx-bucket --drop-atr --coarse-persistence --min-n 8 --recency-weight`
   (Flags per synth: min-n 8 for reliability, recency x3 recent, drop-atr/coarse for reg, entry-ctx for prior/adverse/pers.)
6. Create inherit test config (for fair three-way; copy max_volume structure + *only* override IL):
   - `cp experiments/configs/max_volume.yaml experiments/configs/test_YYYYMM_window_fixed.yaml` (or from prior test_2024/2025h2)
   - Edit (search_replace or manual): set ATTACH_ENTRY_CONTEXT: true, backtest_detailed_export: true
   - Add/override at end:
     ```yaml
     intelligence_layer:
       enabled: true
       mode: empirical_v1
       empirical_tables_path: logs/empirical_intelligence_tables/broad_fixed_.../empirical_intelligence_tables.json
       dynamic_ensemble:
         enabled: true
         mode: table_rich
       rich_state_parquet: logs/rich_historical/appropriate_for_window/...
     ```
   Example: test_2025h2_full_regularised_fixed.yaml , test_recent_60d_fixed_il.yaml
7. Run three-way on hold-out (period NOT in build enriched) + recent:
   - Volume: as #2 (pure max_volume)
   - Previous tables config (optional delta)
   - Fixed: the inherit yaml above
   Use same --start/--end or --days + --export-csv --log-file for each. Record backtest_trades_*.csv + json.
8. Enrich *all three* (same rich for consistent prior/adverse/pers/rich_hmm labeling).
9. Analysis (pandas or /tmp/ script; use analyze-export skill if on detailed backtest_log JSON):
   - High-level: N, total PnL, WR, mean PnL/trade for vol vs fixed (target exact match post-inherit).
   - Per-strat + regime heatmaps (groupby strategy + rich_hmm + poor/pers bins; wr/mean_pnl/sl/n/size for all 7 strats).
   - poor (prior_candle_return <=0.0005 & adverse_momentum), poor+pers_long (rich_regime_persistence >=480), stoch_bad trouble (strategy in stoch/stochrsi + hmm 0/3 or bear_chop).
   - size_mult describe + on poor vs overall; dyn_mult if present.
   - intel_reason value_counts (empirical_*/minn_*/no_table_*/forgiving_*/entry_adverse etc) for hit rates.
   - Examples of poor stoch_bad rows (pnl, size_mult, intel_reason, refinement_reasons).
   - Contrast fixed vs vol (N match? poor wr/SL lift or cons size?).
10. Gov: todo_write, append detailed (cmds + exact nums + slices layman) to STRATEGY_REFINEMENT_WORKTREE_PLAN.md, update lessons.md (new rule + link artifacts), guardian PASS if milestone, AGENTS if pattern. Cross-ref PRODUCTION.
11. Decision: If N/PnL stable vs vol + poor+pers / stoch_bad trouble WR/SL >= vol (and better than 5y reval 62.9%) across 2+ windows: promote fixed tables/configs (update PRODUCTION, recommend for paper/Shadow). Else: more data/higher min-n/stronger dyn cap.

## Process 2: Over-Trading Diagnosis + Fix (if IL inflates N vs vol)
1. Run vol + IL on same window (e.g. 2024 full or 2025h2); enrich both.
2. Slices on IL enriched: size_mult describe/value_counts, corr(size_mult, dynamic_ensemble_mult), groupby intel_reason or regime/strat, count base_conf<0.6, high-size vs low-size WR (median split), n per bucket from tables.
3. Identify: tiny-n still active? Dyn boosting trouble? Loose base (IL yaml not inheriting vol)?
4. Fixes (minimal): builder --min-n 8 + --recency-weight; IL n<8 guard (0.35/0.75 stoch_bad trouble + reasons; 0.5/0.85 general; copy to v2 exit); force IL test yamls inherit max_volume (copy structure + override only IL).
5. Rebuild + re-run three-way (Process 1) + slices. Verify N matches vol, PnL no worse, poor risk red intact (size on poor stoch ~0.33, poor+pers wr lift).
6. Gov as above. Document in lessons: "min-n/recency + inherit reins over-trade while preserving soft poor-ctx benefit."

## Process 3: Revisit / Extend to All Other Strategies
1. From latest tables csv/json: unique strategies + bucket counts + sample poor-ctx keys per strat.
2. On any enriched three-way (fixed or vol): per-strat groupby + poor/pers filter -> wr/mean_pnl/sl/n/size_mean for trouble (hmm0/3 or low_vol/bear_chop). Heatmap print (as in 2024/2025h2 analyses).
3. If non-stoch shows consistent poor-ctx negative in trouble (multiple windows, n>=8-10, wr<< overall or vs good-ctx): add symmetric upstream tagging in its vectorized runner (mirror adverse/bad_prior/pers_long +5c/MTF logic using entry_context or rich; mild conf/size e.g. 0.95 only in bad+poor; emit to refinement_reasons). Rebuild tables (auto via strat col). Re-run three-way + slices to quantify.
4. If no consistent signal (or n too small): leave as-is (IL/tables provide soft via buckets; upstream stoch-specific per dx). Do not add preemptively (volume-first).
5. Always: verify no volume loss on pure max_volume; IL soft; gov.
6. Evidence from 2024+2025h2: stoch/stochrsi primary (upstream + high trouble vol/SL); macd has buckets + good agg but small poor n; rsi_mean high vol low poor incidence. (2025h2 heatmap confirmed no extension.)

## Process 4: Quick Verification / Hit-Rate Check (no full three-way)
- Point rich config (IL enabled, fixed tables + matching rich) at window.
- Run harness (backtest skill or direct) on window.
- Enrich.
- `python -c "
import pandas as pd
df = pd.read_parquet('enriched_...');
print(df['intelligence_reason'].value_counts().head(10));
print( ((df.prior_candle_return <= 0.0005) & (df.adverse_momentum == True)).sum() );
print( (df.rich_regime_persistence >=480).sum() );
"`
- + poor stoch slices + pers hit count (str contains 'pers_long' or 'empirical_').
- Compare size_mult on poor vs good.
- If poor size cons + hit on poor/pers + N close to vol: good.

## Using Skills (per .grok/skills/)
- **backtest**: For recent 60/90/180d (or paper/Shadow): follow skill (confirm config backtest_detailed_export true for rich; run python tests/test_180day... --days 60 --export-csv --config ...; quick invariant check on newest in tests/logs or logs/; record artifacts; gov).
- **analyze-export**: After rich detailed_export run (backtest_log_*.json + trades csv): locate newest, load/summarize (N/PnL/WR/SL by regime), deep slices (regime x exit_reason priority; stoch in bad; entry_context adverse/prior on losers vs winners; smc if present). Produce md tables + top signals + suggested lesson. Use for diagnosis backing gov.
- **ablation-study**: For focused levers (e.g. min-n 8 vs 6/10, recency x3 vs x2/none): hypothesis + minimal diff; establish baseline (backtest skill 60d+90d rich); apply variant (only build flag or small); re-run same windows; cross-window matrix (N/PnL/SL/regime/shift + poor size); decision + gov (lessons/PRODUCTION). One change at a time; both windows; rich artifacts.

## Turning into Script/Orchestrator (Future)
- Simple: bash script with functions for each step, date stamping, auto naming enriched/backtest_*, logging to PLAN.
- Python: use subprocess for the python calls, argparse for window (start/end or days), --build-tables, --threeway-only, --analyze, --gov, config paths. Parse outputs for N/PnL/WR to auto-compare parity.
- Schedule: via cron or scheduler for periodic on new data append (Process 0 trigger -> rebuild if n new > threshold -> three-way on sliding hold-out -> promote if pass).
- Always preserve: volume first run independent; full --export + enrich; gov at end.

**Example end-to-end for new 2025 H2-like (from 2026-06-04 session)**:
cd ... && python tests/... --start 2025-07-01 --end 2025-12-31 --config .../max_volume.yaml --export-csv --log-file logs/..._vol.json --data-file ...
python scripts/enrich... --trades logs/backtest_trades_... --rich-state logs/rich.../2025_h2/... --output logs/enriched_..._vol.parquet ...
# cp + edit for test_..._fixed.yaml (tables=fixed json, rich=2025_h2)
python tests/... --start... --config experiments/configs/test_..._fixed.yaml --export-csv ...
python scripts/enrich... --trades logs/backtest_trades_... --rich... --output logs/enriched_..._fixed_il.parquet ...
python /tmp/analyze_holdouts.py  # or custom
# todo_write, append PLAN, edit lessons/AGENTS, etc.

**Status**: This + SYNTHESIS_..._2026-06.md + Lesson 18/19 make repeatable by any (human or subagent). Next: implement as executable script if campaigns continue.

(Use with new synth doc for full context.)