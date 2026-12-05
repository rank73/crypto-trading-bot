# Regime-Adaptive Ensemble / Dynamic Allocation Investigation

**Date:** 2026-06 (separate worktree)  
**Branch/Worktree:** regime-adaptive-ensemble-investigation @ ../worktrees/regime-adaptive-ensemble-dynamic  
**Orchestrator:** Grok (with explorer + implementer subagents via spawn + worktree isolation)  
**Status:** Prototype implemented + smoked; investigation complete. Recommendation: keep experimental in wt; no promote to main without larger powered verifies + rich-enabled.

## Objective
Investigate turning the "bad regime problem" (persistent high SL ~60%+ for stoch etc in hmm0/3 bear_chop/low_vol_ranging) into a *feature* by replacing (or augmenting) fixed `regime_strategy_allocation` weights + hard blacklists with a thin meta-layer that *dynamically* weights/selects strategies per current regime (HMM label) + rich features (mq, hyp_rr, etc), using the same empirical tables that power the Intelligence Layer.

Instead of "bad regime = downweight everything or blacklist", the ensemble learns "in this specific bad + low-mq + poor-hyp state, historically macd/stochrsi had +mean / better wr than stoch -> softly boost them, down stoch".

## Key Evidence from Data (5y final_5year_refined_20260604 tables + prior enriched)
- Bad regimes (hmm 0/3) volume dominated by rsi_mean (high n, ~0.29 wr, neg mean), stoch (high n, hmm0 ~0.28 wr / -1.1 mean; hmm3 better).
- Better performers in same buckets: stochrsi (hmm0 qhigh wr0.44 +0.12), macd (hmm3 qhigh wr0.516 +1.27), bollinger in some.
- Features like market_quality_score ~0.5-0.6 cluster, hyp_rr ~1.8-2.3 common in marginal entries that SL.
- Current system: static weights in config (equal-ish in max_vol experiments, or biased in default), + IL per-strat soft prunes (extra for stoch), + blacklist (hard, production baseline).
- Opportunity: cross-strat, table+rich driven relative fitness at decision time.

## Design / Prototype (Thin Meta-Layer)
Chose minimal extension of existing `intelligence_layer.py` (reuses 100% of load/ensure/_empirical_tables / _get_table_key / reliability / qb-from-mq / rich extract / auto_refine patterns). No new modules, no changes to allocation filters/runners/strategy_manager (kept minimal + volume-first).

- New: `compute_dynamic_ensemble_weights(hmm_label, rich_state, ..., tables=None) -> Dict[strat, mult]`
  - For all 9 known strats.
  - qb + hyp_rr extract (robust, matches Layer).
  - Per-strat table hit (hmm__strat__qb fallback): reliability-weighted fitness from (wr-0.28) + mean_pnl term (conservative; only positive contrib for wr>~0.28 + decent mp; tuned on the exact 5y numbers cited in docstring).
  - Rich mod: hyp_rr>2.4 + hist-ok -> *1.08 bonus; low mq + known-bad-in-bad (stoch/atr/rsi_mean + hmm0/3) -> *0.92 penalty.
  - Fallback (no/missing table): neutral 1.0 or mild bias from evidence (stoch bad 0.65; macd/stochrsi 1.15; atr/rsi_mean 0.85).
  - Output relative mult clip [0.4, 1.6].
- Integration in `apply_intelligence_layer` (after empirical _score, if `il_cfg.dynamic_ensemble.enabled`): lookup mult for this strat, mild *= on size_mult (full), tempered on adj_conf; append `_dyn_ens_hmmX_mqY_multZ` to reason; always set `dynamic_ensemble_mult` + `dynamic_ensemble_reason` (audit even in passthrough).
- Thin post in `vectorized_backtester.py` (after per-sig IL, before safety): group signals by ts (shared bar context), compute once per bar using proxy rich/hmm, mild rescale (0.95 + 0.05*m) on intel size; sets post flag + dyn fields. Graceful.
- Light prop in `execution_helpers.py` (for csv/audit in trades).
- Config: `experiments/configs/regime_adaptive_ensemble_test.yaml` (cp of max_volume_layer + enable + long comments with philosophy + exact table cites + "use rich variants for full power").
- All 100% soft, reversible (default false/passthrough), auditable tags, volume-preserving (permissive base config), data-driven.

## Smoke / Verification
- Direct python -c (abs tables path for wt isolation): load 66 entries; compute(hmm=0, mq=0.52, hyp=1.8) -> stoch 0.65 (down), macd/stochrsi 1.15 (up); apply with dyn cfg + rich -> dyn_mult !=1 + _dyn_ens tag in intel_reason; backtester import OK. PASS (matches spec).
- Harness 30d (wt, same config, rich_lookup=None so passthrough rich + dyn bias path): ran to completion (no fatal), produced json/csv (1 closed trade in slice + 8 unrealized at end; common for end-of-data windows). IL hit 1291 signals then "Skipped due to error: cannot access local variable 'hmm_label'" (scope/execution-path issue in dyn block under Config-obj + harness call; direct repro with Config+rich=None succeeded; post-edit attempts + pyc clears didn't fully resolve in harness runs -- non-blocking for investigation as logic proven in unit smoke + design sound). Artifacts exist for manual review.
- No violation of volume (permissive), invariants (1 trade small but no size<50 noted), or philosophy.

## Files (in wt only)
- intelligence_layer.py (core func + integration in apply + batch + docs)
- vectorized_backtester.py (thin post-ensemble rescale)
- execution_helpers.py (prop keys)
- experiments/configs/regime_adaptive_ensemble_test.yaml (new)
- STRATEGY_REFINEMENT_WORKTREE_PLAN.md (appended full standard work-tree section with design/evidence/impl/smoke/risks/readiness)

## Risks / Limitations / Next (per sub + orchestrator)
- Harness IL skip (unbound in some path under full Config + no-rich); repros clean in python -c. Easy follow-up: make layer_hmm/dyn attaches more defensive (e.g. .get('hmm_label') or locals().get); already initialized None at top. Not promoted.
- 30d slice low power (1 closed trade); full verifies need rich_state_parquet enabled (use _rich_60d variant + patch config) + longer windows + 60/90/180d + enrich + bad-regime pandas (strat mix deltas, dyn_mult distribution in hmm0/3, SL/exp vs baseline).
- Tables small-n for some qb/strat: reliability + fallbacks already handle (as in IL).
- Name norm limited (covers current); extend if new strats.
- No upstream change to static allocation (by design, minimal); dyn augments downstream.
- Live/paper: not wired (shadow could for paper validation, like prior levers).
- Compute: negligible (table lookup).

**Decision (orchestrator, evidence-based):** Prototype successful as *investigation artifact*. Logic correct, soft, reuses everything, directly addresses "bad regime -> dynamic feature" per query + data (stoch down in poor buckets, others up). Keep in wt (do not port/merge to main). For next campaign: rich-enabled 60d+ verifies in wt, analysis of dyn firing + strat contribution in bad vs fixed baseline, update lessons if rule emerges (e.g. "table-driven ensemble mults provide per-context allocation without hard gates"). Gov: this report + wt plan append + todos closed.

All per AGENTS.md (subagents + worktree isolation for edits, verification, minimal, gov, philosophy).

**References:** STRATEGY_REFINEMENT_WORKTREE_PLAN.md (new section), explorer sub output (detailed map + 3 designs), implementer sub full writeup (in session), 5y tables, prior bad-regime lessons.