# Production Configuration

**Last updated**: 2026-06-02 (June 2026 hybrid research state; see below for current best validated)

This document captures recommended settings and the evolution of the trading bot research baseline.

**Legacy May 2026 baseline** (hard gates, for reference only): See the original content archived in git history at commit before 2026-06 work (SMC Phase 3 + hard `regime_strategy_blacklist` for stochastic in bear_chop/low_vol_ranging). That baseline achieved low frequency with defensive posture.

## Current Best Validated State (June 2026 Hybrid Research — Active Frontier)

**Philosophy (enforced across all work)**: Volume-first permissive baselines (max_volume / max_volume_layer) + soft Intelligence Layer (rich per-candle state + 5y empirical tables for advisory scoring/soft mults/reasons only) + upstream signal quality polish at generation time. No new hard gates/blacklists on rich features or regimes. Rich state is **advisory intelligence for entry selection + real-time management**, not a bouncer. All changes minimal/reversible/auditable (tags, reasons, layer_*, dyn_*, v2_*, refinement_reasons always emitted).

**Key validated stack (post upstream v1 merge + ensemble top-level + v2 + rich flow fixes + 90d rich ensemble verify)**:
- **Core volume gen**: Permissive (SMC often disabled in research configs for max visibility; all strats including stochastic enabled in bear_chop/low_vol via allocation weights ~0.10-0.15; no hard stoch blacklist in the layer paths). See `experiments/configs/max_volume.yaml` and `max_volume_layer*.yaml`.
- **Intelligence Layer** (`trading_bot/strategies/helpers/intelligence_layer.py`): 
  - `mode: empirical_v1` (or table_rich).
  - Loads 5y refined empirical tables (e.g. `final_5year_refined_20260604` or full_5year_... 66 entries, n~1473+ from volume baselines + verifies).
  - Soft conf/size from table lookup (hmm x strategy x quality_bucket) + rich mods (mq, hyp_rr, trajectory, adverse, prior, etc.).
  - **Upstream stoch v1 polish integrated**: `refinement_reasons` (upstream_bad_setup_5c, upstream_tight_rng, upstream_vol_expand, mtf:counter_bias_20c_soft, ...) produced in strategy_runners (stoch + stochrsi symmetry) using per_candle_regime + cheap proxies + MTF + config-tunable regime_adaptive_params (in bear_chop/low_vol_ranging). Triggers extra Layer soft (~0.9 size / 0.94 conf) on tagged bad stoch in hmm0/3. Tags fire 100% on bad signals in polisher; visible in 5/8/30 of 60/90/180d trades + 18/24 in 90d rich ens.
  - **v2 empirical exits** (compute_soft_exit_adjust_from_empirical): soft SL/TP mults (0.8-1.6 clip) + reasons "empirical_exit_v2_{key}_n..._wr..." when rich + tables hit poor buckets. Wired in execution_helpers create/check_exits; carries entry rich/layer. Selective lift proven in rich (e.g. v2 bad subsets ~28-59% SL vs non 77-100%).
  - **Regime-Adaptive Ensemble / Dynamic Allocation** (top-level IL feature, ported from dedicated worktree): opt-in under `intelligence_layer.dynamic_ensemble.enabled` (use with rich for power). compute_dynamic_ensemble_weights uses 5y tables + rich (hmm + mq/hyp/prior/adverse/traj) + now refinement_reasons for extra synergy to produce per-sig soft dyn_mult (e.g. stoch ~0.4-0.65 in bad poor buckets; macd/stochrsi ~1.15-1.25 boost). Post-IL bar rescale (group-by-ts mild for same-candle multi-strat fairness + _bar_ens flags). Always emits dynamic_ensemble_* + _dyn_ens_* tags. Turns bad regimes into feature via soft allocation.
- **Verification harness**: `tests/test_180day_backtest.py` (standard --days N --config ... --export-csv --log-file ...). Always produces JSON + backtest_trades_*.csv + (optional enrich with rich_state). Invariants enforced (ATR pre-pos, entry next-open timing, $50 floor last, regime canonical, no lookahead).
- **Shadow / paper**: `trading_bot/shadow.py` supports full stack (_simulate_upstream for tags, _apply_shadow_intel_layer for dyn+refine+layer+v2, paper_bad_regime_comparison emit vs 5y reval 62.9% SL / 37.1% WR n=566 for stoch bad + current reasons). Used for live/paper validation and "what would the rich IL have done".
- **Enrich / analysis**: scripts/enrich_volume_baseline_with_rich_state.py (carries refinement_reasons now); pandas slices on enriched (has_ref benefit, mq/hyp bins, v2 vs non, dyn_mult dist in bad, etc.).

**Recommended configs for research / paper / Shadow validation (current best)**:
- `experiments/configs/max_volume_layer.yaml` (permissive volume + IL passthrough + upstream tags + layer refine; good for baseline + upstream validation).
- `experiments/configs/max_volume_layer_rich_60d.yaml` + matching rich_state_parquet (Batch2 for 60d window) — unlocks full v2 + layer_mq + rich features.
- `experiments/configs/regime_adaptive_ensemble_rich_60d.yaml` + driver `scripts/run_ensemble_verify.py` (dyn top-level + rich; preferred for bad-regime allocation tests + full audit).

**Latest key empirical highlight (90d rich ensemble verify, 2026-06-02, per STRATEGY_REFINEMENT_WORKTREE_PLAN.md and handoff)**:
- 50 trades (vol preserved vs ~53-54 passthrough priors).
- bad 34; stoch_bad 24 @ **50.0% SL**.
- has_real_ref (upstream+layer_refine+dyn tags) stoch_bad: 18n @ **33.3% SL** (vs no_ref 6n @100% — dramatic control on tagged marginals).
- rich attach 16/50; dyn active (14 non-1, _dyn_ens in 50/50 intel_reason); layer_refine prints on upstream-tagged bad stoch; v2 heuristic in edges (full empirical on rich hits).
- Deltas: ~12-17pt lift on stoch_bad vs 180d passthrough (67.6%), reval 5y bad stoch 62.9% n566, prior passthrough 53-60%.
- 60d rich ens analog: 28tr, stoch_bad 12@50%.
- Rec from data + sub RPT: **Promote rich_* configs** for all future verifies/paper/Shadow (surface v2/dyn/refine/power + audit). If larger (180d rich when parquet ready) sustains <~48-52% bad_stoch SL on has_ref slices: integrate as preferred path. Else document "structural limit of classic stoch in hmm0/3 even post upstream+layer+dyn" (cite all n/windows/5y + 120 sims) + pivot (stronger dyn downweight stoch bad per tables; favor macd/stochrsi in chop).

**5y re-val aggregate (final refined tables + verifies + key years, 566tr / 421 bad)**: stoch 116n 62.9% SL 37.1% WR +0.61 (modest sustained lift vs legacy ~0.33 wr / higher SL); macd strong small-n in bad (42% SL); new alts (rsi_mean 122n 87.7% SL) add volume but marginal quality — not promoted to core. Refinements + final tables kept.

**Other**: Full gov (todo_write live, append-only exec logs to PLAN.md + PROGRESS_*.md + lessons.md + guardian PASS entries, AGENTS.md coherence). Philosophy checks repeated PASS on every major phase (vol/soft/evidence/audit/minimal/gov). Hard culls / reality blacklists tried in local experiments post-handover produced worse SL (e.g. 75% on 60d) or volume loss without quality justification — reverted; reconfirmed soft advisory superior for the mandate.

## Legacy May Settings (for comparison / old baselines only)
(See git history or original file pre-2026-06 commits for the hard SMC + hard stoch blacklist in bear_chop/low_vol. Those were superseded by the upstream soft + IL soft + dyn allocation work.)

## Guidance
- For any change touching IL, runners, exits, ensemble, rich flow, or allocation: full --export-csv verify on 60/90/180d (or equiv via skills), enrich, pandas slices (focus bad_stoch has_ref / mq bins / dyn / v2), compare vol/SL/WR/exp vs priors (50% / 33% has_ref benchmark from 90d rich ens), guardian-style philosophy check, update PLAN/lessons/todo.
- Prefer existing skills: /backtest, /analyze-export, /ablation-study.
- Paper/live integration lags (see docs/paper-live-*.md); backtester is the research platform with full stack.
- Never add hard vetoes on rich without first proving (via controlled rich-artifact experiments + Guardian review) that advisory/scoring version is insufficient.

---

**Status (post 12h+ ctx/pers/min-n synthesis 2026-06-03)**: The June 2026 hybrid volume + rich IL + upstream v1 + v2 exits + top-level Regime-Adaptive Ensemble (with 90d rich ens 50tr/24 bad_stoch@50%/has_ref@33.3% as prior control point) remains the active best validated state. Latest refinement solidifies: entry-ctx (prior/adverse/ATR) + regime_persistence (coarse), forgiving hierarchical lookup, 2020-2026 data scale, --min-n 8 + recency in builder/layer (87 reliable buckets), IL test configs inherit max_volume base, three-way validation (2024 hold-out 400t exact vol match post-fix, PnL +24.68, poor+pers_long 34n@44.1% WR preserved, size cons; 60d 32t). All 7 strats covered uniformly in tables (stoch 22 buckets, rsi_mean 20, stochrsi 14, macd 12, bb 10, atr_squeeze 8, ma 1); upstream tags stoch/stochrsi-specific per diagnosis but IL soft applies to all. See full repeatable processes + per-strat slices + evidence in docs/SYNTHESIS_MULTI_STRAT_CTX_PERSISTENCE_MINN_RECENCY_2026-06.md (and STRATEGY_REFINEMENT_WORKTREE_PLAN.md append + lessons #18). 

Promote the fixed tables (logs/empirical_intelligence_tables/broad_fixed_min8_recency_20260603/) + test_*_fixed.yaml as new default for rich verifies/paper/Shadow **only after** re-running three-way + per-strat poor/pers heatmaps on 1+ additional independent hold-out (e.g. 2025 H2 / 2023) confirms N/PnL stable vs vol baseline + poor+pers_long / stoch_bad trouble poor WR/SL consistently >= vol + directional vs 5y reval 62.9%. 

**2026-06-04 update**: 2025 H2 (111t exact parity) + 2023 full (247t exact +117 31.2% wr, poor 25n@36% size0.71) three-ways + heatmaps on all three. 3/3 parity + poor red (wr >= overall, size cons 0.61-0.71); has_ref in paper 85.7% wr lift; heatmaps no non-stoch upstream; ablation 8+x3 optimal. **3-window validated GO: promote broad_fixed_min8_recency_20260603 + fixed yamls as default for rich/paper/Shadow.** Use scripts/semi_adaptive_rebuild.py for refreshes. Start from max_volume + fixed IL + full export/gov. (PLAN append, lessons 19+20, new synth, AGENTS.)

All new work starts from max_volume (or layer) + latest fixed rich IL configs + full export/audit/gov. Old hard-gate is historical only. Philosophy (volume-first soft advisory rich) unchanged.

---

## Phase 5 Flip the Switch (Architectural Unification / Retire Legacy for Richer Work — Live Rollout, 2026-06)

**Per approved plan.md (Inc 3 + Phase 5 success criteria) and todo/roadmap/handover Entry 020**:
- Richer yamls (paper_richer_iter1.yaml + successors that enable intelligence_layer + regime_adaptive_params) are now eligible to drive the **full unified modern stack on live** (testnet-first): native runner birth (refinement_reasons / has_native_richer_tags / upstream_*/poor_ctx_*/quality from strategy_runners + per_candle_context + config) + IL (empirical_v1 + dynamic_ensemble table_rich) + exec/risk helpers parity (via live_execution_adapter for kelly + regime SL/TP + anti + safety; execution_helpers_applied + meta).
- "Flip the switch": the same richer config/yaml produces the validated richer intelligence (soft size/conf/exit nudges + full audit tags) from full backtester harness → paper recent-window (main --config or collection with parity ON) → live streaming (MODE=live with guard + parallel sacred).
- **Sacred always parallel/required**: max_volume.yaml + explicit legacy_baseline preset (parity OFF, thin RiskManager, exact 5-oscillator legacy construction) must remain 100% independent and bit-identical. Run in separate terminal for continuous volume/N/PnL/WR/invariants comparison. Never edit max_volume.yaml or _build_legacy_baseline for richer experiments.
- Deprecation for richer: Shadow/parity_il = pure diagnostic/observer only (pre-signal rich ctx + post rich logs). Legacy path = sacred volume baseline only.
- Current scope (per user): no real keys / authenticated testnet / live trading yet ("we shant be doing real keys yet as that is for live trading and it can wait"). All Inc 3 deliverables (docs, reinforcement, flip sections, three-way + public testnet proxy evidence) complete in paper + bounded public sim scope. Full live evidence package + production eligibility when user explicitly directs readiness.

**Key verified evidence (Inc 2 gate + Inc 3 close)**:
- p4 three-ways (2026-05-01..06-06): sacred max_volume 26 trades, PnL -154.29, WR 34.6% exact prior match (no regression, 100% retention); richer arm N-parity + soft IL/exec effects (size_mult ~0.888 mean on IL subsets).
- Paper richer (full modern + parity): 1879+ records (20260609 jsonl), native/refinement/exec structure on richer arm; 300-candle + 400-step collection clean with correct banners + rich loading.
- Public testnet proxy (Inc 2 "real testnet run", no trading): /tmp/real_testnet_launch.py + sim (USE_TESTNET=true LIVE_RICHER_APPROVED=1 PUBLIC_ONLY; guard passed; richer unified path + native obs/IL/HMM active; parallel sacred cmd documented + runnable independently).
- Sacred parallel: always clean legacy (0 native, correct SACRED banner + Path=SACRED_LEGACY).
- Reinforcement + artifacts: see reinforced paper_richer_iter1.yaml, run_paper...collection.py, main.py banners/guard, report stub, handover 020, INC2_EVIDENCE Inc3 append, todo/roadmap/NEW.

**Exact commands** (paper-safe today; richer live testnet when directed + small size + monitoring):
- Richer paper: `PYTHONPATH=. python scripts/run_paper_diagnostic_collection.py --config experiments/configs/paper_richer_iter1.yaml --replay --replay-steps 400 --replay-window 400`
- Sacred parallel (mandatory): `python main.py --config experiments/configs/max_volume.yaml`
- Richer live testnet (future): `USE_TESTNET=true LIVE_RICHER_APPROVED=1 python main.py --config experiments/configs/paper_richer_iter1.yaml` (term 2: sacred parallel)
- Harness three-way (sacred vs richer): `PYTHONPATH=. python tests/test_180day_backtest.py --config experiments/configs/max_volume.yaml --start 2026-05-01 --end 2026-06-06 --export-csv ...` (repeat for richer yaml); enrich + slices on has_native etc.
- Verify: `PYTHONPATH=. python scripts/integration_p0_verify.py`; inspect jsonl for native fields on richer only; use richer_vs_sacred_report.py on parallel logs.
- Rollback: switch to max_volume.yaml (or richer yaml + preset=legacy_baseline + enable_execution_helpers_parity=false).

**Success (when full live executed)**: richer live produces native richer birth + IL + exec parity effects visible in obs/jsonl/trades; sacred parallel exact prior behavior; evidence package (live reports vs sacred + invariants) committed; docs synced; user can "flip the switch" for richer yaml on live and get the modern intelligence validated in bt/paper.

**Process reminder**: Any future live richer work follows AGENTS (plan mode for arch, todo_write, verification/harness/three-ways, sacred baseline, evidence appends, soft-only). Paper/testnet + sacred parallel + evidence gate never relaxed.

All new Phase 5 work starts from the above + current best research baseline in this file. Philosophy unchanged.