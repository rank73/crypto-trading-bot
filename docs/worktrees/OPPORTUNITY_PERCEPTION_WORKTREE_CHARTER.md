# Opportunity Perception Worktree Charter

**Codename:** `opportunity-perception-rthi`  
**Full name:** Real-Time Historical Intelligence (RTHI)  
**Established:** 2026-07-05  
**Status:** Planned — bootstrap via `scripts/setup_opportunity_perception_worktree.sh`  
**Branch:** `worktree/opportunity-perception-rthi`  
**Worktree path:** `../worktrees/opportunity-perception-rthi`

---

## 1. Mission

Build a **perception-first trading layer** that sees standard intraday opportunity (fast 15m flushes, partial stoch setups, regime-local chop inside HMM trend) **before** committing capital — and grounds every live moment in **what historically worked in similar states**.

The champion path optimises for *closed-bar textbook entries*. This worktree optimises for *situational awareness + evidence-gated action*. Nothing here replaces the champion until ablation proves net lift.

**North star:** Every tradeable or near-tradeable moment is **witnessed**, **scored against history**, and either **acted on** (Track B sleeve) or **logged for learning** — never invisible.

**Extended vision:** A **window-agnostic Market Understanding Engine** — given any OHLCV window (live or supplied), produce the same probabilistic situational picture (rule outcomes, analog WR, path nowcasts from 1m-inside-15m) so every regime and strategy acts with foresight, not hindsight. See [OPPORTUNITY_PERCEPTION_VISION_ADDENDUM.md](./OPPORTUNITY_PERCEPTION_VISION_ADDENDUM.md).

---

## 2. Problem Statement (Anchored)

**Incident:** 2026-07-05 22:08–22:30 UK — BTC flush to ~62595, bounce to ~63034 (~0.7%). Champion: 0 signals, 0 entries, 0 rich jsonl.

**Root causes (confirmed):**
| Layer | Failure |
|-------|---------|
| Stoch gate | Requires prev K **and** D ≤ 25; K oversold at 21:45 but D=32.6; crossover at 22:00 with K=46 (recovered) |
| Timing | `current_bar_only=True`; 22:08 low intrabar; decision only at 15m close |
| Regime | HMM `bear_trend` → selector stoch-only v0; bear_chop RSI sleeve never engaged |
| Micro | Gate-only (`filter_at_close`); cannot originate signals |
| Observability | No signal → no jsonl → no Grafana → no learning loop |

This is **standard 15m intraday structure**, not a unicorn. The worktree exists because the current architecture treats it as non-existent.

---

## 3. Relationship to Existing Assets

| Asset | Location | RTHI use |
|-------|----------|----------|
| Dense per-candle state | `ShadowRunner`, `generate_per_candle_state.py` | Feature vector for similarity + live state |
| Historical reference | `scripts/reference_utils.py`, `data/shadow_reference/` | Time-nearest enrichment (extend → feature-nearest) |
| 5y empirical tables | `next-champion-research` artifacts (~1809 trades, 40 buckets) | Outcome priors by (regime, strategy, entry-context bucket) |
| Rich backtest exports | `logs/backtest_*`, `--export-csv` harness | Train meta-labels, counterfactual replay |
| Micro confirmation | `trading_bot/micro_confirmation.py` | Evolve from gate → sensor + optional entry assist |
| Regime service | `trading_bot/regime_service.py` | HMM + **local overlay** (range/trend friction) |
| Grafana / soak stack | `monitoring/`, `soak_grafana_api.py` | Witness + analog panels |
| Architecture target | `docs/architecture/professional-day-trading-architecture-on-dense-state-2026-06.md` | Layer 0–4 implementation spine |

**Non-goals in this worktree:**
- Replacing champion config without 60d+90d ablation PASS
- Hard gates that kill volume (soft scoring only until proven)
- Training opaque black-box models without audit tags

---

## 4. Target Architecture

```
┌─────────────────────────────────────────────────────────────────────────┐
│ Layer 0 — Market Observation (existing + extend)                        │
│   15m OHLCV + 1m WS + forming-bar state                                 │
└───────────────────────────────┬─────────────────────────────────────────┘
                                ▼
┌─────────────────────────────────────────────────────────────────────────┐
│ Layer 1 — Opportunity Witness (NEW)                                     │
│   Rule events: partial_setup, recovery_cross, intrabar_flush, bounce…   │
│   → paper_opportunities_*.jsonl + Prometheus + Grafana annotations      │
└───────────────────────────────┬─────────────────────────────────────────┘
                                ▼
┌─────────────────────────────────────────────────────────────────────────┐
│ Layer 2 — Historical Intelligence Engine (NEW)                        │
│   Methods M1–M6 (see §5): analog retrieval, bucket lookup, meta-edge    │
│   Output: perception_score, historical_wr, analog_count, confidence     │
└───────────────────────────────┬─────────────────────────────────────────┘
                                ▼
┌─────────────────────────────────────────────────────────────────────────┐
│ Layer 3 — Dual-Track Decision                                           │
│   Track A: Champion path (unchanged, control)                         │
│   Track B: Opportunistic sleeve (size-capped, tagged, ablation-only)    │
└───────────────────────────────┬─────────────────────────────────────────┘
                                ▼
┌─────────────────────────────────────────────────────────────────────────┐
│ Layer 4 — Feedback Loop (NEW)                                           │
│   Daily replay → counterfactual PnL → ablation matrix → promote/reject  │
└─────────────────────────────────────────────────────────────────────────┘
```

---

## 5. Methods Catalogue — Real-Time Understanding with Historical Reference

Each method is implementable with existing data/compute. Ordered by **risk / complexity**. All outputs must carry **audit tags** (which method, which neighbors, which bucket).

### M1 — Rule-Based Opportunity Witness (P0, days)

**What:** Deterministic event detector on every poll (60s) using live OHLCV + 1m state.

**Events:**

| Type | Trigger (example) |
|------|-------------------|
| `stoch_partial_setup` | K ≤ OS, D > OS |
| `stoch_recovery_cross` | K crossed above D but prev_K > OS |
| `intrabar_flush` | Forming 15m low drops ≥ X% from bar open, volume z > 1 |
| `intrabar_bounce` | Recovery ≥ Y% from bar low before close |
| `regime_local_mismatch` | HMM trend + local range < threshold |
| `rsi_approach_os` | RSI within 5 pts of oversold |

**Historical reference:** Attach **time-nearest** `reference_utils` row + **same-event counts** from last 30d witness log.

**Compute:** O(1) per poll. No ML.

---

### M2 — Feature-Space Analog Retrieval (P1, week)

**What:** Extend `reference_utils.get_context_near_time` → `find_analog_states(feature_vector, k=50)`.

**Feature vector (live, ~20 dims):**
- Stoch K, D, RSI, ATR%, 5/20-bar range%, prior return, volume z
- HMM label, local trend strength, micro intrabar_health
- Bar position (0–1 through forming 15m candle)

**Historical corpus:**
- Enriched backtest trades (`entry_context` from rich exports)
- Per-candle state parquets from replay
- Soak `paper_opportunities` + `paper_signals` jsonl (once witness live)

**Scoring:**
- Weighted L2 or cosine distance in normalised feature space
- Regime-aware: prefer same HMM label ±1, down-weight cross-regime analogs
- Output: `analog_win_rate`, `analog_mean_mfe`, `analog_sl_rate`, `top_k_ids`

**Compute:** Pre-index with `sklearn.neighbors.NearestNeighbors` or `faiss` on ~2k–10k labeled rows. Query <10ms.

---

### M3 — Empirical Bucket Lookup (P1, days)

**What:** Map live state → discrete bucket → lookup 5y table outcome.

**Already exists:** IL empirical tables (`empirical_negative_hmm_*`, `wr`, `n` in `intelligence_reason`). RTHI surfaces this **at witness time**, not only post-entry.

**Bucket keys:** `(hmm_label, strategy_family, q_bucket, prior_sign, adverse_flag, pers_bin)` — same schema as merged 5y tables in `next-champion-research`.

**Output:** `bucket_wr`, `bucket_n`, `bucket_mean_pnl`, `size_multiplier_suggestion`

**Compute:** O(1) hash lookup.

---

### M4 — Meta-Label Edge Model (P2, 1–2 weeks)

**What:** Lightweight classifier: P(profitable | features, side, regime).

**Training data:** Rich export CSVs (60d/90d/180d/5y) with `entry_context`, `exit_reason`, `pnl_pct`.

**Models (in order of interpretability):**
1. **Binned calibration** — score deciles vs realised WR (no sklearn)
2. **Logistic regression** — interpretable coefficients per feature
3. **Gradient boosted trees** — only if (1–2) show lift; SHAP tags required

**Live:** `meta_edge = model.predict_proba(live_features)` attached to witness events and Track B proposals.

**Guardrail:** Shadow mode 2 weeks before sizing influence.

---

### M5 — Local Regime Overlay (P2, week)

**What:** `effective_regime = f(hmm_regime, local_range, trend_strength, persistence)`

**Rules (config-driven):**
- HMM `bear_trend` + 20-bar range < 1.2% + trend_strength < 0.15% → `local_chop`
- `local_chop` → enable bear_chop sleeve weights (stoch 0.65 + RSI 0.35) for Track B only

**Historical reference:** Compare overlay label distribution in 5y data vs HMM-only; measure WR delta for stoch longs in `local_chop`.

---

### M6 — Intrabar Entry Assist (P3, 1–2 weeks)

**What:** Extend `MicroConfirmationService` with `mode: entry_assist` (alongside `filter_at_close`).

**Trigger:** Witness `intrabar_flush` + M2 analog_wr > threshold + micro momentum flip + spread OK.

**Action:** Track B provisional entry at `size_multiplier ≤ 0.5` before 15m close.

**Historical reference:** Replay 1m paths on historical flush events; measure capture rate vs close-only.

---

### M7 — Counterfactual Replay Engine (P1, days)

**What:** `scripts/rthi_replay_window.py --start --end` — given UTC/UK window, reconstruct witness events, run M2/M3/M4 scores, simulate Track A vs Track B entries with harness economics.

**Output:** JSON report + Grafana annotation seed.

**Use:** Daily cron on prior session; auto-flag windows where `perception_score > 0.6` but `track_a_fired = false`.

---

### M8 — Contextual Sleeve Bandit (P4, optional)

**What:** After M1–M4 stable, allocate Track B size across sleeves (relaxed stoch, RSI-only, micro-assist) via Thompson sampling on **regime × event_type** reward.

**Historical reference:** Prior from bucket WR; update from paper Track B outcomes.

**Defer** until Track B has ≥100 tagged trades.

---

## 6. Data Plan

### Corpus to index (one-time + rolling)

| Dataset | Est. rows | Purpose |
|---------|-----------|---------|
| Rich 60d/90d/180d exports | 500–2k trades | Meta-label train, analog labels |
| 5y enriched vol | ~1,800 trades | Bucket priors, regime conditioning |
| `data/shadow_reference/` | ~50k bars | Time-nearest context |
| Per-candle replay parquets | Variable | Dense state analogs |
| Live `paper_opportunities_*.jsonl` | Growing | Online calibration |

### Storage in worktree

```
data/rthi/
  analog_index.pkl          # M2 nearest-neighbor index
  bucket_tables.json        # M3 snapshot from 5y tables
  meta_label_model.joblib   # M4 (when trained)
  witness_schema_v1.json
```

Symlink `data/` from main repo where possible; never mutate main `data/persistence/`.

---

## 7. Paper Soak Arm Design

**Arm name:** `champion_rthi_witness` (Phase 1–2) → `champion_rthi_track_b` (Phase 3+)

| Phase | Config flag | Behaviour |
|-------|-------------|-----------|
| 1 | `rthi_witness.enabled: true` | Log only; champion entries unchanged |
| 2 | `rthi_historical.enabled: true` | Attach M2/M3 scores to witness events |
| 3 | `rthi_track_b.enabled: true` | Paper entries on Track B, 0.5× size, separate ledger tag |
| 4 | Promote | Merge winning rules into champion after ablation |

**Config:** `experiments/configs/paper_rthi_witness_soak.yaml` (created in PR-1)

**Grafana rows (new):**
- Opportunity events / min (by type)
- Witness → analog WR scatter
- Track A vs Track B funnel
- Missed-move annotations (M7 replay)

---

## 8. Success Metrics

### Phase 1 (witness only, 7d soak)

| Metric | Target |
|--------|--------|
| Opportunity events / day | ≥5 on BTC 15m (proves perception) |
| Jul-05-like events tagged | 100% replay match |
| Champion entry count delta | 0 (witness must not trade) |

### Phase 2 (historical scores, 14d)

| Metric | Target |
|--------|--------|
| M2 analog attach rate | ≥80% witness events |
| Score separation | `analog_wr(top quartile)` − `analog_wr(bottom)` ≥ 10pp |
| M7 daily replay | Automated, <5 min runtime |

### Phase 3 (Track B paper, 30d ablation)

| Metric | Target |
|--------|--------|
| Witnessed-opportunity capture rate | ≥40% of M7 "high-score missed" windows |
| Track B 60d PnL | ≥ Track A on same window (or neutral with higher capture) |
| SL rate Track B | ≤ Track A + 5pp in bear regimes |
| Volume | Track B trades ≤ 30% of Track A count (selective) |

---

## 9. Invariants (Binding)

1. **Champion untouched** — main soak arm keeps running; RTHI is parallel arm until promotion.
2. **Witness before trade** — no Track B without witness + historical score logged first.
3. **Soft scoring default** — M4/M8 influence size, not hard veto, until ablation PASS.
4. **Audit tags** — every RTHI output includes `rthi_methods[]`, `analog_ids[]`, `bucket_key`.
5. **Ablation gate** — 60d + 90d harness before any merge to `integration/transition-post-batch2`.
6. **Volume philosophy** — Track B adds capture without doubling noise; cap concurrent opportunistic positions.

---

## 10. Team & Workflow

| Role | Responsibility |
|------|----------------|
| Explorer | Map call sites: `strategy_manager`, `micro_confirmation`, `reference_utils` |
| Implementer | Worktree-isolated PRs per §11 |
| Verifier | 60d/90d + replay scripts |
| Reviewer | Invariant check vs charter |

**Branch hygiene:** Stack PRs on `worktree/opportunity-perception-rthi`. Rebase daily from `integration/transition-post-batch2`.

---

## 11. Professional Standards

Institutional gap closure: [RTHI_PRO_GAP_CHECKLIST.md](./RTHI_PRO_GAP_CHECKLIST.md) (walk-forward, purged CV, portfolio layer, parity, calibration gates).

---

## 12. PR Plan Summary

Full DAG: [OPPORTUNITY_PERCEPTION_PR_PLAN.md](./OPPORTUNITY_PERCEPTION_PR_PLAN.md)

| PR | Title | Est. |
|----|-------|------|
| PR-1 | Worktree scaffold + witness schema + config | 1d |
| PR-2 | `OpportunityWitnessService` + jsonl + metrics | 2d |
| PR-3 | Grafana witness panel + annotations API | 1d |
| PR-4 | M2 analog index builder + live query | 3d |
| PR-5 | M3 bucket lookup at witness time | 2d |
| PR-6 | M7 counterfactual replay CLI | 2d |
| PR-7 | M5 local regime overlay | 2d |
| PR-8 | Track B relaxed stoch + config sleeve | 3d |
| PR-9 | M6 micro entry_assist mode | 3d |
| PR-10 | M4 meta-label shadow + calibration report | 5d |

---

## 12. Bootstrap

```bash
# From main repo
./scripts/setup_opportunity_perception_worktree.sh

cd ../worktrees/opportunity-perception-rthi
cat docs/worktrees/OPPORTUNITY_PERCEPTION_WORKTREE_CHARTER.md
```

Copy this charter into the worktree `docs/worktrees/` on create. First implementer task: PR-1.

---

## 13. Open Questions (Resolve in PR-1 design review)

1. **Testnet vs spot OHLCV** for analog index — champion uses testnet; analog corpus from spot backtests. Document delta tolerance.
2. **Feature normalisation** — rolling z-score vs fixed calibration from 5y.
3. **Track B ledger** — separate jsonl or `sleeve=opportunistic` tag in existing champion ledger?
4. **Promotion criteria** — single 60d window or walk-forward 3×60d?

---

*Charter version 1.0 — 2026-07-05. Incident-anchored. Implements perception-first architecture aligned with `professional-day-trading-architecture-on-dense-state-2026-06.md` Layers 0–4.*