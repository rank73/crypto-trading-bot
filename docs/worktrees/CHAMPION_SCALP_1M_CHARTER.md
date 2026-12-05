# Champion 1m Scalp — Worktree Charter

**Status:** Phase 0 active  
**Branch:** `experiment/champion-scalp-1m`  
**Path:** `../worktrees/champion-scalp-1m`  
**Created:** 2026-07-08

---

## Mission

Prove or disprove **fee-adjusted expectancy** for the champion stack at **1m primary** (break-even floor 0.2% round-trip @ `fee_rate: 0.001`), without disturbing live champion soak.

## Hard constraints (non-negotiable)

1. **Never** restart, reconfigure, or share PID/ledger with champion soak.
2. **Never** call `scripts/launch_d1_soak.sh` for the scalp arm.
3. **Never** add `champion_scalp_1m` to `paper_soak_watchdog.py` champion restart list.
4. **Never** repoint metrics port `:9101` (champion + sacred). Scalp sidecar is `:9103` if used.
5. Live arm `champion_bc72h_progress_dynamic` must keep **ledger prefix `champion`**.
6. No paper soak until **Phase 1 harness gate** passes (not clearly fee-negative).

## Phases

| Phase | Exit criteria |
|-------|----------------|
| **0** | Worktree + charter + PR-1 isolation design; zero soak processes |
| **1** | 60d harness 1m vs 15m; fee-adj kill/proceed |
| **2** | 7d isolated paper soak (`champion_scalp_1m`) if Phase 1 passes |
| **3** | Promote / park / kill decision |

## Locked open-question decisions (Orchestrator v2.2)

| # | Question | Decision |
|---|----------|----------|
| 1 | Harness vs paper first | **Harness-first** |
| 2 | BE definition | **Strict fee math** (0.2% BE / 0.4% technical win) |
| 3 | Universe | **BTC/USDT only** |
| 4 | Success bar | **Fee-adj 7d positive** minimum; $/day parity stretch |
| 5 | Book model | **Independent book** (`champion_scalp_1m`) |

## Namespace (Phase 2)

| Artifact | Path |
|----------|------|
| Arm | `champion_scalp_1m` |
| Status | `logs/paper_status/champion_scalp_1m_status.json` |
| PID | `logs/paper_status/champion_scalp_1m.pid` |
| Ledger | `logs/paper_status/ledger/champion_scalp_1m_*` |
| Rich | `logs/paper_rich/champion_scalp_1m/` |
| Metrics | `:9103` (optional) |

## PR order (reviewer-adjusted)

PR-0 (this charter + bootstrap) → PR-1 (isolation) + PR-3 (config) → PR-4 (harness) ∥ PR-2 (metrics) → Phase 2: PR-5/6 → PR-7 decision.

## P0 isolation invariant (PR-1)

| Arm | Ledger prefix |
|-----|---------------|
| `champion` | `champion` |
| `sacred` | `sacred` |
| `champion_bc72h_progress_dynamic` | **`champion`** (preserve live) |
| `champion_scalp_1m` | **`champion_scalp_1m`** (verbatim) |

## Kill criteria (Phase 1)

- Fee-adj 60d PnL < −$50
- Mean net/trade < −0.05% notional
- Trade count >15× champion with worse net/trade
- Any invariant violation

## References

- `docs/plans/CHAMPION_SCALP_1M_DESIGN.md`
- `docs/handoffs/CHAMPION_SCALP_1M_HANDOFF.md`
- `docs/handoffs/champion-scalp-1m-design-review.md`
- Explorer reports under `docs/handoffs/champion-scalp-1m-explorer-*.md`
