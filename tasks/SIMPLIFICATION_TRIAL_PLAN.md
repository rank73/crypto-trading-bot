# Simplification Trial Plan — Iter1 Deconstruction → Minimal Champion

**Created**: 2026-06-19  
**Status**: Approved direction, not yet started  
**Branch**: `integration/transition-post-batch2` @ `efa697f`  
**Baseline evidence**: `logs/reverify_20260619/` (sacred + iter1 + iter3 three-way, 2026-01-01..06-06)

---

## 1. Problem statement

Iter1 is the best richer config on the 2026 H1 window (+$309.50, 47.6% WR, 124t) but wins **despite** complexity, not because of it:

- **86.6%** of PnL from `low_vol_ranging` alone
- **79.5%** of PnL from three cells: low_vol stoch, low_vol macd, low_vol rsi_mean
- **Tagged trades underperform untagged** (44% vs 55% WR; +$145 vs +$165 PnL)
- **low_vol tagged stoch is net negative** (−$6.7, 29% WR) while **untagged stoch is +$104.7** (57% WR)
- Iter3 generalized iter1's patterns to more cells and lost ~$45 on the same window

**Goal**: Understand what iter1 actually contributes, strip fragility, identify a minimal champion strategy/config, then validate with walk-forward + Monte Carlo before paper trading.

**Non-goals (this trial)**:
- No new structural hypotheses (calendar, post-liquidation, etc.)
- No iter3 re-merge without ablation proof
- No real keys / live trading until Phase 4 gate passes
- `max_volume.yaml` stays sacred and untouched throughout

---

## 2. Guiding principles

1. **Evidence-first** — every removal or keep decision backed by paired harness runs + enriched analysis
2. **Volume sacred** — sacred `max_volume.yaml` side-by-side on every comparison window
3. **Soft-only** — no new hard gates during simplification; we're removing layers, not adding filters
4. **One change per step** — ablation ladder isolates causality
5. **Document actual runtime** — experiment yaml ≠ runtime filters (config.yaml merge); every minimal config must log effective thresholds
6. **Small before big** — single-strategy champion before multi-strat portfolio; paper before live

---

## 3. Architecture map (iter1 layer stack)

```
Layer 0: OHLCV pipeline (1m → 15m resample)
Layer 1: HMM regime (4 states)
Layer 2: 9 vectorized strategy runners
Layer 3: RAP (regime_adaptive_params) — iter1: low_vol_ranging only
Layer 4: Confidence filter + cooldowns (config.yaml merge — hidden)
Layer 5: SMC filters (OFF in iter1 ✓)
Layer 6: Intelligence Layer (252 empirical tables + dynamic ensemble)
Layer 7: Kelly sizing + execution helpers parity
Layer 8: SL/TP per regime + shadow/parity observability
```

**Signal funnel (iter1, 2026 H1)**: 11,441 raw → 4,283 post-SMC → **124 trades** (1.08% retention)

---

## 4. Win attribution summary (frozen baseline)

| Rank | Cell | Trades | WR | PnL | % of iter1 |
|------|------|--------|-----|------|------------|
| 1 | low_vol.stochastic | 24 | 37.5% | +$98.02 | 31.7% |
| 2 | low_vol.macd | 9 | 33.3% | +$84.85 | 27.4% |
| 3 | low_vol.rsi_mean | 19 | 78.9% | +$63.10 | 20.4% |
| 4 | bear_trend.stochastic | 10 | 70.0% | +$26.50 | 8.6% |
| 5 | bear_chop.stochastic | 11 | 54.5% | +$16.40 | 5.3% |

**Champion candidates for simplification trial**:
- **A** — low_vol stoch untagged path (highest edge density, smallest n)
- **B** — stoch-only all regimes (56t, +$142, 46.4% WR) ← **primary trial candidate**
- **C** — low_vol top-3 portfolio (52t, +$246, 51.9% WR) ← fallback if B too thin

**Known drag**: stochrsi (−$49 vs sacred), `upstream_bad_setup_5c` tag (−$13.9 on 14 fires)

---

## 5. Phase plan

### Phase 0 — Freeze & instrument (1 session)

**Objective**: Make the filter stack visible before changing anything.

| Task | Deliverable |
|------|-------------|
| P0.1 | Tag current baseline artifacts in `logs/reverify_20260619/` as frozen reference |
| P0.2 | Add or run filter kill-rate report: raw → confidence → cooldown → IL → opened trade |
| P0.3 | Document **effective runtime config** for iter1 (merged config.yaml + experiment yaml) |
| P0.4 | Create `experiments/configs/` sandbox prefix: `simplification_*` (never mutate iter1) |

**Exit criteria**: Kill-rate table exists; effective confidence thresholds written down per regime.

---

### Phase 1 — Ablation ladder (same primary window)

**Primary window**: 2026-01-01 .. 2026-06-06 (matches frozen baseline)  
**Secondary windows** (after primary): 2025 H2, 90d recent, 2023 full (volume check only)

Run paired: **sacred** (`max_volume.yaml`) + **ablation variant** at each step.

| Step | Config name | What changes | Hypothesis |
|------|-------------|--------------|------------|
| S0 | `paper_richer_iter1.yaml` | None (reference) | +$309 baseline |
| S1 | `simplification_s1_no_il.yaml` | `intelligence_layer.enabled: false` | IL may be double-penalizing tagged trades |
| S2 | `simplification_s2_no_upstream.yaml` | Empty RAP proxy keys (stoch territory widen only) | Upstream tags hurt low_vol stoch |
| S3 | `simplification_s3_base_stoch.yaml` | S2 + disable rsi_mean/ma/atr RAP extensions | Phase 3 bloat removal |
| S4 | `simplification_s4_stoch_only.yaml` | Single strategy: stochastic | 8 strategies add noise |
| S5 | `simplification_s5_lowvol_stoch.yaml` | S4 + regime gate: low_vol_ranging only | Original 04.06 champion cell |
| S6 | `simplification_s6_pure_stoch.yaml` | S5 + no RAP at all (base levels only) | Absolute minimum signal path |

**Per-step workflow** (mandatory):
```bash
# 1. Harness (sacred + variant)
python tests/test_180day_backtest.py \
  --start-date 2026-01-01 --end-date 2026-06-06 \
  --data-file data/historical/BTCUSDT_1m_2026.csv \
  --config experiments/configs/<config>.yaml \
  --export-csv --log-file logs/simplification/<step>_<date>.json

# 2. Enrich
python scripts/enrich_volume_baseline_with_rich_state.py \
  --trades logs/backtest_trades_*.csv \
  --rich-state logs/rich_historical_large_fixed/rich_state_2026_2025-01-01_2026-06-06_every2.parquet \
  --output logs/simplification/enriched_<step>.parquet

# 3. Analyze: headline + regime×strat + tagged vs untagged + top tags on losers
```

**Exit criteria**: Identify the **lowest-complexity step** that matches or beats S0 on PnL with equal or better WR. Record which layers are net harmful.

---

### Phase 2 — Champion selection & minimal config build

**Objective**: Promote one champion from ablation results.

| Task | Deliverable |
|------|-------------|
| P2.1 | Decision memo: which of A/B/C won ablation (expected: S4 or S5) |
| P2.2 | Build `experiments/configs/paper_stoch_minimal_v0.yaml` (< 50 lines target) |
| P2.3 | Explicit override of `signal_filtering.confidence_thresholds` in minimal yaml (no hidden merge) |
| P2.4 | Disable: shadow, parity, dynamic_ensemble, IL, non-champion strategies |
| P2.5 | Re-verify minimal v0 on primary + secondary windows |

**Minimal v0 spec (target)**:
```yaml
strategies: [stochastic]
intelligence_layer.enabled: false
enable_shadow_mode: false
enable_backtester_parity_mode: false
enable_execution_helpers_parity: false
smc_filters.enabled: false
regime_adaptive_params: {}  # or territory-widen only, no proxy keys
signal_filtering.confidence_thresholds: <explicit per regime>
```

**Exit criteria**: Minimal v0 within **95% of S0 PnL** on primary window OR higher WR with acceptable trade count; sacred not regressed in low_vol.

---

### Phase 3 — Robustness (walk-forward)

**Objective**: Prove the minimal champion isn't a single-window artifact.

| Fold | Train / dev | Test (held-out) |
|------|-------------|-----------------|
| WF1 | 2025-01-01 .. 2025-06-30 | 2025-07-01 .. 2025-12-31 |
| WF2 | 2025-07-01 .. 2025-12-31 | 2026-01-01 .. 2026-06-06 |
| WF3 | 2026-01-01 .. 2026-04-01 (dev) | 2026-04-01 .. 2026-06-06 (held-out) |

**Per fold**: Run sacred + minimal v0; report trades, WR, PnL, max drawdown, regime breakdown.

**Exit criteria**: Positive PnL in **≥ 2 of 3** test folds; no fold with WR < 35% unless n < 10 (document).

---

### Phase 4 — Monte Carlo & paper gate

**Objective**: Quantify distribution of outcomes before paper mode.

| Task | Method |
|------|--------|
| P4.1 | Bootstrap 1000+ trade-sequence reshuffles from walk-forward pooled trades |
| P4.2 | Report: median PnL, 5th/95th percentile, max DD distribution, ruin prob (DD > 20%) |
| P4.3 | Sensitivity: ±20% on SL/TP, ±1 regime misclassification rate (if feasible) |
| P4.4 | Paper gate checklist (all must pass) |

**Paper gate (all required)**:
- [ ] Minimal v0 beats or matches sacred on primary window
- [ ] Walk-forward: ≥ 2/3 test folds positive PnL
- [ ] Monte Carlo: 5th percentile PnL > −$100 (on $10k capital)
- [ ] Single-page config doc: every active filter listed with effective value
- [ ] No layer with proven negative contribution still enabled
- [ ] `tasks/lessons.md` entry written

**Only after gate**: `python main.py --mode paper --config experiments/configs/paper_stoch_minimal_v0.yaml`

---

## 6. Decision tree

```
Start iter1 baseline (S0)
    ↓
Ablation S1–S6 → find lowest step ≥ S0 PnL
    ↓
    ├─ S4/S5 wins → build paper_stoch_minimal_v0 (stoch champion)
    ├─ S6 wins     → pure base stoch + HMM only (ultra-minimal)
    └─ S0 still best → iter1 needs refinement, not just removal
              → targeted fix: disable upstream_bad_setup_5c only (S2a)
    ↓
Walk-forward 3 folds
    ↓
    ├─ ≥ 2/3 positive → Monte Carlo → paper gate
    └─ < 2/3 positive → try Candidate C (low_vol top-3) OR widen to stoch+bear_trend only
```

---

## 7. Artifacts & file conventions

```
experiments/configs/
  simplification_s0..s6.yaml     # ablation ladder
  paper_stoch_minimal_v0.yaml    # champion (Phase 2 output)

logs/simplification/
  <step>_sacred.json / .csv
  <step>_variant.json / .csv
  enriched_<step>.parquet
  ablation_summary.md            # comparison table (Phase 1 output)
  walkforward_summary.md         # Phase 3 output
  monte_carlo_summary.md         # Phase 4 output

tasks/
  SIMPLIFICATION_TRIAL_PLAN.md   # this file
  simplification-trial-todo.md   # live checklist (create when Phase 0 starts)
```

---

## 8. Success metrics

| Metric | Target |
|--------|--------|
| Config lines (minimal v0) | < 50 yaml lines |
| Active strategies | 1 (stoch) or 3 (top-cell portfolio) |
| Active soft layers | ≤ 2 (regime + base signal) |
| Primary window PnL | ≥ 95% of iter1 (+$294) |
| Tagged trade WR | Must not be below untagged (fix inversion) |
| Walk-forward | ≥ 2/3 folds positive |
| Sacred low_vol regression | None (max_volume low_vol WR not worse by > 5pp) |

---

## 9. Risks & mitigations

| Risk | Mitigation |
|------|------------|
| Small n (7 untagged stoch winners) | Walk-forward + bootstrap; don't overfit to tags |
| Config merge hides real filters | Explicit `signal_filtering` block in every simplification yaml |
| Removing IL hides future edge | S1 isolates IL; re-enable only if S1 proves IL helps |
| Stoch-only too few trades | Fallback to Candidate C (low_vol top-3, still 3 strategies) |
| 2026 H1 not representative | WF folds include 2025; hold 2023 as volume sanity check only |

---

## 10. Immediate next actions

1. **Create** `tasks/simplification-trial-todo.md` with Phase 0 checklist
2. **Run** filter kill-rate report on iter1 (Phase 0.2)
3. **Build** `simplification_s1_no_il.yaml` and run S0 vs S1 paired backtest
4. **Append** results to `logs/simplification/ablation_summary.md` after each step

**First command when starting**:
```bash
mkdir -p logs/simplification
python tests/test_180day_backtest.py \
  --start-date 2026-01-01 --end-date 2026-06-06 \
  --data-file data/historical/BTCUSDT_1m_2026.csv \
  --config experiments/configs/paper_richer_iter1.yaml \
  --export-csv --log-file logs/simplification/s0_iter1_reference.json
```

---

## 11. References

- Frozen baseline: `logs/reverify_20260619/`
- Iter1 config: `experiments/configs/paper_richer_iter1.yaml`
- Sacred config: `experiments/configs/max_volume.yaml`
- Stoch upstream runner: `trading_bot/strategies/helpers/strategy_runners.py` (`run_stochastic_strategy_vectorized`)
- IL module: `trading_bot/strategies/helpers/intelligence_layer.py`
- Runtime filter source: `config.yaml` → `signal_filtering.confidence_thresholds`
- Prior analysis: conversation 2026-06-19 (three-way sacred/iter1/iter3 + win attribution)