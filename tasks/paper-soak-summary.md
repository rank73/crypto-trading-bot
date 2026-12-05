# Paper Soak Summary — Gate D (living document)

**Status**: IN PROGRESS — Gate D pre-flight complete (2026-06-25); awaiting ≥168h + user sign-off
**Mirror** (final): `logs/simplification/paper_soak_summary.md` (local, gitignored)  
**Plan**: `tasks/PAPER_SOAK_REALISM_PLAN.md` §D.6  
**Champion**: `experiments/configs/paper_stoch_minimal_v1_bc72h_progress_soak_dynamic_guards.yaml`  
**Sacred**: `experiments/configs/max_volume.yaml` (unchanged)

---

## Gate hierarchy

| Gate | Status | Evidence |
|------|--------|----------|
| A — Watchdog | PASS | `tests/test_paper_soak_watchdog.py` |
| B — Funding | GO | H1 drag quantified; funding ON promoted |
| C — Slippage | PASS | C0–C2 stress documented |
| D1 — 48h stability | CONDITIONAL PASS | `tasks/d1-segmented-gate.md` (~40h, remainder waived) |
| D2 — 7d activity | IN PROGRESS | `tasks/d2-segmented-gate.md` |
| **Gate D** | PENDING | This doc + user sign-off |

---

## D2.2 Harness spot-check (2026-06-24)

**Window**: 2026-01-01 → 2026-06-06, 15m, champion yaml (funding ON, max_hold 336h)

| Path | Trades | Realized PnL | Status |
|------|-------:|-------------:|--------|
| Harness (`execute_trades`) | 171 | +$316.40 | PASS |
| Paper engine (`--paper`) | 171 | +$316.40 | PASS |

**Exit mix (both)**: SL 87, TP 52, max_hold 32 — WR 45.0%

**Artifacts** (local):
- `logs/simplification/d2_harness_spotcheck_harness.json`
- `logs/simplification/d2_harness_spotcheck_paper.json`

**Conclusion**: Post ABL-004 / soak-ops changes, harness ≡ paper-engine parity **unchanged** on H1.

---

## Cumulative soak tally

Refresh: `python3 scripts/paper_soak_segments.py`

| Phase | Cumulative | Target | Notes |
|-------|----------:|-------:|-------|
| D1 | ~40h | 48h | CONDITIONAL PASS (waived) |
| D2 | **44.0h** | 168h | **~124h remaining** (~5.2d at current uptime) |

---

## Daily equity (rollup from `paper_soak_daily.py`)

| Date | Champion balance | Champion realized | Sacred realized | Δ PnL |
|------|-----------------:|------------------:|----------------:|------:|
| 2026-06-24 | $10,000 | $0.00 | $91.37 | — |
| 2026-06-25 | $9,968.90 | −$31.10 | +$53.05 | 12 champion / 10 sacred closes (post-restart sessions) |

*2026-06-25: champion pid 12024 (09:40 UTC), sacred pid 14995 (09:49 UTC). Ledger: 12 closes in JSONL.*

---

## Rejections funnel (champion)

| Metric | Value | Notes |
|--------|------:|-------|
| Rejection rate | 0% | 216 signal batches, 0 rejections |
| Sacred rejection | 99.3% | 1823/1836 — expected volume baseline |

---

## Funding cumulative

| Arm | Cumulative funding paid | Notes |
|-----|------------------------:|-------|
| Champion | $0.00 | 12 closes; holds <8h avg; accrual ON |
| Sacred | $0.00 | 10 closes post-restart; accrual ON |

---

## Regime PnL rollup (champion closed trades)

| Regime | Trades | PnL | WR% |
|--------|-------:|----:|----:|
| low_vol_ranging | 12 | −$31.10 | 33.3% |

*Source: ledger + `champion_status.json` (2026-06-25 11:45 UTC). All closes in target H1 regime.*

---

## Economics refresh (Day 3 — 2026-06-25)

**Artifacts**: `logs/simplification/walkforward_summary.md`, `monte_carlo_summary.md`

### Walk-forward (funding ON, max_hold 336h)

| Fold | Trades | WR | PnL | vs prior |
|------|-------:|---:|----:|----------|
| WF1 2025H2 | 142 | 43.0% | +$153.47 | ↑ vs +$127.55 (93t, Jun-21 run) |
| WF2 2026H1 (H1) | 171 | 45.0% | +$316.40 | = canonical H1 baseline |
| WF3 held-out | 55 | 38.2% | +$38.04 | ↓ vs +$157.33 (42t, Jun-21 run) |

**3/3 folds positive** — WF3 thin but not negative.

### Monte Carlo (pooled 368 minimal trades)

| Metric | Value | Gate |
|--------|------:|------|
| 5th pct PnL | +$181.47 | PASS (> −$100) |
| Median PnL | +$506.69 | PASS (> 0) |
| P(PnL < 0) | 0.5% | — |

**Note**: WF3 drift warrants monitoring; no champion yaml change without ablation.

---

## Phase E connector gaps (Day 5 — 2026-06-25)

**Report**: `docs/phase-e-connector-gap-analysis.md`

| P0 gap | Detail |
|--------|--------|
| Exchange brackets | SL/TP software-only; no `STOP_MARKET` / `TAKE_PROFIT_MARKET` |
| Cancel / amend | Not implemented on `BinanceConnector` |
| Partial fills | Logged, not reconciled; timeout leaves orphan orders |
| Position mode | No hedge/one-way or leverage setup |

Funding: public rate history ✓ (`trading_bot/funding.py`); live account sync ✗.

---

## H1 exit diagnosis (Day 4 — 2026-06-25)

**Report**: `logs/simplification/d2_h1_exit_diagnosis.md`

| Finding | Detail |
|---------|--------|
| PnL concentration | 89.5% in `low_vol_ranging` (103/171 trades) |
| SL rate | 50.9% (vs 61.9% on prior 139t) — max_hold 336 adds 32 timed exits |
| Worst SL% regime | `high_vol_chaos` 60% (n=15, ~$0 PnL) |
| Stoch-only low_vol SL | ~68% — unchanged vs prior; hold cap not stoch purity drives improvement |

---

## Soak vs H1 regime (Day 2 — 2026-06-24)

**Report**: `logs/simplification/soak_vs_h1_regime_compare.md`

| Source | Key finding |
|--------|-------------|
| H1 harness | **89.5%** PnL in `low_vol_ranging` (103/171 trades) |
| Live jsonl | 100% signals in `high_ranging` (live HMM label) |
| Live trades | `bear_trend`, `high_vol_chaos` on closed ledger (harness-style keys) |

**Action**: Use `champion_status.json` trade regimes for soak/backtest comparison until label mapping is documented.

---

## Trade-rate plausibility (D2)

**H1 implied**: ~0.9 trades/day → 7d band **2–19 closes** (0.3×–3×)

| Observed (D2 cumulative) | In band? |
|--------------------------|----------|
| **6.55 trades/day** (12 closes / 1.83d) | **No** (above 3× band 2.66/day) |

**Note**: Elevated rate driven by post-restart burst (12 closes in ~2h session slice). Re-evaluate at ≥168h; wide band allows 2–19 closes over 7d (~0.3–2.7/day). Not a HALT trigger — monitor.

---

## Watchdog / ops

| Metric | Value |
|--------|-------|
| Aggregate pass rate | ~99.4% |
| Champion kill-switch | Never |
| Startup grace | 300s (`--startup-grace-seconds`) |
| Sacred rejection alerts | Suppressed (expected) |

---

## Rich observability (D2.3)

| Flag | Status |
|------|--------|
| `enable_rich_observability` | ON (2026-06-24) |

**Health check** (2026-06-24, since champion restart):

| Metric | Value |
|--------|------:|
| Records (post-restart) | 192 |
| ABL-004 proxy | LIKELY_STOCH_ONLY (vote long max 11 vs legacy ~14–15) |
| Dominant regime | high_ranging |
| Confidence mean | 0.543 |

Refresh: `python3 scripts/analyze_soak_jsonl.py` → `logs/simplification/soak_jsonl_health.md`

---

## Trade tracker (ledger)

| Source | Path | Count |
|--------|------|------:|
| Champion closed trades | `logs/paper_status/ledger/champion_closed_trades.jsonl` | 12 |
| Ledger summary | `logs/paper_status/ledger/champion_ledger_summary.json` | cumulative from 00:44 UTC |
| Daily rollup | `logs/paper_status/daily/soak_YYYY-MM-DD.json` | auto via cron |

Refresh: `bash scripts/paper_soak_daily_cron.sh`

---

## Gate D pre-flight (Day 6 — 2026-06-25)

| Criterion | Status | Notes |
|-----------|--------|-------|
| D2 runtime ≥168h | **IN PROGRESS** | 44.0h / 168h (~26% complete) |
| D2 trade-rate documented | **DONE** | 6.55/day — above band, burst explained |
| Harness ≡ paper parity | **PASS** | D2.2 spot-check 171t / +$316.40 |
| Economics (WF + MC) | **PASS** | Day 3 refresh |
| Watchdog / ops | **PASS** | 0% rejection, 0 connector errors |
| Sacred independence | **PASS** | Separate pid, status, 99% rejection (expected) |
| Persistence / ledger | **PASS** | JSONL + archive on restart |
| Phase E gap doc | **DONE** | `docs/phase-e-connector-gap-analysis.md` |
| Daily cron | **INSTALLED** | `scripts/install_soak_crontab.sh` → 08:00 UTC |
| Explained HALTs | **YES** | Overnight deaths → `launch_d1_soak.sh` restart |

**Gate D sign-off ready?** **NO** — need ~124h more soak + sustained trade-rate view + user approval.

**ETA 168h** (no further outages): ~2026-06-30 if uptime holds.

---

## Gate D sign-off (pending)

- [ ] D2 cumulative ≥168h
- [x] D2 trade-rate plausibility documented (wide band OK)
- [x] No unexplained ERROR storms (overnight deaths explained + playbook)
- [x] Sacred independent (separate status, no bleed)
- [ ] User sign-off before Phase E keys

**User sign-off**: _pending_

---

## Champion mutation log (2026-07-09)

| Item | Detail |
|------|--------|
| Change | Bear-only bc4 `exit_strategy` graft (4% TP bear cells) |
| Validation | `experiments/tp_phase_viability/validation_20260709/VALIDATION_REPORT.json` |
| Restart | pid 3422823 → 3424560 |
| Ledger amend | `:17`/`:18` TP 10% → 4% (jsonl lines 71–72) |
| First TP exits | `:14`, `:15`, `:17` @ 2026-07-10 (4% geometry confirmed) |
| Observability | Grafana `paper_soak_overview.json` v16 + exporter cumulative metrics |
| GRC doc | worktree `research/06_reports/SPRINT_STATUS_20260709.md` |

**Harness parity:** D2.2 spot-check predates bc4 graft — re-run H1 harness ≡ paper before treating parity as current.