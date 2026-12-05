# Repo Fragmentation Full Audit — Orchestrator

| Field | Value |
|-------|--------|
| **Campaign** | `docs/audits/repo-fragmentation-full-2026-07-22/` |
| **Started** | 2026-07-22 ~20:45 UTC |
| **Status** | **COMPLETE** — see `REPORT_CONSOLIDATED.md` |
| **Repo** | `.` |
| **Branch tip** | `champion/soak` @ `aade5c1` (+ large dirty tree) |
| **Method** | Specialized subagents R1–R8 + CONS |
| **Stance** | **Read-only on runtime.** Agents may **write only** their report under this campaign dir. |
| **Writing** | STE L1+L2 for all new report prose (`docs/standards/ASD_STE100_WRITING_STANDARD.md`) |

---

## Mission

This repo is **months old and fragmented**. Prior campaigns audited soaks or single programs. This campaign maps **whole-repo truth**:

1. What is live economic SOT vs research vs dead.
2. Where docs, configs, git state, and processes **conflict**.
3. What pollution blocks safe work (tracked junk, worktrees, mount names).
4. Ranked **P0/P1/P2** backlog to defragment — not strategy redesign.

### Explicit non-goals

- No strategy redesign, new H-IDs, or Sacred promotion.
- No soak restart/kill without owner order.
- No force-push, no mass rewrite of history for STE.
- Do not treat prior audit markdown as live truth without re-check.

### Binding hierarchy

| Priority | Subject |
|---------:|---------|
| **1** | Champion soak = sole live economic SOT |
| **2** | Measurement honesty (status ↔ ledger ↔ exporter) |
| **3** | Ops integrity (sidecars, paths, watchdog) |
| **4** | Repo hygiene (git pollution, doc conflicts, dead programs) |

Spine wins on economic identity: `docs/decisions/CHAMPION_PROGRAM_SPINE.md`.

---

## Known seeds (re-verify; do not copy as fact)

| Seed | Source |
|------|--------|
| Sidecars broken on `data-mount` path alias | soak e2e 2026-07-22 |
| Watchdog zombie-loop | soak e2e 2026-07-22 |
| `src/` TUI pollution ~35M tracked / now many staged deletes | FILE_SYSTEM_MAP + git status |
| Dirty tree: trading_bot + tests + scripts modified uncommitted | `git status` |
| Many closed programs (micro entry, multi-scale, H-1001) still present | PHASE_STATUS / decisions |
| 15+ worktrees under `../worktrees/` | host fs |
| `NEW_INSTANCE_STARTUP_PROMPT.md` stale (Jun integration lane) | file header |

---

## Agent roster

| ID | Domain | Output |
|----|--------|--------|
| **R0** | Orchestrator | this file |
| **R1** | Live soaks & economic path | `R1_live_soaks_economics.md` |
| **R2** | Git / worktree / pollution | `R2_git_worktree_pollution.md` |
| **R3** | Documentation conflicts & agent bootstrap | `R3_docs_agent_bootstrap.md` |
| **R4** | Config & experiment sprawl | `R4_config_experiment_sprawl.md` |
| **R5** | Product code architecture & dual paths | `R5_code_architecture.md` |
| **R6** | Tests, harness, verification culture | `R6_tests_verification.md` |
| **R7** | Ops, monitoring, mount/path resilience | `R7_ops_monitoring.md` |
| **R8** | Closed programs & research inventory | `R8_closed_programs_inventory.md` |
| **CONS** | Consolidation | `REPORT_CONSOLIDATED.md` |

---

## Deliverable format (every agent)

Write STE-aligned prose. Use this skeleton:

```markdown
# Rx — Title
**As of:** ISO-UTC
**Verdict:** healthy | degraded | broken | fragmented | n/a

## Scope
- What you checked

## Inventory (tables)
- Facts with paths

## Findings
### F-Rx-001 — short title
- **Severity:** P0 | P1 | P2 | info
- **Claim:** one sentence
- **Evidence:** path, command, metric, timestamp
- **Impact:** what fails or confuses agents
- **Action:** imperative steps for owner (do not execute restarts)

## Cross-links
- Related agent IDs

## Open questions
- Unknowns
```

---

## Severity guide

| Sev | Meaning |
|-----|---------|
| **P0** | Live economics untrusted, or process safety broken, or SOT identity wrong |
| **P1** | Agents/humans will take wrong action; major fragmentation; measurement gap |
| **P2** | Debt that slows work; cleanup when owner has bandwidth |
| **info** | Map fact only |

---

## Exit criteria

1. R1–R8 files exist with evidence.
2. CONS ranks P0/P1/P2 and names a **first defrag slice**.
3. RESEARCH_LOG has campaign open/close entry.
4. No agent restarted soaks or edited live economic config.
