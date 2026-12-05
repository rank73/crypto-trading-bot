# Repo Fragmentation Full Audit — Consolidated Report

| Field | Value |
|-------|--------|
| **Campaign** | `docs/audits/repo-fragmentation-full-2026-07-22/` |
| **As of** | 2026-07-22 ~20:50 UTC |
| **Branch tip** | `champion/soak` @ `aade5c1` (**large dirty tree**) |
| **Agents** | R1–R8 complete |
| **Overall verdict** | **fragmented** — Champion **main alive**; ops supervision **broken**; docs/git/config **misleading** |

---

## Executive summary

This repo is a multi-month stack of closed research, live soak ops, and uncommitted product work. The **economic process still runs**. The **measurement and agent bootstrap layers do not match** that process.

| Layer | Verdict | One line |
|-------|---------|----------|
| Champion main + status drift | **healthy** | PID alive; status fresh; `equity_drift_usd=0` |
| Edge sample (lifetime PnL) | **broken / contaminated** | trail/purge/void history; do not claim edge |
| Sidecars + :9101 metrics | **broken** | `data-mount` path collapse; hollow exporter |
| Git / worktrees | **fragmented** | ~1900 staged TUI deletes; dirty economic spine |
| Docs / bootstrap | **fragmented** | NEW_INSTANCE still sells Jun integration + v0 yaml |
| Config surface | **fragmented** | 108 YAMLs; live Champion dirty; arm-name collisions |
| Product architecture | **fragmented** | dual paths OK if labeled; CLI backtest dead |
| Tests | **fragmented** | sample tests pass; bare collect broken; no CI |
| Closed programs | **fragmented** | ACTIVE labels on CLOSED work |

**Do not treat Grafana :9101 or lifetime realized PnL as edge truth until owner repairs sidecars and sample windows.**

---

## Agent scoreboard

| ID | Domain | Verdict | Report |
|----|--------|---------|--------|
| R1 | Live soaks / economics | **degraded** | `R1_live_soaks_economics.md` |
| R2 | Git / worktree / pollution | **fragmented** | `R2_git_worktree_pollution.md` |
| R3 | Docs / agent bootstrap | **fragmented** | `R3_docs_agent_bootstrap.md` |
| R4 | Config sprawl | **fragmented** | `R4_config_experiment_sprawl.md` |
| R5 | Code architecture | **fragmented** | `R5_code_architecture.md` |
| R6 | Tests / verification | **fragmented** | `R6_tests_verification.md` |
| R7 | Ops / monitoring | **broken** | `R7_ops_monitoring.md` |
| R8 | Closed programs | inventory done | `R8_closed_programs_inventory.md` |

---

## Ranked backlog

### P0 — fix first (live truth / safety of judgment)

| ID | Claim | Owner action (do not auto-run without order) |
|----|--------|-----------------------------------------------|
| **P0-1** | Watchdog is a **zombie loop** after ~20:08Z (path errors on `data-mount`) | Sidecar-only restart of watchdog from **current** mount path |
| **P0-2** | Exporter **:9101 HTTP 200 with zero samples**; Prom `up=1` is false green | Restart metrics exporter with paths under `<project-root>/...` |
| **P0-3** | Signal watcher + trade notifier **dead** (stale pidfiles) | Relaunch watcher + notifier; fix restart scripts to current mount |
| **P0-4** | Bootstrap docs point at **wrong branch + wrong Champion yaml** | Banner/supersede `NEW_INSTANCE_STARTUP_PROMPT.md` and `docs/NEW_INSTANCE_STARTUP_PROMPT.md` |
| **P0-5** | Live Champion YAML **dirty vs git** — economics not reconstructible from tip | Owner: freeze commit or document “running ≠ tip” before any full restart |

### P1 — wrong agent/human action risk

| ID | Claim | Owner action |
|----|--------|--------------|
| **P1-1** | Alerts blind to hollow exporter (need gauges / real down) | Fix alert rules after exporter emits series |
| **P1-2** | systemd unit paths: `data-mount` / `data-mount` / live `data-mount` | One path policy; reinstall user units |
| **P1-3** | Micro-entry YAMLs reuse Champion **arm name** → status collision risk | Rename arms or quarantine under archive |
| **P1-4** | Root `config.yaml` is alternate identity if `--config` omitted | Document mandatory `--config`; consider fail-fast |
| **P1-5** | Staged **src/** TUI delete (~1900 files) mixed with product dirt | Commit **src-only** chore; never `git add -A` |
| **P1-6** | Broken worktree `learn-trade-btc` (missing data-mount gitdir) | Repair or remove worktree registration |
| **P1-7** | Root `PHASE_STATUS.md` still “Active = multi_scale” while PROGRAM FINAL | Point at Champion + closed program index |
| **P1-8** | No CI; bare `pytest` collect errors | Add `pytest.ini`; untrack `tests/OLD`; drop root junk tests |
| **P1-9** | CLI `main.py backtest` imports missing module | Document dead entry or restore thin wrapper |
| **P1-10** | Dual accounting: status realized ≠ pure ledger edge | Edge claims from ledger + clean windows only |

### P2 — debt (schedule)

| ID | Claim |
|----|--------|
| **P2-1** | 18 worktrees (~2.4G); retire closed research trees |
| **P2-2** | Tracked junk: `.coverage`, Optuna HTML, ETHUSDT.csv, OLD tests |
| **P2-3** | 100+ research YAMLs flat in `experiments/configs/` |
| **P2-4** | ~1.3G+ cold logs mixed with live `paper_status` |
| **P2-5** | Mega-modules / near-zombies (architecture polish) |
| **P2-6** | STE not in all bootstrap paths (only AGENTS path) |
| **P2-7** | CapV2/GRC/RTHI still up — inventory only unless owner wants fleet cut |

---

## First defrag slice (recommended order)

Execute only with owner order. **Do not restart Champion main** unless you accept book continuity risk.

### Slice A — Ops truth (hours)

1. Confirm mount is only `<local-data-dir>`.
2. Restart **exporter only**: Prometheus exporter (Champion :9101), paper soak watchdog, signal watcher, trade notifier, lookout if required.
3. Verify: `curl :9101/metrics` has samples; `infra_health_check` / watcher health green; watchdog log advances.
4. Leave Champion main running unless full restart is intentional.

### Slice B — Bootstrap honesty (hours)

1. Add **SUPERSEDED** banners to both NEW_INSTANCE prompts → point at `AGENTS.md` + spine + live YAML.
2. Rewrite root `PHASE_STATUS.md` to standing map: Champion ACTIVE; closed programs listed CLOSED.
3. One-line STE pointer already in AGENTS; add to superseded banners.

### Slice C — Git hygiene (hours)

1. Commit staged `src/` deletions alone (`chore: remove tracked TUI pollution`).
2. Fix or prune broken `learn-trade-btc` worktree.
3. Do **not** commit economic dirty tree until owner reviews diffs.

### Slice D — Config quarantine (days)

1. Mark live + Sacred configs in a short `experiments/configs/LIVE.md`.
2. Move or banner closed micro_entry / H-1001 / trail_ablation families (owner chooses move vs banner).
3. Resolve arm-name collisions on research YAMLs.

### Slice E — Verification floor (days)

1. Add `pytest.ini` with ignores for OLD and junk.
2. Untrack `tests/OLD` and `.coverage`.
3. Optional minimal CI collect + unit subset.

---

## What is *not* wrong

- Champion **main** still updates status; drift **0**.
- Spine ↔ AGENTS live identity table **aligned** when agents read the right docs.
- Trail-off sentinel still meaningful (no new trail while config trail off — re-check after restarts).
- Bounded unit tests on dirty tree **passed** large samples (R6).
- Docker Prometheus/Grafana containers **up** (host scrape content for Champion is the failure).

---

## Live inventory snapshot (R1/R7)

| Arm / process | State (audit window) |
|---------------|----------------------|
| Champion main | **Alive** — economic SOT process |
| Sacred | Comparator present (drift noise) |
| CapV2 / GRC / RTHI | Research soaks alive in worktrees; metrics fuller than host Champion exporter |
| Breakout :9105 | Down |
| Watchdog | Alive PID, **not supervising** |
| Watcher / notifier | **Dead** |
| Exporter :9101 | **Hollow** |

---

## Closed vs active programs (R8 summary)

| Status | Examples |
|--------|----------|
| **ACTIVE** | Champion soak (SOT), Sacred comparator, CapV2, GRC, RTHI, STE writing, some research worktrees |
| **CLOSED** | H-1001, Micro Entry, Multi-Scale Path, Integrity Freeze campaign, Breakout dual-TF residual |
| **Risk** | CLOSED work still has ACTIVE-looking charters, launchable YAMLs, large logs |

---

## Cross-cutting root causes

1. **udisks mount rename** (`data-mount` → `data-mount`) broke absolute-path sidecars without killing long-lived main.
2. **Months of layered missions** without demoting bootstrap docs.
3. **Uncommitted economic spine** (structure_tp, capacity, rthi_shadow, soak metrics) on top of frozen tag narrative.
4. **Flat artifact layout** (configs, logs, worktrees) with weak quarantine.

---

## Explicit non-actions from this audit

- No soak kill/restart executed by agents.
- No strategy redesign, Sacred promotion, or H-ID reopen.
- No force-push; no mass STE rewrite of history.
- No file moves into archive (proposals only).

---

## Exit criteria check

| Criterion | Status |
|-----------|--------|
| R1–R8 reports with evidence | **Met** |
| CONS ranked P0/P1/P2 + first defrag slice | **Met** |
| RESEARCH_LOG campaign entry | **Open logged; close below** |
| No agent restarted soaks | **Met** |

---

## Next action for owner

1. Approve **Slice A** (sidecar-only repair) if Grafana/ops truth is required now.  
2. Approve **Slice B** if new agent instances must stop reading June integration prompts.  
3. Defer product commit of dirty `trading_bot/*` until a dedicated review session.

**Campaign status:** **COMPLETE** (audit). Defrag execution is a separate owner-ordered program.
