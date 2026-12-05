# Opportunity Perception (RTHI) — PR Plan DAG

**Worktree:** `opportunity-perception-rthi`  
**Base branch:** `integration/transition-post-batch2`  
**Stack branch:** `worktree/opportunity-perception-rthi`

---

## Dependency Graph

```mermaid
flowchart TD
    PR1[PR-1 Scaffold]
    PR2[PR-2 Witness Service]
    PR3[PR-3 Grafana Witness]
    PR4[PR-4 M2 Analog Index]
    PR5[PR-5 M3 Bucket Lookup]
    PR6[PR-6 M7 Replay CLI]
    PR7[PR-7 M5 Local Regime]
    PR8[PR-8 Track B Sleeve]
    PR9[PR-9 M6 Entry Assist]
    PR10[PR-10 M4 Meta-Label]
    PR11[PR-11 MUE Facade]
    PR12[PR-12 Path Forecast]
    PR13[PR-13 Rule Shadow]
    PR14[PR-14 Analyse Window CLI]
    PR15[PR-15 Parity Monitor]
    PR16[PR-16 Portfolio Layer]
    PR17[PR-17 Walk-Forward + Purged CV]
    PR18[PR-18 Alpha Diversification]

    PR1 --> PR2
    PR2 --> PR3
    PR2 --> PR4
    PR4 --> PR5
    PR2 --> PR6
    PR5 --> PR6
    PR4 --> PR7
    PR5 --> PR8
    PR7 --> PR8
    PR2 --> PR8
    PR8 --> PR9
    PR4 --> PR10
    PR6 --> PR10
    PR6 --> PR11
    PR5 --> PR11
    PR2 --> PR11
    PR11 --> PR12
    PR11 --> PR13
    PR11 --> PR14
    PR11 --> PR15
    PR10 --> PR16
    PR11 --> PR16
    PR8 --> PR16
    PR6 --> PR17
    PR10 --> PR17
    PR16 --> PR17
    PR11 --> PR18
```

**Pro standards:** [RTHI_PRO_GAP_CHECKLIST.md](./RTHI_PRO_GAP_CHECKLIST.md)

---

## PR-1: Worktree scaffold + witness schema

**Branch:** `rthi/pr-1-scaffold`  
**Files:**
- `docs/worktrees/OPPORTUNITY_PERCEPTION_WORKTREE_CHARTER.md` (copy)
- `trading_bot/rthi/__init__.py`
- `trading_bot/rthi/schemas.py` — `OpportunityEvent` dataclass, event types enum
- `experiments/configs/paper_rthi_witness_soak.yaml` — witness-only soak
- `tests/test_rthi_schemas.py`

**Acceptance:**
- `pytest tests/test_rthi_schemas.py` pass
- Config loads in harness dry-run

---

## PR-2: OpportunityWitnessService

**Branch:** `rthi/pr-2-witness`  
**Depends:** PR-1

**Files:**
- `trading_bot/rthi/witness.py` — `OpportunityWitnessService.observe(df_15m, df_1m, micro_state) -> List[OpportunityEvent]`
- `trading_bot/rthi/stoch_rules.py` — partial_setup, recovery_cross detectors
- `trading_bot/rthi/intrabar_rules.py` — flush, bounce detectors
- Wire into `strategy_manager.generate_all_signals` **after** strategy run, **before** aggregation (observe-only)
- `trading_bot/rthi/writer.py` — append `logs/paper_rich/{arm}/paper_opportunities_YYYYMMDD.jsonl`
- `trading_bot/soak_prometheus.py` — `champion_opportunity_events_total{type}`
- `trading_bot/status_snapshot.py` — last 5 witness events summary

**Acceptance:**
- Replay Jul-05 22:00–22:30 UK → emits `stoch_partial_setup` + `stoch_recovery_cross` + `intrabar_flush`
- Champion signal count unchanged when `rthi.track_b.enabled: false`
- Unit tests per event type

---

## PR-3: Grafana witness panel

**Branch:** `rthi/pr-3-grafana`  
**Depends:** PR-2

**Files:**
- `trading_bot/soak_grafana_api.py` — `build_opportunities_table()`, `build_opportunity_annotations()`
- `scripts/champion_prometheus_exporter.py` — `/api/opportunities`
- `monitoring/grafana/dashboards/paper_soak_overview.json` — Opportunity Witness row
- `tests/test_soak_grafana_api.py` — extend

**Acceptance:**
- `/api/opportunities` returns last 50 events
- Dashboard shows event type breakdown + annotation on replay window

---

## PR-4: M2 analog index

**Branch:** `rthi/pr-4-analog`  
**Depends:** PR-2

**Files:**
- `scripts/rthi_build_analog_index.py` — ingest rich CSV exports, build feature matrix, save `data/rthi/analog_index.pkl`
- `trading_bot/rthi/analog.py` — `AnalogRetrievalEngine.query(feature_vector, k, regime_hint) -> AnalogResult`
- `trading_bot/rthi/features.py` — shared feature extraction (live + offline)
- `tests/test_rthi_analog.py` — synthetic neighbors

**Acceptance:**
- Index builds from latest 90d export (≥100 labeled rows)
- Query latency <50ms on laptop
- Jul-05 22:08 features return neighbors with metadata

---

## PR-5: M3 bucket lookup

**Branch:** `rthi/pr-5-buckets`  
**Depends:** PR-4

**Files:**
- `scripts/rthi_snapshot_bucket_tables.py` — export IL empirical tables → `data/rthi/bucket_tables.json`
- `trading_bot/rthi/buckets.py` — `BucketLookupEngine.resolve(live_features) -> BucketOutcome`
- Attach `bucket_wr`, `bucket_n` to witness events in `witness.py`

**Acceptance:**
- Bucket key stable across live + replay
- Witness jsonl includes `historical_bucket` block

---

## PR-6: M7 counterfactual replay CLI

**Branch:** `rthi/pr-6-replay`  
**Depends:** PR-2, PR-5

**Files:**
- `scripts/rthi_replay_window.py` — `--start --end --symbol BTC/USDT`
- Output: `logs/rthi/replay_YYYYMMDD_HHMM.json`
- `scripts/rthi_daily_missed_moves.py` — cron-friendly, last 24h high-score non-trades

**Acceptance:**
- Jul-05 window report shows `track_a_fired: false`, `witness_events: [...]`, `analog_wr`, counterfactual Track B PnL estimate

---

## PR-7: M5 local regime overlay

**Branch:** `rthi/pr-7-local-regime`  
**Depends:** PR-4

**Files:**
- `trading_bot/rthi/local_regime.py` — `compute_local_regime(hmm, ohlcv) -> LocalRegimeState`
- `trading_bot/selector_runtime.py` — optional `use_local_overlay` for Track B only
- Witness event `regime_local_mismatch` uses same logic

**Acceptance:**
- Jul-05 22:00–22:30 → `local_chop` or `local_ranging` despite HMM bear_trend
- Status snapshot exports `local_regime` + `hmm_regime`

---

## PR-8: Track B opportunistic sleeve

**Branch:** `rthi/pr-8-track-b`  
**Depends:** PR-2, PR-5, PR-7

**Files:**
- `trading_bot/rthi/track_b.py` — `TrackBDecisionEngine` — converts witness + analog/bucket scores → `Signal` proposals
- `trading_bot/strategies/helpers/strategy_runners.py` — `relaxed_stoch_gate` flag (prev_k ≤ OS only)
- `experiments/configs/paper_rthi_track_b_soak.yaml`
- Ledger tag `sleeve=opportunistic`
- Guards: max 1 Track B / 4h, 0.5× size cap

**Acceptance:**
- Jul-05 replay with Track B enabled → at least one long attempt on recovery_cross or relaxed gate
- 60d ablation script `scripts/rthi_ablation_60d.sh` runs clean
- Track A unchanged when Track B disabled

---

## PR-9: M6 micro entry_assist

**Branch:** `rthi/pr-9-entry-assist`  
**Depends:** PR-8

**Files:**
- `trading_bot/micro_confirmation.py` — `mode: entry_assist`, `assist_on_witness_types: [...]`
- `trading_bot/rthi/entry_assist.py` — bridge witness → micro → Track B early entry

**Acceptance:**
- Simulated 1m flush path enters before 15m close in replay fixture
- No assist when `analog_wr < threshold`

---

## PR-10: M4 meta-label shadow

**Branch:** `rthi/pr-10-meta-label`  
**Depends:** PR-4, PR-6

**Files:**
- `scripts/rthi_train_meta_label.py` — binned + logistic on rich exports
- `trading_bot/rthi/meta_edge.py` — shadow `meta_edge` on witness (no sizing influence default)
- `docs/worktrees/RTHI_CALIBRATION_REPORT_TEMPLATE.md`

**Acceptance:**
- Calibration plot: top decile WR − bottom ≥ 10pp on holdout 60d
- `meta_edge` attached to jsonl; `rthi_meta_shadow_only: true` default

---

## Verification Matrix (per PR ≥8)

| Check | Command |
|-------|---------|
| Unit tests | `pytest tests/test_rthi_* -q` |
| 60d harness | `scripts/rthi_ablation_60d.sh` (Track B configs) |
| Replay spot-check | `python scripts/rthi_replay_window.py --start 2026-07-05T21:00:00Z --end 2026-07-05T22:00:00Z` |
| Soak smoke | `paper_rthi_witness_soak.yaml` 1h paper dry-run |

---

## PR-11: MarketUnderstandingEngine facade

**Branch:** `rthi/pr-11-mue`  
**Depends:** PR-2, PR-5, PR-6

**Files:**
- `trading_bot/rthi/market_understanding.py` — `MarketUnderstandingEngine.analyse()`
- `trading_bot/rthi/schemas.py` — extend `UnderstandingResult`
- Unified output for live + replay (vision addendum §3)

**Acceptance:**
- Same `UnderstandingResult` shape from live poll and `rthi_replay_window.py`

---

## PR-12: Path forecast (1m in 15m)

**Branch:** `rthi/pr-12-path-forecast`  
**Depends:** PR-11, PR-4

**Files:**
- `trading_bot/rthi/path_forecast.py` — `p_close_above_open`, `expected_mfe_bps`, `expected_mae_bps`
- Net edge after spread (`edge_net_bps`)

**Acceptance:**
- Jul-05 22:08 → `p_close_above_open` > 0.5; MFE positive vs 22:00 open

---

## PR-13: Rule shadow (per-strategy would-fire)

**Branch:** `rthi/pr-13-rule-shadow`  
**Depends:** PR-11

**Files:**
- `trading_bot/rthi/rule_shadow.py` — `evaluate_all_generators()` → block_reason, relaxed variant
- Attach to `UnderstandingResult.rule_outcomes`

**Acceptance:**
- Jul-05 22:00 → stoch `would_fire=false`, `block_reason=prev_d_not_oversold`

---

## PR-14: Window analyse CLI

**Branch:** `rthi/pr-14-analyse-window`  
**Depends:** PR-11

**Files:**
- `scripts/rthi_analyse_window.py` — `--csv-15m`, `--csv-1m`, `--as-of`, `--json-out`

**Acceptance:**
- User-supplied OHLCV window → full UnderstandingResult JSON (any window goal)

---

## PR-15: Live↔replay parity monitor

**Branch:** `rthi/pr-15-parity`  
**Depends:** PR-11, PR-14

**Files:**
- `scripts/rthi_parity_check.py` — compare live witness jsonl vs replay on same `as_of`
- Prometheus `champion_rthi_parity_drift`

**Acceptance:**
- 7d soak: stoch K/D drift < 1% for matched timestamps

---

## PR-16: Portfolio decision layer (Layer 4)

**Branch:** `rthi/pr-16-portfolio`  
**Depends:** PR-8, PR-10, PR-11

**Files:**
- `trading_bot/rthi/portfolio.py` — `PortfolioDecisionEngine`
- Regime capacity, defence mode, stack penalty
- All Track B entries require portfolio approval

**Acceptance:**
- 3rd same-side long ≤ 25% nominal; defence mode blocks Track B

---

## PR-17: Walk-forward + purged CV + deflated Sharpe

**Branch:** `rthi/pr-17-validation`  
**Depends:** PR-6, PR-10, PR-16

**Files:**
- `scripts/rthi_walk_forward.py` — 3×60d folds + 90d holdout
- `scripts/rthi_train_meta_label.py` — add `--cv purged --embargo-bars 4`
- `scripts/rthi_deflated_sharpe.py`
- `scripts/rthi_leakage_audit.py`
- `regime_stratified.json` in ablation output

**Acceptance:**
- All P0 items in [RTHI_PRO_GAP_CHECKLIST.md](./RTHI_PRO_GAP_CHECKLIST.md) §Promotion gate

---

## PR-18: Alpha diversification

**Branch:** `rthi/pr-18-alpha`  
**Depends:** PR-11

**Files:**
- Wire `StateNativeCore` / dense state into MUE as generator #3
- Extend `features.py` (volume_accel, flush_velocity, spread_regime)
- `UnderstandingResult.mtf_bias`

**Acceptance:**
- Live poll passes `per_candle_context`; ≥3 generators in `rule_outcomes`

---

## Promotion Gate (worktree → main)

**Institutional minimum** — all P0 from [RTHI_PRO_GAP_CHECKLIST.md](./RTHI_PRO_GAP_CHECKLIST.md):

- [ ] PR-1→6 merged; 7d witness soak clean
- [ ] PR-11→15 — MUE + parity green 7d
- [ ] PR-17 walk-forward ≥2/3 folds; purged CV; leakage audit
- [ ] PR-8 + PR-16 — Track B only via portfolio; analog_n ≥ 30
- [ ] PR-10 calibration PASS; regime-stratified ablation
- [ ] M7 replay: ≥40% capture on 10 validation windows
- [ ] Reviewer sign-off; `tasks/lessons.md` entry

**Witness-only merge (lower bar):** PR-1→6 + PR-3 can merge to main without Track B — observability only.

---

*PR plan v1.1 — 2026-07-05 (pro gap checklist integrated)*