# Design Summary — Champion 1m Scalp Paper Simulation

**Output files:**
- Design document: `/tmp/grok-design-doc-401f0e26.md`
- This summary: `/tmp/grok-design-summary-401f0e26.md`

**Date:** 2026-07-08

---

## What was produced

A full systems design document for an **isolated 1m scalp paper simulation** that reuses the champion stack (stoch minimal, regime selector, live entry guards, harness execution) while **not disturbing** the live champion soak (PID ~3066213, arm `champion_bc72h_progress_dynamic`).

---

## Core approach

1. **Worktree isolation** — branch `experiment/champion-scalp-1m` at `../worktrees/champion-scalp-1m`; no changes to main soak launchers or watchdog restart paths.
2. **Separate arm namespace** — `champion_scalp_1m` with dedicated status, ledger, PID, and rich log directories.
3. **Gated phases:**
   - **Phase 0:** Design + worktree bootstrap only (no soak)
   - **Phase 1:** 60d harness (1m vs 15m H1) — kill if fee-adjusted expectancy clearly negative
   - **Phase 2:** 7d isolated paper soak only if Phase 1 passes
   - **Phase 3:** Promote learnings, park as research, or kill

---

## Key technical findings (codebase-verified)

| Issue | Impact | Proposed fix (PR-1/PR-2) |
|-------|--------|--------------------------|
| `resolve_soak_arm()` returns `"champion"` for custom arms | Ledger collision | Pass through explicit `paper_soak_arm` |
| `resolve_status_path()` routes scalp config → `champion_status.json` | Status collision | Explicit `paper_status_file` + arm-aware routing |
| `soak_metrics` hardcodes 15m dedup | Wrong signal frequency at 1m | Config-driven bar minutes |
| `ledger_arm_from_status()` collapses `champion_*` | Rich log misrouting | Whitelist legacy arms only |
| Champion SL/TP 4–20% vs 0.2% fee BE | Economically non-viable at 1m | Scalp exit grid ablation in Phase 1 |
| HMM 1000 bars @ 1m ≈ 17h context | Regime instability risk | Monitor; optional 15000-bar ablation |
| `micro_confirmation` is 15m-overlay | Undefined at 1m primary | Disable in experiment config |

---

## Config highlights (`paper_stoch_minimal_v1_scalp_1m.yaml`)

- `timeframe` / `backtest_interval`: `1m`
- `paper_soak_arm`: `champion_scalp_1m`
- `micro_confirmation.enabled`: `false`
- Scaled guard cooldowns/spacing; reduced `max_hold_hours` (24–48h)
- Scalp-scale SL/TP grid (0.35–0.60%) — **not** champion swing defaults

---

## PR plan (8 PRs)

| PR | Title | Phase |
|----|-------|-------|
| PR-0 | Charter + worktree bootstrap | 0 |
| PR-1 | Custom arm isolation (ledger/status) | 0–1 |
| PR-2 | Timeframe-aware soak metrics | 1 |
| PR-3 | Experiment config scaffold | 0–1 |
| PR-4 | 60d harness ablation + kill/proceed memo | 1 |
| PR-5 | Isolated soak launcher + champion PID guard | 2 |
| PR-6 | 7d soak ops + daily reporting | 2 |
| PR-7 | Phase 3 decision + conditional promotion | 3 |
| PR-8 | Optional Grafana arm template | 2+ |

---

## Open questions (unanswered — listed in design doc)

1. Harness replay first vs straight live paper? *(default: harness first)*
2. BE definition: strict 0.2% vs "green after N minutes"? *(default: strict fee math)*
3. BTC-only vs multi-symbol? *(default: BTC-only)*
4. Success bar: 7d fee-positive vs champion $/day parity? *(default: fee-positive minimum)*
5. Independent book vs shadow-only? *(default: independent book)*

---

## Note

The three explorer handoff markdown files referenced in the task brief were **not found on disk** at design time. Risks and findings from those reports were incorporated via the task description and direct code inspection.

---

## Recommended next step

Approve PR-0/PR-1 scope, create the worktree, and run Phase 1 harness **before** any paper soak — consistent with `AGENTS.md` verification culture and the hard champion-soak constraint.