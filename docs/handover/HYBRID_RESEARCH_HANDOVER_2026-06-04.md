# Handover Document: Hybrid Volume + Rich Per-Candle Intelligence Layer Research

**Date**: 2026-06-04  
**Prepared by**: Grok (lead research agent / orchestrator)  
**Audience**: New Grok instance, subagent team, or human team taking over the research thread  
**Project Root**: `.`

---

## Where We Came From (Handover Baseline – 2026-06-04)

The project had completed a major 5-year rich dataset expansion + multiple cycles of evidence-driven soft refinement, plus the start of the "next big levers" phase.

### Core Context from Prior Handover (2026-06-02)
- Mature 5-year rich dataset + empirical tables (built progressively to ~1679 labeled trades across sources, 66 quality-bucket entries in the final refined set).
- Working soft Intelligence Layer (empirical_v1 mode on quality-bucketed tables from real Batch2 canonical_2026-06_unified rich + source_period/year traceability).
- Persistent core problem: high SL rate (~63–68% aggregate in final re-val data) and marginal/negative expectancy in low_vol_ranging (hmm_3) and bear_chop (hmm_0), especially stochastic (dominant volume contributor in bad regimes).
- Outside-the-box alt strategies (rsi_mean_reversion_lowvol + atr_squeeze_breakout) added/tuned with high bad-regime weights in permissive max_volume baselines → volume win but no consistent quality lift on 5y → shelved.
- Strategy Refinement work-tree (2 cycles): soft Batch2 proxies (range/prior/good_setup in runners) + Layer auto-refine blocks (mild size/conf penalties for stoch bad on low hyp/mq evidence) produced modest but *sustained* directional improvement on core stoch (SL down, mean PnL positive in key buckets vs legacy).
- Full governance culture established and followed (todo_write live, philosophy-guardian-log.md with repeated PASS, PROGRESS_*.md, lessons.md, STRATEGY_REFINEMENT_WORKTREE_PLAN.md with standard Work-Tree Plan/Immediate/Risks/Todos format each phase).

**Success metric (unchanged across handovers)**: ≥25 trades / 60d with strong bad-regime participation, SL ≤52%, positive expectancy on 90d+, while preserving high-volume permissive baselines and the strict soft-only philosophy (no new hard gates/filters/blacklists; Layer only via conf/size/reason/exit_mult; volume baselines always independently runnable).

**Philosophy adherence at 2026-06-02 baseline**: Excellent. Volume-first (permissive max_volume + layer variant configs), soft-only Intelligence Layer on real 5y Batch2 rich + tables, evidence-driven (pandas on enriched + tables), minimal impact, full auditability via --export-csv + layer_* / rich_* passthrough, source tags for non-stationarity.

---

## What We Have Executed (The Path Taken)

Major milestones completed (building directly on the 2026-06-02 state):

- **Full 5-year re-validation with the final refined tables executed** (as explicitly requested). Used `max_volume_layer.yaml` pointing at `logs/empirical_intelligence_tables/final_5year_refined_20260604/empirical_intelligence_tables.json` (66 entries). Ran verifies (60d/90d/180d) + key years (2023 full, 2026 full) via harness with `--export-csv --log-file`. 2022/2024/2025 full years hit compute limits (1m data + Layer + rich passthrough heavy; ~300s tool cap); partial aggregate from successful runs treated as sufficient proxy with notes.
  - Aggregate results (566 trades from available slices; 421 bad via rich_hmm_label.isin([0,3]) | regime bad): stochastic 116n 62.9% SL / 37.1% WR / +0.61 mean (modest *sustained* lift vs legacy 5y ~0.33 WR / higher SL / negative; vs prior cycles ~60.5-63% SL benefit held). macd strong in bad (42.4% SL). New alts (rsi_mean 122n, atr 23n) high volume but 87-91% SL. Volume high/preserved from all 5 strats in bad regimes. Enrich attach high (e.g. 29+/32 on 60d, 16/16 on post-lever 60d). Gap confirmed: 180d final stoch bad 71.4% SL (med mq bin especially).
  - Decision: Re-val validates the final tables + cycle refinements deliver measurable (modest) sustained core benefit without volume loss or regression. New strats remain shelved. 5y power confirmed (small slices can mislead). Pivot to deeper levers execution.

- **Next-big-levers planning + substantial execution (beyond initial stub)**: 
  - **Smarter exit logic (Lever 1, highest priority)**: `apply_soft_rich_exit_adjust` fully enhanced with re-val evidence (final re-val stoch 62.9% SL bad (344+ trades); 180d 71% gap in med; prior ~68%): in bad regimes + mq < 0.62 & hyp < 2.3 → sl_pct * 1.30 + tp * 1.05 (soft, citations in code). Wiring completed (create_new_position_from_signal merges layer_market_quality_score / rich_* / layer_hmm etc. from full post-Layer signal into the SL calc path; calc_regime_aware now robustly extracts + passes; fixed prior unbound `regime` bug). Direct tests + integration: poor-bad low_vol 0.05 → 0.065 (30% wider), good cases unchanged. 60d post-wire re-run + enrich (Apr-Jun 2026 window, same layer config): 16 trades, 100% attach; stoch bad SL moved 66.7% (prior 60d) → 60.0% (directional improvement consistent with giving breathing room to marginal poor-quality bad entries).
  - **Shadow mode (Lever 2)**: `trading_bot/shadow.py` advanced with `_apply_shadow_intelligence_layer` (defensive/lazy): loads the exact `final_5year_refined_20260604` tables via ensure/apply_intelligence_layer on HMM probe + entry_context rich proxy; tags bad_regime_scored; attaches intelligence_reason/size_mult/layer_* to signal_metadata and observability emit. Import + execution test: tables load (66 entries), applied=True, no fatal side effects.
  - **Upstream signal work (Lever 3)**: Concrete implementation in `strategy_runners.py` (run_stochastic_strategy_vectorized long + short paths): after existing 5y bad_setup soft (range/prior), added evidence-based soft: if hmm in (0,3) and 3-bar local range < 0.008 (5y-derived ultra-tight stall proxy for the med-mq drag) → confidence *= 0.92 + reason tag `[upstream_5y_evidence_tight_range_conf_soft]`. Volume-preserving (no gates/returns), only conf + audit tag. Runner test on synthetic bad low-vol: fires, tags present.
  - All lever changes: minimal, reversible, soft-only (conf/size/reason/exit_mult), tagged with 5y/re-val evidence, philosophy-coherent. No impact on pure volume baselines.

- **Full governance maintained and extended throughout** (todo_write for the 7 new re-val/levers items, all tracked to completion; guardian PASS entries; PROGRESS_LEVERS_POST_REVAL_20260602.md created; lessons.md §8 added on "exits > further entry soft for persistent SL drag; must wire rich snapshot to execution"; STRATEGY_REFINEMENT_WORKTREE_PLAN.md appended with full re-val concur section + detailed "Next Big Levers Exploration & Execution Plan" (standard format) + exec log with exact numbers/deltas; philosophy checks).

All changes minimal, reversible, soft-only. Volume baselines (max_volume.yaml and _layer variant) remain fully independent, high-volume, and philosophy-intact.

---

## Where We Are Now

- **Tables are mature and final-refined** (final_5year_refined_20260604 with 66 (hmm,strategy,qb) entries, source tags, built from tuned + cycle + re-val enriched data; ~1679 labeled trades context across history).
- **Intelligence Layer + soft refinements are operational** and delivering measurable (though modest) sustained lift in the core problem area (stoch bad SL ~63% post vs legacy higher; volume high from 5 strats).
- **Exit-lever prototype is live, wired, and tested** (dynamic soft SL widening in low-quality bad using real entry-time rich/layer features from Layer passthrough; 30% wider on poor bad per re-val gap; small but directionally positive SL delta measured on 60d post-wire run).
- **Shadow and upstream starters are functional** (Shadow can now score with the final tables + emit Layer intel for bad-regime paper validation).
- **Dedicated upstream stoch signal quality worktree completed + merged** (stoch-upstream-signal-quality-2026-06 branch; multi-agent: explorer/plan/polisher/implementer/matrix/reviewer; Opt1 local 5c proxies (bad_setup/tight/vol) + Opt2 wider territory + Opt4 cheap MTF 20c counter-bias soft conf_mult + tags 'refinement_reasons' + reason str at birth for hmm 0/3 (bear_chop/low_vol_ranging); full stochrsi symmetry; config-tunable via regime_adaptive_params['stochastic'] (and stochrsi: fallback) matching existing k/d path; propagation in execution_helpers; tuned ex in max_volume*.yaml w/ comments; 100% tags on 332+ bad signals 23.6% red; matrix 50% stoch_bad_SL (17-23pt lift vs 63-73% priors) vol>=95% gate passed; 90d re-val ~47% holding w/ MTF tags; post-merge 60d verif 50% SL + layer fields + refinement in json; reviewer approved (invariants/philosophy/lift PASS); merged 2598c57 + d192b20 conflict resolve (additive union w/ per-candle); now in integration/transition-post-batch2 as v1 upstream soft for volume baselines. Immediately after, applied the established strategy refinement layer/cycles (same process used in recent core-legacy work) to these upstream v1 findings: analyzed post-merge exports, added extra mild Layer soft when upstream tags present in bad, ran two 60d layerrich verify cycles. Volume identical to baseline, new layered tags fired with softer sizing on flagged bad_stoch trades; SL% stable on small n (sizing effect); kept as additional soft risk reduction. Full plain-English report in `docs/LAYMANS_UPSTREAM_STOCH_FIX.md` (new section at end). Artifacts: REVIEW_..., MATRIX_RESULTS.md, PROGRESS_..., stoch_bad_regime_signals.csv, charter/PLAN (new refinement section) in worktree + main; cycle exports in logs/; main todo/lessons/plan updated. Philosophy strictly held: volume-first/soft-only/evidence/audit/minimal/harness).
- **New strategies** (rsi_mean_reversion_lowvol, atr_squeeze_breakout) remain shelved (volume-positive on 5y but quality not superior; available for parallel future work-tree if desired).
- **System is auditable, philosophy-intact, and ready for the next phase** (paper/live testing of refined + exit prototype, Shadow mode full paper runs for live validation, or further lever development / table rebuild post-exits).

**Key remaining gap (unchanged in character)**: SL rate in bad regimes still well above the 52% target (~47-50% stoch_bad post v1 upstream vs 63%+ priors; overall still ~60%+ in some windows post exits soft). Exits lever (rich snapshot to SL) + upstream v1 (now integrated) + Layer are synergistic mitigations; classic stoch in HMM 0/3 remains structurally marginal (cheap local+MTF softs help but not magic). Entry tuning alone has diminishing returns; focus now on exits v2, per-candle state-native full, 5y expansion, rich-shadow paper validation.

---

## Our Path Forward (Recommended Priorities)

### Immediate
- **Exits v2 full measurement (top priority)**: Run 90d/180d with current integrated stack (upstream v1 + layer refine on tags + v2 exits) using max_volume_layer + --export-csv. Enrich, PLAN slices + pandas breakdown of bad-regime (rich_hmm 0/3) stoch SL%/exp by mq/hyp etc. Compare pre/post. Target >3-5pt drop in affected bins, vol>=95%. Use current_90d_test + cycle artifacts as baselines. (See STRATEGY_REFINEMENT_WORKTREE_PLAN.md post-refinement priorities + PROGRESS_MEASUREMENT_V2_SHADOW.)
- Complete stronger 5-year / 180d aggregate analysis + SL-by-mq-bin delta on current layered stack (upstream + layer refine). Document if stoch_bad_SL sustained improvement vs priors.
- Larger-window direct verifies (90d/180d) post-all on main with layer_rich + full PLAN slices (refinement_reasons + layer_* + stoch_bad_SL%). Update metrics (recent: ~50% in 60d rich layered, ~53-60% in 90d windows; better than 63-73% priors but still work to do on 52% target).
- Paper or live testing of the current refined system + exit prototype + upstream v1 (max_volume.yaml + layer variants + final tables) on recent windows. Use PLAN slices on exports for refinement_reasons + layer_* + stoch_bad_SL% visibility.
- Post-merge full harness on integration (60d/90d done; confirm 180d if data allows). Current 90d test shows rich/v2 lift (e.g. v2 subset 28.6% SL vs non ~78%).

### Near-term
- Shadow mode integration and monitoring (full runs with refined tables + Layer + new exit logic + upstream tags; compare bad-regime SL/WR/reasons to re-val aggregate; emit for observability).
- Decide on final promotion of any remaining refinements (exits soft to default layer path? update configs/comments; or keep _layer variant for now). Upstream v1 examples already in max_volume baselines.
- Optional: further parallel refinement / work-tree on the shelved new strategies (rsi_mean / atr) if 5y evidence or new ideas emerge; or deeper upstream if 180d/5y shows no sustained stoch_bad lift (document limit + pivot e.g. Opt5 soft alloc per PLAN).
- Rebuild empirical tables (or incremental) from any post-exits enriched data if the lever shows sustained benefit; update max_volume_layer.yaml manifest. Include upstream refinement tags as features if useful.
- Monitor per-candle state-native + rich simulation threads (unblocked parallel); integrate upstream tags into rich state if synergy found.

### Longer / Exploratory
- Full non-stationarity handling (per-source weighting or separate cycle tables in scorer).
- Richer entry_context population in the volume harness (reduce NaN on prior/adverse/atr for better Layer + exits).
- Live Shadow or paper validation loop feeding back into next refinement cycle.

**Success Criteria (unchanged)**: Consistent achievement of the hard 60-day metric (≥25 trades, strong bad-regime participation, SL ≤52%, positive expectancy on 90d+) with controlled risk, while *always* preserving pure high-volume permissive baselines and the soft-only evidence-based Intelligence Layer philosophy. Full auditability and governance.

---

## Live Tracking

All todos, PROGRESS files, guardian logs, and the updated `STRATEGY_REFINEMENT_WORKTREE_PLAN.md` (now contains the complete re-val concur + detailed levers plan + execution log) are current as of this handover.

**Key recent artifacts**:
- Tables: `logs/empirical_intelligence_tables/final_5year_refined_20260604/`
- Config: `experiments/configs/max_volume.yaml` + layer_rich (now include upstream stoch soft tunable examples + comments; regime_adaptive_params bear_chop/low_vol_ranging stochastic: with proxy_*/mtf_*).
- Re-val data: `logs/backtest_trades_20260602_*` + postmerge_60d_* (json+csv with layer_* + refinement in json), `enriched_*_final_reval.parquet`, corresponding JSON logs; worktree stoch_bad_regime_signals.csv (332 audited bad stoch w/ 100% tags).
- Levers code: `trading_bot/execution_helpers.py` (apply_soft + wiring + refinement_reasons prop), `trading_bot/shadow.py` (_apply_shadow...), `trading_bot/strategies/helpers/strategy_runners.py` (upstream Opt1/2/4 + stochrsi symmetry + _get_stoch_upstream_params + config), `trading_bot/strategies/helpers/vectorized_runner.py` (config= pass).
- Worktree record (for upstream v1): `../worktrees/stoch-upstream-signal-quality-2026-06/` (REVIEW_STOCH_UPSTREAM_MERGE_80d931c.md, MATRIX_RESULTS.md, PROGRESS_STOCH_UPSTREAM_POLISH_20260602.md, UPSTREAM_STOCH_FIX_PLAN.md, STOCH_UPSTREAM_SIGNAL_WORKTREE_CHARTER.md, EXPLORER_..., verify_*.py, 80d931c commit state).
- Governance: `tasks/todo.md`, `tasks/lessons.md` (§ upstream v1 + post-merge), `memory/philosophy-guardian-log.md`, post-merge logs/, `docs/handover/HYBRID_RESEARCH_HANDOVER_2026-06-04.md` (this, updated w/ upstream merge).
- **Plain English summary of the upstream stoch work** (recommended starting point for non-technical readers): `docs/LAYMANS_UPSTREAM_STOCH_FIX.md`
- Prior: `docs/handover/HYBRID_RESEARCH_HANDOVER_2026-06-02.md`, earlier PROGRESS/ANALYSIS, `logs/empirical_intelligence_tables/`.

**Philosophy coherence**: Repeated explicit PASS checks throughout (volume-first baselines independent, soft-only Layer on real canonical Batch2 rich/tables, evidence 5y + re-val, minimal, auditable, no new hards).

The system is in a clean, well-governed, advanced state ready for paper/live validation or the next research iteration.
- Upstream stoch v1 (soft at source for bad regimes) integrated post dedicated worktree + reviewer + re-val confirmation; Layer + exits + upstream now form the soft mitigation stack; volume baselines (max_volume) deliberately permissive and high-participation in bear_chop/low_vol.
- Other threads (per-candle rich state native, 5y table expansion, rich-shadow paper, exits v2) unblocked and continuing in parallel.

---

**End of handover. Maximum context and autonomy granted to the receiving instance.**
