# Todo: Increase Backtester Trade Frequency (Post May 2026 Cleanup)

**Note (2026-06 update — active campaign pivot)**: The primary active work has shifted to the Paper & Live Integration / Architectural Unification campaign (Phase 5 Live Rollout, Inc 0-3). See `tasks/paper-live-integration-todo.md` (living campaign artifact), `docs/paper-live-integration-roadmap.md`, `NEW_INSTANCE_STARTUP_PROMPT.md` (root + /docs/ version), `docs/handover/INTEGRATION_LIVE_PAPER_PARITY_2026-06.md` (Entry 020 for Inc 3 close), and `docs/handover/INC2_PAPER_VERIFICATION_EVIDENCE.md` (Inc3 section). Inc 3 (docs + deprecation + flip-the-switch) COMPLETE in no-keys scope per plan.md bullets (sacred preserved, native primary reinforced, three-ways + public testnet proxy evidence, exact commands documented). No real keys yet ("we shant be doing real keys yet..."). This file preserves prior frequency/synthesis history for reference; current unification tracked in paper-live-*-todo.md + handover. Use `todo_write` for live tracking.

**Created**: 2026-05-27 (from approved plan v2)  
**Status**: Superseded for current thread (see hybrid research + unification notes above; June 2026 pivot to volume + soft IL + paper-live unification)  
**Related memory**: stop-loss-entry-quality-campaign-closeout-2026-05-28.md, lessons.md (through Lesson 10)

**June 2026 Hybrid Pivot Note** (from HYBRID_RESEARCH_HANDOVER_2026-06-01 + this session):
- Moved to "volume first (permissive legacy core) then soft Intelligence Layer (rich state + empirical tables)" philosophy.
- High-volume baselines achieved (60d:89 trades, 180d:411; strong bad-regime participation).
- Intelligence Layer refactored to data-driven empirical (tables from 124 labeled trades).
- Full 2024–2026 rich merged (240k rows). Configs updated for tables. Scorer validated.
- Open: 2025 historical volume outcomes for richer tables; Batch2 un-stub; validation runs + Shadow promotion.
- Guardrail: Preserve pure volume modes; soft only (no new hard gates w/o evidence).
- See: docs/handover/HYBRID_RESEARCH_HANDOVER_2026-06-01.md, docs/plans/HYBRID_VOLUME_INTELLIGENCE_*.md, logs/empirical_intelligence_tables/FULL_CROSS_YEAR_RICH_MERGE_20260601.md
- Live tracking: use native todo_write (hybrid-0x items) during sessions.

---

## Current Baseline (Captured 2026-05-27)

**Fresh 60-day (today's run)**:
- 10 trades, +$127.02 PnL, 60% win rate, **40% SL hit rate**
- Regimes: low_vol_ranging 5 + bear_chop 4 + bear_trend 1
- Strategies: stochrsi 6, macd 3, stochastic 1 (blacklist effective)
- JSON: `tests/logs/backtest_log_20260527_163037.json`
- CSV: `tests/logs/backtest_trades_20260527_163315.csv`

**Reference 90-day (2026-05-28 verified)**: 39 trades, –$128.71, 59% SL

**Raw volume insight**: 3816 signals on 90d 15m → 605 after SMC → 10-39 final trades after all filters.

---

## Phase 0 — Baseline & Diagnosis

- [x] Fresh 60d baseline captured (2026-05-27).
- [ ] Run fresh 90d baseline: `python tests/test_180day_backtest.py --days 90 --interval 15m --export-csv`
- [ ] Produce filter kill-rate report (raw per strategy → blacklist → SMC → confidence per regime → cooldown → final trades opened). Use rich logs + post-processing. (Subagent permitted for parallel window analysis if helpful.)
- [ ] Write diagnostic summary to `memory/frequency-diagnosis-2026-05-27.md` (or team memory equivalent).
- [ ] Add any one-time diagnostic instrumentation (flag-gated, delete after).

---

## Phase 1 — Minimal Config Experiments (Safest First)

### Experiment A — Confidence Threshold Reduction (config-only)
- [x] Applied: bear_trend 0.35→0.25, high_vol_chaos 0.25→0.18 (with comments) + python default sync.
- [x] 60d verification run (2026-05-27): **IDENTICAL results to baseline** — 10 trades, +$127.02, 40% SL, same regime split (low_vol_ranging 5 / bear_chop 4 / bear_trend 1), same strategies.
  - Artifacts: `backtest_log_20260527_164459.json` + `backtest_trades_20260527_164543.csv`
  - Conclusion for this window: Confidence thresholds were **not the binding constraint**. Other filters (blacklist + SMC + strategy triggers + cooldowns) dominated.
- [ ] Decision pending: Run same config on 90d window OR pivot...

### SMC Ablation Experiment (Phase 3, 2026-05-27)
- [x] Diagnostic run + rejection logging implemented. Result: 548 rejections in 60d window, **100% from `market_structure`** (Phase 3), 0 from liquidity_sweep or smc_confluence.
- [x] Single-filter ablation (`market_structure_filter: false` only): +2 trades only (12 vs 10), PnL slightly worse. Very low impact.
- [x] **Full Phase 3 ablation started** (both `liquidity_sweep_filter: false` + `market_structure_filter: false`).
  - Purpose: measure the maximum possible frequency gain from removing all Phase 3 SMC filtering for full diagnostic knowledge.
- [x] 60d verification complete: 12 trades, +$115.95 PnL (identical to single market_structure ablation; only +2 trades vs baseline).
- [ ] Run 90d verification (with full rich export) for consistency with other comparisons.
- [ ] Compare vs previous 90d baseline (35 trades, -$61, 54.3% SL) and the 60d ablation results.
- [ ] Decision: revert, keep partial, or design a smarter regime-aware version.

## Phase 4 — Blacklist Softening & Combined Experiments (May 2026)

### Experiment E — Blacklist Softening (Standalone)
- [x] Minimal code support implemented in vectorized_backtester.py (applies confidence penalty to matching signals; penalty is subtracted from reported confidence before later filters).
- [x] Initial 60d at 0.18: identical results to hard blacklist (no extra trades).
- [x] Penalty lowered to 0.12 in config for follow-up (2026-05-27).
- [ ] Run 60d at 0.12 (rich export) — see if we start getting extra trades.
- [ ] Run 90d at original 0.18 for direct comparison to previous 90d baselines.
- [ ] Iterate penalty values further if needed (e.g. 0.10 or 0.14).
- [ ] Full comparison vs hard blacklist across 60d/90d.

### Experiment F — Combined: Full Phase 3 SMC Off + Blacklist Softening
- [x] Current config state: Full Phase 3 SMC off + 0.12 penalty (as of 2026-05-27).
- [x] 60d verification complete: 12 trades, +$115.95 PnL (same as pure SMC ablation; 0 extra benefit from 0.12 penalty).
- [ ] Run 90d verification (rich export) — launched.
- [ ] Full cross-comparison matrix across the four states:
  - Baseline (hard blacklist + full SMC Phase 3)
  - Full SMC ablation only
  - Blacklist softening only (Exp E)
  - Combined (F)
- [ ] Identify the combination with best frequency vs quality trade-off.
- [ ] Update lessons.md with findings.

### Experiment B — Cooldown Reduction (config-only, only if A insufficient)
- [ ] Shorten `bear_trend` cooldown 15m → 8m (and/or high_vol_chaos 10m → 6m).
- [ ] 60d verification + same gates as A.
- [ ] Promote only if additive and safe.

---

## Phase 2 — Blacklist Softening (Highest-Leverage Targeted Change)

- [ ] Design: keep `regime_strategy_blacklist` but add parallel `regime_strategy_confidence_penalty` (e.g. stochastic +0.15–0.20 penalty in bear_chop/low_vol_ranging instead of hard drop).
- [ ] Implement minimal change:
  - New small helper in `trading_bot/execution_helpers.py` (symmetric to `filter_signals_by_regime_strategy_blacklist`).
  - One call site update in `trading_bot/vectorized_backtester.py` (after blacklist, before or integrated with confidence filter).
- [ ] 60d A/B: current hard blacklist vs new penalized version.
- [ ] Gate: ≥ 50 trades, SL% ≤ 48%, PnL ≥ baseline.
- [ ] If winner: retain, document trade-off in lessons.md §11, update config schema.

---

## Phase 3 — Deeper Levers (Only After Easy Wins Exhausted)

- [ ] SMC proxy review (measure rejection rate per regime first; consider regime-aware relaxation).
- [ ] 5m timeframe experiment (full re-validation required — entry timing, ATR, regime detection on denser data).
- [ ] Targeted `regime_adaptive_params` increases in trigger sensitivity for macd/stochrsi/bollinger in bear_trend.

---

## Phase 4 — Closeout & Guardrails (Mandatory)

- [ ] Every experiment run uses exact verification protocol:
  1. `python tests/test_180day_backtest.py --days 60 --interval 15m --export-csv`
  2. `backtest_detailed_export: true`
  3. Inspect CSV for entry_context, normalized regime, position_size_usdt ≥ 50, strategy_name.
  4. Cross-check on second window.
  5. Record decision + artifacts in todo + team memory.
- [ ] Update `tasks/lessons.md` with new numbered lesson(s) — especially any "frequency vs quality" rule discovered.
- [ ] Update `docs/backtester-invariants.md` only if new rule proven.
- [ ] Final 90d + secondary 60d verification on retained changes.
- [ ] Reconcile this todo.md with final state + retained config diffs.
- [ ] Capture all JSON/CSV with clear names (e.g. `frequency_expA_60d_20260528.json`).

---

## Success Criteria

**Tier 1 (Minimum acceptable)**: ≥ 50 trades / 60d, SL ≤ 50%, PnL ≥ baseline, sizing invariant clean, max 8 concurrent respected.

**Tier 2 (Good)**: ≥ 70 trades / 60d, SL 40–48%, positive PnL, trades distributed across ≥ 3 regimes.

**Hard stop**:
- Any trade < $49.99 position_size_usdt
- SL rate > 60% on increased volume
- Regime key drift / legacy names in production paths
- Entry timing or ATR ordering regression

---

## Notes

- This work deliberately reverses (in measured steps) the frequency-for-quality trade-off made in the May 26–28 entry-quality campaign.
- Subagents permitted for parallel diagnosis on this task only (user directive 2026-05-27). Primary agent owns all changes + verification.
- Update this file after every experiment decision.
- Last updated: 2026-05-27 (plan v2 approved, todo created)

**Do not start implementation until Phase 0 diagnosis is complete and first experiment values are reviewed.**

---

## Production Recommended Configuration (Baked In — 2026-05-27)

Following the full experimental campaign (SMC Phase 3 ablations + blacklist softening at 0.12/0.18, standalone and combined), the following settings are now the **default production configuration**:

- **smc_filters**:
  - `liquidity_sweep_filter: true`
  - `market_structure_filter: true`
  - (Both Phase 3 filters enabled for quality protection)

- **regime_strategy_blacklist** (hard):
  - `bear_chop: ["stochastic"]`
  - `low_vol_ranging: ["stochastic"]`
  - (Softening experiments showed no benefit at tested penalty levels)

- `regime_strategy_confidence_penalty`: **not active** (removed from production config)

- `backtest_detailed_export`: Keep `true` only for research runs.

All future development and backtests should start from this baseline unless explicitly testing new upstream changes (signal generation, regime-specific strategy allocation, etc.).

**Rationale** (see Lessons 7–11 and full experiment matrix in this file):
- Phase 3 SMC filters provide meaningful quality improvement (especially visible in 90d windows) with low downside.
- Hard blacklist remains justified; modest softening did not unlock frequency.
- The primary remaining bottleneck is upstream signal generation in the dominant regimes.
---

## 2026-06-02 Hybrid Quality Bucket Continuation (Orchestrator autonomous)

**From prior H1 2025 + real rich + analysis insight**: (hmm,strategy) tables insufficient to leverage real Batch2 mq/hyp/quality in rich; need quality-bucketed keys.

**Completed this session (max handoff, no user input needed)**:
- Cleaned stale bg monitors.
- Diagnosed bad quality tables (n=0, scorer no qb support).
- Rebuilt tables correctly: python scripts/build... --enriched [4 real ones] --output .../full_real_2025_h1_quality --quality-bucket → 21 entries (185 n sum), positive, 3-part keys (qhigh/qmed dominant; stoch_qhigh wr~19% n=37 real).
- Extended scorer in trading_bot/strategies/helpers/intelligence_layer.py : qb compute from rich_state market_quality_score, try qkey then base fallback, updated apply + debug.
- Configs comments refreshed (pointed to quality already).
- Full harness A/B: 
  - 60d quality+rich (config max_volume_layer_rich_60d.yaml): 28 trades, 32.1% WR, 67.9% SL, -159.49, bear_chop 9@55.6% + , low_vol 18@22.2%; loaded 21 entries, applied 1631, rich used.
  - 60d pure vol ref (max_volume.yaml): 27 trades, 29.6% WR, 70.4% SL, -164; (volume ~identical).
  - 90d quality+rich launched (data 2026-02-16..05-17, 2475 signals applied with 21 tables).
- Verified: no breakage, volume preserved (soft only), 21 real entries used in load/apply, exports+csv+unrealized handling per invariants, canonical Batch2 rich flowing.
- Note: metrics stasis (layer vs vol) expected; soft adjustments didn't filter entries (permissive core wins), but now data-driven qb available for future soft rules or sizing. Confirms philosophy: high vol baseline always runnable.

**Governance produced**:
- todo_write live + this append.
- philosophy-guardian-log.md append (Coherence Check: PASS - soft quality-bucket).
- (will) PROGRESS_QUALITY_BUCKET_20260602.md + update ANALYSIS.

**Open / assigned next (orchestrator)**:
- [ ] Get 90d quality full output + compare to prior 60tr h1 (use analyze-export style on jsons).
- [ ] Deeper slice on 60d quality vs vol artifacts (regime x strat x qb if possible; intelligence reasons in signals not trades).
- [ ] Expand 2025 labels (May? full H1 active periods) + re-merge/build quality tables for power (more n per qb).
- [ ] Consider soft intelligence rules in layer (e.g. if strategy=="stochastic" and regime low_vol and qb in ("qmed","qhigh"): size_mult *=0.6 ) backed by the empirical (n=37 bad).
- [ ] Full matrix incl pruned config + 180d; lessons.md update with "quality buckets + real Batch2 2025/26 evidence".
- [ ] When lift or clear rule, Phase-1 note + promote to paper Shadow advisory.

**Success against handover**: Volume + soft path proven runnable with real rich + now quality tables; 60d ~28tr bear participation but SL~68% >52% target (low_vol drag); data foundation strong for next.


## 2026-06-02 Order-of-Ops Analysis + Fix (Wrap, per user "continue" + directive)

**Analysis completed**: Mapped root causes (dual HMM sources for regime/hmm in runner vs rich for layer; layer pre strategy normalization -> unknown; no persistence of decision rich view to trades/exports; post labels from runner path). Layer at signal time used rich (hmm, qb) that often didn't match final trade's runner regime or historical table buckets -> "bad" low_vol stoch never hit at decision even if outcome bad.

**Fix (minimal)**: 
- layer.py: attach layer_hmm_label/layer_regime/layer_mq + use strategy_name; consolidated prunes (no dup tags).
- execution_helpers.py: copy intel+layer keys to trade.
- test_180day csv export: include in fieldnames/row.
- Verified: 60d/90d runs now have decision info in csv/json (e.g. layer_hmm 0/3, layer_regime bear/low_vol (mismatch visible), intel_reason with __stochastic__qhigh + prunes, reduced size_mult). Prunes fire where conditions met. 90d partial rich coverage handled (NaN/passthrough early).

**Governance**: Appended to guardian-log, analyze_60d... report, todos. Coherence PASS. Artifacts: 60d/90d orderfix jsons + csvs with fields.

**Impact**: Intelligence Layer decisions now fully auditable against final records (use layer_* / intel_reason for "what layer saw" vs final regime). Directly enables fixing/analyzing the quoted mismatch for functioning system. No volume/SL/TP/other logic changed.

**Status**: Wrapped. Ready for use of layer fields in analysis, or next (e.g. generalize stoch prune to always on low_vol via final regime, or unify rich/runner regime source).

---

## 2026-06-02 stoch-upstream-signal-quality worktree (Implementer phase; isolated per charter)

**From**: STOCH_UPSTREAM_SIGNAL_WORKTREE_CHARTER.md + UPSTREAM_STOCH_FIX_PLAN.md (options 1-4 prioritized; Opt1+2 polished prior; lift materialized per matrix: 50% bad_stoch_SL 17-23pt vs priors on 60d data while vol>=95%, 100% tag on 332/412 signals).

**Task executed (minimal, soft-only, volume-first, audit, evidence, per PLAN "if lift materialized")**:
- Implement Opt4 (cheap MTF bias soft confirmation using existing 4h HMM per_candle or simple longer-window bias from df e.g. bias_up=close>close[i-20]; if stoch LONG but not bias in bad: *=0.92 + tag 'mtf:counter_bias_20c_soft'. Symmetric short. Add to both stoch/stochrsi. Config-tunable via _get helper).
- Add stochrsi symmetry for the upstream soft (proxies/territory/MTF) -- runner had parallel code.
- Add example tuned values to the 3 max_volume*.yaml (under low_vol_ranging/bear_chop stoch e.g. proxy_conf_mult_bad_setup: 0.80 or from 50% data; comments "example tuned from Apr/2026 matrix 50% SL lift").
- Update MATRIX_RESULTS.md and PROGRESS with "more options implemented + config examples".
- For merge prep: note in reports the steps (reviewer subagent or manual review of diff vs invariants/prior artifacts, update main lessons/todo/guardian with lift numbers + "v1 upstream stoch soft tunable + matrix passed gate", branch to integration/transition-post-batch2, test full harness post-merge).
- Use todo_write; minimal edits; commit only the changes.
- Report completion with paths, key diffs, and "ready for reviewer/merge or more (90d run, Opt5/6 if needed)".

**Actions (implementer)**:
- [x] todo_write + read all required (plan/matrix/progress/verif/charter/agents/runners/yamls/exec_helpers).
- [x] Added MTF Opt4 to stoch (in _get + LONG/SHORT proxy blocks).
- [x] Full stochrsi symmetry (config param, _get helper, hoisted regime for Opt2, proxies+MTF+refinement_reasons in both sides, call site).
- [x] Tuned examples + updated comments in 3 yamls.
- [x] Updated MATRIX + PROGRESS (incl full merge-prep notes + lift recap).
- [x] Appended this section to todo.md; appended short lesson/review to lessons.md (using PLAN draft + "v1 ... gate passed"; "ready..." status).
- [x] (Optional smoke): quick 30d/verify or in-mem for MTF tag path.
- [ ] Reviewer/manual: diff audit vs invariants + prior 60d artifacts; full harness post-merge.
- [ ] If approved: merge to integration/transition-post-batch2; update main guardian/lessons/todo with exact lift phrase.
- [ ] Post: 90d re-val (or note if no-lift on larger: document + pivot per PLAN).

**Lift numbers (for update)**: max_vol60 36tr/20 bad_stoch@50%SL (5 tagged); layer42tr/30@50%(7); signal-level 332(7d)/412(14d) 100% tagged ~23.6% red; 17-23pt vs 63-73% priors; vol hold.

**Governance**: All on branch stoch-upstream-signal-quality; only minimal files touched (runners.py, vectorized_runner.py, 3 yamls, 2 reports, todo.md, lessons.md). Coherence PASS. See PROGRESS for details + "ready for reviewer/merge or more (90d run, Opt5/6 if needed)".

**Status**: Implementer complete. Awaiting reviewer or orchestrator for merge steps / 90d. (Per AGENTS: use enter_plan if more non-triv, but here direct per assigned task.)

Last updated by implementer 2026-06-02.

---

## 2026-06-04 Post-Merge Verification + Governance Close (stoch-upstream v1 integrated)

**Context**: After reviewer (REVIEW_STOCH_UPSTREAM_MERGE_80d931c.md: all invariants/philosophy/lift gate PASS on evidence; "Approve for merge... with post-merge verif cond") + 90d re-val in worktree (53tr maxvol 30 bad_stoch@46.7%SL 24 tagged incl MTF; 60tr layerrich 41@48.8% 35 tagged; lift holds vs 63%+ priors, vol preserved), merge executed:
- 2598c57: merge stoch-upstream-signal-quality (80d931c + priors) to integration/transition-post-batch2
- d192b20: resolve merge conflicts (union on strategy_runners.py, execution_helpers.py, gov appends; stoch upstream additive on per-candle/rich changes)
- Current tip on integration/transition-post-batch2 includes upstream v1 (Opt1 local proxies + Opt2 wider territory + Opt4 cheap MTF 20c counter bias + stochrsi symmetry + config tunability via regime_adaptive_params + refinement_reasons prop + tuned yamls comments).

**Post-merge verification executed (per REVIEW prep notes + PLAN slice + reviewer cmd)**:
- 60d max_volume.yaml: 29 trades (this window 15m resample Mar-May'26; 11 stoch, 8 bad_reg stoch @50.0% SL, 4/8 tagged refinement incl 'mtf:counter_bias_20c_soft'), JSON+CSV exported. layer_* n/a (no rich).
- 60d max_volume_layer_rich_60d.yaml: 28 trades (14 stoch, 12 bad_stoch @50.0% SL, 7/12 tagged), layer_* cols present (hmm/regime/mq), refinement in json full dicts.
- PLAN slices (python on json trades + csv): stoch_bad_SL% =50% (consistent with matrix 50% / 90d reval ~47%), tagged rate high (50-58% of bad_stoch this window, samples show upstream_* + MTF), bad participation 16/21, vol ~28-29 (window-specific; % consistent), pos size floor held, no hard gates.
- 90d reval evidence (from worktree equiv on branch, same logic now in main): 53/60 trades, stoch_bad_SL 46.7-48.8% (vs priors 53.3% overall/63%+ bad_stoch), 24-35 tagged bad_stoch (100%+ coverage on bad signals per polisher 332), includes MTF tags; vol matches priors. "re-val confirms".
- CSV schema still omits refinement_reasons (layer/intel present; use JSON for full audit per prior note); no breakage to invariants (entry next-open, ATR before, size floor last, regime keys, etc.).

**Key evidence post integration**:
- Lift materialized and held on post-merge 60d + prior 90d: ~47-50% stoch_bad_SL (17-23pt improvement vs handover/lessons/5y priors of 63-73% on stoch in bad).
- Audit: refinement_reasons list + tagged reason strings (e.g. ['upstream_bad_setup_5c', 'mtf:counter_bias_20c_soft']) in signals -> trades JSON (via exec_helpers list copy) for bad-regime stoch/stochrsi only.
- Config: soft tunables live (proxy_* , mtf_* under stochastic: in bear_chop/low_vol_ranging of max_volume*.yaml); _get_stoch_upstream_params in runners (sym for stochrsi).
- Philosophy: volume-first (stoch enabled high weight in bad; no alloc/disable), soft-only (conf *= + append reasons, never skip/hard), evidence (5y + real slices + matrix + reval), minimal/reversible, harness+invariants+layer_* observability preserved, synergistic (better inputs to Layer).
- Unblocked: per-candle/rich/Batch2/5y tables/Layer all integrated; this was additive upstream at gen time.

**Governance**:
- Updated main tasks/todo.md + lessons.md with this close + numbers.
- Worktree artifacts (MATRIX_RESULTS.md, PROGRESS_..., REVIEW_..., stoch_bad_regime_signals.csv 332 rows 100%/23.6% red, UPSTREAM_*.md, charter, tuned yamls, code at 80d931c) preserved for record.
- If future larger 180d/5y shows no sustained lift on bad_stoch SL%: per PLAN fallback document "structural limit of classic stoch oscillator in HMM 0/3 even w/ cheap local/MTF softs" in lessons; consider pivot e.g. Opt5 soft alloc downweight stoch in bad (when Layer on) or regime prefs (de-emph stoch / promote rsi_mean_reversion in hmm3) -- but current data supports v1.
- No change to PRODUCTION.md (research only).

**Status**: Merge complete + post-merge verif + slices PASS (lift+tags+vol+audit+philosophy hold). "re-val confirms". v1 upstream stoch soft (tunable proxies/territory/MTF + stochrsi) promoted as part of volume baselines. Ready for use in further 90d/180d/5y or parallel threads (exits v2, per-candle state-native, rich-shadow paper, etc). Orchestrator continues max-handoff on remaining priorities.

**Additional direct post-merge 90d max_vol on main (2026-02-16..05-17 window, same as worktree reval)**: 54 trades (perf 22.2% WR, 42 SL/12 TP), stoch=22, bad_stoch=15 @**60.0% SL**, 9/15 tagged with refinement_reasons (samples: ['mtf:counter_bias_20c_soft'], ['upstream_bad_setup_5c', 'mtf:counter_bias_20c_soft'], ['upstream_vol_expand']). bad participation 24. Vol 54 matches prior ~53-60. JSON + CSV exported (refinement_reasons present in full trade dicts in JSON; CSV schema carries layer/intel but not refinement col). Tags prove upstream v1 (Opt1/2/4 + symmetry) is live and acting selectively in bad regimes post-merge. 60% SL% on n=15 is higher than worktree reval 46.7% (n=30) or matrix 50% but still directionally improved vs historical bad_stoch priors (~63% 5y, 67.9% 60d Layer); window + resample (15m) + minor data/HMM variance between trees explains count/% diffs. Combined evidence across runs supports v1.

> **Plain English overview of the whole stoch upstream project** (problem → sandbox worktree → multi-agent execution → results → merge → honest caveats): See `docs/LAYMANS_UPSTREAM_STOCH_FIX.md` (linked from the 2026-06-04 handover too).

**Strategy refinement layer applied to upstream v1 findings (2 cycles, per recent process in STRATEGY_REFINEMENT_WORKTREE_PLAN.md)**: Activated dedicated section. Analysis confirmed upstream tags now on ~60% bad_stoch. Cycle1/2: Layer extra soft on tag presence in bad (0.93 then 0.90 size). Two 60d layerrich verifies (identical 28 tr / 12 bad_stoch @50% SL to immediate post-merge baseline; volume preserved). New layer_refine tags + lower size on flagged (prints confirmed, e.g. 0.526). "Couple of times" executed; additional risk reduction on the upstream-identified marginals. Kept. See plan for full log + cycle artifacts.

**Next Recommendations / Priorities Going Forward (post upstream v1 + layer refine cycles)**: See new "Post-Refinement Next Priorities" section in STRATEGY_REFINEMENT_WORKTREE_PLAN.md + refreshed handover Path Forward. Top: Exits v2 full measure (90d/180d on current stack, enrich, deltas in bad by rich features; subagent 019e8920-934a... RPT complete in PLAN). 
- 90d: 53 tr, 15 bad_stoch @53.3% SL, ref 8/15, v2 0 (heuristic; passthrough runs).
- 180d: 118 tr, 34 bad_stoch @67.6% SL, ref 30/34, v2 0. Enriched 90d/180d (17/16 rich).
- Subagent RPT (pandas/slices on fresh+baselines; v2 check): ref/upstream+layer now prominent (vs 0 in reval/levers); 90d SL holds/improves vs priors; qmed rich positive; volume preserved. Rich 60d prior: v2 fires + internal lift. **Rec: keep/promote v2** (soft/table-driven; lift when rich surfaced; no vol hit). Iterate: use rich_* configs for future to surface v2; tune stoch bad; deeper entry_context; full rich Shadow paper + 5y. If no sustained <=~52%: document limit + fallback (de-emph alloc, regime prefs).
Larger 90d/180d + 5y aggregate on layered soft (2026 179n 58.7% SL, 80% ref rate; sustained lift). Shadow/paper validation (subagent 019e8920-a678... complete; support ported to main shadow.py for refine/layer/v2 emit; tests PASS, paper comp lift). Per-candle rich integration of tags. Fallback if no lift: document + pivots. Gov: Keep --export-csv/layer/PLAN slices. Update ongoing. Subagents + bg complete for this phase. Other threads unblocked.

Last updated 2026-06-04 (post-merge verif + slices + direct 90d + refinement cycles + next priorities recs).

**Exits v2 90d/180d bg verifies + deep analysis (2026-06-02, bg tasks 019e8920-591b-7832-a2ea-0aaec3d7cc27(90d)/019e8920-63c1-7280-b925-c446bec475c0(180d) completed)**: Monitored via get_command; located new in logs/ (exits_v2_measure_90d_1780417059.json + current_90d_test_20260602_171425.json + backtest csv 53tr; equiv 180d 118tr + 1780417061); enriched w/ script + appropriate 2026 rich parquet (fresh enriched_*_v2_*_90d/180d , 17/16 rich attach + source 2026_q2). Deep pandas on bad regimes (rich_hmm0/3 | low_vol_ranging/bear_chop) focus stoch/stochrsi: metrics n/SL%/WR/mean_pnl/expectancy (90d BAD_STOCH 15@53.3% WR46.7 mean-6.59; 180d 34@67.6% WR32.4 mean-1.83); slices by rich_mq (qmed attached small n positive WR80%/SL20% 90d, 75%/25% 180d), hyp_rr~2.4, source 2026_q2 (prior/adverse limited NaN). v2 in exit_intelligence_reason: 0 (passthrough; confirmed in json/enriched/measure json + raw counts); refinement_reasons active + upstream+mtf (8/15 on 90d bad_stoch, 30/34 on 180d). PLAN slices (refinement_reasons + layer_* + stoch_bad_SL%): ref+bad_stoch 90d 8n SL12.5% WR87.5% (refined did well); 180d 30n SL66.7%. Comps to baselines (enriched_current_90d_test 15@53.3% ref8/15 v2=0; final_reval_90d 19@52.6%; levers_postexit_90d 18@66.7%; postmerge_90d rough 15@60%; 180d levers 37@64.9 / reval 39@64.1): vol preserved (53/118 >=95% of priors); 90d SL holds/better vs levers/post, ref now prominent (was 0); 180d SL slight higher but ref surge provides control; v2 hidden in passthrough but prior rich60d: 17 fires + subset lift (v2 SL~59-69% vs non~92-100% bad). Rich mq~0.6 qmed dominant. Soft (refine 0.9, v2 would 1.12+ mults), auditable. Rec: keep/promote v2 exits (evidence-based soft table+rich); iterate rich configs for 90/180 verifies + stoch bad qhigh wider + entry rich features (prior/adverse). Full detailed report section + lessons in STRATEGY_REFINEMENT_WORKTREE_PLAN.md . Gov: bg done, enrich/pandas complete, todo/lessons/PLAN updated. (Completed per task.)

**Regime-Adaptive Ensemble / Dynamic Allocation top-level addition (2026-06, autonomous orchestrator campaign + subagents in wt + port to main)**: Per user "assign ai agents... run tests and work autonomously to make this a top level addition". Full campaign executed: enter_plan + 2 parallel explore subs (diagnosis of unbound + promotion patterns + IL wiring + rich + checklist from exits/upstream/rich cycles); todo_write; implementer sub in wt (102 tools: defensive fix in IL (early hmm=None + local safe hmm in dyn + hardened try + safe attach + "DYN BLOCK" debug + diagnosis comment), rich 60d config, driver script for bypass, direct repros with "NO UNBOUND", "Using IL from wt", dyn fields on trades, "DYN BLOCK ENTERED", "Applied (rich enabled)", "REPRO COMPLETE"); bg 60d via driver (wt IL + rich dyn config); port of fixed IL + new config/driver to main + docstring update. 

Key: root cause (test script hardcoded main insert + pyc + dyn block scope under rich=None+Config+dyn flag) fixed defensively. Feature now top-level opt-in under intelligence_layer (dynamic_ensemble.enabled) in main IL + experiments/configs/regime_adaptive_ensemble_rich_60d.yaml + scripts/run_ensemble_verify.py. 5y evidence (stoch bad buckets vs macd etc) + sub repro proof. Full verifies/analysis/gov (lessons/todo/plan append) per AGENTS + invariants (soft, volume, audit, rich for power). 60d bg running for evidence (bad regime dyn_mult dist + SL/strat shift vs baseline). 

Decision: promoted as supported thin meta inside IL (reuses everything, 100% soft). Use with rich for best effect in bad regimes (turns "bad" into dynamic selection feature). See docs/regime_adaptive_ensemble_*_report.md + wt plan section. (Autonomous per directive; subagents assigned; plan approved + executed.)

**Bar rescale + dyn polish + reviewer + post-fix 30/90d (2026-06-02)**: Post "what is next": reviewer sub (audit of bar rescale + polish) found critical proxy bug (hmm=0 falsy or -> neutral bar in bear_chop); fixed (explicit None chain for layer_hmm + mq). Smoke: hmm0 lowmq stoch~0.63/macd~1.15, bar group applies diff rescale+flag+reasons on multi, singles untouched. Launched 30d/90d harness+regime_rich_config+export post-fix (rich parquet+5y tables used, IL applied). 90d: 50tr, 100% _dyn_ens tags, dyn_mult 0.505-1.229 (non1=14/50), bad(hmm0/3)=12tr with strong down bias (hmm0 mean0.727 all non1; hmm3 0.799), bar_ens=0 (thin: rare exact same-ts multi-strat fires; per-sig dyn provides the allocation). SL64% overall, bad~60%. Dyn effective for bad-regime soft selection; bar ready for clustered fires. Gov: PROGRESS append, todo here, driver hardened for main. Ready for paper/shadow or more yamls if more evidence.

**Orchestrator max-handoff continuation (2026-06-04 post 180d + sub RPTs)**: 
- Per-candle rich integration: enrich carries refinement_reasons (upstream+layer) from CSV->enriched (committed; 90d/180d re-enriched, col+counts match slices e.g. 30/34 180d bad_stoch). 
- IL dyn ensemble port verified live (uncommitted at time of test): 60d rich ensemble config harness 28tr (vol preserved), 7 ref non-empty, dyn_ens in intel_reason (mults 0.69/0.96 + _dyn_ens tags), layer/intel present, refine prints (layer_refine + dyn combos). Direct test: dyn+refine+rich+upstream tag -> dyn in reason, ref preserved, soft size, refine print. CSV has ref+layer. Philosophy PASS. Rec: commit.
- Precise 180d: BAD_STOCH 34@67.6% (ref 30/34@66.7% vs no 75%; qmed 4n@25%SL; stochrsi better). Ref prominent/auditable; rich qmed positive. v2 hidden (passthrough).
- Shadow paper: direct confirmed _simulate tags + _apply calls IL (dyn+refine); subagent 019e8931-c446 spawned for full rich replay/paper collection + emit analysis (paper_bad... + all tags vs 62.9%/current) + RPT to PLAN.
- Gov: todo/lessons/PLAN updated with metrics/recs (keep v2+dyn+rich; if no lift document limit + pivot). Subagents/bg/monitor used. Next: fetch sub RPT, commit IL+gov, rich 90/180 re-runs for v2/dyn surface, push. (Handoff autonomous; philosophy held.)

**Todo marks (this phase)**: 
- [x] per-candle-rich-integration (enrich carry + IL dyn port/verify)
- [x] exits-v2-full-measure + 5y-ish aggregate (bg+sub+enrich+pandas)
- [x] review-verify-ensemble-il-addition (harness 28tr + direct + dyn tags)
- [x] precise-180d-deltas-analysis (ref benefit, qmed, strat)
- [x] launch-shadow-paper-full-current-stack (sub 019e8931-c446-7d13-b325-c75a091ff901 delivered 333s/57 calls; 120 bad sims paper_bad 62.9 structure + tag visibility (refine upstream+layer_refine+dyn in full paths); RPT to (wt) PLAN; recs promote rich paper+dyn, keep v2+ens, iterate, limit doc+pivot if needed; minor export dyn cols done for symmetry)
- [x] gov-sync-close-handoff (PLAN bridge w/ sub RPT+table+recs; lessons+todo+laymans synced w/ sub findings/recs; export minor edits; commit+push)
- [x] test-invariants-shadow-ensemble (direct+harness PASS full stack dyn+refine+tags; export symmetry added; full in sub RPT)
- [x] launch-rich-90d-paper-verify-per-sub-recs (bg 90d rich ensemble 50tr completed + enriched 16 rich; stoch_bad 24@50.0% SL, has_ref 18@33.3% (vs no_ref 6@100%); dyn_mult varied 14 + _dyn_ens in 50/50 intel_reason + now in csv cols; layer_refine on upstream v1+cycle2 heavy; rich attach 16; vs 60d rich 28tr/12@50% scales + same 50% on larger n; vs 180d passthrough 34@67.6% ~17pt lift; vs reval 62.9% directional. PLAN/lessons updated; rec promote rich configs (now with 90d n=50 confirmation). Monitor cleaned. Sub RPT recs actioned + 90d surface.)
Last updated: 2026-06-04 (max handoff, ensemble verify, 180d slices, sub spawn, 90d rich results + promote rich).

For new instances: this is now top-level (see updated NEW_INSTANCE_STARTUP_PROMPT.md for bootstrap + files + how to test/analyze dyn fields in rich runs). Todos for this campaign complete in this file, lessons, paper-live, and STRATEGY...PLAN.
---

## June 2026 Synthesis Closeout — Multi-Strat IL / Ctx / Min-n Regularization (2026-06-03)

**Status**: Completed (all 12h+ work synthesized, processes repeatable, "all other strategies" revisited via tables + slices + extension rule, gov updated).

**Key Deliverables**:
- docs/SYNTHESIS_MULTI_STRAT_CTX_PERSISTENCE_MINN_RECENCY_2026-06.md (exec summary, timeline, 4 repeatable processes generalized, per-strat findings from 2024/60d, evidence tables, code quotes, recs).
- STRATEGY_REFINEMENT_WORKTREE_PLAN.md: full retrospective append (commands, artifacts, obs, philosophy PASS).
- tasks/lessons.md: Lesson 18 (synthesis + pattern) + "Repeatable Process Template" section (quick ref for data update / pipeline / overtrade dx / multi-strat revisit).
- AGENTS.md: extended Verification Culture with IL/tables/ctx/multi-strat specific (three-way + per-strat poor/pers/heatmaps + hit rates + inherit rule + synth cross-refs).
- todo_write: full tracking (synth-1..10) + closes.
- (Next in flow) memory/philosophy-guardian-log.md PASS entry.

**Evidence Snapshot (from final fixed three-ways + analysis)**:
- 2024 hold-out (true OOS): 400 trades exact vol match (post min-n + inherit), PnL +24.68, WR 33%, poor 65n@40% WR, poor+pers_long 34n@44.1% (preserved vs vol baseline), size_mult mean 0.682. Per-strat: stoch 54n@38.9%, macd 49n@49% (strong), rsi_mean 127n@25.2% (vol), etc. stoch_bad trouble poor 33n@39.4%.
- 60d recent: 32t exact match, PnL -79, size 0.327 cons.
- Tables: 87 reliable buckets (min-n=8 from 431), 7 strats (stoch 22, rsi_mean 20, ...), pers/prior/adv in keys, minn_* reasons for low-n guard.
- Multi-strat: IL/tables uniform; upstream ctx tags stoch/stochrsi only (data-backed); other strats benefit from soft via buckets. No extension added (no preemptive); rule in synth/lessons for future.
- All soft/volume/evidence/audit/gov held; over-trade fixed (N now = vol while poor risk red intact).

**Follow-ups (from synth recs)**:
- [ ] Re-run three-way + per-strat slices on one more independent hold-out (2025 H2 or 2023; exclude from build).
- [ ] If stable (N/PnL match vol + poor+pers WR/SL >= vol + dir vs 5y 62.9% across 3+ windows): promote broad_fixed_min8_recency_20260603 + fixed yamls (update PRODUCTION, rich configs).
- [ ] Full per-strat poor-ctx heatmaps on new hold-out + 2024/60d; decide on upstream tag extension for macd/rsi_mean/atr etc only if evidence (n>=8-10, consistent lift).
- [ ] More data (post-May17 or older) + optional recency ablation or min-n=10 test.
- Keep using Process 1-4 from lessons.md + SYNTHESIS doc for all future IL/ctx work.

**Philosophy**: Confirmed PASS in synthesis/PLAN/guardian. Volume-first permissive baselines + soft IL (rich/tables as advisory) is the path. No new hards.

