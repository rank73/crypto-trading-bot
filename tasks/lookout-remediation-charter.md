# Lookout Remediation Worktree Charter

**Worktree**: `../worktrees/lookout-remediation`  
**Branch**: `integration/lookout-remediation`  
**Created**: 2026-07-03  
**Parent**: `integration/transition-post-batch2`  
**Process**: `docs/self-referential-change-process.md`

---

## Mission

Address the 2026-07-03 senior analyst review: soak **integrity is green** but **behavior is concentrated and statistically unrepresentative**. Burn-in must not green-light promotion without concentration limits, honest funnel metrics, and live/offline reconciliation.

**Do not touch the running burn-in soak from this worktree.** Merge + controlled restart only after burn-in completes (~48h) or explicit human override.

---

## Analyst gaps → work items

| Analyst concern | Work item | Status |
|-----------------|-----------|--------|
| One-way book / 7-deep short ladder | RC-L2 global + regime guards; deploy on restart | code ready |
| Micro reduce still stacks | RC-L8 micro `veto_reduce_when_stack_ge` | **Phase 2** |
| `signals_in=1579` misleading | RC-L5 dedupe + `signal_funnel` metrics | **Phase 2** |
| Burn-in passes uptime only | `soak_behavior_audit.py` promotion criteria | **Phase 2** |
| No live vs offline funnel | `soak_funnel_report.py` | **Phase 2** |
| Ledger ≠ execution mid-run | `open_ledger_mirror` in `audit_soak_integrity.py` | **Phase 2** |
| high_vol_chaos selector undefined | `regime_to_best_cell.yaml` has hvc preset; selector falls back to v0 | documented |
| Poll-path exits under-exercised | RC-L7 doc only; H10 poll on bear_chop/bear_trend in yaml | monitor post-restart |

---

## Phase 1 (committed `6e4d4e7`)

RC-L1–L13 code + tests. Running soak pid **pre-deploy** — guards/funnel dedupe inactive until restart.

## Phase 2 (this session)

1. `signal_funnel` in `SoakMetrics` + status exposure  
2. Micro stack veto (reduce → veto when stack ≥ N)  
3. Global concentration caps (`max_same_side_symbol`, `max_same_side_total`)  
4. `scripts/soak_behavior_audit.py` — concentration, funnel, regime, sample size  
5. `scripts/soak_funnel_report.py` — live vs H1 reconciliation  
6. Ledger mirror check in integrity audit  

---

## Deploy runbook (post burn-in)

```bash
cd .
git merge integration/lookout-remediation   # after review
bash scripts/run_soak_qualification.sh
python3 scripts/soak_behavior_audit.py --arm champion
python3 scripts/soak_funnel_report.py --arm champion
bash scripts/launch_d1_soak.sh --champion-only   # controlled restart
python3 scripts/paper_soak_watchdog.py --expect-running --max-age-seconds 180
```

**Verify post-restart:**

- `champion_status.json` → `metrics.signal_funnel.signals_unique_15m` ≈ jsonl unique rows  
- New bear_chop solo-leg entries → `rejections_other` increments  
- `soak_behavior_audit.py` → no `one_way_book` / `symbol_side_stack` critical flags  

---

## Promotion gate (revised)

Burn-in **uptime PASS** is necessary but not sufficient. Watchdog now enforces:

| State field | Meaning |
|-------------|---------|
| `champion_burn_in_integrity_passed_at` | 48h elapsed, zero HALTs → Gate D uptime unfreezes |
| `champion_burn_in_passed_at` | Integrity **+** `promotion_ready` from behavior audit |
| `champion_burn_in_behavior_blocked` | Timer done but concentrated / tiny sample / etc. |

Continuous (every watchdog tick, audit cached hourly):
- Concentration + funnel advisories → Lookout alerts
- Ledger mirror drift → **HALT** (also in `audit_soak_integrity.py`)

Before Gate D / v1 promotion sign-off:

| Criterion | Tool |
|-----------|------|
| Integrity (ledger, equity, replay) | `audit_soak_integrity.py` |
| Behavior (concentration, funnel) | `soak_behavior_audit.py` + watchdog |
| Live vs H1 shape | `soak_funnel_report.py` |
| ≥2 canonical regimes in session OR documented market stickiness | behavior audit advisories |
| Session closes within 0.3×–3× H1-implied band | `champion-soak-integrity-plan.md` Phase IV |

Post burn-in restart: `bash scripts/post_burnin_restart.sh`

---

## Sacred parallel

`max_volume.yaml` unchanged. This worktree edits champion path only.