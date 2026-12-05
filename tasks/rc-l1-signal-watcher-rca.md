# RC-L1: Signal Watcher Stall — Root Cause Analysis

**Date**: 2026-07-03  
**Process**: `docs/self-referential-change-process.md` (full)  
**Symptom**: `champion_signals_human.log` and `champion_inconsistencies.jsonl` frozen since 2026-07-02 22:17 UTC while soak continued emitting signals.

## Analysis

| Check | Expected | Actual |
|-------|----------|--------|
| Watcher PID alive | yes | yes (539867 bash, 539871 python) |
| New jsonl lines Jul 3 | `paper_signals_20260703.jsonl` | 8 lines written |
| Watcher open FD | today's file | **`paper_signals_20260702.jsonl`** (proc 539871 fd 5) |
| Human log mtime | updates with signals | frozen Jul 2 22:17 |

## Root cause

`watch_champion_human.py --follow` resolves the signals path **once** at startup via `_default_signals_path()` (`paper_signals_YYYYMMDD.jsonl`). At 22:17 UTC on Jul 2 it opened `paper_signals_20260702.jsonl` and blocked on `readline()`.

At **UTC midnight Jul 3**, `observability.log_rich_paper_signals` began appending to **`paper_signals_20260703.jsonl`**. The watcher never reopened the new daily file — classic **log rotation / date boundary** bug. Process remained healthy (sleeping on EOF of yesterday's file).

## Failure mode

- Lookout `champion_signals` shows external PID alive but no fresh summary.
- Inconsistency rules (`bear_chop_rsi_only_vote`, stack warnings) not applied to Jul 3 session.
- Operator may misdiagnose as "pipe died" and restart without fix → **recurs every UTC midnight**.

## Fix

1. **Code**: In follow mode, poll `_default_signals_path()` each loop; on change, close old handle, open new file, seek to end (or tail replay).
2. **Ops**: Launcher writes `champion_signal_watcher.meta.json` (pid, watched path, last line ts).
3. **Lookout**: Health check compares meta `watched_file` to expected daily path + human log mtime.

## Rollback

Revert `watch_champion_human.py` follow rollover; watcher returns to midnight stall behavior.

## Reference

- `scripts/watch_champion_human.py` `run_file()` follow branch
- `trading_bot/observability.py` daily jsonl naming
- `tasks/lookout-remediation-todo.md` RC-L1