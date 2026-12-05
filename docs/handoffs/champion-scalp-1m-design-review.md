# Design Review — Champion 1m Scalp Paper Simulation

**Reviewer:** Senior Staff Engineer (sub-agent)  
**Date:** 2026-07-08  
**Design doc:** `docs/plans/CHAMPION_SCALP_1M_DESIGN.md`  
**Verdict:** **Conditional approve** — Phase 0 OK; hold Phase 2 until PR-1 and ops gaps are fixed.

---

## Summary

The design is directionally sound: worktree isolation, harness-first gating, and kill criteria match `AGENTS.md`. Codebase claims about `resolve_soak_arm()`, `resolve_status_path()`, `_PRIMARY_BAR_MINUTES`, and `ledger_arm_from_status()` are verified.

**Top blockers:**
1. PR-1 as written could break live champion ledger continuity (`champion_bc72h_progress_dynamic` must keep `champion_*` ledger paths).
2. `paper_soak_daily.py` and `soak_funnel_report.py` are not arm-aware as documented.
3. PR-4 should not depend on PR-2 for harness-only Phase 1.
4. Economic table misstates champion bear_chop TP (4% vs actual **20%** in `config.yaml`).

---

## Issues

### Issue 1 — Ledger prefix regression (critical)
- **Severity:** critical
- **Section:** Isolation fixes — PR-1
- **Description:** Live champion uses `paper_soak_arm: champion_bc72h_progress_dynamic` but ledger prefix is `champion` today. Naively passing through all `paper_soak_arm` values would repoint production to `champion_bc72h_progress_dynamic_*` ledger files.
- **Suggestion:** Add explicit arm → ledger prefix map: legacy champion arms → `champion`; new arms (e.g. `champion_scalp_1m`) → verbatim. Regression-test `champion_bc72h_progress_dynamic` → `champion`.
- **Status:** open

### Issue 2 — PID guard brittleness (critical)
- **Severity:** critical
- **Section:** Champion soak protection
- **Description:** Hardcoded PID ~3066213 is ephemeral. `launch_d1_soak.sh` writes `logs/paper_status/champion.pid` regardless of yaml `paper_soak_arm`.
- **Suggestion:** Guard script should read `champion.pid`, validate cmdline/config path, cross-check `champion_status.json` `process_pid`, and monitor `champion_*` ledger mtimes.
- **Status:** open

### Issue 3 — paper_soak_daily.py not arm-aware (high)
- **Severity:** high
- **Section:** PR-6 / Observability
- **Description:** Design uses `paper_soak_daily.py --arm champion_scalp_1m`; script only has `--champion-status`, `--sacred-status`, `--date`, `--out-dir`.
- **Suggestion:** Add `--arm` or `--status-path` to PR-6.
- **Status:** open

### Issue 4 — soak_funnel_report.py gaps (high)
- **Severity:** high
- **Section:** Verification commands
- **Description:** `soak_funnel_report.py --status` does not exist. `_session_signals()` hardcodes `logs/paper_rich/champion`.
- **Suggestion:** Use `resolve_signals_dir(arm=arm)`; add `--status-path`.
- **Status:** open

### Issue 5 — PID file sync (high)
- **Severity:** high
- **Section:** PR-1 (`_sync_arm_pidfile`)
- **Description:** PID sync only runs for `champion`/`sacred` status stems. `champion_scalp_1m.pid` will not be created.
- **Suggestion:** Generalize `_sync_arm_pidfile` for any `{arm}_status.json`.
- **Status:** open

### Issue 6 — PR dependency ordering (high)
- **Severity:** high
- **Section:** PR Plan
- **Description:** PR-4 depends on PR-2 but Phase 1 harness does not use live `SoakMetrics`. PR count mismatch (8 vs 9).
- **Suggestion:** PR-0 → PR-1 + PR-3 → PR-4 in parallel with PR-2; gate Phase 2 on PR-1 + PR-2.
- **Status:** open

### Issue 7 — exit_strategy wiring (high)
- **Severity:** high
- **Section:** Config fork / Phase 1
- **Description:** Champion yaml defers `exit_strategy`; live uses `config.yaml` (bear_chop SL 15%, TP 20%). Scalp grid lacks yaml wiring spec.
- **Suggestion:** Add concrete `exit_strategy` template to PR-3; baseline harness must use champion exit source.
- **Status:** open

### Issue 8 — Economic table error (high)
- **Severity:** high
- **Section:** Economic model
- **Description:** Table cites bear_chop TP 4.0%; `config.yaml` has 20% TP.
- **Suggestion:** Correct to 20% TP / 15% SL.
- **Status:** open

### Issue 9 — Incomplete isolation scope (medium)
- **Severity:** medium
- **Section:** Isolation completeness
- **Description:** Omits `soak_prometheus.py`, `soak_grafana_api.py`, `champion_prometheus_exporter.py`.
- **Suggestion:** Centralize arm resolution or expand PR-1/PR-2 scope.
- **Status:** open

### Issue 10 — Cooldown scaling unspecified (medium)
- **Severity:** medium
- **Section:** Config fork
- **Description:** Cooldown "÷15" yields fractional minutes.
- **Suggestion:** Specify explicit 1m cooldown integers.
- **Status:** open

### Issue 11 — slot_release inherit (medium)
- **Severity:** medium
- **Section:** Config fork
- **Description:** Champion has `slot_release.enabled: true`; scalp fork does not state inherit vs disable.
- **Suggestion:** Default `slot_release.enabled: false` for Phase 1.
- **Status:** open

### Issue 12 — Phase 1 criteria loose (medium)
- **Severity:** medium
- **Section:** Phase 1 criteria
- **Description:** No locked calendar window; technical-win >40% not tied to `fee_math.technical_win_pct()`.
- **Suggestion:** Lock dates in phase1 script; define technical win via fee_math.
- **Status:** open

### Issue 13 — Indicator wall-clock risk (medium)
- **Severity:** medium
- **Section:** Risks
- **Description:** HMM context shrink discussed but not indicator wall-clock shrink (`k_period: 10` = 10m @ 1m vs 150m @ 15m).
- **Suggestion:** Add risk row + optional Phase 1b ablation.
- **Status:** open

### Issue 14 — Shadow-only fallback (medium)
- **Severity:** medium
- **Section:** Alternatives
- **Description:** Shadow-only fallback mentioned but no PR/trigger workflow.
- **Suggestion:** Charter decision tree if PR-1 slips.
- **Status:** open

### Issue 15 — Worktree cwd collision (medium)
- **Severity:** medium
- **Section:** Worktree
- **Description:** Relative `logs/` paths collide if experiment launched from main repo cwd.
- **Suggestion:** Launcher must `cd` worktree, fail closed on main `champion.pid`.
- **Status:** open

### Issue 16 — 60d harness duration (low)
- **Severity:** low
- **Section:** Key Decisions
- **Description:** Full 60d harness may run after mid-window kill signal is obvious.
- **Suggestion:** Optional 14d/30d checkpoint.
- **Status:** open

### Issue 17 — Doc drift (low)
- **Severity:** low
- **Section:** References
- **Description:** Explorer handoffs were missing at design time.
- **Suggestion:** Canonicalize on PR-0; recreate handoffs before Phase 1 sign-off.
- **Status:** open

### Issue 18 — Bootstrap base branch (low)
- **Severity:** low
- **Section:** PR-0 bootstrap
- **Description:** GRC script pins base branch; scalp bootstrap does not.
- **Suggestion:** Document base ref; confirm logs not shared with main.
- **Status:** open

---

## Strengths

- Hard champion constraint is explicit and repeated.
- Harness-first gating aligns with AGENTS.md verification culture.
- Isolation risks correctly identified from code inspection.
- PR plan is incremental and reviewable.
- Kill criteria are concrete and fee-aware.

---

## Recommendation

Proceed with **PR-0 + revised PR-1 + PR-3 + PR-4 harness**. Do **not** start Phase 2 soak until PR-1 regression tests pass for live champion arm and ops scripts are arm-aware.