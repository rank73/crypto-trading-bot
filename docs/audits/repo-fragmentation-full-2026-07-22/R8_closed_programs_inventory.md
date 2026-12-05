# R8 — Closed Programs & Research Inventory

**As of:** 2026-07-22T21:50Z  
**Verdict:** **fragmented**  
**Agent:** R8  
**Scope:** Closed, parked, active, and unknown research programs that still occupy tree, worktrees, agent rules, configs, scripts, and `logs/`. Read-only inventory. No files moved.

---

## Scope

Checked:

- Campaign brief: `docs/audits/repo-fragmentation-full-2026-07-22/00_ORCHESTRATOR.md`
- Decisions: `docs/decisions/*FINAL*.md`, `H-1001_CLOSED.md`, `INTEGRITY_FREEZE.md`, `CHAMPION_PROGRAM_SPINE.md`
- Status pointers: root `PHASE_STATUS.md`, `logs/*/PHASE_STATUS.md`, `multi_scale_path_research/AGENTS.md`
- Charters: `docs/charters/`, `docs/worktrees/*`
- Experiments: `experiments/` (+ configs)
- Residue dirs: `archive/`, `diagnostic-team/`, `lessons/`, `memory/`
- Bootstrap risk: root `AGENTS.md`, `NEW_INSTANCE_STARTUP_PROMPT.md`, `PRODUCTION.md`
- Host worktrees under `../worktrees/`
- Log dir sizes (`du -sh logs/*/`)

Live process truth for parallel soaks is **seeded** from soak e2e S4 (2026-07-19) and root `AGENTS.md`. R8 does **not** re-prove PIDs; R1 owns live soak economics.

---

## Summary counts

| Status | Count (named programs below) |
|--------|-----------------------------:|
| **ACTIVE** | **8** |
| **CLOSED** | **7** |
| **PARKED** | **4** (threads inside closed programs + hybrid era) |
| **UNKNOWN** | **5** (stale charters / worktrees without FINAL) |

**Top risks (short):**

1. **Stale ACTIVE labels** on closed Multi-Scale / Micro Entry paths (agents can resume wrong mission).  
2. **Bootstrap docs** (`NEW_INSTANCE_STARTUP_PROMPT.md`, `PRODUCTION.md`, worktree `AGENTS.md`) still sell **June hybrid / integration lane** as production.  
3. **Launchable closed configs** sit next to Champion yaml (`micro_entry_*`, `H-1001_*`, E1–E3 trail arms).  
4. **~1.3G+ closed-era log bulk** under `logs/` (simplification, paper_rich, baselines) without archive layout.  
5. **Worktree AGENTS** for CapV2/RTHI/GRC/breakout still copy **PRODUCTION hybrid** rules, not program close/status.

---

## Inventory (programs)

Status values: **ACTIVE** | **CLOSED** | **PARKED** | **UNKNOWN**.

| Program | Status | Role | Status evidence | Primary paths (do not move) |
|---------|--------|------|-----------------|-----------------------------|
| **Champion soak** | **ACTIVE** | Sole live economic SOT | `docs/decisions/CHAMPION_PROGRAM_SPINE.md` Status ACTIVE; root `AGENTS.md`; config + status live | `experiments/configs/paper_stoch_minimal_v1_bc72h_progress_soak_dynamic_guards.yaml`; `logs/paper_status/champion_status.json`; arm `champion_bc72h_progress_dynamic` |
| **Sacred** (`max_volume`) | **ACTIVE** | Multi-market **comparator only** | Spine priority 2; `launch_d1_soak.sh` SACRED_CFG; status/pid present | `experiments/configs/max_volume.yaml`; `logs/paper_status/sacred_status.json`; exporter `:9101` arm=sacred |
| **Capacity V2** | **ACTIVE** (research soak) | Micro 15m capacity experiment | Soak e2e S4 inventory; worktree + yaml | Worktree `champion-scalp-1m`; `paper_stoch_minimal_v1_micro_15m_capacity_v2.yaml`; exporter `:9103` |
| **GRC bear spot** | **ACTIVE** (research soak) | GRC structure research | `docs/worktrees/GRC_BEAR_SPOT_WORKTREE.md`; S4 | Worktree `grc-bear-spot`; `:9104` |
| **RTHI / opportunity perception** | **ACTIVE** (research) | Witness / perception; not economic peer | Spine “Not Champion”; RTHI charters; S4 witness | Worktree `opportunity-perception-rthi`; branch `research/rthi-batch-corpus`; `:9102` |
| **Volume spike prediction** | **ACTIVE** (research) | Successor to breakout | Pointer “Active research division from 2026-07-14”; charter Phase 0 | Worktree `volume-spike-prediction-v1`; `docs/worktrees/VOLUME_SPIKE_PREDICTION_POINTER.md` |
| **learn-trade-btc** | **ACTIVE** (offline research) | Isolated edge discovery; engine dark | Worktree `MISSION.md` Status ACTIVE 2026-07-18 | Worktree `learn-trade-btc`; pointer `experiments/LEARN_TRADE_BTC_WORKTREE.md` |
| **STE writing standard** | **ACTIVE** (process) | Forward writing rule from 2026-07-22 | `docs/standards/ASD_STE100_WRITING_STANDARD.md`; `STE100_WRITING_FORWARD.md` | docs only |
| **H-1001** | **CLOSED** | Offline integrity vessel; KILL for promotion | `docs/decisions/H-1001_CLOSED.md` | Frozen yaml `experiments/configs/H-1001_integrity_frozen_stoch_minimal.yaml`; `logs/H-1001_validation_20260715/` (~1.1M); integrity **code retained** |
| **Integrity Freeze campaign** | **CLOSED** (code stays) | Measurement hygiene delivered 2026-07-15 | `INTEGRITY_FREEZE.md` + H-1001 close amendment | Code in `trading_bot/measurement_integrity.py`, trail default OFF, tests |
| **Micro Entry Research** | **CLOSED** (threads PARK/KILL) | Entry-only PARK; soft-trail KILL; Phase 4 blocked | `docs/decisions/MICRO_ENTRY_RESEARCH_FINAL.md`; `logs/micro_entry_research/PHASE_STATUS.md` | Charter `docs/charters/AGENTS_MICRO_ENTRY_RESEARCH.md`; configs `micro_entry_*` + E1–E3 yamls; `logs/micro_entry_research/` (~15M) |
| **Multi-Scale Path Research** | **CLOSED** (G9 kill) | P0–P3 done; P4/soak blocked | `docs/decisions/MULTI_SCALE_PATH_RESEARCH_FINAL.md`; `logs/multi_scale_path_research/PHASE_STATUS.md`; `multi_scale_path_research/AGENTS.md` | Scripts `scripts/mspr_phase*.py`; `logs/multi_scale_path_research/` (~11M); root `PHASE_STATUS.md` (see F-R8-001) |
| **Breakout dual-TF** | **CLOSED** | Archived 2026-07-14; successor volume-spike | `docs/worktrees/BREAKOUT_MOMENTUM_POINTER.md`; worktree `ARCHIVED_2026-07-14.md` | Worktree `breakout-momentum-v1`; setup `scripts/setup_breakout_momentum_worktree.sh`; `:9105` expected down |
| **champion-scalp-1m (1m primary product)** | **PARKED / absorbed** | Phase 0 charter still “active”; live arm is CapV2 15m capacity, not pure 1m scalp promote | Charter `docs/worktrees/CHAMPION_SCALP_1M_CHARTER.md` Phase 0; design draft; CapV2 yaml in same worktree | Worktree `champion-scalp-1m`; main-tree `experiments/champion-scalp-1m/` (~17M harness residue) |
| **Hybrid volume + IL research era** | **PARKED** (historical) | June 2026 hybrid frontier; not Champion SOT | Handovers 2026-06-01…05; `PRODUCTION.md` still claims “Active Frontier” (stale) | `docs/handover/HYBRID_*`; `docs/plans/HYBRID_*`; `experiments/configs/hybrid.yaml`; `max_volume_layer*.yaml`; large `logs/paper_rich`, `logs/simplification` |
| **Simplification S1–S6 trial** | **CLOSED** (delivered Champion path) | Ablation that selected stoch-minimal vessel | Inventory + `logs/simplification/` (~613M); configs `simplification_s*.yaml` | Historical only; do not relaunch as live program |
| **Trail ablation (research bulk)** | **CLOSED** / residual | Soft-trail grids; Micro Entry KILL restates | `logs/trail_ablation/` (~16M); Micro Entry FINAL “Do not” | Keep as negative evidence only |
| **Diagnostic team** | **UNKNOWN** | Charter Status Active (2026-07-03); no FINAL | `diagnostic-team/CHARTER.md` | `diagnostic-team/` (~ reports + scripts) |
| **next-champion-research worktree** | **UNKNOWN** | Bootstrap still points here as research lane | `NEW_INSTANCE_STARTUP_PROMPT.md` | `../worktrees/.../next-champion-research` |
| **phi-shift / RAE / upstream worktrees** | **UNKNOWN** | Host dirs exist; no in-tree FINAL inventory | `ls ../worktrees/` | `phi-shift-*`, `regime-adaptive-ensemble-dynamic`, `stoch-upstream-*` |
| **memory/ + lessons/** | **UNKNOWN** (archive-like) | May–Jun agent memory; not living SOT | File dates 2026-05–06 | `memory/` (~500K + large philosophy log); `lessons/guardian/` |
| **archive/** | **CLOSED residue** | Already archived slices | Dir layout | `archive/complex-matrix-2026-06-15` (~3M); `archive/empirical_intelligence_tables` (~3M); `archive/agent-instructions` |

### Required-list cross-check

| Named in mission | Covered | Status here |
|------------------|---------|-------------|
| Champion soak | yes | ACTIVE |
| Sacred | yes | ACTIVE (comparator) |
| H-1001 | yes | CLOSED |
| Micro Entry | yes | CLOSED (+ PARK/KILL threads) |
| Multi-Scale Path | yes | CLOSED |
| RTHI | yes | ACTIVE research |
| Capacity | yes | ACTIVE research soak (CapV2) |
| GRC | yes | ACTIVE research soak |
| learn-trade-btc | yes | ACTIVE offline research |
| champion-scalp-1m | yes | PARKED / CapV2 host |
| volume-spike | yes | ACTIVE research |
| breakout | yes | CLOSED |
| hybrid research | yes | PARKED / historical |

---

## Thread dispositions (inside closed programs)

| Parent | Thread | Disposition | Evidence |
|--------|--------|-------------|----------|
| Micro Entry | Entry-only F2–F4 / playbook | **PARK** — do not promote | `MICRO_ENTRY_RESEARCH_FINAL.md` |
| Micro Entry | Soft-trail E1/E2/E3 on C0 | **KILL** | same + Phase 3b-2 M5 |
| Micro Entry | Phase 4 paper soak | **BLOCKED** | same |
| Multi-Scale | H1–H6 close rules | **FAIL all** · program kill G9 | `MULTI_SCALE_PATH_RESEARCH_FINAL.md` |
| Multi-Scale | P4 / `mspr_*` soak | **BLOCKED** | same |
| H-1001 | Promotion | **KILL** | `H-1001_CLOSED.md` / `H-1001_VALIDATION.md` |
| Breakout | Dual-TF paper | **CLOSED** · stopped | `ARCHIVED_2026-07-14.md` |

---

## ACTIVE-looking residue that can mislead agents

| Residue | Looks like | True status | Risk |
|---------|------------|-------------|------|
| Root `PHASE_STATUS.md` field **“Active program”** = `multi_scale_path_research` | Live mission | Body says PROGRAM FINAL / closed | Agent loads Multi-Scale as current work |
| `docs/charters/AGENTS_MULTI_SCALE_PATH_RESEARCH.md` footer **Status: ACTIVE — P3 authorized** | Live charter | FINAL closed 2026-07-16 | Reopen P3/P4 by mistake |
| `docs/charters/AGENTS_MICRO_ENTRY_RESEARCH.md` long mission body | Live program | Footer CLOSED; FINAL exists | Skip footer → resume Phase 4 |
| `docs/plans/MICRO_ENTRY_FORWARD_PATH_LABELLER.md` **Status: ACTIVE** | Live plan | Parent program CLOSED | Label work continues under dead charter |
| `docs/worktrees/CHAMPION_SCALP_1M_CHARTER.md` **Phase 0 active** | Fresh experiment | CapV2 soak already using worktree; 1m scalp not promoted | Confuse CapV2 with Phase 0 scalp |
| `diagnostic-team/CHARTER.md` **Status: Active** | Standing team | No campaign link to Champion spine | Parallel “truth” without owner |
| `NEW_INSTANCE_STARTUP_PROMPT.md` (2026-06-25) | Bootstrap SOT | Branch `integration/…`, champion **v0**, D2 gate | Wrong branch, wrong yaml, wrong program |
| `PRODUCTION.md` (2026-06-02) **Active Frontier** hybrid | Production baseline | Champion is S4 stoch path; IL off on soak | Agents enable hybrid stack as “current best” |
| Worktree `AGENTS.md` (CapV2, RTHI, GRC, breakout, volume-spike) | Hybrid PRODUCTION rules | Stale copy of old root AGENTS | Research arms bootstrap to hybrid, not spine |
| `experiments/configs/paper_stoch_minimal_v1_micro_entry_*` (8 yamls) | Paper soak configs | Phase 4 **blocked** | `CHAMPION_CFG=…` override or ad-hoc main.py |
| `experiments/configs/H-1001_integrity_frozen_stoch_minimal.yaml` | Live freeze identity | Vessel only; closed | Replace Champion identity |
| Scripts `scripts/mspr_phase*.py`, `entry_locked_pure_exit.py`, `build_micro_entry_buckets.py` | Runnable research | Closed programs; artifacts only | Re-run matrices → new “evidence” without charter |
| `scripts/setup_breakout_momentum_worktree.sh` | Fresh setup | Breakout CLOSED | Recreate dead division |
| `multi_scale_path_research/AGENTS.md` | Correctly CLOSED | OK pointer | Prefer this over root PHASE_STATUS wording |

---

## Log directories (closed / research bulk)

`logs/` total ~**2.9G**. Top buckets:

| Path | Size | Belongs to | Suggested class |
|------|-----:|------------|-----------------|
| `logs/paper_status/` | **1.3G** | Champion + Sacred **live** ops + ledgers | **KEEP hot** |
| `logs/simplification/` | **613M** | S1–S6 simplification trial (CLOSED) | cold archive |
| `logs/paper_rich/` | **492M** | Hybrid / paper rich observability era | cold archive (or split live arm subdirs if still written) |
| `logs/per_candle_baselines/` | **121M** | Volume / rich baseline era | cold archive |
| `logs/rich_historical/` (+ year slices) | **~45M+** | Hybrid historical rich runs | cold archive |
| `logs/trail_ablation/` | **16M** | Trail research (killed on C0) | cold archive |
| `logs/micro_entry_research/` | **15M** | Micro Entry CLOSED | freeze under closed program |
| `logs/multi_scale_path_research/` | **11M** | Multi-Scale CLOSED | freeze under closed program |
| `logs/empirical_intelligence_tables/` | **11M** | Hybrid IL tables era | cold archive |
| `logs/research_mission_20260715/` | **6.1M** | Integrity / research mission day | cold archive |
| `logs/H-1001_validation_20260715/` | **1.1M** | H-1001 CLOSED | freeze under closed program |
| `logs/hyp1_evals/` | **80K** | Early H1 evals | cold archive |
| Loose files at `logs/*` root | many (~1200 files) | Year baselines, revals, ensemble | cold archive / flatten |

**Live-adjacent status files** (not closed): `champion_status.json`, `sacred_status.json`, pid files for champion/sacred/watchdog/exporter (dates show ongoing ops).

**Note:** Size of `paper_status` includes live ledgers. Do not archive without owner freeze of soak identity.

---

## Configs still in tree that encode closed programs

| Pattern | Count / examples | Status |
|---------|------------------|--------|
| `H-1001_*.yaml` | 1 | CLOSED vessel |
| `paper_stoch_minimal_v1_micro_entry_*` | 8 (playbook knobs + E1–E3) | Phase 4 blocked |
| `micro_entry_playbook_v1.yaml` | 1 | PARK |
| `simplification_s1`…`s6` | 6 | CLOSED trial |
| `hybrid.yaml`, `max_volume_layer*.yaml` | several | Historical hybrid |
| `ablation_*` | many (~20+) | Ablation residue |
| Research-named under `experiments/configs/research/` | 4 | Research lane copies |

Champion SOT remains the single bc72h progress dynamic yaml. Sacred remains `max_volume.yaml`.

---

## Scripts that can revive closed work by mistake

| Script | Program | Safe use |
|--------|---------|----------|
| `scripts/mspr_phase1_path_phenomenology.py` | Multi-Scale | Read-only re-run for audit only; no P4 |
| `scripts/mspr_phase2_architecture_matrix.py` | Multi-Scale | same |
| `scripts/mspr_phase3_hypothesis_matrix.py` | Multi-Scale | same — all cells dual-window red |
| `scripts/entry_locked_pure_exit.py` | Micro Entry | Negative-evidence only |
| `scripts/build_micro_entry_buckets.py` | Micro Entry | same |
| `scripts/label_forward_path_micro.py` | Micro Entry | same |
| `scripts/setup_breakout_momentum_worktree.sh` | Breakout CLOSED | **Do not run** for new work |
| `scripts/setup_champion_scalp_1m_worktree.sh` | Scalp / CapV2 | Worktree already exists |
| `scripts/setup_volume_spike_prediction_worktree.sh` | Volume spike ACTIVE | OK if intentional |
| `scripts/setup_grc_bear_spot_worktree.sh` | GRC ACTIVE | OK if intentional |
| `scripts/setup_opportunity_perception_worktree.sh` | RTHI ACTIVE | OK if intentional |
| `scripts/launch_d1_soak.sh` | Champion + Sacred | **Correct** live launcher — keep |

---

## Recommended archive layout (do **not** move files yet)

Proposed **logical** layout for a later owner-approved defrag. Paths below are targets, not executed moves.

```text
archive/programs/
  H-1001/
    decisions/          # copy or git-mv of H-1001_*.md + INTEGRITY_FREEZE link note
    configs/            # H-1001_integrity_frozen_stoch_minimal.yaml
    logs/               # from logs/H-1001_validation_20260715/
  micro_entry/
    decisions/          # MICRO_ENTRY_* FINAL + M5 memos
    charters/           # AGENTS_MICRO_ENTRY_RESEARCH.md (stamp CLOSED at top)
    configs/            # micro_entry_* + E1–E3 paper yamls
    scripts/            # entry_locked_*, build_micro_*, label_forward_path_micro.py
    logs/               # logs/micro_entry_research/
  multi_scale_path/
    decisions/          # MULTI_SCALE_PATH_* FINAL + P* M5
    charters/
    scripts/            # mspr_phase*.py + tests pointer
    logs/               # logs/multi_scale_path_research/
    tree/               # multi_scale_path_research/ dir
  breakout_dual_tf/
    pointers/           # BREAKOUT_MOMENTUM_POINTER.md
    note/               # ARCHIVED_2026-07-14.md reference (worktree stays)
  hybrid_era_2026_06/
    handovers/          # HYBRID_RESEARCH_HANDOVER_*
    plans/              # HYBRID_VOLUME_*
    configs/            # hybrid.yaml, max_volume_layer*, simplification_s*
    logs/               # simplification/, paper_rich/ (after soak-safe split), per_candle_*, rich_*
  trail_ablation/
    logs/               # trail_ablation/
  diagnostic_team/      # if owner retires diagnostic-team/
  memory_lessons/       # memory/, lessons/ when cold

archive/logs_loose/     # flatten root logs/*.log *.json year baselines after index
```

**Keep in hot tree:**

- Champion + Sacred configs, status, ledgers  
- Spine + root `AGENTS.md` (audit/campaign current)  
- Measurement integrity code + tests  
- Active research worktrees (RTHI, CapV2, GRC, volume-spike, learn-trade-btc) — not “deleted,” only clearly labeled  
- CLOSED stamp files **at program root** (short AGENTS pointer only)

**Pointer rule after archive:** each closed program leaves a 20-line `docs/programs/<name>_CLOSED.md` with status, FINAL path, and “do not launch” list.

---

## Findings

### F-R8-001 — Root PHASE_STATUS still labels Multi-Scale as “Active program”

- **Severity:** P1  
- **Claim:** Root `PHASE_STATUS.md` uses field **Active program** = `multi_scale_path_research` while the same file and FINAL declare program closed.  
- **Evidence:** `PHASE_STATUS.md` lines: Active program + PROGRAM FINAL / G9 kill; FINAL at `docs/decisions/MULTI_SCALE_PATH_RESEARCH_FINAL.md`; correct pointer `multi_scale_path_research/AGENTS.md` says CLOSED.  
- **Impact:** Session bootstrap that reads `PHASE_STATUS.md` first resumes a killed program.  
- **Action:** Rename field to **Last closed program** or replace file with one-line redirect to FINAL. Do not delete FINAL.

### F-R8-002 — Micro Entry and Multi-Scale charters retain ACTIVE-looking mission text

- **Severity:** P1  
- **Claim:** Long charters still read as live missions; CLOSED is only a footer or separate FINAL.  
- **Evidence:** `docs/charters/AGENTS_MICRO_ENTRY_RESEARCH.md` mission + phases; CLOSED only near end. `docs/charters/AGENTS_MULTI_SCALE_PATH_RESEARCH.md` footer “Status: ACTIVE — P3 frozen…”. Labeller plan `docs/plans/MICRO_ENTRY_FORWARD_PATH_LABELLER.md` Status ACTIVE.  
- **Impact:** Agent follows charter body → Phase 4 / P4 soak or trail grid on Champion stack.  
- **Action:** Add **CLOSED banner as first heading** in both charters; set labeller plan Status to HISTORICAL; point to FINAL only.

### F-R8-003 — Bootstrap docs sell closed or superseded programs as production

- **Severity:** P1  
- **Claim:** `NEW_INSTANCE_STARTUP_PROMPT.md` and `PRODUCTION.md` describe integration lane + hybrid IL frontier, not Champion soak SOT.  
- **Evidence:** Startup prompt Last updated 2026-06-25; branch `integration/transition-post-batch2`; champion yaml **v0**; research lane `next-champion-research`. `PRODUCTION.md` “Current Best Validated State (June 2026 Hybrid Research — Active Frontier)” with IL + max_volume_layer as core. Spine + root AGENTS disagree (Champion SOT, IL off on soak).  
- **Impact:** New sessions edit wrong branch/yaml and treat hybrid as economic truth. Cross-link **R3** (docs / agent bootstrap).  
- **Action:** Retire or stamp SUPERSEDED on both files; one-line redirect to spine + root AGENTS. R3 owns full bootstrap map.

### F-R8-004 — Closed program paper yamls sit next to live Champion config

- **Severity:** P1  
- **Claim:** Blocked Micro Entry and closed H-1001 configs remain launch-shaped next to SOT yaml.  
- **Evidence:** `experiments/configs/paper_stoch_minimal_v1_micro_entry_*.yaml` (8 files); `H-1001_integrity_frozen_stoch_minimal.yaml`; FINAL “Do not launch Phase 4”; H-1001_CLOSED “do not replace champion YAML”.  
- **Impact:** Env override `CHAMPION_CFG=…` or ad-hoc `main.py --config` starts killed policy as “champion.”  
- **Action:** Move under `experiments/configs/archive/closed/` **after** owner order; or prefix `CLOSED_` and deny-list in `launch_d1_soak.sh`.

### F-R8-005 — Research scripts for closed programs remain first-class in `scripts/`

- **Severity:** P2  
- **Claim:** MSPR and Micro Entry runners look like normal tooling.  
- **Evidence:** `scripts/mspr_phase{1,2,3}_*.py`, `entry_locked_pure_exit.py`, `build_micro_entry_buckets.py`, `label_forward_path_micro.py`. FINALs say research-only / no P4.  
- **Impact:** Agent re-runs matrices and treats new JSON as open program progress.  
- **Action:** Add header comment `PROGRAM CLOSED — see FINAL`; optional move to `scripts/archive/closed_programs/`.

### F-R8-006 — Worktree AGENTS.md files still describe hybrid PRODUCTION baseline

- **Severity:** P1  
- **Claim:** CapV2, RTHI, GRC, breakout, volume-spike worktrees open with old hybrid AGENTS, not program status.  
- **Evidence:** Head of each worktree `AGENTS.md` cites PRODUCTION.md hybrid “current best”; learn-trade-btc worktree is the exception (isolated mission). Breakout worktree still has hybrid AGENTS despite CLOSED archive marker.  
- **Impact:** Research soaks get wrong economic hierarchy and may treat hybrid stack as promote path.  
- **Action:** Per worktree: short AGENTS pointer (purpose + CLOSED/ACTIVE + “Champion SOT is main tree only”).

### F-R8-007 — ~1.3G closed-era logs mix with live paper_status in one tree

- **Severity:** P2  
- **Claim:** Closed research log bulk dominates disk next to live status without index.  
- **Evidence:** `du`: simplification 613M, paper_rich 492M, per_candle 121M, trail_ablation 16M, micro 15M, mspr 11M, H-1001 1.1M; loose `logs/` root ~1200 files. Live `paper_status` 1.3G.  
- **Impact:** Slow audits; agents confuse historical rich/simpl logs with live economics.  
- **Action:** Owner-approved cold archive per recommended layout; keep ledger/status hot; write `logs/README.md` index (status → program).

### F-R8-008 — champion-scalp-1m charter status conflicts with CapV2 live use

- **Severity:** P2  
- **Claim:** Charter says Phase 0 active (no soak); same worktree hosts Capacity V2 research soak.  
- **Evidence:** `CHAMPION_SCALP_1M_CHARTER.md` Phase 0; CapV2 yaml + S4 process inventory on that worktree; main-tree `experiments/champion-scalp-1m/phase1_harness/` residue.  
- **Impact:** Agents launch pure 1m scalp soak or treat CapV2 as Phase 0 incomplete.  
- **Action:** Split or stamp: “1m scalp product PARKED; worktree hosts CapV2 research soak only.”

### F-R8-009 — Hybrid research still marketed as “Active Direction” in plans

- **Severity:** P2  
- **Claim:** Hybrid executive plan Status Active Direction (2026-06-01) with no close stamp.  
- **Evidence:** `docs/plans/HYBRID_VOLUME_INTELLIGENCE_EXECUTIVE.md`; handovers through 2026-06-05 “Next high priority” paper/live hybrid; spine now Champion SOT without IL.  
- **Impact:** Agents reopen IL/volume factory as default discovery path.  
- **Action:** Stamp HISTORICAL; point to simplification → Champion lineage and spine.

### F-R8-010 — Breakout setup script and Prometheus :9105 remain after CLOSED

- **Severity:** info  
- **Claim:** Closed breakout still has setup script and monitoring slot.  
- **Evidence:** `scripts/setup_breakout_momentum_worktree.sh`; S4 `:9105` expected down; pointer CLOSED.  
- **Impact:** Low if agents read pointer; residual scrape noise.  
- **Action:** Comment setup script CLOSED; leave :9105 in Prometheus with explicit DOWN-expected note (R7).

### F-R8-011 — diagnostic-team and memory/ are orphan “Active” / undated SOT

- **Severity:** P2  
- **Claim:** Independent diagnostic charter Active (2026-07-03) and large `memory/` corpus have no link to Champion spine or campaign exit.  
- **Evidence:** `diagnostic-team/CHARTER.md`; `memory/MEMORY.md`, `philosophy-guardian-log.md` (~270K); `lessons/guardian/`.  
- **Impact:** Second-opinion narratives without owner gate.  
- **Action:** Stamp PARKED or archive; require spine link for any “Active” team.

### F-R8-012 — Program count: more ACTIVE research arms than closed FINALs advertise

- **Severity:** info  
- **Claim:** Tree + host hold **8 ACTIVE** programs/soaks vs **7 CLOSED** with FINAL/archive stamps; agents see “everything is research.”  
- **Evidence:** Inventory table above; host worktree list ≥15 dirs.  
- **Impact:** Attention scatter; accidental economic peer treatment of CapV2/Sacred/RTHI.  
- **Action:** Maintain single `docs/programs/INVENTORY.md` (or this R8) as SOT for status; CONS backlog first defrag slice = bootstrap + CLOSED banners (with R3).

---

## Cross-links

| Agent | Link |
|-------|------|
| **R3** | Bootstrap conflicts: `NEW_INSTANCE_STARTUP_PROMPT.md`, `PRODUCTION.md`, worktree AGENTS, root AGENTS vs spine — F-R8-003, F-R8-006 |
| **R1** | Live soak purpose: Champion SOT vs Sacred comparator vs CapV2/GRC/RTHI research |
| **R2** | Worktree sprawl under `../worktrees/` |
| **R4** | Config sprawl: micro_entry_*, H-1001, hybrid, simplification next to SOT |
| **R6** | Closed-program tests (`test_mspr_*`) still in suite — keep as freeze contracts, not open mission |
| **R7** | Exporter ports 9102–9105 and breakout DOWN expectation |
| **CONS** | First defrag slice candidates: F-R8-001–004 + R3 bootstrap |

---

## Open questions

1. Is CapV2 still **intentionally** running, or only residual after scalp Phase 0? (R1 live check.)  
2. Should volume-spike remain ACTIVE if Phase 0 has no recent artifacts since 2026-07-14?  
3. Owner intent for `diagnostic-team/` and `next-champion-research` worktree: park or delete?  
4. Does `logs/paper_rich/champion*` still receive writes from live soak (split before archive)?  
5. Are phi-shift / RAE host worktrees abandoned (UNKNOWN)?

---

## Done criteria (R8)

| Criterion | Met |
|-----------|-----|
| Inventory table with ACTIVE/CLOSED/PARKED/UNKNOWN + evidence | **Yes** |
| Required programs listed | **Yes** |
| ACTIVE-looking closed residue documented | **Yes** |
| Log dirs + sizes | **Yes** |
| Recommended archive layout (no moves) | **Yes** |
| Cross-link R3 bootstrap | **Yes** (F-R8-003) |
| Findings F-R8-NNN STE-aligned | **Yes** (12 findings) |

**Counts for handoff:** **ACTIVE 8** · **CLOSED 7** · **PARKED 4** · **UNKNOWN 5**.  
**Top risks:** stale ACTIVE labels (Multi-Scale/Micro Entry), bootstrap hybrid/integration docs, launchable closed yamls beside Champion SOT.
