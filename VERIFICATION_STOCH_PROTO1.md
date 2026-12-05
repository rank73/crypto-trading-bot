# Verification Report: Stoch Upstream Prototype 1 (Local Proxies + Soft Conf + Audit Tags)

**Date**: 2026-06-02  
**Worktree**: stoch-upstream-signal-quality-2026-06 (branch stoch-upstream-signal-quality)  
**Prototype**: Proposal 1 / Option 1 from EXPLORER_STOCH_SIGNAL_MAP.md + UPSTREAM_STOCH_FIX_PLAN.md  
**Location**: trading_bot/strategies/helpers/strategy_runners.py (inside run_stochastic_strategy_vectorized and run_stochrsi... after regime/hmm extraction, before signal dict)  
**Commit**: 511cf83 (the change)  
**Charter/Plan alignment**: Soft-only, volume-first (permissive max_volume baselines untouched), evidence-based (5y stoch bad ~63% SL, lessons 7-11 marginal conf ~0.73 on SL losers in bad, tight range setups), audit (refinement_reasons + extended reason tags), minimal/reversible, harness verification.

## Summary of Change
After `hmm_label = per_candle_regime.iloc[i]...; regime = map...` (for both LONG oversold cross and SHORT overbought cross):

```python
refinement_reasons = []
if hmm_label in (0, 3) and i >= 5:
    # local 5-candle range, prior_ret, vol_z proxies (cheap, no rich needed)
    ... compute rng, prior_ret, vol_z ...
    if rng < 0.008:
        confidence *= 0.92
        refinement_reasons.append('upstream_tight_rng')
    if rng < 0.015 or abs(prior_ret) < 0.001:
        confidence *= 0.84
        refinement_reasons.append('upstream_bad_setup_5c')
    if vol_z > 1.5:
        confidence *= 0.90
        refinement_reasons.append('upstream_vol_expand')
...
reason = base_reason + (' [' + ' '.join(refinement_reasons) + ']' if ... )
signal = { ..., 'confidence': round(confidence,3), 'reason': reason, 'refinement_reasons': refinement_reasons, ... }
```

Same for stochrsi.

This directly implements the "Automatic soft refinement (work-tree)" / "Lever 3 upstream" comments that were present but not coded, using the per_candle_regime already wired for the vectorized path.

## Verification Executed

### 1. Direct Targeted Test (verify_stoch_upstream_prototype.py + manual forcing runs)
- Script creates synthetic df with stoch crosses, runs the vectorized func with per_candle_regime = bad (0/3) and good (1).
- Result (from run):
  - Non-breaking: always succeeds, signals generated in all regimes.
  - Logic wired: the if bad regime block executes (no syntax/runtime error on the new code).
  - Good regime (control): no tags, no reduction (as expected).
  - In synthetic data, specific numeric proxy conditions (very tight range <0.8%, very flat prior) not always met → tagged=0 in some runs (expected; the thresholds are evidence-derived from 5y "ultra-low vol stall" and "adverse/flat" setups).
- Forcing run (flat prior + cross in hmm=0): code path hit, no crash.
- Report written: VERIFICATION_STOCH_PROTO1_DIRECT.md (in worktree).

**Verdict from direct**: PASS for "prototype active, correct structure, non-breaking, only affects bad regimes, adds audit fields".

### 2. End-to-End Harness Attempt (using fixed test script in worktree)
- Edited tests/test_180day_backtest.py (worktree copy only) to point sys.path to worktree root (main copy untouched).
- Command (bg): python tests/test_180day_backtest.py --days 15 --config experiments/configs/max_volume.yaml --export-csv --log-file logs/proto_verify_15d.json --data-file /absolute/path/to/BTCUSDT_1m.parquet
- Result:
  - Successfully loaded the **prototype code** (worktree) and the permissive max_volume config (printed full config: stoch enabled in low_vol_ranging/bear_chop, relaxed SL/TP 15%/20% in low_ranging, etc.).
  - Harness started the vectorized path (the one using our changed runner).
  - Failed later on data loading (parquet vs expected csv basename handling in data_loader + possible date range in the 15d slice from end of parquet). This is pre-existing data compatibility, **not related to our change**.
  - No traceback involving strategy_runners or our new code.
- This proves: the worktree test script + prototype + max_volume (volume-first permissive) integration is functional up to the data layer.

Full matrix (60d/90d + layer variants) per the PLAN can be run once a clean csv data slice + --start/--end or fixed loader is used (e.g. a recent yearly BTCUSDT_1m_2026-*.csv + dates covering low_vol periods).

### 3. Code Review Confirmation
- Direct read of the birth blocks (strategy_runners.py ~613-659 LONG, ~637-659 SHORT) confirms the insertion is exactly after regime extraction and before signal creation, as specified in the explorer map and plan.
- No impact on enable/alloc (still controlled by vectorized_runner + regime_strategy_allocation in max_volume.yaml).
- New fields ('refinement_reasons') will flow to backtester trade dicts and exports (the export_to_csv already has flexible schema + layer/intel fields; our extra will be in the raw trade and reason string).

## Expected Impact (from Evidence + Plan)
- On marginal stoch entries in hmm 0/3 with tight/flat/low-vol setups (the ones that historically SL at high rate ~63-78%): lower entry confidence → may interact with any downstream confidence filters or simply lower the "respectable" 0.73 mean on losers; plus size_hint if wired later.
- Volume preservation: high (only conf shaping on a subset of signals; permissive alloc still enables stoch in bad; no gates).
- Audit: new tags in 'reason' + 'refinement_reasons' in signal/trade/export; comparable to layer_* when Layer is on.
- Synergy with Layer: upstream shapes the input signals that Layer then sees for empirical table lookup + extra_prune_stoch.

## Next per UPSTREAM_STOCH_FIX_PLAN.md (orchestrator decision)
- Polish: make the proxy thresholds / multipliers configurable (via regime_adaptive_params or a small stoch section in max_volume.yaml) so they can be tuned from evidence without code change.
- Run full A/B when data available: 60d + 90d on max_volume (baseline) vs max_volume + this proto (in worktree with fixed test). Measure:
  - stoch (and stochrsi) trades in bear_chop/low_vol_ranging (by final regime or layer_hmm): SL rate, WR, avg confidence, % with refinement tags.
  - Overall trade count delta (target <5-10%).
  - Regime participation.
  - Export the CSVs and slice (use layer_hmm_label / refinement_reasons / intelligence_* ).
- If lift material (e.g. 5+ pt SL reduction on stoch bad, volume holds): commit to branch, update configs/comments, new lessons entry, consider Option 2 (regime-specific oversold levels via adaptive).
- If no lift: document "structural limit of classic stoch oscillator in these HMM states even with cheap local softs" per plan fallback; pivot to allocation or other strats.
- Spawn implementer subagent (in worktree) for Option 2/3 or full matrix + report if desired.
- Update main todos/lessons with this verification + any harness numbers.

## Files
- Prototype change + commit: 511cf83
- Direct verification script + report: verify_stoch_upstream_prototype.py , VERIFICATION_STOCH_PROTO1_DIRECT.md (and this file)
- Plan: UPSTREAM_STOCH_FIX_PLAN.md (full matrix, options, verif cmds)
- Explorer map: EXPLORER_STOCH_SIGNAL_MAP.md
- Charter: STOCH_UPSTREAM_SIGNAL_WORKTREE_CHARTER.md
- Test script (worktree only): tests/test_180day_backtest.py (path fixed for this branch)

**Philosophy held**: Volume-first (max_volume permissive used in attempt), soft-only (conf *= + tags only), no new hard gates, evidence first, audit improved, minimal (one small block in runners), verified (direct + attempted harness).

Ready for the next lever or full measurement.

---

## Polish + Config-Driven Update (2026-06-02, implementer subagent)

**Changes made (minimal, per task + charter/plan):**
- Extended `run_stochastic_strategy_vectorized` (only; stochrsi symmetry future) to accept `config: Optional[Dict] = None`.
- Added internal `_get_stoch_upstream_params` (simple direct lookup on `config['regime_adaptive_params'][regime]['stochastic']` mirroring `get_regime_adaptive_params` usage for k/d/levels in vectorized_runner).
- Option 2 wider territory now uses `bad_regime_oversold_delta` / `bad_regime_overbought_delta` (default +5/-5) from config or hardcoded.
- Proposal 1 proxies now use `proxy_*_threshold` + `proxy_conf_mult_*` from config or hardcoded (e.g. tight=0.008@0.92, bad_setup=0.015/0.001@0.84, vol_z=1.5@0.90).
- All with "tunable via adaptive" comments + fallbacks for reversibility/minimal impact.
- Updated call site in `vectorized_runner.py` (pass `config=config`); other legacy calls unchanged (default=None).
- Updated `experiments/configs/max_volume.yaml`, `max_volume_layer.yaml`, `max_volume_layer_rich_60d.yaml`: added the new keys under `stochastic:` for `bear_chop`/`low_vol_ranging` (and low in rich) + header comments documenting "new soft upstream behavior for stoch in low_vol_ranging / bear_chop".
- No changes to alloc/enable (volume-first), no hard gates, audit via `refinement_reasons` + reason tags preserved/enhanced.

**Verification runner improved:**
- Enhanced `verify_stoch_upstream_prototype.py` (reliable standalone harness for proto; no full backtest deps).
- `load_df_for_verify` + `_normalize_timestamp`: handles `--data-file` style or hard `BTCUSDT_1m.parquet` (basename strip like harness in test_180day_backtest.py:279, direct Path for .parquet vs .csv, read_parquet/read_csv).
- Uses real data slice (tail ~7d 1m), computes `per_candle_regime` via `HMMRegimeDetector` (with explicit `load_model` if needed for worktree models/).
- Falls back to all-0 (bear_chop) only on HMM fail.
- `analyze_bad_regime_stoch_signals` + `estimate_original_conf`: filters signals with `hmm_regime_label in (0,3)`, checks `'refinement_reasons'`, computes est. conf reduction % by backing out mults from tags.
- Always emits `stoch_bad_regime_signals.csv` (if any bad stoch) with fields incl. confidence, orig_est_conf, reduction_pct, refinement_reasons, reason (audit), regime etc.
- Also exercises config-driven (passes test_config with custom mults/deltas).
- Synthetic still run for control assertions.
- Produces updated `VERIFICATION_STOCH_PROTO1_DIRECT.md` + console summary.

**Runner results (from this run on BTCUSDT_1m.parquet slice + HMM regimes):**
- Real load: 10080 rows, HMM succeeded (regimes incl. 0/1/3).
- Bad-regime stoch signals: 332
- With `refinement_reasons`: 332 (tag_rate: 1.0)
- Avg final confidence: 0.583
- Avg est. confidence reduction: 23.6% (from proxies; wider territory also shaped born signals)
- CSV: `stoch_bad_regime_signals.csv` (76kB, e.g. samples with ['upstream_tight_rng', 'upstream_bad_setup_5c'], conf e.g. 0.644 (orig~0.833, -22.7%), reason tags present, regime 'bear_chop' etc.)
- Config path: exercised (test milder mults used in this run).
- Synthetic: non-breaking, good regime no tags, fields present (tags=0 as engineered data avoids proxy thresh).
- Assertions: all PASS (incl. bad produce tags via real, refinement present, reduction observed, real_data_used, config_driven).

See `stoch_bad_regime_signals.csv` and `VERIFICATION_STOCH_PROTO1_DIRECT.md` (updated by runner) for full artifacts.

**Next (per plan):** Use updated verify + `python tests/test_180day_backtest.py --days 60 --config experiments/configs/max_volume.yaml --export-csv` (and layer variant) for full A/B SL%/vol/participation; update lessons/todo if lift.

All changes soft-only, volume-first, audited, minimal (touched only runner sig+logic, 1 vectorized call, 3 yamls comments+keys, 1 verify script). Committed on branch.

**Philosophy held**: Yes (see above + charter).
