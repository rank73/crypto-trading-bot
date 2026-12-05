# Lookout Remediation — Temporary Todo List

**Created**: 2026-07-03  
**Process**: `docs/self-referential-change-process.md` (full process for execution/risk/ops items)  
**Source**: Lookout full review 2026-07-03 + priority problem list  
**Status**: ACTIVE — delete or merge into `tasks/paper-soak-realism-todo.md` when complete

---

## P0 — Soak validity & capital exposure

| ID | Item | Process tier | Status | Owner |
|----|------|--------------|--------|-------|
| RC-L1 | Signal watcher stall — root-cause analysis + durable fix | Full | **done** | agent |
| RC-L2 | bear_chop position stack guard (cap / cooldown / same-side) | Full | **done** | agent |
| RC-L3 | bear_chop entry policy — ensemble vs solo-leg (require 1.0 or dual-agreement) | Full | **done** | agent |

## P1 — Correctness & observability

| ID | Item | Process tier | Status | Owner |
|----|------|--------------|--------|-------|
| RC-L4 | Engine regime refresh — verify in running process + restart runbook | Full | **pending restart** | agent |
| RC-L5 | `signals_in` metric inflation — dedupe per bar/signal fingerprint | Full | **done** | agent |
| RC-L6 | Lookout inconsistency stream — backfill from soak_start + live pipe health | Full | **done** | agent |
| RC-L7 | Open stack exit behavior — trailing_stop / max_hold in bear_chop review | Full | **done (doc)** | agent |

## P2 — Secondary

| ID | Item | Process tier | Status | Owner |
|----|------|--------------|--------|-------|
| RC-L8 | Micro confirmation — veto or block repeat same-side when stack ≥ N | Full | **done** | agent |
| RC-L9 | Sacred baseline alert noise — connector sweep freshness | Fast | **done** | agent |
| RC-L10 | `champion_ledger_summary` null fields — align with status | Fast | **done** | agent |

## P3 — Document / accept

| ID | Item | Process tier | Status | Owner |
|----|------|--------------|--------|-------|
| RC-L11 | Burn-in Gate D freeze — document expected, no code change | Fast | **done** | agent |
| RC-L12 | Pre-v1 inflated vote history — archive note in audit | Fast | **done** | agent |
| RC-L13 | Solo-leg vote structure — document as design constraint in conclusions | Fast | **done** | agent |

---

## Per-item process tracker

Each RC-L* item must complete: Plan → Implement → Test → Analyze → Interpret → Evaluate → Refine → Conclude → Iterate.

### RC-L1: Signal watcher stall
- **Objective**: Find why human/inconsistency pipe froze Jul 2 22:17; fix so watcher survives soak lifetime.
- **Success**: New signals appear in `champion_signals_human.log` within 1 bar; inconsistencies jsonl grows; Lookout `champion_signals` registered alive with fresh summary.
- **Risks**: Restart without root-cause fix → repeat stall.

### RC-L2: bear_chop stack guard
- **Objective**: Prevent unbounded same-side stacking in bear_chop (observed 7 shorts).
- **Success**: New entries blocked when `open_by_regime[bear_chop] >= cap` or same-side cooldown active; rejection logged to soak metrics + rich jsonl.
- **Risks**: Over-tightening kills valid ensemble entries.

### RC-L3: Entry policy bear_chop
- **Objective**: Align live entries with promoted v3_rap ensemble intent.
- **Success**: Configurable gate: reject `Weighted_Vote` legs < 1.0 in bear_chop OR require both stoch+RSI raw votes before aggregate entry.
- **Risks**: Trade count drops sharply; document in conclusions.

### RC-L4: Engine regime refresh deploy
- **Objective**: Confirm `engine.py` regime refresh active after controlled restart.
- **Success**: Zero `{}` regime on first post-restart signal in jsonl.
- **Risks**: Restart resets burn-in counters — coordinate with RC-L11.

### RC-L5: signals_in dedupe
- **Objective**: `signals_in` reflects unique actionable signals, not 10s cache re-emits.
- **Success**: Counter within ±1 of jsonl line count per session.
- **Risks**: Ops dashboards that assumed old semantics.

### RC-L6: Lookout backfill
- **Objective**: On launch, seed inconsistency/position streams from soak_start offset; monitor pipe health.
- **Success**: `champion_inconsistencies` summary matches manual scan of session jsonl.
- **Risks**: Race on index.json (already has flock).

### RC-L7: Exit behavior stack
- **Objective**: Understand why 7 shorts have no exits since 05:30; fix if trailing_stop too loose for chop.
- **Success**: Document expected hold/exit; optional bear_chop trailing tighten if harness supports.
- **Risks**: Premature exits in valid trends.

### RC-L8: Micro + stack
- **Objective**: When stack ≥ N, micro reduce → veto for same-side entries.
- **Success**: Logged veto in rejection metrics when stack blocks.
- **Risks**: Interaction with RC-L2 duplicate logic — unify.

### RC-L9: Sacred connector sweep
- **Objective**: Refresh sacred connector error count in watchdog_state.
- **Success**: `sacred_errors.conn` updates on tick.
- **Risks**: Low.

### RC-L10: Ledger summary nulls
- **Objective**: Populate open_positions and session_realized_pnl in champion_ledger_summary.json.
- **Success**: Lookout `champion_ledger` poll shows non-null summary.
- **Risks**: Low.

### RC-L11–L13: Documentation
- **Objective**: Record burn-in expectation, historical vote leak scope, solo-leg design note.
- **Success**: Entries in this file § Conclusions + optional `logs/paper_status/audit/`.

---

## Conclusions (filled as items complete)

### RC-L1 — Signal watcher stall (2026-07-03)
- **Root cause**: UTC midnight jsonl rollover; watcher held FD on yesterday's file (`tasks/rc-l1-signal-watcher-rca.md`).
- **Fix**: `watch_champion_human.py` polls daily path; meta file + health script; Lookout auto-restart on unhealthy pipe.
- **Ops**: Backfilled 9 inconsistency records; restarted watcher pid 644288 (was 539867 on stale file).

### RC-L2/L3/L8 — bear_chop entry guards
- **Fix**: `live_entry_guards` in champion yaml + `apply_live_regime_entry_guards()` in `live_signal_filters.py`.
- **Effect**: New entries in bear_chop require ensemble vote (≥0.95), cap 3/regime, max 2 same-side, block same-side when stack≥4.
- **Deploy**: Requires champion process restart (pid 532366 still pre-guard). Existing 7-short stack unchanged.

### RC-L4 — Engine regime refresh (pending)
- **Code**: `engine.py` refreshes `current_regime` after `get_strategy_signals()` — committed earlier.
- **Running process**: pid 532366 started pre-patch; `{}` regime may still appear until restart.
- **Runbook**: After burn-in qualifies (~48h), controlled restart via `launch_d1_soak.sh` champion path; verify first post-restart jsonl has non-empty regime. Coordinate with RC-L11 (burn-in counter reset).

### RC-L5 — signals_in dedupe
- **Fix**: `SoakMetrics.record_signals_emitted()` fingerprints `{symbol}|{side}|{bar_open}`.
- **Note**: Running soak still shows inflated cumulative 1579; resets on next restart.

### RC-L6 — Lookout backfill
- **Fix**: `lookout_stream.py` reads jsonl from byte 0 on first start (`backfill_complete` flag).
- **Ops**: Restart `champion_inconsistencies` lookout stream to ingest backfilled jsonl.

### RC-L7 — Open stack exit behavior (no code change)
- **Finding**: 7 bear_chop shorts (8–11h old) underwater as BTC rose ~61600→62100; last exits were trailing_stop winners at 05:30 UTC.
- **Expected**: `max_hold_hours: 336`; trailing_stop only fires on favorable excursion then reversal — adverse drift alone does not exit.
- **Action**: Document only; optional future tighten bear_chop trailing via selector cell config (not in scope).

### RC-L9 — Sacred connector errors
- **Root cause**: Watchdog `--champion-only` skipped sacred error counter sync.
- **Fix**: `_sync_arm_error_counters()` refreshes `sacred_errors` from `sacred_status.json` each tick + sacred log sweep.

### RC-L10 — Ledger summary nulls
- **Fix**: `SoakLedger.sync_runtime_summary()` called from status snapshot; populates `open_positions`, `session_realized_pnl`.

### RC-L11 — Burn-in Gate D freeze
- **Expected**: First 48h after soak start, watchdog reports burn-in alert and freezes effective uptime for Gate D. Not a defect.

### RC-L12 — Pre-v1 inflated vote history
- **Scope**: Jul 2 session before selector wiring fix showed vote weights >1.5 in jsonl. Historical only; post-fix signals show 0.3/0.7/1.0 correctly. No retroactive ledger change.

### RC-L13 — Solo-leg vote structure
- **Design constraint**: `Weighted_Vote` encodes per-leg weights (0.65 stoch + 0.35 RSI). Solo-leg fires (0.3/0.7) are valid strategy output; v3_rap promotion intent requires **entry guard** (RC-L3), not strategy vote format change.

---

## Phase 2 — Analyst behavior gaps (2026-07-03)

| Item | Status |
|------|--------|
| `signal_funnel` metrics (`signals_unique_15m`, conversion rates) | **done** |
| Micro reduce → veto when stack ≥ N | **done** |
| Global concentration caps (`max_same_side_symbol/total`) | **done** |
| `scripts/soak_behavior_audit.py` | **done** |
| `scripts/soak_funnel_report.py` | **done** |
| `open_ledger_mirror` in integrity audit | **done** |
| Charter: `tasks/lookout-remediation-charter.md` | **done** |
| Watchdog behavior gate (`promotion_ready` for full burn-in pass) | **done** |
| Continuous ledger mirror alert in watchdog | **done** |
| `scripts/post_burnin_restart.sh` runbook | **done** |

Worktree: `../worktrees/lookout-remediation` on `integration/lookout-remediation`.

## Next iteration

1. **RC-L4 deploy**: Controlled champion restart after burn-in qualifies; verify regime + entry guards live.
2. **Monitor**: `python3 scripts/soak_behavior_audit.py` + `soak_funnel_report.py` daily during soak.
3. **Merge** worktree → main after burn-in; re-run qualification; restart champion.
4. **Merge** this file conclusions into `tasks/paper-soak-realism-todo.md` when soak restarts.