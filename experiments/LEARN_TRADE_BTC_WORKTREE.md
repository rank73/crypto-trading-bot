# Learn-to-trade research lives in a separate worktree

**Do not develop LTB / fp-btc-scalp-06 in this `champion/soak` checkout.**

| Item | Value |
|------|--------|
| **Worktree path** | `../worktrees/learn-trade-btc` |
| **Branch** | `experiment/learn-trade-btc` |
| **Artifact root** | `experiments/learn-trade-btc/` (inside that worktree) |
| **Related** | `experiments/fp-btc-scalp-06/` (same worktree) |
| **Main checkout** | `.` on `champion/soak` — Champion SOT only |

```bash
cd ../worktrees/learn-trade-btc
# research only here
```

Historical OHLCV: worktree `data/historical` → symlink to main (gitignored).
