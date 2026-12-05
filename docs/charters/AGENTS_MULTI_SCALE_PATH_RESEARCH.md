# AGENTS.md — Multi-Scale Path Research Program

**Mission charter for autonomous multi-scale path phenomenology and (later) architecture discovery.**  
This document governs **`multi_scale_path_research` only**. It does **not** replace root `AGENTS.md` (Champion Program / live soak SOT).

| | |
|--|--|
| **Program / namespace** | `multi_scale_path_research` |
| **Working directory** | `.` |
| **Artifact root** | `logs/multi_scale_path_research/` |
| **Config / arm prefix** | `mspr_*` / `multi_scale_path_*` only — **never** `micro_entry_*`, never champion soak names |
| **Champion branch (read-only SOT)** | `champion/soak` on main repo — **do not disturb live soak** |
| **Trail on champion** | **OFF** forever in this program’s scope — no merge of trail/manage overlays to soak |
| **Process log** | `RESEARCH_LOG.md` (append every material decision) |
| **Plan review SOT** | `docs/decisions/MULTI_SCALE_PATH_PLAN_M5_REVIEW.md` |
| **Economic floor** | `fee_rate: 0.001` → **0.20% RT break-even** · **0.40% technical-win band (soft, not hard TP)** |

---

## Micro Entry is CLOSED (authoritative)

**Do not continue, reopen, or soft-fork Micro Entry Research.**

| Source | Disposition |
|--------|-------------|
| `docs/decisions/MICRO_ENTRY_RESEARCH_FINAL.md` | **FINAL** |
| Entry-only filters (F2–F4 / playbooks) | **PARK** — do not promote |
| Soft-trail on C0/champion stack (E1/E2/E3) | **KILL** adoption (entry-locked dual-window fail) |
| Free-harness 90d overlay “wins” | **Re-entry capacity**, not pure-exit edge |
| Phase 4 `micro_entry_*` paper soak | **Blocked** |
| Live champion soak | **Untouched** throughout Micro Entry |

**Forbidden reopens (G11 / veto):**

- Regime blacklists / side vetoes from Micro Entry as “quick multi-scale wins”
- E1/E2/E3 soft-trail bands or nearby % trail grids on C0/champion entries
- Relabeling C0 soft-trail failure as “wrong manage TF” without a **new** entry stack **and** entry-locked isolation
- Writing under `logs/micro_entry_research/` or configs named `micro_entry_*` as if this program continues that line

Micro Entry artifacts may be **cited as negative evidence** only. Optional futures listed in its FINAL (different exit family, purged CV path-conditioned entry, accept C0 flat baseline) may **inform** design; they are **not** a license to re-grid killed knobs.

---

## Mission (authorized scope)

Map **fee-clearance upper bounds** and (only later, after gates) **decision × manage feasibility** across pre-registered horizons, using dual-window honesty and entry-locked isolation when manage ≪ decision.

**Three layers (keep separate):**

| Layer | Meaning | Example |
|-------|---------|---------|
| **Data resolution** | How finely we observe the path | 1m OHLCV spine (optional high-res) |
| **Decision timescale** | When we enter / change mind | 5m / 15m / 1h / 4h / 1d — **earned, not assumed** |
| **Manage timescale** | When we protect / exit | Often finer than decision; **not** automatic product |

**1m is not the product constraint.** 1m (or finest available) is a **data spine** for path labels. Product decision TF must be **earned** from P1 upper-bound maps + later pre-registered tests.

**End state for the *first mission* (this charter revision):**  
P0 complete + amended **P1 phenomenology** complete + **fresh M5 review of P1 results**.  
**No P2 architecture matrix, no playbook, no paper soak** until that M5 review explicitly authorizes a frozen matrix appendix.

**Explicit non-goals:**

- Replacing, restarting, or reconfiguring **live champion soak** (`champion_bc72h_progress_dynamic`)
- Any merge of research trail/manage overlays to champion yaml or soak
- Hard TP at 0.6% (or any hard micro TP) as default product
- Claiming **expectancy**, **edge**, or “path pays after fees” from MFE-only labels (G4)
- Trade count / win rate / trail fire-rate as primary KPI
- ML kitchen-sink feature search in P0–P1
- Reopening Micro Entry killed/parked knobs

---

## North star (skeptic-edited)

> **Map fee-clearance upper bounds and decision×manage feasibility across pre-registered horizons with dual-window honesty and entry-locked isolation — never confuse MFE hit rates or free-harness re-entry capacity with multi-era expectancy, and do not reopen Micro Entry’s killed trail/entry knobs.**

---

## First mission only: P0 + amended P1

| Phase | Name | Status gate | Exit |
|-------|------|-------------|------|
| **P0** | Charter freeze | **THIS FILE** + locks below | Calendars locked · sampler frozen · holdout sealed · G0–G11 in force · no harness “winners” |
| **P1** | Cross-scale path phenomenology (upper bound only) | After P0 | Dual-window path map + labels parquet + M5 one-pager shortlist (≤3 candidate decision scales) — **none “validated”** |
| **P1b** | Fresh M5 review of P1 | After P1 artifacts | Written memo: infeasible scales / P2 candidates / or program park |
| **P2+** | Architecture matrix, hypotheses, harness $ | **NOT AUTHORIZED** | Only if P1b M5 **explicitly** approves a **≤5-cell matrix frozen in a charter appendix before any P2 run** |

**Lead must refuse P2 compute** until P1b memo exists and matrix cells are frozen pre-run.

---

## Gates G0–G11 (mandatory — every claim)

| # | Gate | Requirement |
|---|------|-------------|
| **G0** | **New charter + namespace** | This program is `multi_scale_path_research`. Separate logs (`logs/multi_scale_path_research/`), configs/arms (`mspr_*` / `multi_scale_path_*`). **Not** `micro_entry_*`. Champion soak / trail OFF untouched. |
| **G1** | **Locked calendars** | Fixed **end date** + at least **two** evaluation windows (default **60d + 90d**) **and** one **sealed holdout era** unused for selection until confirmatory gate. No end-date shopping; no compare to unlocked historical baselines (e.g. old phase1 +$207). |
| **G2** | **Fee model freeze** | Primary `fee_rate=0.001`. Any later “proceed” claim (P2+) requires stress **1.5× and 2×** fee_rate. Net = fee-adj. **No trade-count KPI.** |
| **G3** | **Entry sampler pre-reg** | Exact dumb-entry (or frozen hist) definition **before** first P1 label table ranks: timestamp rule, side rule, notional, closed-bar, max concurrent, **re-entry policy**. See § P0 freeze defaults. |
| **G4** | **MFE vocabulary ban** | Path labels must **not** use “expectancy,” “edge,” or “pays after fees.” Allowed: MFE/MAE distributions, `P(MFE ≥ 0.20%)`, `P(MFE ≥ 0.40%)`, time-to-threshold, MAE hit rates. |
| **G5** | **Look budget** | Horizon set **fixed** (no live expansion). At most **one** secondary cut in P1: session **or** vol quartile **or** HMM regime (charter pick). `min_n` enforced; suppress thin cells. No fine-bucket argmax narrative. |
| **G6** | **P2 matrix freeze** | When/if P2 is ever authorized: ≤5 architecture cells, names + exit rules fixed in charter appendix **before** runs. No mid-program trail-% grid. **Not part of first mission.** |
| **G7** | **Isolation doctrine** | If manage TF ≪ decision TF: **entry-locked pure-manage** arm required before any free-harness $ claim. Free-harness short-hold $ is **capacity**, not manage edge. (Phase 3b-2 lesson.) |
| **G8** | **Dual-window proceed** | Any architecture “interesting” claim (P2+ only): fee-adj net ≥ 0 on **both** locked windows **and** vs dumb control on both. Single-window green is **not** proceed. |
| **G9** | **Program kill** | Stop and write FINAL if: all pre-registered matrix cells dual-window red after fee stress; or only greens fail entry-lock; or sealed holdout fails after selection; or P1 shows no horizon with plausible upper-bound fee room under frozen sampler **and** M5 concurs park. **No “one more horizon.”** |
| **G10** | **No soak / no champion merge** | Explicit until G8 + sealed holdout pass (and only after authorized P2+). Research yamls only. First mission: **no soak language as deliverable.** |
| **G11** | **Mechanism E firewall** | Multi-scale manage is **not** reopening E1/E2/E3 on C0. Soft-% trail again requires a **different exit family** or **different entry stack**, pre-registered, entry-locked. |

**M5 rule:** Exploration may **describe**; only pre-registered cells on dual locked windows + sealed holdout may **claim**. Maximal cell after many looks = hypothesis generation, not confirmation.

---

## P0 — Charter freeze (defaults locked here)

### Calendars (G1)

| Lock | Value |
|------|--------|
| **End date** | `2026-07-08` (align with Micro Entry locked harness end; 1m data coverage) |
| **Window A** | 60 calendar days ending `2026-07-08` |
| **Window B** | 90 calendar days ending `2026-07-08` |
| **Sealed holdout** | `2026-01-01` ≤ t &lt; `2026-04-09` (era **before** 90d window start; **do not rank or shortlist on holdout until confirmatory gate**) |
| **Exploration note** | Full-history descriptive stats allowed for phenomenology **only if** primary rank tables are always published **separately** for Window A and Window B; selection for P2 candidates uses A/B only, never holdout |

### Fee model (G2)

| Item | Value |
|------|--------|
| Primary fee_rate | `0.001` (per side) |
| RT fee floor (reference) | **0.20%** gross |
| Soft tech band (reference) | **0.40%** gross — quality floor, **not** hard TP |
| Stress (P2+ only) | 1.5× and 2× fee_rate required for proceed claims |

### Path horizons (G5) — frozen

`{1, 5, 15, 60, 240, 1440}` minutes. **No expansion** after first P1 look.

### Primary reporting horizons (rank diagnostics)

Pre-register for “primary” discussion: **15m** and **60m**.  
Other horizons are **secondary diagnostics** only (not “best scale wins” argmax theater).

### Entry sampler for P1 (G3) — **S-dumb** (default)

| Field | Spec |
|-------|------|
| **Name** | `S-dumb-15m-grid` |
| **Decision grid** | 15m closed bars on BTCUSDT (timestamps = bar open of completed bar; **closed-bar honesty**) |
| **Stride N** | Every **4** completed 15m bars (one sample per hour of 15m grid) |
| **Side** | Alternate LONG / SHORT by sample index (even → LONG, odd → SHORT) |
| **Entry price** | Next 1m bar **open** after decision timestamp (no same-bar fantasy) |
| **Notional** | Fixed **$500** notional per sample (labels only; not a live size claim) |
| **Max concurrent** | **N/A for P1 labels** — each sample is an independent path label (no portfolio sim in P1) |
| **Re-entry policy** | **N/A for P1** — no trading book; pure path labels per timestamp |
| **Symbol** | BTCUSDT |
| **Spine** | `data/historical/BTCUSDT_1m.parquet` (or project-standard 1m path) |

**S-hist** is optional later and must be labeled “champion-signal-conditional upper bound” if used; default for architecture honesty is **S-dumb** only in first mission.

### Path construction (frozen)

| Field | Spec |
|-------|------|
| Start | First 1m bar **strictly after** entry (closed-bar) |
| Favorable / adverse | LONG: fav from high, adv from low; SHORT: inverted (same as `label_forward_path_micro.py`) |
| MFE / MAE | Running max favorable / adverse over horizon |
| Thresholds | BE = **0.002**, TECH = **0.004** |
| Adverse probe (one) | `P(MAE ≥ 0.004)` within each horizon (pre-registered single adverse threshold) |
| OHLC honesty | Use bar high/low for MFE/MAE; document if conservative MAE-first ordering is used for joint paths |

### Secondary cut (G5) — one only

**Vol quartile** of 60m realized range/ATR on the 1m spine at entry (quartiles computed within each evaluation window separately).  
**Not** session and regime in the same P1 table. Min_n: **30** per reported cell; suppress below.

### P0 exit checklist

- [x] This charter exists under `docs/charters/`
- [x] `logs/multi_scale_path_research/` created
- [x] `RESEARCH_LOG.md` session open for Multi-Scale Path Research
- [x] G0–G11 acknowledged; Micro Entry CLOSED cited
- [x] No strategy yaml; no harness winner claims

---

## P1 — Cross-scale path phenomenology (amended)

### Goal

Descriptive **upper-bound** map only:

> At which horizons does gross path clear **0.20% / 0.40%** often enough to *possibly* fund a product later, under **S-dumb-15m-grid**, on locked windows A and B?

### Protocol

1. Apply **S-dumb-15m-grid** on Window A, Window B (and optional full-history descriptive only).
2. Label each sample on 1m spine for all frozen horizons.
3. **Primary report metrics** (per horizon, **per window separately**):
   - `n`
   - `P(MFE ≥ 0.20%)`, `P(MFE ≥ 0.40%)`
   - median time-to-BE (among BE hitters)
   - median MFE, p25/p75 MFE
   - `P(MAE ≥ 0.40%)` within horizon
4. **Secondary:** one vol-quartile cut with min_n=30.
5. **Dual-window honesty:** side-by-side A vs B; **flag rank inversion** across windows (do not average away).
6. **Interpretation (mandatory text in report):**
   - Low `P(MFE≥0.20%)` → **negative control** for product at that scale (even perfect exit cannot clear fees often).
   - High hit rates **only suggest** candidates for a *later* P2 — they are **not** expectancy.
   - Explicit: *Micro Entry already saw high 60m path hit rates that failed harvest — P1 is not a re-promote of that atlas.*

### P1 artifacts

| Artifact | Path |
|----------|------|
| Path map | `logs/multi_scale_path_research/phase1_path_map.md` |
| Labels | `logs/multi_scale_path_research/labelled/*.parquet` |
| Window tables | `logs/multi_scale_path_research/phase1_window_tables.*` |
| Phase status | `logs/multi_scale_path_research/PHASE_STATUS.md` |
| M5 P1 review | `docs/decisions/MULTI_SCALE_PATH_P1_M5_REVIEW.md` (after P1) |

### Forbidden in P1

- Playbook yaml, trail overlays, soft-% grids  
- Free-harness multi-entry $ books  
- ML / feature search  
- Champion config edits or soak launch  
- Expanding horizon set after first look  
- Language: expectancy / edge / “pays after fees”  
- Selecting P2 matrix cells **before** P1b M5 memo  
- Ranking on sealed holdout  

### P1 success (not a promote)

Map complete + dual-window tables + M5 one-pager: scales **infeasible** vs **≤3 candidate decision scales for a future pre-registered P2** — **none validated**.

---

## P2+ (not authorized in this charter revision)

Only after **`docs/decisions/MULTI_SCALE_PATH_P1_M5_REVIEW.md`** says proceed **and** a charter **appendix** freezes ≤5 architecture cells (G6) **before** any run:

- Dual-window fee-adj net (G8)  
- Entry-locked pure-manage when manage ≪ decision (G7)  
- Fee stress 1.5× / 2× (G2)  
- Sealed holdout confirmatory (G1)  
- No champion merge (G10)  
- No E1–E3 reopen (G11)  

Until then: **Lead vetoes all P2 compute.**

---

## Core principles

1. **Upper bound before harvest** — MFE maps are not expectancy (G4).  
2. **Observe ≠ decide ≠ manage** — three layers; do not collapse them.  
3. **Dual-window from first claim** — not a final ribbon.  
4. **Isolation when fast manage** — entry-locked before free-harness $ (G7).  
5. **One look budget** — fixed horizons; one secondary cut (G5).  
6. **Champion sacred** — trail OFF; no merge; separate namespace (G0, G10).  
7. **Micro Entry CLOSED** — cite only; do not reopen.  
8. **Sub-agents in parallel** — Lead integrates only.  
9. **Verification before done** — artifact paths on every claim.  
10. **Kill criteria real** — stop and FINAL when G9 fires; no horizon shopping.

---

## Team roles (spawn in parallel when independent)

### Lead — Multi-Scale Path Research Orchestrator

- Owns phase transitions, G0–G11 enforcement, P2 veto until P1b M5.  
- Prevents champion soak edits and Micro Entry reopens.  
- **Spawn when:** session start; phase boundaries; conflicts.

### Agent M1 — Forward Path & Labeling Engineer

- Builds/maintains multi-horizon labeller on 1m spine under S-dumb.  
- Outputs MFE/MAE/time-to-threshold per frozen horizons.  
- **Spawn when:** P1 labeling; path-construction correctness.

### Agent M2 — Path Map & Tables Specialist

- Window A/B tables, vol-quartile secondary cut, inversion flags.  
- **Spawn when:** P1 aggregation; sparsity / min_n enforcement.

### Agent M3 — Harness & Verification Engineer

- **Not primary in P0–P1** (no $ harness winners). May verify label pipeline smoke tests.  
- **Spawn when:** P2+ only (after authorization); entry-locked pure-manage runs.

### Agent M4 — Live Parity & Isolation Guardian

- Champion soak read-only health; namespace collision checks.  
- **Veto power:** block any process that risks champion PID/ledger/status.  
- **Spawn when:** any risk of live/paper collision; never required for pure offline P1 labels if no paper process.

### Agent M5 — Quant Analyst & Expectancy Skeptic

- Enforces G4 vocabulary; dual-window honesty; kill/proceed.  
- **Required:** P1b review memo before any P2.  
- **Spawn when:** P1 complete; any claim of “candidate scale”; promotion language.

### Agent M6 — Playbook & Config Adopter

- **Disabled in P0–P1.** No playbook yaml.  
- **Spawn when:** only after P2+ authorization (not first mission).

### Agent M7 — Documentation & Research Log Engineer

- `RESEARCH_LOG.md`, `PHASE_STATUS.md`, CHANGELOG for tooling.  
- **Spawn when:** session open/close; phase complete; veto/kill.

### Default sub-agent workflow (first mission)

```
1. M7 opens session log (namespace multi_scale_path_research)
2. Lead confirms P0 locks (this charter) + champion read-only
3. Parallel: M1 (label) + M2 (table schema) | M4 (optional isolation check)
4. M1/M2 produce phase1_path_map + parquets (Windows A & B)
5. M5 writes MULTI_SCALE_PATH_P1_M5_REVIEW.md (shortlist or park)
6. M7 closes session; Lead refuses P2 until M5 authorizes frozen matrix appendix
```

---

## Autonomy & human input rules (non-negotiable)

- You are a **fully autonomous research team**. Minimize all human input.
- **Never** ask clarifying questions, for confirmation, or for next steps unless there is a genuine, **irreversible safety risk** (live capital, champion soak PID/ledger disturbance, force-push to shared branches).
- Make **every decision** yourself using roles, gates G0–G11, and this charter.
- Prefer **decisive action + documentation** over asking.
- If stuck, choose the **most conservative scientifically sound path**, document the assumption in `RESEARCH_LOG.md`, and continue.
- When first-mission success criteria are met (P0+P1+P1b) **or** kill criteria fire, **stop** and document. **Do not wait** for human approval to stop.
- Use sub-agents **freely and in parallel**. The **Lead** owns the mission and has final authority.
- **P2 is not a judgment call for convenience** — it requires written M5 P1b authorization.

### Safety risks that justify pausing (only these)

| Risk | Required action |
|------|-----------------|
| Live champion soak restart/reconfig/ledger wipe | **STOP** — offline / worktree only |
| Real exchange keys / non-dry-run execution | **STOP** — paper/harness/labels only |
| Force-push or rewrite `champion/soak` history | **STOP** — document blocker |
| Editing `experiments/configs/paper_stoch_minimal_v1_bc72h_progress_soak_dynamic_guards.yaml` in place | **STOP** — never; new research filenames only |
| Soft-reopen Micro Entry killed knobs as “multi-scale” | **STOP** — document veto |

All other choices within G0–G11 (implementation details of labeller, table format) are **agent decisions**.

---

## Hard constraints (never break)

1. **Live champion soak untouched** — no shared PID, ledger, status, metrics port, or `launch_d1_soak.sh` for research arms.  
2. **Trail default OFF on champion** — no research merge of trail/protect overlays to soak.  
3. **Sacred yaml untouched** — `experiments/configs/max_volume.yaml` read-only forever.  
4. **No in-place champion promotion** — research configs get new names under `mspr_*` / `multi_scale_path_*`.  
5. **Closed-bar honesty** — no same-bar high/low fill fantasy.  
6. **Evidence-first** — no edge language without artifact paths and window labels.  
7. **Namespace discipline** — artifacts under `logs/multi_scale_path_research/`; not `logs/micro_entry_research/`.  
8. **Micro Entry CLOSED** — do not reopen.

---

## Verification culture

| Work | Required evidence |
|------|-------------------|
| Path claim | Parquet path + window label + `n` + MFE hit rates (G4 language) |
| Dual-window | Tables for A and B side-by-side; inversion noted |
| P1 complete | `phase1_path_map.md` + labelled artifacts + M5 P1b memo |
| Any future $ claim | Dual-window fee-adj net + entry-lock if manage≪decision + fee stress |
| Champion health | Read-only status check; no writes |

**Primary KPIs (P1 — upper bound only):**

- `pct_mfe_be` — % samples with MFE ≥ 0.20%  
- `pct_mfe_tech` — % samples with MFE ≥ 0.40%  
- `median_time_to_BE` — minutes (among hitters)  
- `pct_mae_tech` — % samples with MAE ≥ 0.40% within horizon  
- **Not** fee-adj net, not expectancy, not trade count

Reuse tooling where fit: `scripts/label_forward_path_micro.py` patterns, `scripts/entry_locked_pure_exit.py` (P2+ isolation), `.grok/skills/research-log`.

---

## Code & artifact map

| Area | Path |
|------|------|
| This charter | `docs/charters/AGENTS_MULTI_SCALE_PATH_RESEARCH.md` |
| M5 plan review | `docs/decisions/MULTI_SCALE_PATH_PLAN_M5_REVIEW.md` |
| Micro Entry FINAL (CLOSED) | `docs/decisions/MICRO_ENTRY_RESEARCH_FINAL.md` |
| Research outputs | `logs/multi_scale_path_research/` |
| 1m spine | `data/historical/BTCUSDT_1m.parquet` |
| Path labeller (reuse/extend) | `scripts/label_forward_path_micro.py` |
| Entry-locked pure-exit (P2+) | `scripts/entry_locked_pure_exit.py` |
| Champion soak config (READ-ONLY) | `experiments/configs/paper_stoch_minimal_v1_bc72h_progress_soak_dynamic_guards.yaml` |

---

## What you must not do

- Touch **live champion soak** (PID, ledger, status, launch scripts, in-place soak yaml).  
- Enable or merge **trailing_stop** / soft-trail overlays onto champion.  
- Reopen Micro Entry knobs or write as `micro_entry_*` continuation.  
- Claim expectancy from MFE maps.  
- Run P2 architecture matrix before P1b M5 authorization + frozen appendix.  
- Use free-harness short-hold $ as manage-edge proof without entry-lock.  
- Expand horizons or architecture mid-flight.  
- Rank or shortlist on sealed holdout during exploration.  
- Launch paper soak under this program in P0–P1.

---

## Session start checklist (autonomous)

1. Read **this charter** + `MULTI_SCALE_PATH_PLAN_M5_REVIEW.md` + latest `RESEARCH_LOG.md` multi-scale entries.  
2. Confirm Micro Entry remains **CLOSED** (do not load Micro Entry as active mission).  
3. Confirm champion soak healthy **read-only** if any process risk.  
4. Identify phase from `logs/multi_scale_path_research/PHASE_STATUS.md`.  
5. If P0 incomplete → finish P0 locks only.  
6. If P0 done and P1 incomplete → spawn M1/M2/M7 (M5 at end).  
7. If P1 done without P1b → spawn **M5 only** for review; **do not start P2**.  
8. Execute; log; stop at first-mission complete or G9 kill.

---

## First-mission deliverable template

When P0+P1+P1b complete, ensure:

1. Charter + G0–G11 locks (this file)  
2. `logs/multi_scale_path_research/phase1_path_map.md` (Windows A & B)  
3. Labelled parquet(s) with frozen sampler id  
4. `docs/decisions/MULTI_SCALE_PATH_P1_M5_REVIEW.md` — infeasible scales / ≤3 candidates / or park  
5. Explicit statement: **P2 not started** unless M5 authorized frozen matrix appendix  
6. Explicit: **champion soak untouched; trail OFF; Micro Entry CLOSED**

---

## Hard veto list (Lead — no exceptions without new M5 + pre-reg)

1. Reopen Micro Entry knobs (F2–F4, E1–E3) as multi-scale quick wins.  
2. Merge research trail/manage to champion soak or live yaml.  
3. Free-harness short-hold PnL as exit/manage edge without entry-lock.  
4. “Path pays after fees” from MFE-only labels.  
5. Hard 0.6% (or hard micro TP) as default product.  
6. Single-window or single-horizon promotion after multi-cell search.  
7. Trade count / WR / trail fire-rate as primary KPI.  
8. ML kitchen sink in P0–P1.  
9. 1m-only product constraint (spine OK; product TF must be earned).  
10. Expanding matrix or trail-% mid-program.  
11. Using sealed holdout for exploratory ranking.  
12. Paper soak before dual-window + holdout + fee stress (and not in first mission).  
13. Relabeling C0 soft-trail failure without new entry stack + isolation.  
14. End-date shopping or unlocked baseline comparisons.  
15. Fine-bucket “best cells” (n ≪ min_n) as mechanism proof.  
16. Starting P2 without written P1b M5 authorization.

---

**Created:** 2026-07-16  
**Status:** ACTIVE — **P3 frozen hypothesis matrix authorized** (see Appendix B; P2 Appendix A historical)  
**Namespace:** `multi_scale_path_research`  
**Upstream plan review:** `docs/decisions/MULTI_SCALE_PATH_PLAN_M5_REVIEW.md` (**PROCEED-WITH-CHANGES**)  
**P1 M5:** `docs/decisions/MULTI_SCALE_PATH_P1_M5_REVIEW.md` — Lead **accepted** shortlist  
**Micro Entry:** **CLOSED** — `docs/decisions/MICRO_ENTRY_RESEARCH_FINAL.md`  
**Lead:** Multi-Scale Path Research Orchestrator (autonomous)  
**Champion soak:** sacred · trail **OFF** · no merges  

---

## Appendix A — P2 Frozen Architecture Matrix (G6)

| Field | Value |
|-------|--------|
| **Authorized** | 2026-07-16 — Lead accepts P1 M5 shortlist; freezes matrix **before** compute |
| **Mission window SOT** | root `AGENTS.md` (P2 Architecture Feasibility Mission) |
| **Cells** | **exactly 5** — no additions, no mid-flight changes |
| **Stop** | After dual-window tables + M5 feasibility one-pager; **no P3/P4** |

### A.1 Frozen cells (pre-registered)

| ID | Decision TF | Manage TF | Mode | Isolation |
|----|-------------|-----------|------|-----------|
| **C1** | 60m | none | dumb baseline | max concurrent 1; no re-entry during hold |
| **C2** | 240m | none | dumb baseline | max concurrent 1; no re-entry during hold |
| **C3** | 1d (1440m) | none | dumb baseline | max concurrent 1; no re-entry during hold |
| **C4** | 60m | **5m** | entry-locked pure manage | no free re-entry; next entry only after flat + next decision bar |
| **C5** | 240m | **15m** | entry-locked pure manage | same |

### A.2 Sampler (G3 — frozen from P1)

| Spec | Value |
|------|--------|
| Family | **S-dumb** closed-bar |
| Decision grid | Completed bars of **decision TF** (not 15m product grid) |
| Stride N | **4** (same N as P1 `STRIDE_15M_BARS`) |
| Side | Alternate LONG/SHORT by accepted-entry index |
| Entry price | First 1m **open** at/after decision bar close |
| Path spine | 1m OHLCV; path starts first 1m bar **strictly after** entry |
| Max concurrent | **1** |
| Re-entry | Baseline: none during hold. Manage: **entry-locked** (no manage-bar re-entry) |
| Notional | $500 reference only |

### A.3 Manage exit family (G11 — **not** E1/E2/E3 soft-%)

**Family ID:** `M-dumb-BE_or_MAE_or_horizon`

On each **completed manage bar** within `[entry, entry + decision_horizon]`:

1. If running **MAE ≥ 0.40%** → exit at manage-bar close (adverse tech stop)  
2. Else if running **MFE ≥ 0.20%** → exit at manage-bar close (BE capture at manage resolution)  
3. Else continue  
4. At decision horizon end → exit at last 1m close of horizon  

Baseline cells: no manage checks; hold full decision horizon; exit at horizon end.

### A.4 Labels & metrics (G4 vocabulary)

- MFE/MAE + time-to-BE/tech (0.20% / 0.40%) on 1m spine over hold path  
- n, P(MFE≥0.20%), P(MFE≥0.40%), median time-to-BE  
- Dual-window A/B side-by-side; sealed holdout **unused for selection**  
- Fee primary `0.001`; stress **1.5×** and **2×** on path fee-floor clearance (RT = 2×fee_rate)  
- Manage cells also report exit reason mix + realized gross vs fee floors  
- **Forbidden:** expectancy, edge, “pays after fees,” “best,” promote, soak, champion merge  

### A.5 Windows (G1 — unchanged from P1)

| Window | Span |
|--------|------|
| A | 60d ending 2026-07-08 |
| B | 90d ending 2026-07-08 |
| Holdout | 2026-01-01 ≤ t < 2026-04-09 — **sealed** |

### A.6 Deliverables & stop

- `logs/multi_scale_path_research/phase2_matrix_results.md`  
- labelled parquet/csv under `logs/multi_scale_path_research/labelled/`  
- `docs/decisions/MULTI_SCALE_PATH_P2_M5_REVIEW.md`  
- Updated `RESEARCH_LOG.md` + `logs/multi_scale_path_research/PHASE_STATUS.md`  

**Stop at M5 gate.** No P3 hypotheses, no soak, no champion yaml.  

---

## Appendix B — P3 Frozen Hypothesis Matrix (exactly 6 cells)

| Field | Value |
|-------|--------|
| **Authorized** | 2026-07-16 — Lead accepts P2 M5; freezes P3 close-rule matrix **before** compute |
| **Mission window SOT** | root `AGENTS.md` (P3 Hypothesis Testing Mission) |
| **Cells** | **exactly 6** — H1–H6; 60m & 240m only |
| **Stop** | After dual-window + holdout tables + M5 one-pager; **no P4/soak** |

### B.1 Frozen cells

| ID | Decision | Close-rule family | Manage |
|----|----------|-------------------|--------|
| **H1** | 60m | Fixed-horizon baseline | None |
| **H2** | 60m | BE-or-MAE-or-Time (dumb) | Entry-locked 5m |
| **H3** | 60m | Conservative soft-trail (0.40% band) | Entry-locked |
| **H4** | 240m | Fixed-horizon baseline | None |
| **H5** | 240m | BE-or-MAE-or-Time (dumb) | Entry-locked 15m |
| **H6** | 240m | Conservative soft-trail (0.40% band) | Entry-locked |

### B.2 Protocol

- Sampler: S-dumb N=4 (same as P2) on decision grid; alt sides; max concurrent 1  
- Soft-trail 0.40% band is **dumb-entry close rule**, not E1–E3 on C0 (G11 firewall still blocks C0 reopen)  
- Fee: 0.001 + 1.5× / 2× stress on fee-adj net USD  
- Windows A/B for selection; holdout confirm only  
- Metrics: n, net PnL, P(+), median trade PnL, max DD  
- Vocabulary: feasibility / candidate only  

### B.3 Deliverables

- `logs/multi_scale_path_research/phase3_hypothesis_results.md`  
- `labelled/mspr_p3_*`  
- `docs/decisions/MULTI_SCALE_PATH_P3_M5_REVIEW.md`  
- Updated `RESEARCH_LOG.md` + `PHASE_STATUS.md`  

