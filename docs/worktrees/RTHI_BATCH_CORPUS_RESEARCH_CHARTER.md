# RTHI Batch Corpus Research — Pro Quant Charter + Grok Prompt

**Program:** RTHI historical event corpus & model discovery  
**Codename:** `rthi-batch-corpus`  
**Date:** 2026-07-06  
**Status:** Charter — not yet implemented  
**Parent:** [OPPORTUNITY_PERCEPTION_WORKTREE_CHARTER.md](./OPPORTUNITY_PERCEPTION_WORKTREE_CHARTER.md), [RTHI_HANDOFF_PROMPT.md](./RTHI_HANDOFF_PROMPT.md)

---

## COPY-PASTE PROMPT (give this entire section to a new Grok instance)

```
You are building the RTHI BATCH CORPUS research lane for a crypto trading bot.

## Mission
Run multi-year historical simulation to collect every RTHI witness event (and enriched
context) into a labeled corpus — then discover, validate, and model patterns
("this happened here, in these regimes, with this historical edge") BEFORE any
Track B capital or live promotion decisions.

This is what a professional systematic desk does: research on years of data, hold-outs,
walk-forward — then a thin production deployment with monitoring.

## Lane separation (do not mix)
| | Integration lane | Batch corpus lane (YOU) |
|---|------------------|-------------------------|
| Purpose | Live witness soak, Grafana, parity | Multi-year replay, corpus, models |
| Worktree | opportunity-perception-rthi | opportunity-perception-rthi (branch: research/rthi-batch-corpus) OR new worktree |
| Runs | forward paper poll (60s) | bar-step / month-batch replay on parquet |
| Proves | ops + live parity | pattern discovery + calibration + ablation evidence |
| Track B | forbidden until corpus gates PASS | counterfactual only in sim |

REFERENCE (read-only):
  .
ACTIVE RTHI code base:
  ../worktrees/opportunity-perception-rthi
  Branch: research/rthi-batch-corpus (create from worktree/opportunity-perception-rthi)

## Read first (in order)
1. docs/worktrees/RTHI_BATCH_CORPUS_RESEARCH_CHARTER.md (this file — full charter)
2. docs/worktrees/RTHI_HANDOFF_PROMPT.md — what witness/M2/M3 already do
3. docs/worktrees/RTHI_PRO_GAP_CHECKLIST.md — P0 gates (purged CV, walk-forward, leakage)
4. docs/worktrees/OPPORTUNITY_PERCEPTION_VISION_ADDENDUM.md — UnderstandingResult target shape
5. docs/worktrees/OPPORTUNITY_PERCEPTION_PR_PLAN.md — PR-11, PR-14, PR-10, PR-17 dependencies

## Already exists (reuse, do not reinvent)
- trading_bot/rthi/ — witness, analog, buckets, local_regime, replay CLI
- scripts/rthi_replay_window.py — single-window M7 replay (Jul-05: missed_capture=true)
- scripts/rthi_build_analog_index.py, rthi_snapshot_bucket_tables.py
- data/rthi/analog_index.pkl, bucket_tables.json
- tests/test_rthi_* — must stay green

## Your deliverables (in order)

### BC-1: Batch replay orchestrator
- scripts/rthi_batch_replay.py
  --start --end --symbol BTC/USDT
  --csv-15m --csv-1m (parquet or csv)
  --chunk monthly (default)
  --out-dir data/rthi/corpus/
- Output per chunk: events_YYYY_MM.jsonl + manifest.json
- Same event schema as live paper_opportunities_*.jsonl
- Point-in-time analog/bucket: only data with timestamp <= as_of (leakage audit)

### BC-2: Forward outcome labels (no peeking)
For each witness event at bar close T, label using ONLY bars AFTER T:
- fwd_return_1h, fwd_return_4h, fwd_max_mfe_bps, fwd_max_mae_bps (from 1m if available)
- champion_would_fire (rule shadow / stoch gate replay)
- track_a_fired (same logic as rthi_replay_window.py)
Attach as outcome block on each jsonl row.

### BC-3: Corpus aggregation report
- scripts/rthi_corpus_report.py
- Inputs: data/rthi/corpus/**/*.jsonl
- Outputs: logs/rthi/corpus_reports/summary_*.json + markdown tables
- Metrics: event counts by type × hmm_regime × local_regime
- Calibration: analog_wr deciles vs realized fwd_return_4h
- Capture: % windows with missed_capture where analog_n >= 30
- Heatmaps: WR / mean fwd return per cell (n >= 8)

### BC-4: Hold-out validation matrix (mandatory windows)
Run BC-1 on ALL of these; never tune on hold-outs:

| Window ID | Period | Role |
|-----------|--------|------|
| H1_incident | 2026-07-05 21:00–22:30 UTC | Anchor — must capture flush/bounce |
| H2_2023 | 2023 full year | Hold-out 1 |
| H3_2024H2 | 2024-07-01 – 2024-12-31 | Hold-out 2 |
| H4_2025H2 | 2025-07-01 – 2025-12-31 | Hold-out 3 |
| DEV_60d | rolling recent 60d | Dev only |

Plus champion harness exports on same windows for trade baseline comparison.

### BC-5: Meta-label training (PR-10 research)
- scripts/rthi_train_meta_label.py --corpus data/rthi/corpus/ --cv purged --embargo-bars 4
- Target: fwd_return_4h > cost threshold (define in config)
- Pass: top decile WR − bottom decile ≥ 10pp on hold-out year

### BC-6: Counterfactual Track B sim (no live)
- scripts/rthi_counterfactual_track_b.py
- Rules: witness type in allowlist, analog_n >= 30, analog_wr >= threshold, 0.5× size
- Output: PnL curve vs champion trades-only on same windows
- Required before any paper_rthi_track_b_soak.yaml

## Hard rules
- Never edit experiments/configs/max_volume.yaml or paper_stoch_minimal_v0.yaml on main
- Never enable track_b in any soak until BC-4 + BC-6 + RTHI_PRO_GAP_CHECKLIST P0 pass
- analog_n >= 30 before any sizing recommendation in reports
- pytest tests/test_rthi_* green after every PR
- Document OHLCV source (spot vs futures vs testnet) in manifest.json
- Purged labels: no forward return computed from bars before event_time

## Verification commands
cd ../worktrees/opportunity-perception-rthi
git checkout -b research/rthi-batch-corpus  # if not exists
pytest tests/test_rthi_* -q
python scripts/rthi_replay_window.py --start 2026-07-05T21:00:00Z --end 2026-07-05T22:00:00Z
# After BC-1:
python scripts/rthi_batch_replay.py --start 2024-01-01 --end 2024-12-31 --csv-15m ... --csv-1m ...
python scripts/rthi_corpus_report.py --corpus data/rthi/corpus/

## Success definition
Professional quant sign-off on research lane:
- [ ] ≥3 years of events in corpus (or all available history documented)
- [ ] Hold-outs H2–H4 run without parameter retuning
- [ ] Leakage audit clean (rthi_leakage_audit.py)
- [ ] Actionable pattern cells (n>=10) with positive fwd edge after costs
- [ ] Meta-label calibration passes on hold-out
- [ ] Counterfactual Track B beats or matches risk-adjusted baseline on ≥2/3 hold-outs
- [ ] Integration lane can then run short parity soak (48h) before 7d witness promotion

Execute autonomously. Commit per BC-* milestone. Report evidence paths.
```

---

## 1. Executive summary

The **integration lane** (7d witness soak) answers: *does RTHI work in real time and log correctly?*

The **batch corpus lane** answers: *what patterns exist over years, do they pay after costs, and which are worth a sized sleeve?*

A professional systematic desk treats the second question as **primary** and the first as **deployment verification**. This charter defines that research lane.

---

## 2. Why batch-first is pro quant

| Practice | This charter |
|----------|----------------|
| Build labeled datasets of signals **and** non-trades | Witness events + `champion_would_fire=false` |
| Similarity retrieval on state | M2 analog (existing) |
| Empirical stratification | M3 buckets + regime × type heatmaps |
| Meta-labeling | BC-5 on corpus |
| Walk-forward / hold-outs | H2–H4 windows, no tuning on hold-outs |
| Purged CV | embargo-bars on 15m series |
| Thin production sleeve after research | Track B only after BC-6 |

Retail bots optimize entries. Systematic desks optimize **the decision to trade conditional on context** — which requires a corpus of near-misses.

---

## 3. Architecture

```
┌─────────────────────────────────────────────────────────────┐
│ Layer 0 — Historical OHLCV (15m + 1m parquet, documented)   │
└────────────────────────────┬────────────────────────────────┘
                             ▼
┌─────────────────────────────────────────────────────────────┐
│ Layer 1 — Bar-step witness (same rules as live M1)          │
│   stoch_*, intrabar_*, regime_local_mismatch, rsi_approach  │
└────────────────────────────┬────────────────────────────────┘
                             ▼
┌─────────────────────────────────────────────────────────────┐
│ Layer 2 — Point-in-time M2/M3 (as_of filtered)              │
└────────────────────────────┬────────────────────────────────┘
                             ▼
┌─────────────────────────────────────────────────────────────┐
│ Layer 3 — Outcome labels (forward returns, MFE/MAE)         │
│   + champion counterfactual (track_a_fired, block_reason)     │
└────────────────────────────┬────────────────────────────────┘
                             ▼
┌─────────────────────────────────────────────────────────────┐
│ Layer 4 — Corpus store (jsonl per month + parquet rollup)  │
└────────────────────────────┬────────────────────────────────┘
                             ▼
┌─────────────────────────────────────────────────────────────┐
│ Layer 5 — Reports, meta-label, counterfactual Track B sim   │
└─────────────────────────────────────────────────────────────┘
```

**Unification target:** PR-11 `MarketUnderstandingEngine.analyse()` should emit the same `UnderstandingResult` shape for batch and live. Batch lane can start with replay + labels; refactor to MUE when PR-11 lands.

---

## 4. Corpus schema (each jsonl row)

Extends live `OpportunityEvent.to_dict()`:

```json
{
  "event_time": "2026-07-05T21:30:00+00:00",
  "symbol": "BTC/USDT",
  "opportunity_type": "intrabar_bounce",
  "price": 62998.01,
  "stoch_k": null,
  "stoch_d": null,
  "rsi": null,
  "hmm_regime": "bear_trend",
  "local_regime": "local_ranging",
  "historical_analog": { "analog_n": 17, "analog_win_rate": 0.47, "...": "..." },
  "historical_bucket": { "bucket_key": "...", "bucket_n": 0, "...": "..." },
  "reasons": ["bounce=0.62% from low=62609.5"],
  "rthi_methods": ["M1_intrabar", "M2_analog", "M5_local_regime"],
  "outcome": {
    "fwd_return_1h_pct": 0.12,
    "fwd_return_4h_pct": -0.05,
    "fwd_mfe_bps": 45,
    "fwd_mae_bps": -22,
    "track_a_fired": false,
    "champion_block_reason": "prev_d_not_oversold",
    "label_horizon_bars": 16
  },
  "corpus_meta": {
    "window_id": "H1_incident",
    "ohlcv_source": "binance_futures_1m",
    "as_of": "2026-07-05T21:30:00+00:00",
    "build_git_sha": "..."
  }
}
```

---

## 5. Metrics (what "discernable models" means)

### 5.1 Descriptive (BC-3)

| Metric | Definition |
|--------|------------|
| `events_per_month` | Total witness rows |
| `type_regime_matrix` | Count by opportunity_type × hmm_regime × local_regime |
| `missed_capture_rate` | Share of 15m bars with events but `track_a_fired=false` |
| `analog_coverage` | % events with `analog_n >= 30` |

### 5.2 Calibration (pro standard)

| Metric | Definition |
|--------|------------|
| `analog_decile_spread` | Mean fwd_return_4h top decile − bottom decile by analog_wr |
| `bucket_monotonicity` | Higher bucket_wr → higher realized fwd return |
| `meta_label_auc` | Train on DEV only; report on H2–H4 |

### 5.3 Economic (BC-6)

| Metric | Definition |
|--------|------------|
| `counterfactual_pnl` | Simulated Track B entries (0.5×, costs applied) |
| `incremental_sharpe` | Track B sleeve vs champion-only on same window |
| `regime_stratified_sl` | SL rate per HMM × local cell |
| `capacity` | Max concurrent Track B; overlap with Track A |

### 5.4 Gates (from RTHI_PRO_GAP_CHECKLIST)

- Walk-forward ≥2/3 folds PASS
- Purged CV on meta-label
- Leakage audit: zero future analogs
- Regime-stratified ablation: no cell with SL% > champion + 8pp unless capture target met

---

## 6. Data requirements

| Asset | Purpose | Notes |
|-------|---------|-------|
| `BTCUSDT_15m.parquet` | Bar-step witness | Align with champion harness |
| `BTCUSDT_1m.parquet` | Intrabar rules + MFE/MAE | Large; chunk by month |
| `logs/backtest_trades_*.csv` | Rebuild analog index per era | Point-in-time splits |
| Champion exports per window | Baseline trade comparison | `--export-csv` harness |

**manifest.json** per corpus build must record: source URL, fee assumption (default 6bps), label horizons, git sha, config hash.

If 1m history is incomplete, document degradation: intrabar rules OFF for early years, report coverage %.

---

## 7. PR mapping (batch lane)

| ID | Deliverable | Depends | Acceptance |
|----|-------------|---------|------------|
| **BC-1** | `rthi_batch_replay.py` | PR-6, PR-7 | 12 months → jsonl; schema matches live |
| **BC-2** | Outcome labeler | BC-1 | No label uses data before event_time |
| **BC-3** | `rthi_corpus_report.py` | BC-2 | Summary JSON + heatmaps |
| **BC-4** | Hold-out matrix runner | BC-1 | H1–H4 complete; params frozen |
| **BC-5** | Meta-label train | BC-3, PR-10 | 10pp decile spread hold-out |
| **BC-6** | Counterfactual Track B | BC-4, PR-8 design | 2/3 hold-outs PASS |
| **BC-7** | `rthi_leakage_audit.py` | BC-1 | CI green |
| **BC-8** | Parquet rollup | BC-3 | Single `events_corpus.parquet` for ML |

**Integration PRs still required for live:** PR-11 (MUE), PR-14 (analyse CLI), PR-15 (parity), 48h–7d soak.

---

## 8. Sequencing vs integration lane

```mermaid
flowchart LR
    BC1[BC-1 Batch replay]
    BC3[BC-3 Reports]
    BC4[BC-4 Hold-outs]
    BC6[BC-6 Counterfactual Track B]
    PR11[PR-11 MUE]
    SOAK[48h parity soak]
    TB[Track B paper soak]

    BC1 --> BC3 --> BC4 --> BC6
    BC4 --> PR11
    BC6 --> SOAK --> TB
```

**Witness-only merge to main** can proceed on integration evidence (PR-1..6 + 7d soak) **without** BC-6.

**Track B merge** requires BC-4 + BC-6 + all P0 in pro gap checklist.

---

## 9. Worktree setup

```bash
cd .
git worktree add \
  ../worktrees/rthi-batch-corpus \
  -b research/rthi-batch-corpus \
  worktree/opportunity-perception-rthi

# Or branch in existing worktree:
cd ../worktrees/opportunity-perception-rthi
git checkout -b research/rthi-batch-corpus
```

Environment: same venv/requirements as RTHI worktree. No separate soak duty.

---

## 10. What this is NOT

- Not a replacement for champion `test_180day_backtest.py` (trade PnL baseline stays separate)
- Not tick-level ML on every candle (witness rules stay tight; corpus grows on events)
- Not permission to enable Track B live without integration parity soak
- Not an excuse to skip 7d witness soak for **ops promotion** — batch replaces **discovery**, not **monitoring**

---

## 11. First sprint (suggested, 3–5 days)

| Day | Task | Evidence |
|-----|------|----------|
| 1 | BC-1 prototype: replay 2024-Q4 month | `data/rthi/corpus/events_2024_10.jsonl` |
| 2 | BC-2 outcome labels + H1_incident validation | Jul-05 rows have outcome block |
| 3 | BC-3 report on Q4 | `logs/rthi/corpus_reports/summary_2024_Q4.json` |
| 4 | BC-4 H2_2023 full year batch | manifest + row counts |
| 5 | BC-7 leakage audit + pytest | audit PASS, tests green |

---

## 12. Relationship to one-liner

> Memory-equipped perception: witness near-misses, score vs history, trade only when evidence says so.

**Batch lane makes that literal:** it builds the **memory** (corpus + calibrated scores) at scale. Integration lane proves the **eyes** work in real time. Professional quant process uses both — research first, deployment second.

---

*Charter v1.0 — 2026-07-06. Canonical path: `docs/worktrees/RTHI_BATCH_CORPUS_RESEARCH_CHARTER.md`*