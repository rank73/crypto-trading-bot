# M5 Expectancy Skeptic — Multi-Scale Path Research Plan Review

| Field | Value |
|-------|--------|
| **Date** | 2026-07-16 |
| **Role** | M5 Quant Analyst & Expectancy Skeptic |
| **Subject** | Proposed multi-scale first-principles research plan (Lead conversation) |
| **Type** | Plan review only — **not** a backtest; **no invented numbers** |
| **Upstream (closed)** | Micro Entry **PARK/KILL** chain — see §6 |

---

## 1. Verdict

### **PROCEED-WITH-CHANGES**

| | |
|--|--|
| **Call** | Open a **new** multi-scale path research program only after charter gates below are hardened |
| **Do not** | Rubber-stamp P0→P4 as written; do not treat plan as already scientific |
| **Confidence** | **High** on process risks & recycled failure modes · **Medium** on whether any fee-adj multi-scale product exists after fees · **High** that unhardened P1–P2 will recreate Micro Entry selection theater |

**Why not PROCEED as-is:** Direction is scientifically better than “1m-only clear sky” or “try another trail % on C0,” but the draft under-specifies sampling, exploration budget, holdout, and the MFE→expectancy translation. Without those, the multi-horizon × architecture matrix is a **larger** multiple-testing surface than Micro Entry ever ran.

**Why not PARK/REJECT:** The reframe (path economics across decision × manage timescales; 1m as data spine not product TF) is a legitimate open question **after** Micro Entry closed. It is not a continuation of soft-trail knobs on champion entries. Allowed to start **only** as disciplined phenomenology + pre-registered architecture tests — not as strategy search.

---

## 2. What is sound (keep)

1. **Program boundary:** Micro Entry is **CLOSED** (entry PARK; soft-trail **KILL** on entry-locked dual-window fail). New work requires a **new charter**, not reopened Micro Entry knobs. Matches `MICRO_ENTRY_RESEARCH_FINAL.md`.

2. **Three-layer split (observe / decide / manage):** Explicitly separating data resolution, decision TF, and risk/management TF addresses a real failure mode: champion 15m swing geometry + micro manage confounded “exit research” with re-entry capacity (Phase 3b / 3b-2).

3. **1m as optional high-res spine, not the product:** Correct user correction. Micro Entry charter already showed micro scalping with tight TP/SL failed on fee drag; forcing 1m decision TF as the only constraint would recycle that.

4. **Economic floors:** `fee_rate 0.001` → ~**0.20% RT BE**, soft tech ~**0.40%**, success = **fee-adj multi-era expectancy**, not trade count. Aligns with Micro Entry doctrine and M5 gates.

5. **Explicit traps list:** 1m-only product; hard 0.6% TP; single 60d optimize; free-harness short-hold as exit research; ML kitchen sink; trade count as KPI — all **validated vetoes** from Micro Entry + phase1 scalp history.

6. **Entry-locked exit tests when manage ≪ decision:** Non-negotiable. Phase 3b free-harness 90d overlay “wins” (E3 +$37 / E2 +$19 / E1 +$13) **collapsed under entry lock** (re-entry ×4.6–7.4). Any multi-scale “fast manage” arm that free-reenters is **not** exit research.

7. **Dumb entries first for architecture matrix:** Reduces entry-overfit confound when testing decision×manage geometry. Correct sequencing *if* “dumb” is pre-defined (see §4).

8. **No champion merge / no Phase-4-style soak until multi-era pass:** Correct. Champion soak remains untouched; trail default OFF.

9. **North-star intent (map where path pays → coarsest decision + finest useful manage → isolation):** Right scientific order — phenomenology before product — *provided* MFE is treated as **upper bound**, not edge.

---

## 3. What is weak, vague, or overfit-prone (cut or harden)

### 3.1 P1 phenomenology is not “no strategy” — it is a huge look surface

Draft P1: MFE/MAE/time-to-BE over horizons `{1,5,15,60,240,1440}m` × vol/session, “no strategy.”

**Problem:** That is still **6 horizons × session × vol × (implicit side/regime if added)** of ranking surfaces. Micro Entry atlas already produced high `P(BE/tech)@60m` cells that **did not** convert to dual-window fee-adj expectancy under either entry filters or soft-trail harvest. Without pre-registered **primary** horizon(s), **minimum n**, and a **look budget**, P1 becomes hypothesis mining that contaminates P3 “pre-registration.”

**Harden:** P1 outputs **descriptive upper bounds only**. No “best scale wins.” No playbook language. Pre-register which 1–2 primary horizons are decision-relevant for reporting rank; other horizons are secondary diagnostics.

### 3.2 MFE clearance ≠ harvestable expectancy (known, under-weighted)

Phase 3 M5: *“Path quality ≠ realized swing PnL.”* Atlas: many buckets with high P(BE/tech)@60m; champion exits dominated $ outcome; soft trails destroyed right-tail TP mass and left fee scrap.

**Plan weakness:** “Map where path pays after fees” is **ill-posed for pure path labels**. Fees attach to **entry+exit**. MFE only gives an **optimistic upper bound** (if you could exit at MFE without path error, adverse selection, or timing). Calling MFE “pays after fees” will re-inflate the atlas mirage.

**Harden:** Vocabulary: `P(MFE ≥ BE)`, `P(MFE ≥ tech)`, median time-to-threshold — **never** “expectancy” or “pays after fees” until a **pre-registered close rule** produces fee-adj net on dual windows.

### 3.3 Architecture matrix A–E (P2) is too wide too early

Five architectures (15/15, 15+1m protect, 5/5, 1h, 1m negative control) × dual windows × exit variants = selection surface **before** pre-registered hypotheses (P3). Mechanism E (“slow decide / fast manage”) is **conceptually adjacent** to the soft-trail-on-swing thesis **KILL**ed on the C0 stack (Phase 3b-2).

**Harden:**
- Cap P2 to a **fixed small matrix** (≤5 cells, fully pre-registered in charter).
- **E is not a free re-trail of C0/champion entries.** If E is tested, entries must be **architecture-native** (or a frozen dumb sampler), **entry-locked** for pure-manage ablation, and not sold as “Micro Entry continuation.”
- 1m negative control: keep (useful null). Do not expand mid-flight.

### 3.4 Taxonomy A–E (inventory/MM, vol burst, regime direction, event, multi-scale) is catalog, not science

No falsifiers, no measurable signatures, no stop rules. Risk: every sparse green cell gets a story (A–E label after the fact).

**Harden for P0–P1:** Taxonomy is **optional annotation after** locked metrics, not a search tree. Do not spawn five parallel mechanism programs in Phase 1.

### 3.5 “Coarsest decision scale that works” is an optimization criterion

Selecting coarsest-working scale **after** looking at all scales is classic researcher degrees of freedom (same class as argmax trail arm E3 on free-harness 90d).

**Harden:** Pre-register **preference order** (e.g. prefer coarser decision TF *only if* fee-adj dual-window net within ε of finer, and isolation passes). Selection rule written **before** matrix results.

### 3.6 “Dumb entries” underspecified

Unspecified: every-N-bar grid? random timestamps? fixed signal corpus? both sides? size model? Closed-bar honesty?

**Without this, P2 is unreproducible and will be re-tuned under the table.**

### 3.7 Missing cost realism beyond base fee

Plan states fee_rate 0.001. For manage ≪ decision (especially 1m protect), **spread / adverse selection / partial fills** dominate more than on multi-day swing holds. Micro Entry already saw fee drag explode under short-hold re-entry (E1 60d fee_drag ~37× when gross near zero).

**Harden:** Pre-register fee stress (≥1.5× and 2× fee_rate) as **gate**, not optional P4 garnish. At 1m manage, document whether labels use mid, worst-case one-tick, or bar OHLC path (path sim honesty).

### 3.8 P3 “few hypotheses after P1–P2” is sequential peeking unless holdouts are split first

If P1–P2 use full recent data to choose scales, P3 pre-registration is **post-hoc**.

**Harden:** **Lock calendar windows and a sealed holdout era before P1 tables are ranked.** Exploration windows may inform; confirmatory windows may not be peeked for selection.

### 3.9 P4 multi-era validation is late; dual-window must start at P2

Micro Entry repeatedly showed **window inversion** (F3 90d +$184 / 60d −$181; overlays early-green / late-red). Dual-window is not a final ribbon — it is the **minimum** from the first harness claim.

### 3.10 No program-level kill criteria

Draft has traps but no “stop the program” thresholds analogous to Micro Entry S2/S5. Without them, multi-scale grids expand indefinitely.

---

## 4. Missing gates / pre-registration requirements (must add before execution)

Write these into the **new charter (P0)** before any P1 tables or P2 harness:

| # | Gate | Requirement |
|---|------|-------------|
| G0 | **New charter + namespace** | New name (e.g. Multi-Scale Path Research). Separate logs, configs, arm prefixes. **Not** `micro_entry_*` continuation. Champion soak / trail OFF untouched. |
| G1 | **Locked calendars** | Fixed end date + at least **two** evaluation windows (e.g. 60d + 90d) **and** one **sealed holdout era** unused for selection until confirmatory gate. End-date drift destroyed C0 comparability in Micro Entry — do not repeat. |
| G2 | **Fee model freeze** | `fee_rate=0.001` primary; stress **1.5× and 2×** required for any “proceed” claim. Net definition = fee-adj; no trade-count KPI. |
| G3 | **Entry sampler pre-reg** | Exact dumb-entry definition: timestamp rule, side rule, notional, closed-bar, max concurrent, **re-entry policy**. Published before first matrix cell. |
| G4 | **MFE vocabulary ban** | Path labels may not use “expectancy,” “edge,” or “pays after fees.” Allowed: MFE/MAE distributions, hit rates vs 0.20%/0.40%, time-to-threshold. |
| G5 | **Look budget** | Cap P1 slice dimensions (e.g. horizons set fixed; at most one of {session, vol_quartile, regime} as secondary cut in P1). Min_n per reported cell. No fine-bucket argmax narrative. |
| G6 | **P2 matrix freeze** | ≤5 architecture cells, names and exit rules fixed in charter **before** runs. No mid-program trail-% grid. |
| G7 | **Isolation doctrine** | If manage TF ≪ decision TF: **entry-locked pure-manage** arm required before any free-harness $ claim (Phase 3b-2 lesson). Free-harness short-hold $ is **capacity**, not manage edge. |
| G8 | **Dual-window proceed** | Any architecture “interesting” claim: fee-adj net ≥ 0 on **both** locked windows **and** vs dumb control on both — same spirit as Micro Entry S2, stricter than single-window green. |
| G9 | **Program kill** | Pre-register stop: e.g. all matrix cells dual-window red after fee stress; or only green cells fail entry-lock; or sealed holdout fails after selection. Then write FINAL and stop — no “one more horizon.” |
| G10 | **No soak / no champion merge** | Explicit until G8 + sealed holdout pass. Research yamls only. |
| G11 | **Mechanism E firewall** | Multi-scale manage is **not** reopening E1/E2/E3 on C0. Different exit **family** or different entry stack required if soft-% trail is tried again (FINAL optional research #1). |

---

## 5. Multiple-testing & researcher degrees of freedom risks

| Layer | Risk | Severity |
|-------|------|----------|
| Horizon grid (6) | Argmax “best horizon” after peeking | **High** |
| Vol × session × regime cuts | Sparse cells, atlas-style fine-bucket mirage | **High** |
| Architecture matrix (5+) | Family-wise error before P3 | **High** |
| Exit knobs inside each arch | Soft-trail grid theater (already KILLed) | **Critical if reopened** |
| Free vs locked harness | Re-entry confound re-labeled as multi-scale edge | **Critical** (confirmed 3b-2) |
| Sequential P1→P2→P3 without sealed holdout | Fake pre-registration | **High** |
| “Coarsest that works” selection | Post-hoc preference after seeing ranks | **Medium-High** |
| Taxonomy storytelling A–E | Mechanism labels after green cells | **Medium** |
| Single-window residual green | E1 locked 60d +$5.40 pattern — not promote | **High** (historical) |

**M5 rule for this program:**  
**Exploration may describe; only pre-registered cells on dual locked windows + sealed holdout may claim.**  
Maximal cell after many looks = **hypothesis generation**, not confirmatory evidence (same language as Phase 3b M5 on E3 90d).

Approximate look count if unchecked:  
`horizons × cuts × arch × exit variants × windows` easily **>>** Micro Entry’s entry families + 3 trail arms. Without G5–G9, this program is **more** overfit-prone than the one just killed.

---

## 6. Relation to closed Micro Entry — new vs recycled

### Truly new (allowed direction)

| Element | Why new |
|---------|---------|
| Multi decision TF search (5m / 15m / 1h / 4h / 1d) as first-class | Micro Entry was salvage of **champion 15m** stack + micro path labels, not cross-scale product discovery |
| 1m as **data spine** not required decision TF | Micro charter said 1m primary / 5m control for labels; product still orbiting champion entries |
| Architecture-level decision×manage matrix with dumb entries | Micro tested filters/overlays **on C0/champion geometry** |
| Explicit program stop after scale map (not soak-driven) | Healthier north star than “playbook yaml then Phase 4” |

### Recycled failure modes (must not re-enter)

| Failure | Evidence | How plan re-invites it |
|---------|----------|------------------------|
| Path atlas opportunity without fee-adj dual-window edge | Phase 3 M5; atlas P(BE/tech)@60m | P1 MFE map sold as “where path pays” |
| Regime/side non-stationarity / window inversion | F2–F4 dual-window fail | Unlocked vol/session/regime slicing without dual-window |
| Free-harness short-hold $ as exit edge | 3b: n ×4.6–7.4; 3b-2 confirmed re-entry | P2 “fast manage” without entry-lock |
| Soft % trail on swing entries | 3b-2 dual-window FAIL all E1–E3; KILL | Mechanism E + soft protect without new thesis |
| Single-window promote | E1 locked 60d green only | Any single-horizon or single-window green |
| Trade count / WR as success | High WR scrap, fee drag | Implicit if n rises under fast manage |
| Hard tight TP / 0.6% product | Charter non-goal; tp060 churn | If “tech band” becomes hard TP again |
| Champion merge under research names | FINAL do-not list | Any soak language before multi-era |
| End-date / baseline drift | Phase1 +$207 vs locked C0 ~flat | Unlocked calendars |

### Authoritative Micro Entry disposition (do not reopen)

From `MICRO_ENTRY_RESEARCH_FINAL.md` / Phase 3b-2:

- Entry-only micro filters: **PARK**
- Soft-trail on C0 stack: **KILL** adoption (entry-locked dual-window fail)
- Free-harness 90d overlay wins: **re-entry capacity**, not pure-exit edge
- Phase 4 micro_entry soak: **Blocked**
- Champion soak: **untouched**; trail **OFF**

Optional futures already listed in FINAL (different exit family entry-locked; path-conditioned entry with purged CV; accept C0 flat baseline) may **inform** multi-scale design but are **not** permission to re-grid E1–E3.

---

## 7. Recommended amended Phase 0–1 only

### Phase 0 — Charter freeze (mandatory before any compute)

**Deliverable:** `docs/charters/AGENTS_MULTI_SCALE_PATH_RESEARCH.md` (name flexible) + short Lead acceptance note.

**Must include:**

1. Mission: map **upper-bound path opportunity** and **architecture feasibility** across decision×manage timescales after fees — **not** promote a soak arm.
2. Explicit **CLOSED** reference to Micro Entry FINAL; non-goals from §8.
3. G0–G11 from §4 (windows, fees, sampler, look budget, kill, isolation, E firewall).
4. Fixed horizon set for P1: `{1,5,15,60,240,1440}` m **or** a smaller pre-registered subset if compute/data limits — **no live expansion**.
5. Roles: reuse M1 (labeller), M3 (harness), M5 (gates), M7 (log); **no M6 playbook adoption in P0–P1**.
6. Artifact root: e.g. `logs/multi_scale_path_research/` (not under `micro_entry_research/` as if continuation).
7. Success for P0: charter merged + calendars locked + dumb-entry spec written + holdout sealed (dates written; data not ranked on it).

**Exit P0:** Charter complete. **No** harness “winners.” **No** strategy yaml.

### Phase 1 — Cross-scale path phenomenology (upper bound only)

**Goal:** Descriptive map only. Answer: *at which horizons does gross path even clear 0.20% / 0.40% often enough to *possibly* fund a product, under a frozen dumb (or fixed historical signal) entry sampler?*

**Protocol (minimal, concrete):**

1. **Sampler (one of, pre-registered):**  
   - **S-dumb:** closed-bar timestamps every N bars on decision grid (N fixed), alternate or both sides per rule; **or**  
   - **S-hist:** frozen historical signal timestamps from a named export (read-only), no filtering by path outcome.  
   Prefer **S-dumb** for architecture honesty; S-hist only if labeled as “champion-signal-conditional upper bound,” not universal path law.

2. **Labels on 1m spine (or finest available):** For each entry, MFE/MAE and time-to-hit for thresholds 0.20% and 0.40% at each pre-registered horizon. Path construction rule (OHLC, conservative MAE-first, etc.) **frozen**.

3. **Primary report metrics (per horizon, full sample + two locked windows separately):**  
   - n  
   - P(MFE ≥ 0.20%), P(MFE ≥ 0.40%)  
   - median time-to-BE (among hitters)  
   - median MFE, p25/p75 MFE  
   - P(MAE ≥ X) for one pre-registered adverse threshold (e.g. 0.20% or 0.40%)  
   - **Not:** net $, expectancy, “best strategy,” architecture winner.

4. **Secondary cut (optional, one only):** e.g. session **or** vol quartile **or** HMM regime — **pick one in charter**. Min_n enforced; cells below min_n suppressed.

5. **Dual-window honesty:** Publish 60d and 90d (or chosen pair) side-by-side. Flag horizon if rank order **inverts** across windows (do not average away).

6. **Interpretation rules:**  
   - Horizons with P(MFE≥0.20%) too low to clear fees **even at perfect exit** are **negative controls** for product at that scale.  
   - Horizons with high hit rates only **suggest** candidates for P2; they do **not** pass expectancy.  
   - Document explicitly: *Micro Entry already saw high 60m path hit rates that failed harvest — P1 is not a re-promote of that atlas.*

7. **P1 exit artifacts:**  
   - `logs/multi_scale_path_research/phase1_path_map.md`  
   - parquet/csv of labels  
   - M5 one-pager: which scales are **infeasible upper-bound**, which are **candidates for P2**, none “validated.”

8. **Forbidden in P1:** playbook yaml, trail overlays, ML, champion config edits, free-harness multi-entry $ books, expanding horizon set after first look.

**P1 success = map complete + dual-window tables + M5 candidate shortlist (≤3 decision scales) for a **later** pre-registered P2 matrix — not a green expectancy claim.**

**Do not authorize P2 in this memo.** P2 only after P1 M5 review with matrix cells frozen *before* P2 runs (amend charter appendix).

---

## 8. Hard non-goals / veto list for Lead

**Lead must veto any of the following without M5 re-review and new pre-reg:**

1. Reopen Micro Entry knobs (regime blacklists F2–F4, E1/E2/E3 soft-trail bands) as multi-scale “quick wins.”
2. Merge any research trail/manage overlay to champion soak or live yaml.
3. Treat free-harness short-hold PnL as manage/exit edge without entry-locked isolation.
4. Claim “path pays after fees” from MFE-only labels.
5. Hard 0.6% (or any hard micro TP) as default product; soft 0.40% band is quality floor, not TP mandate.
6. Single-window or single-horizon promotion after multi-cell search.
7. Trade count, WR, or trail fire-rate as primary KPI.
8. ML / large feature kitchen sink in P0–P2.
9. 1m-only product constraint (spine OK; product TF must be earned).
10. Expanding architecture matrix or trail-% grid mid-program.
11. Using sealed holdout for exploratory ranking.
12. Phase-4-style paper soak before dual-window + holdout + fee stress.
13. Relabeling C0 soft-trail failure as “wrong manage TF” without new entry stack and isolation.
14. End-date shopping or comparing to unlocked historical baselines (e.g. old phase1 +$207).
15. Publishing fine-bucket atlas “best cells” (n≪ min_n) as mechanism proof.

---

## 9. One-line north star (skeptic-edited)

> **Map fee-clearance upper bounds and decision×manage feasibility across pre-registered horizons with dual-window honesty and entry-locked isolation — never confuse MFE hit rates or free-harness re-entry capacity with multi-era expectancy, and do not reopen Micro Entry’s killed trail/entry knobs.**

---

## Disposition summary

| Item | Call |
|------|------|
| Plan as written | **PROCEED-WITH-CHANGES** |
| Confidence | **High** (process); medium (existence of edge) |
| Micro Entry | Remains **CLOSED** — no soft reopen |
| Immediate work | **P0 charter + locks only**, then amended **P1** phenomenology |
| P2–P4 | **Not approved** until P1 M5 + frozen matrix appendix |
| Champion | **Untouched** |

---

## Artifact / citation index (existing)

| Item | Path |
|------|------|
| Micro Entry FINAL | `docs/decisions/MICRO_ENTRY_RESEARCH_FINAL.md` |
| Phase 3 entry PARK | `docs/decisions/MICRO_ENTRY_PHASE3_M5_MEMO.md` |
| Phase 3b exit PARK | `docs/decisions/MICRO_ENTRY_PHASE3B_EXIT_M5_MEMO.md` |
| Phase 3b-2 entry-locked KILL | `docs/decisions/MICRO_ENTRY_PHASE3B2_ENTRY_LOCKED_M5_MEMO.md` |
| Micro Entry charter (process lessons) | `docs/charters/AGENTS_MICRO_ENTRY_RESEARCH.md` |
| Regime path atlas (MFE mirage context) | `logs/micro_entry_research/regime_entry_atlas.md` |
| This review | `docs/decisions/MULTI_SCALE_PATH_PLAN_M5_REVIEW.md` |
