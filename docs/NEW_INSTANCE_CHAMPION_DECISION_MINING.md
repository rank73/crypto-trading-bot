# New Instance Startup — Champion Decision Mining (P1–P5)

**Paste the block at the bottom into a new Grok Build session.**  
**Mission:** Systematic mining of Champion soak logs. Not a soak E2E audit. Not strategy redesign.

| | |
|--|--|
| **Updated** | 2026-07-23 |
| **Repo** | `.` |
| **Branch** | `champion/soak` |
| **Agent rules** | Root `AGENTS.md` |
| **Plan** | `docs/plans/CHAMPION_DECISION_MINING_PLAN.md` |

---

## Read order (first 10 minutes)

1. `AGENTS.md` (this mission)  
2. `docs/plans/CHAMPION_DECISION_MINING_PLAN.md`  
3. `PHASE_STATUS.md`  
4. Last 3 entries in `RESEARCH_LOG.md`  
5. `docs/decisions/CHAMPION_PROGRAM_SPINE.md` (economic identity only)  
6. Optional map: `docs/architecture/APP_ARCHITECTURE.html`  

**Do not** use `NEW_INSTANCE_STARTUP_PROMPT.md` (SUPERSEDED — June integration lane).  
**Do not** use soak-audit campaign folders as the mission — they are evidence seeds only.

---

## Live identity (fixed)

| Item | Value |
|------|--------|
| Config | `experiments/configs/paper_stoch_minimal_v1_bc72h_progress_soak_dynamic_guards.yaml` |
| Arm | `champion_bc72h_progress_dynamic` |
| Ledger | `logs/paper_status/ledger/champion_*` |
| Artifacts | `logs/champion_decision_mining/` |
| Trail | OFF |
| Sacred | Comparator only |

---

## Phase you execute

| If PHASE_STATUS says | You do |
|----------------------|--------|
| P1 not done | **P1 integrity scoreboard only** |
| P1 done, P2 not | **P2 chop decision graph** |
| P2 done, P3 not | **P3 regime birth audit** |
| P3 done, P4 not | **P4 path labels** |
| P1–P4 done | **P5 policy options memo** (no deploy) |

Default if unclear: **start or finish P1**.

---

## Hard rules

- No soak restart without owner order.  
- No global conf raise.  
- No P5 deploy without owner.  
- No edge claims from trail/purge/manual/void/slot_release.  
- STE L1+L2 on new prose.  
- Evidence: paths, n, timestamps, runnable commands.

---

## Known facts (seed — re-verify)

- ~40 closes historically: only ~3 canonical TP; heavy trail/purge/slot contamination.  
- Live signals almost all `bear_trend`; H1 PnL was mostly `low_vol_ranging`.  
- Inconsistencies dominated by `bear_chop_stoch_only_vote`.  
- Product deploy `ad644c4` live; trail OFF; structure_tp extended_only.

Re-verify every session from ledger + status.

---

## Session exit checklist

- [ ] Artifacts under `logs/champion_decision_mining/`  
- [ ] RESEARCH_LOG entry  
- [ ] PHASE_STATUS updated if phase completed  
- [ ] Next action is one clear command or phase step  

---

## Paste block (new Grok session)

```
Working directory: .
Branch: champion/soak

Mission: Champion Decision Mining P1–P5 (systematic log mining).
Read in order:
1) AGENTS.md
2) docs/plans/CHAMPION_DECISION_MINING_PLAN.md
3) PHASE_STATUS.md
4) last 3 RESEARCH_LOG entries
5) docs/decisions/CHAMPION_PROGRAM_SPINE.md (identity only)

Rules: STE L1+L2 on new prose. No soak restart without owner order.
No global conf raise. No strategy policy deploy before P5 + owner order.
No edge claims from contaminated exits (trail/purge/manual/void/slot_release).
Canonical edge exits only: take_profit, stop_loss, max_hold.

Artifact root: logs/champion_decision_mining/
If phase unclear, execute Phase 1 integrity scoreboard first.

Start: git status -sb; confirm champion status age + exit_reason_counts;
then implement or refresh the current phase deliverables and log the session.
```
