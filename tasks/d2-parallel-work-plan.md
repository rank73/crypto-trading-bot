# D2 Waiting Game — 6-Day Parallel Work Plan

**Created**: 2026-06-24  
**While**: D2 soak accumulates (~22h → 168h)  
**Rule**: Do **not** modify sacred `max_volume.yaml` or stop soak unless HALT  
**Daily habit** (every day, ~5 min): `bash scripts/paper_soak_daily_cron.sh`

---

## Overview

| Day | Date | Theme | Deliverable |
|-----|------|-------|-------------|
| 1 | 2026-06-24 | Inventory + telemetry | Config inventory doc + summary updated |
| 2 | 2026-06-25 | Live vs backtest | Regime/signal rate comparison report |
| 3 | 2026-06-26 | Re-validate economics | WF + Monte Carlo refresh (funding ON) |
| 4 | 2026-06-27 | Entry quality | H1 exit/regime diagnosis (analyze-export) |
| 5 | 2026-06-28 | Phase E prep | Connector gap doc (brackets/fills) |
| 6 | 2026-06-29 | Gate D pre-flight | Summary finalized + crontab + trade tracker |

---

## Day 1 — Champion config inventory (today)

**Goal**: Single-page truth for every active knob on the champion path.

- [x] `tasks/champion-config-inventory.md` — effective values + purpose
- [ ] Run daily cron; paste one-line status into `tasks/paper-soak-summary.md`
- [ ] Skim `logs/simplification/soak_jsonl_health.md` — confirm ABL-004 proxy still ≤12

**Commands**:
```bash
bash scripts/paper_soak_daily_cron.sh
python3 scripts/paper_soak_watchdog.py --expect-running --max-age-seconds 180
```

---

## Day 2 — Live soak vs H1 backtest shape ✓ (2026-06-24)

**Goal**: Is live paper emitting signals in regimes that match where H1 PnL lives?

**Tasks**:
- [x] Run `python3 scripts/analyze_soak_jsonl.py` (full day file + `--since` soak restart)
- [x] Extract H1 regime × exit_reason from `logs/simplification/d2_harness_spotcheck_harness.json`
- [x] Write comparison: `logs/simplification/soak_vs_h1_regime_compare.md`
- [x] Note: `low_vol_ranging` is **89.5%** of H1 PnL — live jsonl not yet in that label

**Delivered**: `scripts/compare_soak_vs_h1.py` (wired into daily cron)

**Open findings** (Day 3+):
- Live HMM labels (`high_ranging`) ≠ harness trade labels (`low_vol_ranging`, …)
- Jsonl logs 3 symbols; yaml watchlist is BTC-only — investigate runtime drift

---

## Day 3 — Walk-forward + Monte Carlo refresh ✓ (2026-06-25)

**Goal**: Confirm funding-ON + max_hold 336 policy still passes robustness gates with current code.

**Tasks**:
- [x] `python3 scripts/run_walkforward_minimal.py` — WF1 +$153/142t, H1 +$316/171t, WF3 +$38/55t
- [x] `python3 scripts/run_monte_carlo_minimal.py` — 5th pct +$181.47 PASS
- [x] Update `tasks/paper-soak-summary.md` § economics with any drift
- [ ] WF3 drift (+$38 vs prior +$157) — monitor; no yaml change without ablation

**Baseline to beat** (funding ON): H1 +$316.40 / 171t; WF1 +$153 (hold 336)

---

## Day 4 — Entry quality / exit diagnosis (analyze-export) ✓ (2026-06-25)

**Goal**: Governance-ready slice on the champion H1 artifact (same skill as Lessons 7–11).

**Tasks**:
- [x] Load `logs/simplification/d2_harness_spotcheck_harness.json` closed trades
- [x] Build regime × exit_reason table (SL / TP / max_hold)
- [x] Worst SL%: `high_vol_chaos` (60%, n=15); PnL engine: `low_vol_ranging` (89.5%)
- [x] Stoch-only slice: low_vol SL ~68% unchanged vs prior; hold-336 cut overall SL 62%→51%
- [x] `logs/simplification/d2_h1_exit_diagnosis.md`
- [x] Lesson stub: max_hold 336 is primary SL-rate lever (see report § Top signals)

**Reference**: `.grok/skills/analyze-export/SKILL.md`

---

## Day 5 — Phase E connector gap analysis ✓ (2026-06-25)

**Goal**: Know exactly what code is missing before testnet keys.

**Tasks**:
- [x] Read `docs/pre-live-execution-checklist.md`
- [x] Audit `trading_bot/connector.py` / `BinanceConnector` — no brackets, no cancel, clientOrderId not passed
- [x] `docs/phase-e-connector-gap-analysis.md`
- [x] Gaps documented: partial fills, cancel/amend, position mode, funding (public ✓, live account ✗)

**No keys required** — read-only code audit.

---

## Day 6 — Gate D pre-flight ✓ (2026-06-25)

**Goal**: On D2 hour 6, everything except sign-off is pre-written.

**Tasks**:
- [x] D2 trajectory: **44.0h / 168h** (~124h remaining)
- [x] `tasks/paper-soak-summary.md` filled (funding, regime PnL, trade rate, ledger tracker)
- [x] Mirror → `logs/simplification/paper_soak_summary.md`
- [x] Crontab: `scripts/install_soak_crontab.sh` (08:00 UTC daily)
- [x] Gate D sign-off ready? **NO** — need ≥168h + user approval (trade rate 6.55/day noted)

---

## What NOT to do during the wait

- Change `max_volume.yaml` or `_build_legacy_baseline`
- Promote new yaml knobs without isolated ablation
- Block on soak hours for engineering
- ABL-003 combined hold+gate (gate inert — skip unless curious)

---

## Quick reference

| Script | Purpose |
|--------|---------|
| `paper_soak_daily_cron.sh` | Daily rollup + segments + jsonl health |
| `paper_soak_segments.py` | D1/D2 hours + trade-rate band |
| `analyze_soak_jsonl.py` | Rich observability health |
| `run_harness_signal_replay.py` | Parity spot-check |
| `run_walkforward_minimal.py` | WF refresh |
| `run_monte_carlo_minimal.py` | Bootstrap refresh |

**Living docs**: `tasks/paper-soak-summary.md`, `tasks/d2-segmented-gate.md`