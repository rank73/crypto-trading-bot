# GRC Bear-Spot Research — Worktree Pointer

**GRC research does not live on main.** It runs in an isolated git worktree:

| Item | Value |
|------|-------|
| **Path** | `../worktrees/grc-bear-spot` |
| **Branch** | `research/grc-bear-spot` |
| **Charter** | `docs/worktrees/GRC_BEAR_SPOT_WORKTREE_CHARTER.md` (in worktree) |

## Bootstrap

```bash
./scripts/setup_grc_bear_spot_worktree.sh
```

## Champion soak (main — unchanged)

Champion continues on main via `scripts/launch_d1_soak.sh`. GRC parallel arm:

```bash
cd ../worktrees/grc-bear-spot
./scripts/launch_grc_soak.sh
```

Do not add `research/` to main until promotion PR from the worktree branch.

## Latest GRC report

**2026-07-09:** `research/06_reports/SPRINT_STATUS_20260709.md` — champion bc4 graft on main, ledger amend, dashboard v16, gap-analysis re-run required (H1 compare stale after exit geometry change).