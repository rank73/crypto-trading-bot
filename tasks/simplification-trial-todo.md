# Simplification Trial — Live Checklist

**Plan**: `tasks/SIMPLIFICATION_TRIAL_PLAN.md`  
**Completed**: 2026-06-19

---

## Phase 0 — Freeze & instrument ✓

- [x] P0.1 — Frozen baseline `logs/reverify_20260619/`
- [x] P0.2 — Kill-rate + funnel documented (`effective_runtime_config_iter1.md`)
- [x] P0.3 — Effective runtime config documented (config merge fragility)
- [x] P0.4 — `logs/simplification/` created

## Phase 1 — Ablation ladder ✓

- [x] S0–S6 all run + enriched
- [x] `logs/simplification/ablation_summary.md`
- [x] Winner: **S4** → `paper_stoch_minimal_v0.yaml`

## Phase 2 — Champion & minimal config ✓

- [x] Decision memo: `ablation_decision.md`
- [x] `experiments/configs/paper_stoch_minimal_v0.yaml`
- [x] Explicit signal_filtering in minimal yaml

## Phase 3 — Walk-forward ✓

- [x] WF1 2025 H2: minimal +$127.55 (93t), sacred +$295.39
- [x] WF2 2026 H1: minimal +$302.39 (139t, 38.1% WR, live-parity exits 2026-06-21), sacred +$288.86
- [x] BUG-001 ablation: cap=8 (+$275) beats cap=10 (+$247); champion yaml → 8; Config lookup fixed
- [x] BUG-002 promoted: `execute_exits_before_entry: true` default (live-parity); baseline redone +$302/139t
- [x] WF3 held-out: minimal +$157.33 (42t), sacred +$99.63
- [x] `walkforward_summary.md` — **3/3 positive**

## Phase 4 — Monte Carlo & paper gate ✓

- [x] Bootstrap 2000: 5th pct $308.88, median $598.64
- [x] `monte_carlo_summary.md`
- [x] `paper_gate_checklist.md` — **CLEARED**
- [x] `tasks/lessons.md` entry

## Phase 5 — Paper smoke ✓

- [x] Restored paper path (`strategy_factory`, `signal_processor`, engine fixes)
- [x] `scripts/run_paper_smoke.py` — bounded 50-iter smoke harness
- [x] Minimal v0 smoke PASS (`paper_smoke_minimal_v0.json`)
- [x] Sacred parallel smoke PASS (`paper_smoke_sacred.json`)
- [x] `logs/simplification/paper_smoke_summary.md`

## Lane 1 — Trust & hygiene ✓ (2026-06-21)

- [x] BUG-003: side-aware `return_pct` in `execute_exits()` + `compute_return_pct()` helper
- [x] FG-005: harness trade table `return_pct` (decimal → percent display)
- [x] FG-001: champion yaml header on canonical +$302 / 139t
- [x] Refresh `h1_baseline_harness.json`, `harness_signal_replay_h1.json` (parity PASS)
- [x] Refresh `walkforward_summary.md`, `monte_carlo_summary.md`, `paper_gate_checklist.md`
- [x] Paper status snapshot (`trading_bot/status_snapshot.py` + `scripts/check_paper_status.py`)

## Lane 2 — Paper soak & realism (see `tasks/PAPER_SOAK_REALISM_PLAN.md`)

**Always-on background soak** (segmented OK). Audit gates: 48h → 7d cumulative. Other lanes proceed in parallel — see `soak_posture.md`.

- [x] Phase A — watchdog + enriched ops ✓
- [x] Phase B — funding first-class + H1/WF drag ✓
- [x] Phase C — slippage stress ablation ✓
- [x] Phase D — D1 CONDITIONAL PASS; D2 in progress — `tasks/d2-parallel-work-plan.md`
- [ ] Phase E — pre-live execution (deferred)