# Post–Wave 1 Status — R0 BLOCKED (preconditions not met)

**Date (check):** 2026-07-14 ~12:50 UTC  
**Mode:** Post-fix monitoring (read-only)  
**Checklist:** `05_POST_WAVE1_MONITORING_CHECKLIST.md`  
**Hierarchy:** Champion = sole live economic SOT · Sacred = comparator-only · H1 = offline gold  

---

## Intake (as provided vs observed)

| Field | User message | Observed on system |
|-------|--------------|-------------------|
| Merge / commit SHAs | Placeholder `[insert …]` | **No Wave 1 commit on `HEAD`** — tip still `e0f4272` (2026-07-08). Wave 1 code is **working-tree only** (uncommitted). |
| Champion restart UTC | Placeholder | **No post–Wave 1 restart.** PID **142845** started **2026-07-13 10:45:45** local (~**2026-07-13 09:45 UTC**), still running. |
| Controlled soak T0 UTC | Placeholder | **No new controlled soak.** Status `soak_started_at` still **2026-07-07T16:39:02Z**. |
| trail / stoch_rsi_ens / funding | Confirmed true in yaml | **Yaml on disk matches** (`trailing_stop.enabled: false`, `strategy_preset: stoch_rsi_ens`, `enable_funding_accrual: true`). |

**Verdict on intake:** Cannot treat this as post-fix evidence. Living Champion process is still **pre–Wave 1 binary**.

---

## Immediate health (checklist §1) — against live Champion

| Check | Result | Evidence |
|-------|--------|----------|
| Process running | **PASS** | PID 142845, config path champion dynamic_guards yaml |
| Config path correct | **PASS** | `…bc72h_progress_soak_dynamic_guards.yaml` |
| Mode paper | **PASS** | `mode: paper` |
| Kill OFF / equity drift ~0 | **PASS** | kill false, `equity_drift_usd: 0.0`, DD ~0.02% |
| Harness path ON | **PASS** | `harness_execution_path: true` |
| **PR6 identity fields in status** | **FAIL** | `strategy_preset`, `signal_identity`, `economic_subject` all **null** |
| **PR5 exit_reason_counts** | **FAIL** | **null** (not emitted by running process) |
| **Wave 1 code loaded by process** | **FAIL** | Status missing Wave 1 fields; process started Jul 13, Wave 1 written Jul 14 |
| Trail-off sentinel (post-T0) | **N/A** | No T0 defined; last close still historical `trailing_stop` 2026-07-13 |
| Open freeze `trailing_params` | **FAIL (expected pre-restart)** | Open ledger sample: SL/TP present, **`trailing_params: null`** on :23/:24/:25 |

### Snapshot numbers (still pre-Wave 1 economics)

| Metric | Value |
|--------|------:|
| Closed (status/ledger) | 27 |
| Realized | +$27.98 |
| Open | 5 longs |
| uPnL | ~+$3.42 |
| Equity | ~$10,031 |
| Exit mix (all-time ledger) | trail 14 · purge 5 · TP 3 · manual 3 · slot 2 · **SL 0 · max_hold 0** |

**Sacred:** process still up (PID 10712) — noted only; **non-gating**.

---

## Wave 1 code presence (disk vs process)

| Layer | Status |
|-------|--------|
| Source on disk | **Present** — `fallback_enabled` / `ensure_trade_exit_freeze` importable; tests were green when implemented |
| Git commit | **Absent** from `HEAD` |
| Running Champion | **Old process** — not re-exec’d after Wave 1 |

---

## Hard-fail sentinels (checklist)

| Sentinel | Status |
|----------|--------|
| No post-T0 trailing with trail off | **Cannot evaluate** — no T0 / no new process |
| Equity identity | **OK** on current process ($0 drift) |
| Session counters R1 | **Cannot evaluate** — Wave 1 session path not live |
| Freeze on opens | **Not applied** until restart restores/opens under PR2 |

---

## Orchestrator verdict

| Question | Answer |
|----------|--------|
| Wave 1 engineering live on Champion? | **NO** |
| Post-fix monitoring of new soak? | **BLOCKED** |
| First post-fix status report (economic)? | **Not possible yet** — this R0 is a **precondition failure** report only |
| Evidence readiness for Wave 2 / v0.2? | **NOT YET** |

**Do not** interpret current +$28 / 27 closes / trail-heavy mix as post–Wave 1 results.

---

## Unblock checklist (do these in order)

1. **Commit Wave 1** (isolated or clear stack) — record real SHAs.  
2. **Restart Champion only** with the Wave 1 code (leave Sacred if possible).  
3. Record **restart UTC** and **controlled soak T0 UTC** (can be same as restart).  
4. Within 10–30 min, confirm status shows:
   - non-null `signal_identity` / `strategy_preset` ≈ `stoch_rsi_ens`
   - non-null `exit_reason_counts`
   - `equity_drift_usd == 0`
   - open trades with `trailing_params.enabled == false` after restore (or after new opens)
5. Re-ping orchestrator with filled intake table (no placeholders).

Then: **R0 health (unblocked)** → **R1 at ~24h** full post-fix report.

---

## Explicit non-claims

- No merge SHA validation  
- No post-fix trail regression pass/fail  
- No Sacred comparison for promotion  
- No edge claim  

**Standing by for real SHAs + restart + T0.**
