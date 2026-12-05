# Lane 3 Ablation — Live Checklist

**Plan**: `tasks/lane3-ablation-plan.md`  
**Decision**: `logs/simplification/lane3_decision.md`

## ABL-001 — Max hold hours (funding ON)

- [x] L3.1 — Policy knobs in config + execution path
- [x] L3.2 — Unit tests `tests/test_lane3_policy.py`
- [x] L3.3 — Run H1 + WF1 + WF3 × hold_off/72/168/336
- [x] L3.4 — `logs/simplification/lane3_abl001_summary.md`
- [x] L3.5 — Pick hold arm: **336h** (WF1 +$153, H1 +$316)

## ABL-002 — Funding regime gate (funding ON)

- [x] L3.6 — Run gate_off / 0.01% / 0.03% / 0.05% on all windows
- [x] L3.7 — `logs/simplification/lane3_abl002_summary.md`
- [x] L3.8 — Decision memo + lessons.md entry

## Gate L3

- [x] WF1 positive or documented accept with advisory only — **+$153.47**
- [x] H1 parity harness check after policy pick — **171t / +$316.40 PASS**
- [x] Update `paper_gate_checklist.md` — promoted max_hold 336h + funding ON

## Deferred

- [ ] ABL-003 combined hold+gate (gate inert; skipped)

## ABL-004 — Live stoch-only path

- [x] L3.9 — `strategy_factory` stoch_minimal preset + champion banner
- [x] L3.10 — Champion restart (2026-06-24); tests `test_abl004_stoch_minimal.py`
- [x] D1 CONDITIONAL PASS — `tasks/d1-segmented-gate.md`