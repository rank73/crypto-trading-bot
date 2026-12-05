# R1 — RTHI Event Quality (Live Witness + Offline Corpus)

**Date:** 2026-07-20  
**Worktree:** `../worktrees/opportunity-perception-rthi`  
**Arm:** `champion_rthi_witness` (Track B capital sleeve OFF; `entries_opened=0` audits green)  
**Scope:** Read-only analysis of live opportunity jsonl + holdout corpus labels. No code changes.

---

## Executive verdict (blunt)

| Question | Answer |
|----------|--------|
| Are live RTHI types high-quality signals? | **Mostly noise / mild positive at best.** Volume is dominated by near-gate stoch chatter that *by design* fails Champion dual-OS entry. |
| Does offline corpus show investable edge by type? | **Only narrow cells.** Best: `intrabar_flush` (+`local_trend`). Worst bulk: `regime_local_mismatch`, `stoch_recovery_cross` (WR after 6bps ≪ 0.50). |
| Can any type usefully filter/boost **Champion** entries *without* Track B? | **Yes, but only as soft advisory.** No hard veto. No auto size-up from raw `analog_wr` / `meta_edge` (meta is analog proxy and **anti-calibrated** globally). |
| Track B trades? | **Still no.** Closure memo + BC-6 robust 0/3 hold. |

**Top types by quality (corpus, labeled 4h):**  
1. `intrabar_flush` — mild real edge  
2. `intrabar_bounce` (esp. `local_trend`) — mild edge; fails outside trend  
3. `stoch_partial_setup` in `local_trend` only — borderline  
Everything else: noise or negative expectancy under cost.

**Champion-fit recommendation:** keep witness as **observe-only overlay**; optionally attach **soft conf mult / tag** when a Champion entry co-occurs with `intrabar_flush|local_trend` (or strict green-shoot), never promote RTHI types into hard entry gates.

---

## 1. Label / field definitions (schema honesty)

### Live jsonl (`logs/paper_rich/champion_rthi_witness/paper_opportunities_YYYYMMDD.jsonl`)

| Field | Meaning |
|-------|---------|
| `opportunity_type` | Detector family (stoch / RSI / intrabar / VSP / regime mismatch) |
| `historical_analog.analog_win_rate` | M2 nearest-neighbor WR on labeled champion trades (`analog_n` usually 50 live) |
| `historical_bucket.bucket_wr` | M3 era-bucket WR (often mq fallback on live) |
| `meta_edge` | Shadow score; with `meta_shadow_only` this is effectively **analog_wr proxy**, not a trained ranker |
| Outcomes | **None.** Live has no trades / no forward labels (witness zero-entry). |

### Offline corpus (`data/rthi/corpus/holdout_matrix/…`, rolled parquet ~79,692 events)

Forward labels from `trading_bot/rthi/outcomes.py` (BC-2):

| Label | Definition |
|-------|------------|
| `fwd_return_4h_pct` | Close-to-close **%** from event `price` to the 15m close **16 bars (4h) after** the event bar; only bars **strictly after** event time |
| `fwd_return_1h_pct` | Same at **+4 bars (1h)** |
| `fwd_mfe_bps` / `fwd_mae_bps` | 1m path max favorable / adverse excursion over next **4h** |
| `label_complete` | `fwd_return_4h_pct` present (~99.96% of corpus) |
| `wr_after_cost` | Share with `fwd_return_4h_pct > 0.06` (**6 bps** round-trip cost, `DEFAULT_COST_BPS`) |
| Direction | **Implicit long** from event price (RTHI long-bias detectors) |
| **Not** trade PnL | No SL/TP simulation — pure horizon mark-to-close |

Corpus window mix: H2_2023 + H3_2024H2 + H4_2025H2 holdouts + DEV windows. Corpus type×regime is almost entirely `hmm=bear_trend`; **live soak is almost entirely `low_vol_ranging`** — transfer risk is real.

Sources: `summary_20260709_190642.{json,md}`, `research_gates_summary.json`, `RTHI_RESEARCH_CLOSURE_MEMO.md`, `signal_validation_20260707_183825.md`.

---

## 2. Live opportunity counts (2026-07-05 → 2026-07-20)

**Files:** 16 daily `paper_opportunities_*.jsonl`  
**Total events:** **1,158**  
**Symbol:** BTC/USDT only  
**Zero-entry audit:** pass every day since Jul 9 (`entries_opened=0`)

| opportunity_type | n | % of live | Notes |
|------------------|--:|----------:|-------|
| `rsi_approach_os` | **356** | 30.7% | RSI in approach band; high chatter |
| `stoch_recovery_cross` | **349** | 30.1% | Nearly all reasons: *“dual OS gate not met”* — **not** Champion entries |
| `stoch_partial_setup` | **248** | 21.4% | K OS, D not dual-OS |
| `intrabar_flush` | **88** | 7.6% | Mid-bar flush detectors |
| `regime_local_mismatch` | **45** | 3.9% | **Spam:** same `2026-07-05T23:15` event re-logged across early files |
| `volume_green_shoot` | **39** | 3.4% | VSP-014 advisory (`advisory_only`, `no_auto_entry`) |
| `intrabar_bounce` | **33** | 2.8% | Flush→bounce pairs |

**Live HMM context:** continuous `low_vol_ranging` (except the early mismatch spam tagged `bear_trend|local_chop`).  
**Cumulative soak start:** ~2026-07-08 (status file); early Jul 5–7 files include bootstrap / replay-ish rows.

### Live enrichment coverage

| Field | Approx coverage | Comment |
|-------|----------------:|---------|
| `historical_analog` present | ~96% (all except mismatch spam) | `analog_n=50` nearly always when present |
| `historical_bucket` present | ~71% (~332 null) | Early days often null; later mq-fallback heavy |
| `meta_edge` present | ~70% (~347 null) | Tracks analog when present; null early |

**Live analog / meta / bucket summary (qualitative from full-file samples Jul 9–20):**

| Type | Typical `analog_wr` / `meta_edge` | Typical `bucket_wr` |
|------|-----------------------------------|---------------------|
| `stoch_recovery_cross` | Wide **0.28–0.74**; mid-band often 0.32–0.45; spikes when K already high | **~0.40–0.46** (`low_vol_ranging|mq_mid|prior_*`) |
| `stoch_partial_setup` | **0.28–0.52**, center ~0.38–0.44 | same buckets |
| `rsi_approach_os` | **0.30–0.50**, center ~0.36–0.42 | same |
| `intrabar_flush` | **0.32–0.52** | prior_neg buckets common (~0.40) |
| `intrabar_bounce` | **0.40–0.68** | mixed |
| `volume_green_shoot` | **0.28–0.74** (noisy) | same low_vol buckets |
| `regime_local_mismatch` | null | null |

**Important:** live `meta_edge ≈ analog_win_rate`. Bucket WR is sticky (~0.41) because live regime is one HMM state — **little ranking power**.

---

## 3. Offline corpus forward payoffs by type

Corpus total: **79,692** events · labeled complete **99.96%** · analog n≥30 coverage **60.8%** · missed Track A rate **91.6%**.

Type-level stats below are **n-weighted from type×hmm×local heatmap cells** in `summary_20260709_190642` (eligible + small unknown cells). Horizon = **4h mark-to-close long**, cost = **6 bps**.

| opportunity_type | n (≈) | WR after cost | mean fwd_4h % | Quality call |
|------------------|------:|--------------:|--------------:|--------------|
| **`intrabar_flush`** | **10,590** | **0.516** | **+0.071** | **Strongest type** — only family with WR clearly >0.50 *and* solid mean |
| **`intrabar_bounce`** | **6,786** | **0.499** | **+0.076** | Mild; **edge concentrated in `local_trend`** (WR 0.50, mean +0.086); ranging/chop weak/neg |
| `stoch_partial_setup` | 5,829 | 0.485 | +0.032 | Noise overall; **only `local_trend` cell** near usable (WR 0.51) |
| `rsi_approach_os` | 5,973 | 0.474 | +0.039 | Mild mean, WR under 0.50 — **not a filter** |
| `stoch_recovery_cross` | 11,821 | **0.437** | +0.031 | **High volume, bad hit rate** — noise / drag |
| `regime_local_mismatch` | **38,659** | **0.432** | +0.011 | **Bulk corpus spam**; WR≪0.5 — pure noise for edge |
| `volume_green_shoot` | — | — | — | **Not in historical corpus** (live VSP product) |

### Best / worst cells (n≥100)

| Cell | n | WR_ac | mean_4h | Read |
|------|--:|------:|--------:|------|
| `intrabar_flush\|bear_trend\|local_chop` | 384 | **0.583** | +0.101 | Best small cell |
| `intrabar_flush\|bear_trend\|local_trend` | 9071 | **0.513** | +0.074 | Best large cell |
| `intrabar_flush\|bear_trend\|local_ranging` | 1133 | 0.522 | +0.038 | Still positive |
| `stoch_partial_setup\|…\|local_trend` | 2477 | 0.509 | +0.051 | Borderline usable *soft* |
| `intrabar_bounce\|…\|local_trend` | 6117 | 0.503 | +0.086 | Soft-only |
| `stoch_recovery_cross\|…\|local_ranging` | 4028 | **0.414** | +0.003 | Noise |
| `regime_local_mismatch\|…\|local_ranging` | 24717 | **0.433** | +0.005 | Noise bulk |
| `intrabar_bounce\|…\|local_ranging` | 463 | 0.469 | **−0.038** | Negative mean |

### Global analog_wr calibration (why not to trust high scores)

From corpus report deciles → fwd_4h:

| Decile | mean analog_wr | mean fwd_4h % | WR after cost |
|-------:|---------------:|--------------:|--------------:|
| 1 (low) | 0.30 | +0.021 | 0.436 |
| 3 | 0.34 | **+0.088** | **0.502** |
| 6 | 0.44 | +0.012 | 0.448 |
| 7 (high) | **0.52** | **−0.012** | **0.405** |

**Decile spread (top−bottom) = −3.3 pp.** High analog_wr is **worse**, not better.  
Signal validation (holdouts, n=41,019, analog_n≥30): Spearman **r = −0.017** (p&lt;0.001).  
→ **Never use high `analog_wr` / `meta_edge` alone to boost Champion conf.**

---

## 4. Strongest vs noise (decision table)

| Type | Live n | Corpus edge | Noise flags | Use for Champion? |
|------|-------:|-------------|-------------|-------------------|
| `intrabar_flush` | 88 | **Best type-level** | Needs `local_trend` (or chop) context | **Soft boost only** on co-occurrence |
| `intrabar_bounce` | 33 | Mild; regime-conditional | Ranging cell negative mean | Soft tag; ignore outside trend |
| `stoch_partial_setup` | 248 | Borderline in trend only | Live regime is ranging | Tag only; no veto |
| `rsi_approach_os` | 356 | WR&lt;0.5 | High rate, low lift | **Ignore for control** |
| `stoch_recovery_cross` | 349 | WR 0.44 | *Designed* as non-entry; dual OS fail | **Ignore / do not boost** |
| `volume_green_shoot` | 39 | No corpus label | Already advisory; lift stats are product-level | Keep advisory; no size |
| `regime_local_mismatch` | 45 (spam) | WR 0.43, huge n offline | Spam + negative economy | **Drop / rate-limit logging** |

---

## 5. Champion-fit: filter or boost without Track B?

### What will **not** work

1. **Hard veto** on any rich RTHI state (philosophy charter + hard-cull history).  
2. **Boost from high `analog_wr` / `meta_edge`** — globally anti-calibrated.  
3. **Treating `stoch_recovery_cross` as near-miss Champion** — reasons explicitly say dual OS not met; corpus WR after cost ~0.44.  
4. **Track B entries** from any type — robust Sharpe CI fails 0/3; closure memo stands.

### What **can** work (safe integration ladder)

**Phase 0 — already true:** parallel witness, zero capital, attach fields to jsonl, Grafana counts. Keep.

**Phase 1 — shadow tags on Champion path (recommended next):**

When Champion **already** emits a long entry signal, attach:

```text
rthi_co_occur: {types: [...], cells: [...], advisory_score: soft_only}
```

Rules (soft only):

| Advisory | Action on Champion entry | Cap |
|----------|--------------------------|-----|
| Co-occur `intrabar_flush` + `local_trend` (or local_volatile with flush≥threshold) within ±1 primary bar | `conf *= 1.05–1.10` (config flag, default **off**) | Mult ∈ [0.85, 1.10] |
| Co-occur `volume_green_shoot` with `green_shoot_strict` + in TOD | tag only / tiny conf +0.02 | no size sleeve |
| Co-occur `stoch_recovery_cross` only | **no change** | — |
| High `meta_edge` alone | **no change** | — |
| `regime_local_mismatch` | optional **advisory reduce** `conf *= 0.90` only if Champion poor-ctx already soft-tagged | never hard block |

**Phase 2 — A/B only after Phase 1 logs 60d:**

- Export Champion trades with/without soft mults.  
- Require: N not collapsed, WR lift in *poor-ctx* cells, no volume loss on pure Champion path.  
- Guardian / philosophy: prove soft advisory before any harder gate.

### Explicit “filter” answer

A **useful filter** is almost always the inverse: **do not add volume** from RTHI types.  
A **useful boost** is **only** flush(+trend) co-occurrence as a *tiny* conf nudge on **existing** Champion entries — not a new entry factory.

---

## 6. Caveats

1. Live ~16d vs corpus multi-year; **regime mismatch** (live low_vol vs corpus bear_trend).  
2. Live has **no outcome labels** — quality claims for live rest on analog/bucket *scores* + transfer from corpus.  
3. Weighted type table aggregates heatmap cells; DEV windows included in corpus rollup (gates BC-3/8). Holdout-only re-slice recommended before any size mult go-live.  
4. `regime_local_mismatch` live count is **inflated by re-log spam** of one event.  
5. Analysis script drafted at `logs/rthi/_eq_analysis_r1.py` for full re-run with pandas when desired.

---

## 7. Deliverable summary

| Item | Result |
|------|--------|
| **Top quality types** | 1) `intrabar_flush` 2) `intrabar_bounce@local_trend` 3) `stoch_partial_setup@local_trend` (borderline) |
| **Noise types** | `regime_local_mismatch`, `stoch_recovery_cross`, bulk `rsi_approach_os`, raw high-`analog_wr` |
| **Champion-fit** | **Observe + optional soft conf co-occur boost on flush/trend only.** No Track B. No hard veto. No analog_wr ranking. |
| **Promotion of Track B** | **Still blocked** (BC-6 robust 0/3; signal validation FAIL) |

---

## Artifact paths

| Artifact | Path |
|----------|------|
| Live jsonl | `logs/paper_rich/champion_rthi_witness/paper_opportunities_20260705..20.jsonl` |
| Daily audits | `logs/paper_status/audit/champion_rthi_witness_audit_*.json` |
| Corpus parquet | `data/rthi/corpus/holdout_matrix/research_gates/events_corpus.parquet` |
| Corpus report | `…/research_gates/corpus_report/summary_20260709_190642.{json,md}` |
| Gates | `…/research_gates/research_gates_summary.json` |
| Signal validation | `logs/rthi/signal_validation/signal_validation_20260707_183825.md` |
| Closure memo | `docs/worktrees/RTHI_RESEARCH_CLOSURE_MEMO.md` |
| Repro script (optional) | `logs/rthi/_eq_analysis_r1.py` |

**Report path (Champion spine):**  
`./docs/audits/rthi-champion-fit-2026-07-20/R1_event_quality.md`
