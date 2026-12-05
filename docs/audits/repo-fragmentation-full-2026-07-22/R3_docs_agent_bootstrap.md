# R3 — Documentation conflicts and agent bootstrap

**As of:** 2026-07-22 ~21:00 UTC  
**Verdict:** **fragmented**  
**Agent:** R3  
**Branch checked:** `champion/soak` (tracks `origin/champion/soak`)

---

## Scope

Read-only audit of **mission claims**, **bootstrap paths**, **stale identity**, and **STE wiring**.

Checked:

| Item | Path |
|------|------|
| Root agent rules | `AGENTS.md` |
| Economic spine | `docs/decisions/CHAMPION_PROGRAM_SPINE.md` |
| Root startup | `NEW_INSTANCE_STARTUP_PROMPT.md` |
| Nested startup | `docs/NEW_INSTANCE_STARTUP_PROMPT.md` |
| Onboarding | `docs/onboarding-prompt.md` |
| Handover | `docs/HANDOVER_TO_NEW_GROK_INSTANCE.md` |
| Team design | `docs/AGENT_TEAM_DESIGN.md` |
| Root phase pointer | `PHASE_STATUS.md` |
| Program phase files | `logs/multi_scale_path_research/PHASE_STATUS.md`, `logs/micro_entry_research/PHASE_STATUS.md` |
| Charters | `docs/charters/*`, `multi_scale_path_research/AGENTS.md` |
| STE | `docs/standards/ASD_STE100_WRITING_STANDARD.md`, `docs/decisions/STE100_WRITING_FORWARD.md`, `.grok/skills/ste-writing/SKILL.md` |
| Stale “living” ops | `PRODUCTION.md`, `tasks/todo.md`, `tasks/paper-live-integration-todo.md`, `tasks/paper-soak-summary.md`, `tasks/d2-segmented-gate.md`, `tasks/champion-config-inventory.md` |
| Closed finals | `docs/decisions/*FINAL.md`, `H-1001_CLOSED.md` |
| Campaign brief | `docs/audits/repo-fragmentation-full-2026-07-22/00_ORCHESTRATOR.md` |

Not executed: soak restarts, config edits, doc mass rewrite (this file only).

---

## Inventory

### A. Documents that claim an active mission (conflict map)

| Rank | Document | Claims to be | Mission / identity it states | Age / note |
|-----:|----------|--------------|------------------------------|------------|
| **1 (intended)** | `docs/decisions/CHAMPION_PROGRAM_SPINE.md` | **Read this first** · **ACTIVE** · living economic program | Champion soak = sole live economic SOT · branch `champion/soak` · config `…dynamic_guards.yaml` · arm `champion_bc72h_progress_dynamic` | 2026-07-16 · **economic truth** |
| **2 (checkout rules)** | `AGENTS.md` | **This checkout’s primary agent rules for the current campaign** | **Champion Soak E2E audit** (2026-07-19) · campaign home `docs/audits/champion-soak-e2e-2026-07-19/` · identity matches spine · STE bound | 2026-07-22 mtime · **ops/audit mission**, not economic redesign |
| **3 (false bootstrap)** | `NEW_INSTANCE_STARTUP_PROMPT.md` | Dual-lane bootstrap · paste prompts for new sessions | Branch **`integration/transition-post-batch2`** · champion **`paper_stoch_minimal_v0.yaml`** · Gate D2 ~33h/168h · research worktree | **Last updated 2026-06-25** · **P0 misleading** |
| **4 (false bootstrap)** | `docs/NEW_INSTANCE_STARTUP_PROMPT.md` | **Primary quick-reference bootstrap** · living SOT = refinement PLAN | June refinement / rich iter1 / weak-cell loop · not Champion soak | Pre-June-25 layer · **worse** than root NEW_INSTANCE |
| **5 (false bootstrap)** | `docs/onboarding-prompt.md` | Single reliable place for new sessions | **Phase 0** paper/live · `tasks/paper-live-integration-todo.md` = **main source of truth** | Stale; root NEW_INSTANCE itself labels this archaeology |
| **6 (false bootstrap)** | `docs/HANDOVER_TO_NEW_GROK_INSTANCE.md` | “Current onboarding” after supersede note | Points to **wrong path** `docs/NEW_INSTANCE…` + paper-live Phase 5 | June 2026 · path may not exist in this checkout |
| **7 (false bootstrap)** | `docs/AGENT_TEAM_DESIGN.md` | **Living reference for new Grok instances** | Hybrid rich-IL philosophy shift · Jun 2026 team blueprint | 2026-06 · IL ON narrative conflicts with Champion IL OFF |
| **8 (phase label)** | `PHASE_STATUS.md` (root) | Mission pointer | **Active program** = `multi_scale_path_research` · also **PROGRAM FINAL** | 2026-07-16 · label **Active** vs body **FINAL** |
| **9 (charter body)** | `docs/charters/AGENTS_MICRO_ENTRY_RESEARCH.md` | Mission charter (does not replace root AGENTS) | Full open-mission language · end-state playbook + phases | Program **FINAL/PARK/KILL** elsewhere |
| **10 (charter body)** | `docs/charters/AGENTS_MULTI_SCALE_PATH_RESEARCH.md` | Mission charter for multi-scale path | Open P0–P1 framing in body · appendices say root AGENTS is mission SOT for P2/P3 | Closed via FINAL + `multi_scale_path_research/AGENTS.md` pointer |
| **11 (correct closed pointer)** | `multi_scale_path_research/AGENTS.md` | Program AGENTS pointer | **PROGRAM FINAL (CLOSED)** · points to FINAL | Good pattern |
| **12 (stale product)** | `PRODUCTION.md` | Current best validated state · **Active Frontier** | Rich IL + dyn ensemble **promote** · not Champion dynamic_guards | 2026-06-02/04 |
| **13 (stale tasks)** | `tasks/paper-live-integration-todo.md` | **Status: Active** · new session start here | Phase 5 live rollout · wrong NEW_INSTANCE path | June 2026 |
| **14 (stale gate)** | `tasks/paper-soak-summary.md` / `tasks/d2-segmented-gate.md` | Gate D living / D2 IN PROGRESS | D2 ~44h; champion yaml already dynamic_guards in soak summary; D2 hours stale vs multi-day Champion lineage | Gate narrative frozen ~2026-06-25 |
| **15 (campaign)** | This fragmentation campaign | `00_ORCHESTRATOR.md` | Repo defrag · not written into root `AGENTS.md` | 2026-07-22 |

**Economic SOT agreement (when spine/AGENTS are used):** Champion config, arm, status, ledger, trail OFF, 1m micro by design — **aligned** between spine and root `AGENTS.md`.

**Mission SOT disagreement:** Root `AGENTS.md` = soak E2E audit · root `PHASE_STATUS.md` = multi-scale “Active” · startups = Gate D / hybrid IL / Phase 0 · charters = open research · no single “what to do today” after economic identity.

### B. Stale branch names vs actual

| Source | Stated branch | Actual checkout |
|--------|---------------|-----------------|
| Live git | — | **`champion/soak`** → `origin/champion/soak` |
| Spine / AGENTS | `champion/soak` | Correct |
| `NEW_INSTANCE_STARTUP_PROMPT.md` | `integration/transition-post-batch2` | **Wrong for Champion** |
| Paste prompt (integration) | same | Wrong |
| Research paste | `research/next-champion-discovery` | May be dead worktree |
| RTHI / worktree docs | `integration/transition-post-batch2` base | Historical; spine: do **not** pull as Champion |
| `tasks/SIMPLIFICATION_TRIAL_PLAN.md` | `integration/transition-post-batch2` | Historical |

Spine already states: `origin/integration/transition-post-batch2` tracks **RTHI history**, not Champion updates.

### C. Stale Champion config names

| Source | Config named as Champion | Truth (spine / AGENTS) |
|--------|--------------------------|-------------------------|
| Spine / AGENTS / config inventory | `paper_stoch_minimal_v1_bc72h_progress_soak_dynamic_guards.yaml` | **Live** |
| Arm | `champion_bc72h_progress_dynamic` | **Live** |
| Root NEW_INSTANCE | `paper_stoch_minimal_v0.yaml` (S4 stoch-minimal) | **Stale** |
| NEW_INSTANCE paste / non-edit rule | Never edit `v0` | Protects wrong file; live is dynamic_guards |
| Harness repro in NEW_INSTANCE | `--config …/paper_stoch_minimal_v0.yaml` | Wrong live identity |
| PRODUCTION / hybrid handovers | rich ensemble / max_volume_layer / IL ON | Opposite of Champion (IL OFF) |
| Spine note | Live preset may be `stoch_rsi_ens` (Wave 1) | Inventory header still says preset `stoch_minimal` (2026-07-10) — **internal identity tension** |

### D. Multiple “source of truth” claims

| Claim domain | Competing SOTs |
|--------------|----------------|
| **Live economics** | Spine + AGENTS (correct) vs NEW_INSTANCE v0 / Gate D hours / PRODUCTION IL stack |
| **Day-to-day work** | onboarding + paper-live-todo “primary living task list” vs AGENTS campaign vs PHASE_STATUS multi-scale |
| **Bootstrap** | root NEW_INSTANCE vs `docs/NEW_INSTANCE…` vs onboarding vs HANDOVER vs AGENT_TEAM_DESIGN |
| **Research program active** | Root PHASE_STATUS “Active multi_scale” vs FINAL + closed pointer; micro-entry charter still open-toned |
| **Evidence history** | `docs/NEW_INSTANCE…` says STRATEGY_REFINEMENT PLAN is living SOT |
| **Mission window (charter appendices)** | Multi-scale charter claims root `AGENTS.md` as P2/P3 mission SOT — true only while multi-scale owned root AGENTS; **now false** (AGENTS is soak audit) |
| **Writing standard** | STE ACTIVE from 2026-07-22 in AGENTS + standard + skill; **absent** from all legacy bootstraps |

### E. STE wiring

| Location | STE present? |
|----------|--------------|
| `AGENTS.md` Writing standard section | **Yes** (L1+L2, links, skill path) |
| `docs/standards/ASD_STE100_WRITING_STANDARD.md` | **Yes** · ACTIVE 2026-07-22 |
| `docs/decisions/STE100_WRITING_FORWARD.md` | **Yes** · ACCEPTED |
| `.grok/skills/ste-writing/SKILL.md` | **Yes** · on-demand skill |
| `NEW_INSTANCE_STARTUP_PROMPT.md` | **No** |
| `docs/onboarding-prompt.md` | **No** |
| `PHASE_STATUS.md` | **No** |
| `docs/AGENT_TEAM_DESIGN.md` | **No** |
| Root `README.md` | **Missing** — no top-level map |

**Gap:** A new instance that never opens root `AGENTS.md` never sees STE. Skill load depends on skill discovery, not bootstrap mandate.

### F. Charters folder claim

| File | Surface claim | Ground truth |
|------|---------------|--------------|
| `docs/charters/AGENTS_MICRO_ENTRY_RESEARCH.md` | Active mission for micro entry discovery | **CLOSED** — `MICRO_ENTRY_RESEARCH_FINAL.md` + phase status FINAL |
| `docs/charters/AGENTS_MULTI_SCALE_PATH_RESEARCH.md` | Active multi-scale mission charter | **CLOSED** — `MULTI_SCALE_PATH_RESEARCH_FINAL.md` · G9 kill |
| `multi_scale_path_research/AGENTS.md` | CLOSED pointer | Correct |
| Learn-trade / LTB charter | Referenced in RESEARCH_LOG historically | **Not** under `docs/charters/` now |

Charters **do** say they do not replace root AGENTS for Champion SOT. They still read as open programs if opened first.

---

## Findings

### F-R3-001 — Root NEW_INSTANCE startup is a wrong-world bootstrap

- **Severity:** **P0**
- **Claim:** `NEW_INSTANCE_STARTUP_PROMPT.md` still defines the new-session world as Gate D on branch `integration/transition-post-batch2` with champion `paper_stoch_minimal_v0.yaml`.
- **Evidence:**
  - File header: **Last updated 2026-06-25**; **Primary branch** `integration/transition-post-batch2`.
  - §2 Champion = `experiments/configs/paper_stoch_minimal_v0.yaml`; D2 **~33h / 168h**.
  - Paste prompt: “Branch: integration/transition-post-batch2… Own: D2 soak to 168h… Do NOT edit paper_stoch_minimal_v0.yaml”.
  - Actual: `git branch` = **`champion/soak`**; spine/AGENTS config = **`…dynamic_guards.yaml`**; arm `champion_bc72h_progress_dynamic`; multi-day Champion lineage post-freeze tag `champion-soak-2026-07-16`.
- **Impact:** A new agent can target the wrong branch (RTHI-aligned history per spine), wrong yaml, wrong gate story, and wrong “do not edit” file.
- **Action:**
  1. Mark root `NEW_INSTANCE_STARTUP_PROMPT.md` **SUPERSEDED** in the first 10 lines.
  2. Point only to: spine → root `AGENTS.md` → live inventory commands.
  3. Do not keep dual-lane Gate D as default paste text without a red banner.

### F-R3-002 — Nested docs/NEW_INSTANCE is an older second false bootstrap

- **Severity:** **P0**
- **Claim:** `docs/NEW_INSTANCE_STARTUP_PROMPT.md` claims to be the primary bootstrap and sets STRATEGY_REFINEMENT_PLAN + rich iter1 as living work.
- **Evidence:** First lines: “primary quick-reference bootstrap”; living SOT = `STRATEGY_REFINEMENT_WORKTREE_PLAN.md`; configs `paper_richer_iter1.yaml` / ensemble rich; no Champion soak identity.
- **Impact:** Agents that follow `docs/` naming or HANDOVER “paste docs/NEW_INSTANCE…” enter the **pre-simplification** refinement theater.
- **Action:** Banner **HISTORICAL / DO NOT USE FOR BOOTSTRAP** at top; link to spine + AGENTS.

### F-R3-003 — If a new agent reads only NEW_INSTANCE, it takes harmful actions

- **Severity:** **P0**
- **Claim:** The exclusive NEW_INSTANCE path produces concrete wrong ops and research moves.
- **Evidence:** Wrong-action table (from root NEW_INSTANCE text + spine counter-facts):

| Wrong action | Why NEW_INSTANCE drives it | Correct (spine / AGENTS) |
|--------------|----------------------------|---------------------------|
| Work on / pull `integration/transition-post-batch2` | Primary branch + paste prompt | `champion/soak` only for Champion; integration tip is RTHI history |
| Treat `paper_stoch_minimal_v0.yaml` as live Champion | §2 + non-edit rules | `…dynamic_guards.yaml` |
| Launch Gate D2 as primary mission (`launch_d1_soak.sh`, 168h tally) | §6 + ownership paste | Audit / soak health; no silent restarts; Gate D is historical |
| Protect v0; edit or compare as if S4-only stoch is live | “Never in-place edit v0” | Live has dynamic guards, bear grafts, 1m micro — inventory required |
| Run H1 harness as live identity proof with v0 | §6 harness command | H1 is offline baseline; live arm differs |
| Open research worktree as peer “lane” without charter | Dual-lane table | Closed programs need FINAL read; new charter only |
| Ignore trail-off / contamination discipline | Not in NEW_INSTANCE | Trail OFF sentinel; sample hygiene bars |
| Assume IL/upstream/dyn ensemble are live product | AGENT_TEAM / PRODUCTION chain if followed next | Champion: IL + dynamic ensemble **OFF** |
| Never learn STE | Not mentioned | STE L1+L2 from 2026-07-22 |

- **Impact:** Identity pollution, wrong restarts, wrong edits, false edge claims, possible pull of non-Champion history.
- **Action:** Replace paste prompts with a 15-line pointer block (see § Recommended bootstrap hierarchy).

### F-R3-004 — Root PHASE_STATUS says multi-scale is Active and Final at once

- **Severity:** **P1**
- **Claim:** Root `PHASE_STATUS.md` mislabels the closed multi-scale program as the **Active program**.
- **Evidence:**
  - `| **Active program** | multi_scale_path_research |`
  - Same file: Phase **PROGRAM FINAL · G9 kill**; points to FINAL.
  - Canonical log phase file correctly says Mission SOT closed; root pointer still says Active.
- **Impact:** Agents that sort by root filenames treat multi-scale as today’s mission and reopen closed work.
- **Action:** Rename field to **Last closed program** or set **Active program: none (Champion soak ops / owner campaign only)**; link spine + AGENTS.

### F-R3-005 — Stacked “primary” docs: onboarding, paper-live todo, PRODUCTION, AGENT_TEAM

- **Severity:** **P1**
- **Claim:** Several June docs still claim living / active / primary status and point agents away from Champion identity.
- **Evidence:**
  - `docs/onboarding-prompt.md`: paper-live todo = **main source of truth**; **Phase 0**.
  - `tasks/paper-live-integration-todo.md`: **Status: Active**; points to missing `docs/NEW_INSTANCE…`.
  - `PRODUCTION.md`: hybrid IL **Active Frontier**; promote rich_* / dyn ensemble.
  - `docs/AGENT_TEAM_DESIGN.md`: living reference; rich IL hard-gate Guardian campaign.
  - Root NEW_INSTANCE §5 already calls onboarding **stale** — but onboarding still claims reliability.
- **Impact:** Session start thrash; agents “promote rich IL” against Champion freeze; wrong Phase language.
- **Action:** One-line **SUPERSEDED → spine + AGENTS** banners on each; no full rewrite required.

### F-R3-006 — Closed research charters still read as open missions

- **Severity:** **P1**
- **Claim:** `docs/charters/` holds full mission prose without a top-line CLOSED banner equal to the FINAL docs.
- **Evidence:**
  - Micro entry charter: full phases, success criteria, end-state playbook; FINAL says PARK/KILL/blocked Phase 4.
  - Multi-scale charter: open mission and “first mission P0+P1”; FINAL G9 kill; pointer under `multi_scale_path_research/AGENTS.md` is correct CLOSED.
  - Charter appendices still name root `AGENTS.md` as P2/P3 mission SOT — false after AGENTS became soak audit.
- **Impact:** Agent loads charter as job description; reopens killed trail/entry knobs or multi-scale P4 soak.
- **Action:** Add 5-line CLOSED header to each charter (status, FINAL path, forbid reopen); keep body for archaeology.

### F-R3-007 — AGENTS mission is soak E2E audit, not “standing Champion-only ops,” and omits fragmentation campaign

- **Severity:** **P1** (ops clarity) / **info** for multi-campaign coexistence
- **Claim:** Root `AGENTS.md` is correctly Champion-identity-aligned but **campaign-scoped** to soak E2E (`docs/audits/champion-soak-e2e-2026-07-19/`), not a standing minimal bootstrap; fragmentation campaign is not linked.
- **Evidence:** AGENTS title/mission = audit questions; campaign home 2026-07-19; RESEARCH_LOG standing note matches; `00_ORCHESTRATOR.md` (this campaign) is separate and not in AGENTS key links.
- **Impact:** New agent may re-run a closed/parallel audit as “the” mission, or miss defrag campaign. Economic identity remains safe if spine is read.
- **Action:** Split **standing identity** (short, permanent) from **active campaign** (replaceable block). Point standing block always to spine. Update active campaign block when owner switches campaigns.

### F-R3-008 — STE is bound only on the AGENTS path

- **Severity:** **P2**
- **Claim:** STE activation is real but not reachable from legacy bootstraps.
- **Evidence:** STE standard + decision + skill + AGENTS § Writing standard exist (2026-07-22). Zero hits in NEW_INSTANCE, onboarding, PHASE_STATUS, AGENT_TEAM_DESIGN. No root README.
- **Impact:** Instances bootstrapped from stale prompts write non-STE audit/log prose; inconsistent handoffs.
- **Action:** Any surviving bootstrap pointer must list STE standard in the first reading order.

### F-R3-009 — Duplicate and broken bootstrap path references

- **Severity:** **P2**
- **Claim:** Handover and paper-live todo point to a NEW_INSTANCE path outside this repo tree.
- **Evidence:** `docs/HANDOVER_TO_NEW_GROK_INSTANCE.md` and `tasks/paper-live-integration-todo.md` cite `docs/NEW_INSTANCE_STARTUP_PROMPT.md` (not under `crypto-trading-bot-clean`). Repo has root and `docs/` copies with different content.
- **Impact:** File-not-found or silent use of an external stale copy.
- **Action:** Point all references to **one** in-repo path after supersede rewrite.

### F-R3-010 — Gate D / D2 task docs freeze a completed narrative as living

- **Severity:** **P2**
- **Claim:** `tasks/paper-soak-summary.md` and `tasks/d2-segmented-gate.md` still say Gate D / D2 **IN PROGRESS** with hour tallies from ~2026-06-25.
- **Evidence:** D2 cumulative **44.0h** in d2-segmented-gate; soak summary Gate D PENDING; Champion lineage is multi-day post-July with freeze tag 2026-07-16. Soak summary does name dynamic_guards (partially updated config, stale gate status).
- **Impact:** Agents re-own D2 accumulation or treat 168h Gate D as open economic gate.
- **Action:** Banner: **Historical Gate D tracker — not live mission**; spine program bars replace Gate D kill language.

### F-R3-011 — Config inventory vs spine preset naming tension

- **Severity:** **info**
- **Claim:** Inventory and spine can disagree on effective preset label without a resolution note at bootstrap.
- **Evidence:** Spine: live preset identity **stoch_rsi_ens** (Wave 1); `tasks/champion-config-inventory.md` (2026-07-10): Preset **stoch_minimal** / ABL-004. Both agree on yaml path for Champion.
- **Impact:** Agents argue “pure S4 stoch” vs ens identity; AGENTS already warns not to assume pure S4.
- **Action:** Re-sync inventory fingerprint from live status dump; one line in spine if preset label is historical-only.

### F-R3-012 — No root README; bootstrap discovery is filename-lottery

- **Severity:** **P2**
- **Claim:** Missing root README forces agents to pick among AGENTS, NEW_INSTANCE, PHASE_STATUS, PRODUCTION by name popularity.
- **Evidence:** `README.md` absent at repo root; many competing “start here” docs (inventory §A).
- **Impact:** Highest-noise docs win; NEW_INSTANCE title outranks spine for naive search.
- **Action:** Optional thin README: hierarchy only (spine → AGENTS → STE → do not use list). Prefer pointer updates over a long README.

---

## Bootstrap path simulation (NEW_INSTANCE only)

**Assume:** New instance reads **only** root `NEW_INSTANCE_STARTUP_PROMPT.md` and executes its paste prompt.

| Step | Likely behavior | Harm |
|------|-----------------|------|
| 1 | `cd` main repo; assume branch `integration/transition-post-batch2` | May checkout/pull wrong tip (RTHI history) |
| 2 | Treat v0 yaml as Champion; refuse edits to v0 | Leaves live dynamic_guards out of mental model |
| 3 | Run daily Gate D habits; own 168h D2 | Restarts / dual soaks / wrong success metric |
| 4 | Use H1 +$316 / 171t as live economic narrative | Contaminates edge claims vs live ledger |
| 5 | Never open spine | Misses trail OFF, 1m micro, Sacred comparator-only, freeze tag |
| 6 | Never open STE | Non-standard prose on handoffs |
| 7 | If it also opens AGENTS after (file says “read AGENTS”) | **Partial recovery** — AGENTS corrects identity and forbids restarts; still risks mission = re-audit E2E |

**Recovery if AGENTS is second file:** Economic identity largely corrected; Gate D ownership and branch paste still fight until agent reconciles conflicts.  
**Recovery if onboarding is second file:** **Worse** — Phase 0 paper-live SOT.

---

## Recommended single bootstrap hierarchy

Do **not** rewrite all history. Apply **pointer / banner** updates only.

### Standing order (new instances)

1. **`docs/decisions/CHAMPION_PROGRAM_SPINE.md`** — economic identity and program bars (wins on economics).  
2. **Root `AGENTS.md`** — checkout rules, active campaign, forbidden actions, STE link (wins on procedure for this tree).  
3. **Active campaign brief** — path named inside AGENTS (today: soak E2E and/or fragmentation orchestrator when owner sets it).  
4. **`docs/standards/ASD_STE100_WRITING_STANDARD.md`** — for all new prose.  
5. **Live facts** — `git status -sb`, status ages, `ps` soaks, exporter metrics (commands already in AGENTS).  
6. **Closed research** — only via `docs/decisions/*FINAL.md` / `*CLOSED.md`; charters are archaeology after CLOSED banner.

### Explicit demote list (banner targets)

| File | Banner to add |
|------|----------------|
| `NEW_INSTANCE_STARTUP_PROMPT.md` | SUPERSEDED 2026-07 → spine + AGENTS; do not use branch/config/paste below |
| `docs/NEW_INSTANCE_STARTUP_PROMPT.md` | HISTORICAL refinement bootstrap; not current |
| `docs/onboarding-prompt.md` | HISTORICAL Phase 0; not current |
| `docs/HANDOVER_TO_NEW_GROK_INSTANCE.md` | HISTORICAL; fix or strike external path |
| `docs/AGENT_TEAM_DESIGN.md` | HISTORICAL hybrid-IL team design; IL OFF on Champion |
| `PRODUCTION.md` | Not live Champion SOT; research archive June 2026 |
| `PHASE_STATUS.md` | Closed program pointer only; not active mission |
| `docs/charters/AGENTS_MICRO_ENTRY_RESEARCH.md` | CLOSED → FINAL path |
| `docs/charters/AGENTS_MULTI_SCALE_PATH_RESEARCH.md` | CLOSED → FINAL path |
| `tasks/paper-live-integration-todo.md` | Not primary SOT; superseded |
| `tasks/paper-soak-summary.md`, `tasks/d2-segmented-gate.md` | Historical Gate D |
| `tasks/todo.md` | Already partially superseded; reinforce |

### Optional thin root README (only if owner wants discovery fix)

Five bullets: spine, AGENTS, STE, “do not start from NEW_INSTANCE/onboarding/PRODUCTION”, live inventory commands. No strategy content.

### AGENTS structure tweak (minimal)

| Section | Content |
|---------|---------|
| **Standing** | Branch, config, arm, spine link, Sacred rule, STE, forbid list |
| **Campaign (replaceable)** | Current mission title + campaign dir + non-goals |
| **Remove dual truth** | Do not leave closed research as “Active program” anywhere at root |

---

## Cross-links

| Agent | Link |
|-------|------|
| **R1** | Live config/arm must match spine; docs that name v0 mislead ops |
| **R2** | Worktree / branch name pollution pairs with NEW_INSTANCE integration branch |
| **R4** | Config sprawl (v0 vs dynamic_guards vs micro_entry_* vs rich_*) |
| **R8** | Closed programs inventory; charters vs FINAL |
| **S0/S2 (soak e2e)** | Prior campaign docs still valid as evidence seeds, not bootstrap SOT |
| **CONS** | Rank pointer-banner pass as first defrag slice for agent safety |

---

## Open questions

1. Does the owner want root `AGENTS.md` to return to **standing Champion ops** after audits, with campaigns only under `docs/audits/*/00_ORCHESTRATOR.md`?  
2. Is Gate D formally closed in a decision memo, or only superseded by spine program bars?  
3. Should root `PHASE_STATUS.md` die in favor of per-program `logs/*/PHASE_STATUS.md` only?  
4. External file `docs/NEW_INSTANCE_STARTUP_PROMPT.md` — still maintained outside repo?

---

## Verdict summary

| Axis | State |
|------|--------|
| Economic identity (spine ↔ AGENTS) | **Aligned** |
| Bootstrap entry points | **Broken / multi-world** |
| Active mission labels | **Conflict** (audit vs multi-scale Active vs Gate D vs hybrid IL) |
| STE | **Wired in AGENTS only** |
| Overall | **fragmented** |

### Top conflicts (for CONS)

1. **NEW_INSTANCE (root + docs/) vs spine/AGENTS** — branch, yaml, mission (P0).  
2. **Root PHASE_STATUS “Active multi_scale” vs PROGRAM FINAL** (P1).  
3. **Onboarding / paper-live todo / PRODUCTION “primary living” vs Champion program** (P1).  
4. **Open-toned charters vs FINAL closed disposition** (P1).  
5. **AGENTS campaign = soak E2E vs later campaigns / standing ops** (P1 clarity).

**First defrag slice (docs only):** supersede banners on the demote list + rewrite root NEW_INSTANCE to a 20-line pointer + fix root PHASE_STATUS Active label. No mass rewrite. No soak touch.
