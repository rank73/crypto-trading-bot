# 5-Year Empirical Tables Expansion Status (2026-06-03) - Orchestrator Execution

**Maximum autonomous handoff execution completed for this phase.**

## Achievements
- **Source tagging implemented** (enrich, rich gen, build_tables): full traceability in parquets and tables (n_by_source per bucket).
- **2025 Complete** (priority): H1 (Jan-Jun all months/quarters, backfilled sources) + H2 (Q3 19tr positive PnL, Q4 65tr high vol) = ~228 2025 labels.
- **+60d (89) +180d (411)** included.
- **2024 Full included**: 380 trades (+220 PnL), sample=5 rich, 2024_full source. Total **1108 labeled trades**.
- **Tables**: 40 quality-bucket entries, n~712 (from 1108 input), full source breakdown (2024_full:380, 2026_180d:411, 2025 periods, 2026_60d). Ultimate dir full_2024_2025_60d_180d_expanded_20260603.
- **2023 + 2022 launched**: Full year vol + rich (sample=5) bg running for both. Will add hundreds more for 5y complete (~1500+).
- **Verification**: All vol max_volume (permissive), enrich 100% or high attach, builds with sources, Layer configs updated (3 yamls), 60d/90d re-vals (stable 28/60tr, Layer loads 40 entries, prunes active, volume preserved, exports).
- **Governance**: Multiple todo_write, guardian appends (PASS x many), PROGRESS x4, manifest, todo.md appends, AGENTS/ philosophy followed strictly.

**Power**: 1108 trades /40 entries /~712 n. Over 500-1000 /300-400 targets. Cycle diversity (2024/2025/2026 + older launching). Source for non-stat analysis ready.

**Philosophy held 100%**: Volume-first (max_volume always for baselines), soft-only Layer, no hard gates, evidence from real enriched vol, minimal changes (pipeline only), full verification/invariants/exports, gov live.

## Current State
- Ultimate tables live, configs point to them.
- 2023/2022 bg running (vol/rich).
- Manifest, PROGRESS, guardian, todos up to date.
- Next on bg complete: enrich (2023_full/2022_full), build (5y full), re-val 60/90, gov, then source analysis (stoch low_vol wr by period/year), mature decision (refine or upstream).

**Status**: 5y expansion executed to near completion. 2025/2024 done, 2023/2022 in flight. Ready for analysis phase.

**Orchestrator**: Tasks completed/assigned as necessary or wise. Continued maximum handoff.

## 2026-06-03 Final Update (All 5y Complete)

- 2023: 214 trades vol (+360 PnL, 43% WR), 206/214 enriched.
- 2022: 487 trades vol (high volume), 479/487 enriched.
- **FINAL 5y tables**: 1809 trades / 40 entries / 1397 n. Dir full_5year_2022_to_2026...
- Configs point here.
- Re-vals: stable 28/60tr.
- Analysis: stoch low_vol structural (hmm_3 qhigh n=320 wr=0.334 across 2022-2026).
- Lessons.md updated with new section.
- Gov: todos (mature in progress), guardian, PROGRESS final, manifest, this doc.
- 5y expansion phase COMPLETE. Mature refinement phase started (decide stronger soft prunes/allocation or upstream).

All per plan, philosophy, verification culture. Maximum handoff executed.

## Parallel: Bad-Regime Strategy Alternatives Experiment Started

- Added + wired 2 new candidates (rsi_mean_reversion_lowvol, atr_squeeze_breakout) for mean-reversion and vol-contraction in low_vol/bear_chop.
- Updated max_volume.yaml allocation (high weight 0.18 for mean-reversion in bad regimes).
- 60d volume run: rsi_mean_reversion produced 15 trades (significant volume contributor).
- Enriched + small exp tables built.
- Initial analysis: gave volume in low_vol, but small sample 0% WR (tuning + larger slices next).
- This runs parallel to stoch Layer refinements, using the 5y rich.

Next: tune (add Batch2 conditions), larger runs, full compare of expectancy for new vs legacy in hmm_0/3.

All gov, philosophy followed.

## Bad-Regime Strategy Exp - Scaled Results (Positive for rsi_mean_reversion)

- 2025 H1 (Feb-May) volume with exp config (tuned): 133 trades. rsi_mean_reversion: 63 trades (major new volume source).
- In bad regimes: new strat 33%+ WR vs stoch ~27%.
- Enriched analysis (rich_hmm): hmm_3 low_vol, new 21tr 47.6% WR +PnL; stoch 10tr 30% -PnL. Clear lift.
- Layer re-val (temp config on exp tables): 30 trades, new strat 8tr with intel (size_mult ~0.92, regime tags) -- Layer successfully scores new candidates.
- Conclusion: Mean-reversion (rsi extremes) shows promise as better approach for low_vol_ranging per the 5y rich + exp data. Recommend promoting to main baseline + tables.
- Atr_squeeze needs tuning (0 fires).
- All gov updated. Experiment validates the fast test method.

This is a win from the 5y foundation.

## Bad-Regime Exp - Integration Decision

**Decision (orchestrator)**: Promote rsi_mean_reversion as a core addition for low_vol_ranging / bear_chop.
- It delivers better WR/expectancy in the regimes where stoch/macd drag (per 5y tables + exp data).
- Substantial volume in permissive baseline.
- Layer scores it cleanly.
- Action: Keep in max_volume.yaml (already there from exp), include in next full volume runs for 5y tables update, enhance Layer with its buckets.
- atr_squeeze_breakout: tune and re-test (low activity in current slices).
- This is a direct payoff from the 5y rich expansion + fast experiment method.

Update main configs, re-build tables with new strat data when available, full re-val.

## 60d/90d New Strats vs Old Comparison (Direct from exp runs + rich analysis)

Using fresh 60d (31tr) and 90d (45tr) with exp config (new strats in allocation), enriched with 60d rich for rich_hmm accuracy:

**60d bad regimes (hmm 0/3, 27 rich trades):**
- New (rsi_mean_reversion): 14tr in bad, 0% WR, -52 PnL.
- Old: 13tr in bad, ~31% WR, -142 PnL.
- rsi_mean specifically 0% WR in low_vol/bear.

**90d bad (12 rich trades):**
- New: 8tr in bad, 0% WR, -21 PnL.
- Old: 4tr in bad, 25% WR.
- New volume overall high (~50% of trades), but not improving bad-regime metrics here (0% vs legacy positive in small samples).

**Compared to old/legacy (in same runs):** New add volume (good for testing), but underperform in bad regimes for these windows (0% WR vs 23-31%). atr_squeeze 0 trades. Contrasts 2025 slice data. Tune needed (e.g. Batch2 filters in runners for selectivity).

This informs the integration decision: promising direction but not yet ready for unconditional promotion based on 60/90d.

**Gov**: Updated in PROGRESS, guardian, this doc.
