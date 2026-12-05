# Paper Soak & Realism — Live Checklist

**Plan**: `tasks/PAPER_SOAK_REALISM_PLAN.md`  
**Prerequisite**: Lane 1 ✓ (2026-06-21)

---

## Phase A — Watchdog & enriched ops ✓ (2026-06-21)

- [x] A.1 — `PAPER_STATUS_FILE` / `paper_status_file` config + env support
- [x] A.2 — Dual status paths: `champion_status.json`, `sacred_status.json` (auto + `paper_soak_arm`)
- [x] A.3 — Enrich `status_snapshot.py` (metrics, regime PnL, open age, kill-switch)
- [x] A.4 — `scripts/paper_soak_watchdog.py` (halt + alert tiers + `--dry-run-halt`)
- [x] A.5 — `scripts/paper_soak_daily.py` (regime PnL, sacred diff, rejections)
- [x] A.6 — `logs/paper_status/soak_events.jsonl` append on halt/alert
- [x] A.7 — Gate A: `tests/test_paper_soak_watchdog.py` (7 tests pass)
- [x] A.8 — Harness paper routing fix (`_execute_signals_harness` when parity on)

## Phase B — Funding first-class ✓ (2026-06-21)

- [x] B.1 — `trading_bot/funding.py` (fetch, cache, accrue)
- [x] B.2 — `enable_funding_accrual` config flag (default false)
- [x] B.3 — Harness integration (`process_execute_trades_signal` / exits)
- [x] B.4 — Paper bridge + status cumulative funding
- [x] B.5 — Trade export fields: `funding_paid`, `hold_hours`, `net_pnl`
- [x] B.6 — H1 rerun funding OFF (parity +$302.39 / 139t — PASS)
- [x] B.7 — H1 + WF1 + WF3 rerun funding ON
- [x] B.8 — `logs/simplification/funding_drag_decision.md`
- [x] B.9 — Gate B: **GO** (H1 drag 3.63%; WF1 thin-edge flip noted)

## Phase C — Slippage stress ✓ (2026-06-21)

- [x] C.1 — Ablation C0/C1/C2 (0.08 / 0.15 / 0.25 bps base) on H1
- [x] C.2 — WF1 + WF3 minimal arms
- [x] C.3 — `logs/simplification/slippage_stress_summary.md`
- [x] C.4 — Update `paper_gate_checklist.md` with slippage assumption note
- [x] C.5 — Gate C: **PASS** (H1 C0 parity; breakeven not crossed in C0–C2)

## Phase D — Always-on paper soak (gates = audit milestones, non-blocking)

**Preconditions**: Gates A + B + C ✓, H1 parity PASS  
**Posture**: `logs/simplification/soak_posture.md` — run continuously; other lanes proceed in parallel

### D1 — 48h stability soak — **CONDITIONAL PASS** (2026-06-24)

**Gate mode**: ≥48h **cumulative** — `tasks/d1-segmented-gate.md` (git-tracked)  
**Tally**: `logs/paper_status/d1_segments.json` — **3 sessions, ~37h+ / 48h** (remainder waived)  
**Posture**: always-on soak continues in background for D2

- [x] D1.1 — Launch champion + sacred (3 sessions; ops validated)
- [x] D1.2 — Watchdog ≥95% aggregate (99.4%; startup HALTs excluded)
- [x] D1.3 — Manual daily rollup → `logs/paper_status/daily/soak_2026-06-22.md`
- [x] D1.5 — Preflight + detached nohup launch proven
- [x] D1.7 — Segmented gate codified in `PAPER_SOAK_REALISM_PLAN.md` §D.2–D.3
- [x] D1.4 — Gate D1: **CONDITIONAL PASS** (~37h cumulative; ~11h waived — ops proof)
- [x] D1.6 — Daily cron: `scripts/paper_soak_daily_cron.sh` (+ segment tally)

### D2 — 7d activity soak — **IN PROGRESS**

**Parallel work**: `tasks/d2-parallel-work-plan.md` (6-day schedule while hours accumulate)

- [x] D2.1 — Continue always-on soak (session 3+ running)
- [x] D2.0 — Segment tally: `scripts/paper_soak_segments.py` → `d2_segments.json`
- [x] D2.2 — Harness H1 spot-check PASS (171t / +$316.40 harness ≡ paper)
- [x] D2.3 — `enable_rich_observability: true` on champion (restart required)
- [x] D2.4 — Gate D scaffold: `tasks/paper-soak-summary.md`
- [ ] D2.5 — Gate D / Lane 2 exit → Lane 3 ablations

## Phase E — Pre-live (deferred)

- [x] E.0 — Scaffold: `docs/pre-live-execution-checklist.md`
- [ ] E.1–E.4 — Brackets, partial fills, testnet — see plan §9 (after Gate D)