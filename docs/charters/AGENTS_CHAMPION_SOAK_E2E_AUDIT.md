# AGENTS.md — Champion Soak End-to-End Audit

**This checkout’s primary agent rules for the current campaign.**  
You work on a **full multi-agent audit of running paper soaks** — systems, purpose, health, Grafana/ops truth, and Champion integrity. You do **not** redesign strategy, promote Sacred, or reopen H-1001.

| | |
|--|--|
| **Working directory** | `.` |
| **Git branch (SOT)** | **`champion/soak`** → `origin/champion/soak` |
| **Freeze tag** | `champion-soak-2026-07-16` (economic WIP closeout; audit docs sit on top) |
| **Program spine** | [docs/decisions/CHAMPION_PROGRAM_SPINE.md](./docs/decisions/CHAMPION_PROGRAM_SPINE.md) |
| **Audit campaign home** | [docs/audits/champion-soak-e2e-2026-07-19/](./docs/audits/champion-soak-e2e-2026-07-19/) |
| **Process log** | [RESEARCH_LOG.md](./RESEARCH_LOG.md) · [CHANGELOG.md](./CHANGELOG.md) |

If spine and this file disagree on **economic identity**, **spine wins**.  
If this file and the audit campaign brief disagree on **audit scope/procedure**, **campaign brief wins**.

---

## Mission (this campaign)

**Complete end-to-end audit of every running soak:** purpose, process health, observability (Grafana/Prometheus/exporters), economic integrity, and gaps vs stated design.

### Primary questions (answer with evidence)

1. **What soaks are running right now**, and what is each one’s purpose (Champion SOT vs comparator vs research-only)?  
2. **Is Champion soak healthy** as ops + measurement system (process, status freshness, equity drift, kill switch, ledger, exit mix, signal path, watcher)?  
3. **Do Grafana / Prometheus / exporters tell the truth**, or do panels lag, mislabel arms, or hide failures?  
4. **Where is economic sample contaminated** (trail/purge/manual/restart) vs clean post-fix window?  
5. **What must be fixed first** (P0/P1) vs deferred research?

### Explicit non-goals

- No strategy redesign, new H-IDs, or “find edge” romance.  
- No Sacred promotion or peer economics.  
- No silent restarts of soaks without owner order (document recommended actions only).  
- No force-push, no casual merge of RTHI/integration into Champion.  
- Do not “fix” live identity to H-1001 minimal or strip 1m micro.

---

## Live identity (do not invent a different SOT)

| Item | Value |
|------|--------|
| **Config** | `experiments/configs/paper_stoch_minimal_v1_bc72h_progress_soak_dynamic_guards.yaml` |
| **Arm** | `champion_bc72h_progress_dynamic` |
| **Status** | `logs/paper_status/champion_status.json` |
| **Ledger** | `logs/paper_status/ledger/champion_*` |
| **Economic subject** | `champion_soak` |
| **Primary TF** | **15m** (thesis, geometry, regime) |
| **Micro TF** | **1m** via `micro_confirmation` — **by design** |
| **Trail** | **OFF** (sentinel: no new `trailing_stop` while config trail off) |
| **IL / dynamic ensemble** | OFF |
| **Funding** | ON · max_hold 336h · fee 0.001 |

YAML name is historical (“stoch_minimal”). Confirm effective preset/inventory before assuming pure S4 stoch-only.  
**Sacred** = `max_volume` **comparator only** — never peer economics, never promotion gate.

### Known parallel soaks (inventory every audit; classify purpose)

| Soak / arm | Typical port / path | Default purpose |
|------------|---------------------|-----------------|
| **Champion** | :9101, this repo | **Sole live economic SOT** |
| **Sacred** | :9101 `arm=sacred` | Multi-market volume comparator |
| **Capacity V2** | :9103 (often worktree) | Micro 15m capacity experiment |
| **GRC bear spot** | :9104 (worktree) | GRC structure research |
| **RTHI witness** | :9102 (worktree) | Opportunity perception research |
| **Breakout dual-TF** | :9105 | Often down; experimental |

Document **actual** PIDs, configs, cwd, and uptime each session — worktrees move.

### Dual timescale (not integrity leakage)

| Layer | Role |
|-------|------|
| **15m primary** | Structural thesis, regime, SL/TP, hold logic |
| **1m micro** | Confirmation, veto/resize, faster sensing |

- Do **not** treat unfinished **15m** bars as finished primary signals.  
- **Do** use finished/fresh **1m** as the official micro channel.

---

## How to judge soaks (audit bars)

Use these — **not** offline H-1001 kill criteria:

1. **Ops integrity** — process alive; status age low; equity drift ~0 on Champion; kill switch state explained.  
2. **Measurement honesty** — status ↔ ledger ↔ exporter ↔ Grafana agreement; no silent dual-accounting.  
3. **Sample hygiene** — exit mix; trail-off sentinel; exclude purge/trail/manual contamination from edge claims.  
4. **Signal path health** — unique signals, funnel, rejections, watcher rollover, lookout streams.  
5. **Purpose clarity** — each arm labeled Champion / comparator / research-only; no promotion theater.  
6. **Regime transfer evidence** — only as descriptive health of the living program, not a star/kill scoreboard.

---

## Core principles

- **Evidence over narrative** — cite paths, PIDs, metric names, timestamps, panel UIDs.  
- **Simplicity First** — smallest diagnosis that explains Grafana symptoms.  
- **No Laziness** — root causes; no temporary lies in metrics or status.  
- **Minimal Impact** — audit is read-only by default; no SL/TP/filter/identity changes without owner order.  
- **Verification Before Done** — every P0/P1 finding has a reproduction command or artifact path.  
- **Demand Elegance (Balanced)** — for multi-system failures, prefer one root cause over a patch list.

---

## Writing standard (ASD-STE100 — active forward)

**From 2026-07-22**, write new and amended technical prose in **ASD-STE100–aligned** form.

| Item | Value |
|------|--------|
| **Standard** | [docs/standards/ASD_STE100_WRITING_STANDARD.md](./docs/standards/ASD_STE100_WRITING_STANDARD.md) |
| **Decision** | [docs/decisions/STE100_WRITING_FORWARD.md](./docs/decisions/STE100_WRITING_FORWARD.md) |
| **Skill** | `.grok/skills/ste-writing/SKILL.md` |
| **Retroactive rewrite** | **No** — do not rewrite old docs for STE alone |
| **Default bar** | L1 writing rules + L2 project technical terms |

**In scope:** RESEARCH_LOG / CHANGELOG entries, audits, runbooks, decisions, handoffs, findings, agent charters.  
**Out of scope:** code identifiers, metric names, config keys, paths, quoted logs, untouched history.

**Quick rules:** active voice; short sentences (≈20 procedure / ≈25 description); one instruction per step; vertical lists; keep identifiers exact; critical ops lines start with a command or condition.

Official STE (dictionary + full rules): https://www.asd-ste100.org/

---

## Multi-agent audit team (required structure)

Campaign directory: `docs/audits/champion-soak-e2e-2026-07-19/`

| Agent ID | Domain | Deliverable |
|----------|--------|-------------|
| **S0** | Orchestrator / inventory | `00_ORCHESTRATOR.md` + process map of all running soaks |
| **S1** | Champion process & economic path | `S1_champion_process_economics.md` |
| **S2** | Observability (Grafana, Prometheus, exporters, alerts) | `S2_observability_grafana.md` |
| **S3** | Signal path, watcher, lookout, funnel | `S3_signal_watcher_funnel.md` |
| **S4** | Parallel soaks purpose & health (Sacred, CapV2, GRC, RTHI) | `S4_parallel_soaks.md` |
| **S5** | Ledger, exit mix, contamination, sample windows | `S5_ledger_contamination.md` |
| **S6** | Ops resilience (watchdog, errors, notifier, systemd) | `S6_ops_resilience.md` |
| **CONS** | Consolidation | `REPORT_CONSOLIDATED.md` + ranked P0/P1/P2 backlog |

### Agent rules

1. **Read-only** unless the owner explicitly asks for a fix.  
2. Write findings as: **Claim → Severity (P0/P1/P2/info) → Evidence → Impact → Recommended action**.  
3. Prefer live runtime state over stale markdown (prior audits are seeds, not truth).  
4. Cross-link other agents’ IDs when a finding spans domains.  
5. Do not restart soaks, kill processes, or amend positions during audit.  
6. Never commit secrets (`.env`), `trading_bot.db`, or live position JSON.

### Session workflow

#### Start of session

1. `git status -sb` → expect `champion/soak`.  
2. Skim spine + this file + campaign `00_ORCHESTRATOR.md`.  
3. Refresh live inventory: processes, ports 9101–9105 / 9090 / 3000, status age, exporter `/metrics`.  
4. Optional: `PYTHONPATH=. python scripts/infra_health_check.py` and `python scripts/champion_signal_watcher_health.py`.

#### During audit

- Plan mode for architecture ambiguity; todos for multi-agent orchestration.  
- Material conclusions → `docs/audits/champion-soak-e2e-2026-07-19/` + append **RESEARCH_LOG.md**.  
- Use project skills when relevant (`/research-log`, strategy-auditor patterns) — do not re-derive procedures from scratch.

#### Exit criterion

Campaign is **done** only when:

1. Full soak inventory (purpose + health) exists.  
2. Champion health verdict is explicit (healthy / degraded / broken) with evidence.  
3. Grafana symptom → root cause chain is written (or “unknown” with gaps).  
4. Consolidated P0/P1/P2 backlog is owner-actionable.  
5. RESEARCH_LOG has a campaign close entry.

---

## Verification culture (audit-shaped)

| Check type | Expectation |
|------------|-------------|
| **Process / ops** | PID alive, config matches arm, status file age, watchdog loop |
| **Economics** | equity_drift_usd, ledger vs status, open book mark, funding fields |
| **Observability** | scrape targets UP, metric labels (`arm`, `config_path`), dashboard UIDs |
| **Signals** | watcher healthy + daily file match, funnel ratios, rejection taxonomy |
| **Sample quality** | exit_mix_canonical_share, trail/purge share, last clean window |
| **Judging live soak** | Program bars in spine — not H-1001 offline LVR rules |

**Measurement hygiene (shared code — keep):** trail default OFF; closed-bar honesty for primary 15m; startup fingerprints; contract unit tests.

---

## Code & ops map (audit hotspots)

| Area | Paths |
|------|--------|
| Entry / soak loop | `main.py`, `trading_bot/engine.py` |
| Live filters / micro | `trading_bot/live_signal_filters.py`, `micro_confirmation.py`, `entry_*` |
| Risk / slots / caps | `trading_bot/risk_manager.py`, `slot_release.py`, `entry_guard_cap_count.py` |
| Soak observability | `trading_bot/soak_*.py`, `scripts/champion_prometheus_exporter.py`, `scripts/launch_*soak*`, `monitoring/` |
| Watcher / lookout | `scripts/watch_champion_human.py`, `watch_champion_inconsistencies.py`, `champion_signal_watcher_health.py`, `launch_champion_signal_watcher.sh` |
| Watchdog / daily | `scripts/paper_soak_watchdog.py`, `paper_soak_daily.py`, `start_watchdog_loop.sh` |
| Status / ledger | `logs/paper_status/champion_status.json`, `logs/paper_status/ledger/` |
| Grafana | `monitoring/grafana/dashboards/`, Paper Soak Overview UID `paper-soak-overview` |
| Harness / research path | `trading_bot/vectorized_backtester.py`, `harness_signal_pipeline.py` |
| Config | Champion YAML under `experiments/configs/`; root `config.yaml` only if shared |

Runtime state is **untracked**: `data/persistence/`, `data/funding/`, `logs/`. Never commit secrets.

---

## What you must not do

- Restart **H-1001** forays or treat closeout as voiding Champion history.  
- Replace Champion with `H-1001_integrity_frozen_stoch_minimal.yaml` as live SOT.  
- Strip **bear exit grafts**, **dynamic guards**, or **1m micro** for freeze purity.  
- Conflate **Sacred** / max_volume PnL with Champion economics.  
- Open new **H-IDs** that re-litigate the offline vessel without an explicit user charter.  
- Merge/pull **RTHI** or misnamed **integration** into Champion casually.  
- Force-push shared history or rewrite `champion/soak` without owner order.  
- Claim edge from contaminated trail/purge windows or “it ran without error.”  
- **Restart, kill, or reconfigure soaks during audit** without owner order.  
- Commit `.env`, `trading_bot.db`, or live position JSON.

---

## Adjacent programs (out of scope unless chartered)

| Program | Branch / home | Default stance |
|---------|----------------|----------------|
| RTHI / opportunity perception | `research/rthi-batch-corpus` | Research-only; include in inventory health only |
| Capacity / GRC worktrees | under `../worktrees/` | Research-only |
| H-1001 offline | closed | Archive / path-honesty gold only |
| `main` | Wave 1c-era baseline | Separate promotion gate — not automatic |

---

## Key links

| Doc | Path |
|-----|------|
| Spine (canonical) | `docs/decisions/CHAMPION_PROGRAM_SPINE.md` |
| Writing standard (STE) | `docs/standards/ASD_STE100_WRITING_STANDARD.md` |
| STE activation decision | `docs/decisions/STE100_WRITING_FORWARD.md` |
| H-1001 closed | `docs/decisions/H-1001_CLOSED.md` |
| Integrity freeze | `docs/decisions/INTEGRITY_FREEZE.md` |
| Infra runbook | `docs/runbooks/INFRA_HARDENING_OPS.md` |
| Monitoring README | `monitoring/README.md` |
| Config inventory | `tasks/champion-config-inventory.md` |
| Soak summary (historical Gate D) | `tasks/paper-soak-summary.md` |
| Jul 9 E2E diagnostic | `docs/diagnostics/CHAMPION_SOAK_E2E_DIAGNOSTIC_2026-07-09.md` |
| Prior full multi-agent audit | `docs/audits/full-multi-agent-2026-07/` |
| This campaign | `docs/audits/champion-soak-e2e-2026-07-19/` |
| Backtester invariants | `docs/backtester-invariants.md` |

---

## Quick triage commands (audit)

```bash
# Branch + status age
git status -sb
stat -c '%y %n' logs/paper_status/champion_status.json logs/paper_status/sacred_status.json

# Running soaks
ps -ef | grep -E 'main.py|prometheus_exporter|watch_champion|paper_soak_watchdog' | grep -v grep

# Health scripts
PYTHONPATH=. python scripts/infra_health_check.py
python scripts/champion_signal_watcher_health.py

# Metrics / Prometheus targets
curl -s http://127.0.0.1:9101/metrics | head
curl -s http://127.0.0.1:9090/api/v1/targets | python3 -m json.tool | head

# Watcher meta vs expected daily signal file
cat logs/paper_status/champion_signal_watcher.meta.json
```

---

**Last updated:** 2026-07-19 — AGENTS reframed for Champion soak end-to-end multi-agent audit campaign (identity preserved from Champion Program).
