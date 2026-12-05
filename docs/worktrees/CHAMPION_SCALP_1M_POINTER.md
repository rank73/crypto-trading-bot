# Champion 1m Scalp — Worktree Pointer

**Scalp experiment does not live on main runtime paths.** It runs in an isolated git worktree:

| Item | Value |
|------|-------|
| **Path** | `../worktrees/champion-scalp-1m` |
| **Branch** | `experiment/champion-scalp-1m` |
| **Base** | `integration/transition-post-batch2` |
| **Arm** | `champion_scalp_1m` |
| **Charter** | `docs/worktrees/CHAMPION_SCALP_1M_CHARTER.md` (in worktree) |
| **Design** | `docs/plans/CHAMPION_SCALP_1M_DESIGN.md` |
| **Handoff** | `docs/handoffs/CHAMPION_SCALP_1M_HANDOFF.md` |

## Bootstrap

```bash
./scripts/setup_champion_scalp_1m_worktree.sh
```

## Champion soak (main — UNTOUCHED)

| Item | Value |
|------|-------|
| PID file | `logs/paper_status/champion.pid` |
| Arm | `champion_bc72h_progress_dynamic` |
| Config | `experiments/configs/paper_stoch_minimal_v1_bc72h_progress_soak_dynamic_guards.yaml` |
| Launcher | `scripts/launch_d1_soak.sh` only |

**Do not** use `launch_d1_soak.sh`, champion watchdog restart, or main `champion.pid` for the scalp arm.

## Scalp arm (worktree only — Phase 2+)

```bash
cd ../worktrees/champion-scalp-1m
# Only after Phase 1 harness pass + PR-1 isolation:
# ./scripts/launch_champion_scalp_1m_soak.sh
```

## Merge policy

No merge to main until Phase 3 evidence. Cherry-pick isolation fixes (PR-1/PR-2) only if promoted.
