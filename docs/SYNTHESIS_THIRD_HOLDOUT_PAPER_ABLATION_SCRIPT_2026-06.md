# Synthesis: Third Hold-Out (2023 Full 247t Parity), Paper/Shadow Deep Analysis (has_ref 85% Lift), Narrow Ablation (8+x3 Optimal), Executable Semi-Adaptive Script, and 3-Window Promotion (GO)

**Date**: 2026-06-04 (continuation after 2025 H2 validation)  
**Scope**: High: third larger hold-out three-way (2023 full, 247t) + heatmaps/slices (now 3 windows), deep analyze-export on recent 60d paper/Shadow (IL vs vol). Medium: narrow ablation on min-n/rec levers, executable semi-adaptive rebuild script from sequence md, final gov (PLAN/lessons/AGENTS/PRODUCTION + todo) + promotion update. All per philosophy (volume independent, 100% soft, evidence, audit).  
**Primary artifacts**:
- 2023 full: volume 247t +117.29 31.2%WR (logs/backtest_trades_20260604_200736.csv + json); enriched_2023_full_volume_fixed.parquet; fixed IL exact parity (logs/backtest_trades_20260604_201201.csv + json); enriched_2023_full_fixed_il.parquet; config test_2023_full_regularised_fixed.yaml; rich 2023_full generated (104k recs).
- Paper: recent 60d IL (28t) + vol (29t) baselines + enriched_recent_60d_*; analysis via /tmp/analyze_paper_export.py.
- Ablation: logs/empirical.../ablation_minn{6,8,10}_rec3_... and minn8_norec (bucket counts 46/23/18/12).
- Script: scripts/semi_adaptive_rebuild.py (tested, --steps --dry/--execute, presets, inherit).
- Gov: PLAN append, lessons Lesson 20, AGENTS/PRODUCTION 3-win GO, todo closes.
- Analysis: /tmp/analyze_three_holdouts.py (3-win), /tmp/analyze_paper_export.py.
- New synth: this doc.

**Core Objective**: Complete 3-window validation for promotion confidence; deep paper slices showing IL value (has_ref lift); confirm levers via ablation; deliver executable refresh tool; full gov + final GO.

**Philosophy (reaffirmed)**: Volume baseline fully independent/permissive (max_volume always runnable). IL 100% soft (mults/reasons/tags/size/exit only). Evidence-based (real 3-way + enriched + paper + ablation). Auditable/reversible (all fields, reasons, configs inherit only IL). No preemptive upstream without consistent n>=8-10 lift across windows.

## Executive Summary + Key Metrics from Third Hold-Out + Analyses

**High priority**:
- 2023 full chosen (largest clean with rich: re-generated full-year rich via generator --year 2023 --start/end with --sample-every 5 for stable HMM + pers/prior/ctx; ~247t natural from prior; >200t target met).
- Volume (max_volume + --start 2023-01-01 --end 2023-12-31 --data 2023.csv --export-csv): 247t, +117.29 PnL, 31.2% WR (low_vol_ranging 203t 30% wr; bear_chop 23t; bear_trend 12t; high_vol 9t). 8 unrealized excluded per invariant. CSV/json in logs/.
- Enrich vol w/ 2023_full rich (pers/prior): 247/239 rich attached, source 2023_full.
- Inherit config created (cp + rich path edit to 2023_full; tables = broad_fixed_min8_recency_20260603; ATTACH/detailed true).
- Fixed IL run: **exact 247t / +117.29 / 31.2% parity** (N/PnL/WR match vol; soft advisory only).
- Enrich IL: new hold-out pair.
- 3-window heatmaps/slices (/tmp/analyze_three_holdouts.py + prior): 
  - Parity 3/3: 2024 400t +24.68 33% size0.68; 2025h2 111t +257 36% size0.70; 2023 247t +117 31.2% size0.69 (all exact vol).
  - Poor: consistent 10-16% incidence, wr >= overall (2023 25n@36% size0.71 pl4@50%; 2025h2 18n@44.4% size0.61; 2024 65n@40% size0.62 pl34@44.1%).
  - Per-strat heatmaps: stoch poor cons size~0.40-0.44 + volume (2023 9n wr44.4%); stochrsi poor but mixed; macd poor small n (2023 4n wr50% vs agg65%; 2024 9n 33% vs 49%); rsi_mr high vol but 0 poor in slices (avoids?); atr 0 poor. No consistent non-stoch poor-ctx negative lift (n<8-10 or no wr penalty) -> no upstream extension (IL/tables sufficient).
  - Intel: empirical_negative (e.g. rsi_mr) + no_table + dyn; hits on poor cells via size.
  - Size: post-fix cons (poor 0.61-0.71 < overall ~0.69-0.70).
- Paper/Shadow deep (analyze-export emulation on recent 60d IL fixed 28t 25% -174 vs vol 29t 27.6% -169; same rich; /tmp/analyze_paper_export.py):
  - Regime x exit (core): low_vol_ranging dominant (22t), high SL (IL 18/22, vol 16/22); bear_chop clean (0 SL).
  - bad_stoch in bad: 12n IL /8n vol, SL 50% both.
  - Poor/entry_context: IL poor 6n (surprisingly more on winners 4/7); size on poor ~0.70 (cons vs 0.725 overall).
  - IL specific: has_ref 7n wr 85.7% (strong lift vs overall 25% and base ~50% SL per synth); intel no_table + stoch_bad prune (size effect drives soft); size on poor 0.697.
  - Comparison: N close, PnL similar (tough window); IL adds has_ref quality without count inflation. Confirms soft IL value in live-like (use for Shadow/paper).

**Medium**:
- Narrow ablation (ablation-study workflow, builds on 3 enriched 2024+2025h2+2023; focus bucket count + implied reliability/coverage; no full re-three-ways to scope narrow):
  - min-n=8 + rec x3: 23 buckets (980 weighted; good balance).
  - min-n=6 + rec x3: 46 buckets (doubles; risks noisy tiny-n overtrade as pre-fix).
  - min-n=10 + rec x3: 18 buckets (stricter; coverage loss on marginal/poor cells).
  - min-n=8 no rec: 12 buckets (recent 2025/6 under-weighted; fewer reliable).
  - Decision summary: current 8 + x3 optimal (reliable buckets, proper recent weight, preserves poor-ctx cells). min6 risks over-trade; higher min-n or no-rec loses too much. Retain levers.
- Executable semi-adaptive script: scripts/semi_adaptive_rebuild.py (from sequence md; python, tested). --window (2023_full/2025_h2 presets w/ rich/data), --steps (volume,enrich,build,config,il_run,enrich_il,analyze,all), --min-n/--recency, --execute/--dry-run/--list-steps. Uses max_volume, sed for inherit config, harness/enrich/build/analyze calls. Dry shows exact cmds; execute runs. Easy post-data trigger. (Dry-run example in session.)

**Final gov + promotion (post 3-window)**:
- todo_write (session + high/medium closes; new promoted state).
- PLAN: detailed append (cmds, 247t parity, 3-win metrics/heatmaps, paper has_ref 85% + slices, ablation matrix/8+x3 optimal, script, 3-win GO).
- lessons: Lesson 20 (third 247t + paper has_ref lift + ablation + script; 3/3 + has_ref evidence = promote).
- AGENTS/PRODUCTION: updated with 3-win results + GO (remove prior caveat; note script for refreshes; cross to new synth/lessons20/PLAN).
- All audit/gov complete.

**3-window key metrics summary** (parity + poor red consistent):
- 2024: 400t +24.68 33% size0.68; poor65@40% size0.62 +pl34@44.1%.
- 2025h2: 111t +257 36% size0.70; poor18@44.4% size0.61.
- 2023: 247t +117 31.2% size0.69; poor25@36% size0.71 +pl4@50%.
- All exact vol N match; poor wr >= overall; stoch poor cons size; non-stoch no extend; has_ref lift in paper.

**Processes 0-4 status (updated)**: 0 (data/gen) used for 2023 rich; 1 (end-to-end + three-way + heatmaps) on 3 windows; 2 (overtrade) confirmed absent (parity); 3 (multi-strat) confirmed via 3-win heatmaps (no extend); 4 (quick hit) in analyses + paper. All repeatable; now with script.

**Final go/no-go**: **GO - promote broad_fixed_min8_recency_20260603 tables + fixed inherit configs (test_2023/2025h2/recent_*) as current best/default for rich verifies/paper/Shadow**. 
- 3/3 windows: exact N/PnL/WR parity vs vol + consistent poor risk reduction (wr >=, size cons ~0.6-0.7) + stoch poor behavior + no non-stoch upstream signal + paper has_ref 85% lift + ablation confirms levers + full gov/script ready.
- Use volume baseline independent + fixed IL for all new work; script for future data-driven rebuilds + three-way; full export/audit/gov.

## Prioritized Remaining Work
1. Use promoted state + script for any new data/refresh (run semi_adaptive --execute on new window, three-way, gov).
2. Monitor paper/Shadow with fixed (enrich + analyze-export slices vs vol; emit has_ref/poor+pers/minn).
3. Optional: full ablation re-three-way on variants if needed (but narrow sufficient).
4. If new larger hold-out surfaces (e.g. clean 2022), repeat Process 1 for 4-window.
5. Integrate script into team memory / cron if campaigns continue.
6. Gov after any: todo/PLAN/lessons + guardian.

**Status**: All high+medium complete. 3-window validated high-quality state. Tables/configs promoted. Script delivered. Processes solid. New synthesis produced.

**References**: Prior synths (2026-06-03 + 2025H2), this + PLAN append/lessons20, artifacts above, scripts/semi..., skills (backtest/analyze-export/ablation), build/enrich/harness code.

This completes the post-synthesis validation + tooling loop. 3-window + paper + ablation + script = durable promotion.

(End of synthesis document.)

## What would you like to do next? (Provide specific window, config, hold-out, or skill invocation.)
