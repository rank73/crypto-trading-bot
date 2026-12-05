# Lane 3 — Funding Realism Policy Ablations

**Created**: 2026-06-22  
**Prerequisite**: Phases B/C complete; D1 deferred (ops validated)  
**Champion**: `experiments/configs/paper_stoch_minimal_v0.yaml`  
**Baseline**: Funding ON, canonical slippage C0 (0.08%)

---

## Motivation

Phase B showed:
- H1 funding drag **3.6%** — acceptable
- **WF1 flips negative** with funding ON (+$12 → −$8)
- Mean hold **212h**, max **1063h** on H1

Lane 3 tests **soft policies** (AGENTS.md) before any hard gate:

| Study | Knob | Arms |
|-------|------|------|
| **ABL-001** | `max_hold_hours` | off / 72 / 168 / 336 |
| **ABL-002** | `funding_regime_gate_max_rate` | off / 0.01% / 0.03% / 0.05% |

Windows: H1 canonical, WF1 2025H2, WF3 held-out.

---

## Implementation

| Component | Path |
|-----------|------|
| Config | `max_hold_hours`, `funding_regime_gate_max_rate` + env overrides |
| Max-hold exit | `check_exit_conditions_for_position` → `exit_reason: max_hold` |
| Funding gate | `process_execute_trades_signal` skips entry when \|rate\| > gate |
| Runner | `scripts/run_lane3_ablation.py` |

```bash
# ABL-001 max hold sweep
python3 scripts/run_lane3_ablation.py --study abl001

# ABL-002 funding gate sweep (after ABL-001 pick)
python3 scripts/run_lane3_ablation.py --study abl002
```

---

## Decision gates

**ABL-001 success**: WF1 net ≥ $0 with funding ON at some hold cap without H1 PnL regression >15%.

**ABL-002 success**: Further WF1 recovery or funding paid reduction with ≤10% H1 trade-count loss.

**Promote to champion yaml** only after both studies + harness H1 parity check.

---

## Deferred

- **ABL-003**: Combined best hold + gate
- **ABL-004**: Paper `main.py` stoch-only path parity (soak trade-rate mismatch)
- D1 segmented soak resume (~29h remaining — `logs/paper_status/d1_paused.md`)