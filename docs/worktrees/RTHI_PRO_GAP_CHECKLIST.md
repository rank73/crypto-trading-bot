# RTHI Professional Gap Checklist

**Purpose:** Close the gap between "disciplined systematic trader" (RTHI v1) and "institutional-grade quant process."  
**Parent:** [OPPORTUNITY_PERCEPTION_WORKTREE_CHARTER.md](./OPPORTUNITY_PERCEPTION_WORKTREE_CHARTER.md)  
**Status:** Living checklist — tick items as PRs land; block promotion when **P0** open.

---

## How to use

| Severity | Meaning |
|----------|---------|
| **P0** | Block champion merge / Track B capital influence |
| **P1** | Required before RTHI v1.0 tag |
| **P2** | v2 roadmap — improves robustness, not blocking v1 witness+score |

Each item lists: gap → pro standard → RTHI action → PR → acceptance test.

---

## A. Research methodology

### A1. Walk-forward validation (P0)

| | |
|---|---|
| **Gap** | Single 60d/90d window → overfit risk |
| **Pro standard** | Anchored or rolling walk-forward; no parameter tuning on holdout |
| **Action** | `scripts/rthi_walk_forward.py` — 3 non-overlapping 60d folds + 1 final 90d holdout |
| **PR** | PR-17 |
| **Pass** | Track B beats or matches Track A on ≥2/3 folds; holdout not worst fold |

### A2. Purged / embargoed CV for meta-label (P0)

| | |
|---|---|
| **Gap** | Standard k-fold leaks serial correlation on 15m bars |
| **Pro standard** | Purged k-fold with embargo (Lopez de Prado Ch. 7) |
| **Action** | `rthi_train_meta_label.py --cv purged --embargo-bars 4` |
| **PR** | PR-10 (revise), PR-17 |
| **Pass** | Holdout calibration monotonic; train/holdout AUC gap < 0.15 |

### A3. Deflated Sharpe / multiple-testing awareness (P1)

| | |
|---|---|
| **Gap** | Many sleeve variants tested; best reported may be luck |
| **Pro standard** | Deflated Sharpe Ratio (Bailey & López de Prado) or Bonferroni on N configs |
| **Action** | `scripts/rthi_deflated_sharpe.py` on ablation matrix |
| **PR** | PR-17 |
| **Pass** | DSR > 0 at 95% for promoted config vs # trials tried |

### A4. Regime-stratified evaluation (P0)

| | |
|---|---|
| **Gap** | Pooled PnL hides bear_chop bleed |
| **Pro standard** | Report WR, SL%, PnL per HMM label + local overlay |
| **Action** | Extend ablation output: `regime_stratified.json` |
| **PR** | PR-6, PR-17 |
| **Pass** | No regime with SL% > champion + 8pp unless capture target met |

### A5. Point-in-time / leakage audit (P0)

| | |
|---|---|
| **Gap** | Analog index or buckets may include future data |
| **Action** | `as_of` filter on index build; `scripts/rthi_leakage_audit.py` |
| **PR** | PR-4, PR-17 |
| **Pass** | Zero analogs with `timestamp > as_of`; audit script CI green |

---

## B. Architecture (Layer 4 — portfolio)

### B1. Central portfolio decision engine (P1)

| | |
|---|---|
| **Gap** | Strategies own sizing; no aggregate risk budget |
| **Pro standard** | All proposals → portfolio layer → final size (possibly zero) |
| **Action** | `trading_bot/rthi/portfolio.py` — `PortfolioDecisionEngine.allocate(proposals, book, understanding)` |
| **PR** | PR-16 |
| **Pass** | No entry without portfolio approval; caps enforced in tests |

### B2. Regime capacity budget (P1)

| | |
|---|---|
| **Gap** | `max_same_side_in_regime` is binary guard, not soft capacity |
| **Pro standard** | Risk budget scales with `edge × regime_capacity × drawdown_state` |
| **Action** | `regime_capacity` from 5y tables + live drawdown; size = base × capacity |
| **PR** | PR-16 |
| **Pass** | Size reduced 50% when DD > 5%; zero new risk when DD > 15% |

### B3. Correlation / crowding (P2)

| | |
|---|---|
| **Gap** | Multiple longs treated independently |
| **Pro standard** | Penalise stacked same-side exposure |
| **Action** | `stack_penalty` in portfolio layer (existing `block_same_side_when_stack_ge` as hard floor) |
| **PR** | PR-16 v2 |
| **Pass** | 3rd same-side long gets ≤ 25% nominal vs 1st |

### B4. Explicit flat / defence mode (P1)

| | |
|---|---|
| **Gap** | No signal = implicit flat; no policy |
| **Pro standard** | `aggregate_edge < threshold` → defence mode (no Track B, reduce Track A) |
| **Action** | `UnderstandingResult.aggregate_edge`; portfolio reads it |
| **PR** | PR-16 |
| **Pass** | Defence mode logged; zero Track B entries when active |

---

## C. Alpha diversification

### C1. Stoch/RSI as generators only (P0 — philosophy)

| | |
|---|---|
| **Gap** | Primary alpha is crowded oscillator logic |
| **Pro standard** | Known weak alpha → meta-label + sizing; diversify generators |
| **Action** | `rule_shadow` reports all generators; MUE scores, doesn't trust one |
| **PR** | PR-13, PR-11 |
| **Pass** | Champion entries require `UnderstandingResult` attachment in jsonl |

### C2. State-native generator sleeve (P1)

| | |
|---|---|
| **Gap** | StateNative quiet in live path |
| **Pro standard** | High-conviction generator active when dense state excellent |
| **Action** | Wire `StateNativeCore` proposals into MUE as generator #3 |
| **PR** | PR-18 |
| **Pass** | Live path receives `per_candle_context` on every poll |

### C3. Microstructure / path features (P2)

| | |
|---|---|
| **Gap** | 20 hand-crafted features |
| **Pro standard** | Volume profile, sweep detection, spread regime |
| **Action** | Extend `features.py`: `volume_accel`, `flush_velocity`, `spread_regime` |
| **PR** | PR-18 |
| **Pass** | Ablation shows incremental lift on flush-type witnesses |

### C4. Cross-timeframe bias (P1)

| | |
|---|---|
| **Gap** | 15m-only regime |
| **Pro standard** | 1h/4h bias feeds sizing, not hard gate |
| **Action** | Already partial in stoch upstream MTF; expose in `UnderstandingResult.mtf_bias` |
| **PR** | PR-12 |
| **Pass** | Counter-bias longs get 0.85× size via portfolio |

---

## D. Execution realism

### D1. Transaction cost in edge estimate (P1)

| | |
|---|---|
| **Gap** | `edge_long` gross of slippage |
| **Pro standard** | Net edge = gross − fees − expected slippage(spread, vol) |
| **Action** | `edge_net_bps` in path forecast; spread from micro WS |
| **PR** | PR-12 |
| **Pass** | Track B threshold uses `edge_net`; Jul-05 replay shows spread deducted |

### D2. Live vs replay parity monitor (P0)

| | |
|---|---|
| **Gap** | Harness and live may diverge silently |
| **Pro standard** | Same `analyse()` path; alert on feature divergence |
| **Action** | `scripts/rthi_parity_check.py` — compare live jsonl vs replay CSV |
| **PR** | PR-15 |
| **Pass** | Max feature delta < 1% on stoch K/D for same `as_of` |

### D3. Fill probability / adverse selection (P2)

| | |
|---|---|
| **Gap** | Paper assumes fill at close |
| **Pro standard** | Model limit vs market; haircut edge on wide spread |
| **Action** | Micro `spread_bps_max` already exists; add `fill_haircut` to edge |
| **PR** | PR-9 |
| **Pass** | Entry assist blocked when spread > 15 bps |

---

## D. Calibration & ML discipline

### E1. Reliability diagrams (P0)

| | |
|---|---|
| **Gap** | `meta_edge` unverified |
| **Pro standard** | Binned predicted vs realised; slope ≈ 1 |
| **Action** | `RTHI_CALIBRATION_REPORT_TEMPLATE.md` mandatory per train |
| **PR** | PR-10 |
| **Pass** | Top decile WR − bottom ≥ 10pp; no inverted bins |

### E2. Minimum analog support (P0)

| | |
|---|---|
| **Gap** | k-NN on 5 neighbors overfits |
| **Pro standard** | `analog_n >= 30` for sizing influence; else witness-only |
| **Action** | `TrackBDecisionEngine` gate |
| **PR** | PR-8 |
| **Pass** | Jul-05 events with low n → witness logged, no Track B |

### E3. Feature importance audit (P1)

| | |
|---|---|
| **Gap** | Black-box trust |
| **Pro standard** | Logistic coefficients or SHAP top-5 per model version |
| **Action** | `meta_label_model_meta.json` with coefficients |
| **PR** | PR-10 |
| **Pass** | Stored alongside `meta_label_model.joblib` |

---

## F. Operations & observability

### F1. Near-miss / witness 100% on high-score windows (P0)

| | |
|---|---|
| **Action** | M1 + M7 daily cron |
| **PR** | PR-2, PR-6 |
| **Pass** | Jul-05 + 9 other tagged windows all produce witness jsonl |

### F2. Understanding blob on every entry attempt (P1)

| | |
|---|---|
| **Action** | `paper_signals` + `paper_opportunities` carry full `UnderstandingResult` hash |
| **PR** | PR-11 |
| **Pass** | Grafana drill-down from entry → analog_ids |

### F3. Model / index versioning (P1)

| | |
|---|---|
| **Action** | `data/rthi/manifest.json` — index build date, export hash, n_rows |
| **PR** | PR-4 |
| **Pass** | Soak status exports `rthi_index_version` |

---

## Promotion gate (revised — institutional minimum)

Merge RTHI Track B to champion **only when all P0 checked**:

- [ ] A1 Walk-forward ≥2/3 folds
- [ ] A2 Purged CV on meta-label
- [ ] A4 Regime-stratified ablation
- [ ] A5 Leakage audit clean
- [ ] C1 Understanding attached to entries
- [ ] D2 Parity monitor green for 7d soak
- [ ] E1 Calibration report PASS
- [ ] E2 analog_n gate enforced
- [ ] F1 Witness on validation windows

**P1 items** required for `rthi/v1.0` tag but may trail initial witness soak.

---

## Roadmap phases (pro-aligned)

| Phase | PRs | Delivers |
|-------|-----|----------|
| **0 — Legibility** | PR-1→3 | Witness, zero risk |
| **1 — Evidence** | PR-4→7, PR-17 partial | Analog, buckets, replay, walk-forward |
| **2 — Understanding** | PR-11→15 | MUE API, path forecast, parity |
| **3 — Sized action** | PR-8→10, PR-16 | Track B + portfolio + meta-label |
| **4 — Alpha breadth** | PR-18 | State-native + features |
| **5 — Promotion** | Ablation + P0 checklist | Champion merge |

---

## Maturity model (self-assessment)

| Level | Description | You are here |
|-------|-------------|--------------|
| L0 | Rules only, blind near-misses | Champion pre-RTHI |
| L1 | Witness + historical scores | After PR-6 |
| L2 | Window-agnostic MUE + calibration | After PR-15 |
| L3 | Portfolio layer + walk-forward promotion | After PR-17 |
| L4 | Diversified alpha + net-edge execution | After PR-18 |
| L5 | Institutional: DSR, capacity, live PnL attribution | Future |

**Target for Jul-05 class misses:** L2 minimum to *act* with evidence; L1 sufficient to *never be blind again*.

---

*Checklist v1.0 — 2026-07-05. Review monthly; tick in PR descriptions.*