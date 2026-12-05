# Champion Deep E2E Audit — Orchestrator Brief

**Campaign:** Deep end-to-end dissection of trading_bot under **Champion soak**  
**Started:** 2026-07-20  
**Repo root:** `.`  
**Branch:** `champion/soak` @ `aade5c1`  
**Rules:** AGENTS.md · `docs/decisions/CHAMPION_PROGRAM_SPINE.md`  
**Mode:** Read-only audit — **no restarts, no strategy redesign**

---

## Mission

1. Map Champion soak control flow **code → live runtime**.  
2. Hunt **errors, fallacies, dual-path lies, accounting bugs, silent filters**.  
3. Separate **ops health** from **economic/measurement truth**.  
4. Produce ranked P0/P1/P2 backlog with evidence (paths, symbols, live metrics).

## Binding hierarchy

| Priority | Subject |
|---------:|---------|
| 1 | Champion soak = sole live economic SOT |
| 2 | Sacred = comparator only |
| 3 | Offline H1/H-1001 = measurement gold, not live replacement |

## Live seed (verify, do not accept blindly) — ~2026-07-20 16:xx UTC

| Item | Seed value |
|------|------------|
| PID | 14524 alive |
| Config | `paper_stoch_minimal_v1_bc72h_progress_soak_dynamic_guards.yaml` |
| Arm | `champion_bc72h_progress_dynamic` |
| Preset | `stoch_rsi_ens` |
| Equity / realized / uPnL | ~$10,042 / +$37.75 / ~+$4 |
| Drift / kill | $0 / OFF |
| Open | 1 long `:32` age ~28h bear_trend |
| Closed | 35 · canonical share ~8.6% |
| Exit mix | trail 14 · purge 10 · slot 5 · TP 3 · manual 3 · **SL 0 · max_hold 0** |
| Session | unique_15m=4 · entries=0 · exits=0 · stale_signal rejections high |
| Selector | bear_trend · Stochastic only |

## Agent roster

| ID | Domain | Output |
|----|--------|--------|
| D1 | Architecture & control flow (main→engine→strategies→exec) | `D1_architecture_control_flow.md` |
| D2 | Signal path, filters, micro, selector, funnel fallacies | `D2_signals_filters_selector.md` |
| D3 | Risk, sizing, slots, caps, exits (SL/TP/hold/trail/purge) | `D3_risk_exits_slots.md` |
| D4 | Execution, paper fills, fees, funding, ledger accounting | `D4_execution_accounting.md` |
| D5 | Regime/HMM wiring vs live labels; dual-path BT vs paper | `D5_regime_dual_path.md` |
| D6 | Live soak integrity: status/metrics/watcher vs code claims | `D6_live_integrity.md` |
| CONS | Consolidation | `REPORT_CONSOLIDATED.md` |

## Finding format

```markdown
### F-Dx-NNN — short title
- **Severity:** P0 | P1 | P2 | info
- **Class:** bug | fallacy | measurement_lie | design_risk | ops
- **Claim:** …
- **Evidence:** paths, line refs, live fields, log snippets
- **Impact:** …
- **Recommended action:** (do not execute)
```

## Exit criterion

- [x] D1–D6 written  
- [x] REPORT_CONSOLIDATED with ranked backlog + overall verdict  
- [x] RESEARCH_LOG entry  
