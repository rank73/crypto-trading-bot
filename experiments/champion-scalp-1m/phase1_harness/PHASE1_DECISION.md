# Phase 1 Decision — Champion 1m Scalp

**Date:** 2026-07-08  
**Orchestrator:** SCALP-ORCHESTRATOR v2.2  
**Verdict:** **KILL (early gate)** — do **not** start Phase 2 paper soak  

Champion soak PID 3066213 remained untouched throughout.

---

## Path chosen (highest ROI)

| Step | Action | Rationale |
|------|--------|-----------|
| 1 | Skip full 60d with swing 15%/20% exits @ 1m | Explorer already proved incompatible; low information |
| 2 | 60d @ 15m champion baseline | Comparison anchor |
| 3 | 14d smoke @ 1m scalp grid (primary) | Cheap kill gate |
| 4 | 14d alternate grids (wide, asym) | Confirm not a single bad cell |
| 5 | **No Phase 2** | All cells fee-negative past kill thresholds |

---

## Results

### 15m champion baseline (60d)

| Metric | Value |
|--------|-------|
| Trades | 51 |
| Net PnL | **+$206.68** |
| Fees | $17.63 |
| Mean net/trade | +$4.05 (~2.28% notional) |
| Tech win (net>0) | 45.1% |
| Mean hold | ~203h |
| Trades/day | ~0.85 |

Artifacts: `baseline_60d_15m_champion.json`, `backtest_trades_20260708_204815.csv`

### 1m cells (14d each)

| Cell | SL/TP (bear_chop / trend) | N | Net PnL | Fees | Tech win | Mean hold | Trades/day |
|------|---------------------------|---|--------:|-----:|---------:|----------:|-----------:|
| **scalp_grid** (primary) | 0.35/0.45 · 0.50/0.60 | 474 | **−$68.38** | $60.86 | 43.5% | 3.8h | ~33.9 |
| **wide** | 0.80/1.20 · 1.00/1.50 | 238 | **−$37.07** | $37.27 | 35.7% | 10.1h | ~17.0 |
| **asym** | 0.50/1.00 · 0.60/1.20 | 343 | **−$28.34** | $47.77 | 36.2% | 6.5h | ~24.5 |

Artifacts: `smoke_14d_1m_scalp_grid.json`, `smoke_14d_1m_wide.json`, `smoke_14d_1m_asym.json`

---

## Kill criteria (design / handoff)

| Criterion | Threshold | Observed (best 14d cell) | Status |
|-----------|-----------|--------------------------|--------|
| Fee-adj PnL | < −$50 on **60d** | −$28 to −$68 on **14d alone** | **FAIL early** |
| Mean net/trade | < −0.05% notional | scalp_grid ≈ **−0.22%** | **FAIL** |
| Trade explosion | >15× with worse net/trade | ~40× density vs 15m; all worse net | **FAIL** |
| Technical win ≥0.4% gross | >40% stretch | scalp_grid **14.8%** @ 0.4% | **FAIL** |

Even optimistic linear scale of best cell (asym −$28 / 14d) → ~−$120 / 60d, still below −$50 kill line.

---

## Diagnosis (QuantAnalyst)

1. **Fee drag dominates:** fees ≈ |net| on tight grid; volume churn pays Binance.
2. **Stop-loss heavy:** SL share 56–64% across cells; edge does not clear 0.2–0.4% floors often enough.
3. **Signal density too high @ 1m** with champion cooldowns already scaled to 1m — still ~20–34 trades/day.
4. **15m champion remains viable** on same calendar window (+$207 / 51t) — hypothesis failure is **timeframe/exit economics**, not data pipeline.

---

## Actions taken / not taken

| Action | Status |
|--------|--------|
| PR-0 worktree + charter | Done |
| PR-1 isolation (ledger/status) | Done (valuable even if scalp killed) |
| PR-3 / PR-4 configs | Done |
| Phase 2 paper soak | **NOT started** |
| Champion soak | **Untouched** |
| Full 60d 1m | **Skipped** (14d multi-cell already decisive) |

---

## Recommendation (Phase 3 lean)

| Outcome | Choice |
|---------|--------|
| **Kill scalp 1m primary hypothesis** | Yes for current stack + fee_rate 0.001 |
| **Park research** | Keep worktree + isolation PRs; optional future: shadow-only, higher fee tier, or different strategy preset |
| **Promote to champion** | **No** |
| **Cherry-pick PR-1 to main** | Optional later — isolation is good engineering independent of scalp economics (requires separate approve) |

---

## Commands to reproduce

```bash
cd ../worktrees/champion-scalp-1m
OUT=./experiments/champion-scalp-1m/phase1_harness

PYTHONPATH=. python tests/test_180day_backtest.py --days 60 --interval 15m --export-csv \
  --config experiments/configs/paper_stoch_minimal_v1_bc72h_progress_soak_dynamic_guards.yaml \
  --log-file $OUT/baseline_60d_15m_champion.json

PYTHONPATH=. python tests/test_180day_backtest.py --days 14 --interval 1m --export-csv \
  --config experiments/configs/paper_stoch_minimal_v1_scalp_1m_grid.yaml \
  --log-file $OUT/smoke_14d_1m_scalp_grid.json
```
