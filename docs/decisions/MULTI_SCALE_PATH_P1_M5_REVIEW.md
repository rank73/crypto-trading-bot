# MULTI_SCALE_PATH_P1_M5_REVIEW — P1 Path Phenomenology (upper bound)

| | |
|--|--|
| **Program** | `multi_scale_path_research` |
| **Phase** | **P1 complete** · P1b M5 (this memo) · **P2 NOT AUTHORIZED** |
| **Date** | 2026-07-16 |
| **Role** | M5 Expectancy Skeptic / Scope Guardian |
| **Inputs** | `logs/multi_scale_path_research/phase1_path_map.md` · labelled parquet/csv · charter `docs/charters/AGENTS_MULTI_SCALE_PATH_RESEARCH.md` |
| **Sampler** | `S-dumb-15m-grid` (G3) |
| **Windows** | A = 60d · B = 90d · end **2026-07-08** |
| **Holdout** | 2026-01-01 ≤ t < 2026-04-09 — **sealed, not ranked** |
| **Fee ref** | fee_rate=0.001 (0.20% RT floor reference only; **no $ harness in P1**) |

---

## Verdict (one line)

**P1 upper-bound map is complete and dual-window honest. ≤3 candidate scales shortlisted for a *future* pre-registered matrix only. P2 remains blocked until Lead freezes a ≤5-cell appendix after accepting this memo. No promote. No soak. No champion merge.**

**Declaration:** **P1 complete — awaiting M5 authorization for P2.**

---

## G4 vocabulary (enforced)

This memo uses **only** path phenomenology language:

- Allowed: MFE/MAE, `P(MFE≥0.20%)`, `P(MFE≥0.40%)`, time-to-threshold, adverse hit rates, upper-bound infeasibility, candidate shortlist.
- **Forbidden as product claims:** expectancy, edge, “pays after fees,” “best scale wins,” playbook, soak readiness.

High gross path hit rates are **not** harvest proof. Micro Entry already demonstrated that high 60m path rates can fail fee-adj dual-window harvest under different entry stacks and soft-trail families (`MICRO_ENTRY_RESEARCH_FINAL.md` — **CLOSED**).

---

## Dual-window primary facts (S-dumb)

| horizon | A n | B n | A P(BE) | B P(BE) | A P(TECH) | B P(TECH) | A P(MAE≥0.40%) | B P(MAE≥0.40%) |
|---------|----:|----:|--------:|--------:|----------:|----------:|---------------:|---------------:|
| 1m | 1055 | 1775 | 5.31 | 4.17 | 0.38 | 0.34 | 0.28 | 0.28 |
| 5m | 1055 | 1775 | 13.84 | 11.77 | 3.6 | 2.99 | 3.89 | 2.93 |
| 15m | 1055 | 1775 | 29.67 | 26.25 | 10.14 | 8.62 | 10.33 | 8.17 |
| 60m | 1055 | 1775 | 52.89 | 50.08 | 28.25 | 25.18 | 30.52 | 27.38 |
| 240m | 1055 | 1775 | 74.98 | 73.46 | 56.4 | 53.07 | 58.48 | 55.27 |
| 1d | 1055 | 1775 | 91.0 | 90.42 | 84.27 | 82.76 | 82.94 | 81.92 |

**Rank inversion / gap flags:** none (horizon order by `P(MFE≥0.20%)` stable A vs B; primary gaps &lt; 5 pp).

**Secondary cut (vol quartile only, min_n=30):** higher vol quartiles show higher dual-window `P(MFE≥0.20%)` **and** higher `P(MAE≥0.40%)` at 15m and 60m — co-movement, not a free lunch. Full cells in `phase1_path_map.md`.

---

## Infeasible / weak / shortlist

### Infeasible (negative control)

| horizon | Why |
|---------|-----|
| **1m** | Dual-window `P(MFE≥0.20%)` ≈ 4–5%; median MFE ≪ fee floor. Even perfect MFE-exit fantasy cannot clear fees often. |
| **5m** | Dual-window `P(MFE≥0.20%)` ≈ 12–14%; same negative-control conclusion. |

### Weak upper-bound (not shortlisted)

| horizon | Why |
|---------|-----|
| **15m** | Dual-window `P(MFE≥0.20%)` ≈ 26–30%; median MFE still below 0.20% on both windows. Charter **primary reporting** horizon — useful diagnostic, **not** a shortlist candidate under the frozen ≥40% dual-window bar. |

### Candidate shortlist (≤3) — **not validated**

| rank | horizon | min(A,B) P(BE) | note |
|-----:|---------|---------------:|------|
| 1 | **1d (1440m)** | 90.42 | Large dual-window gross clearance rate; MAE≈82% co-moves — adverse depth is large. |
| 2 | **240m** | 73.46 | Strong dual-window upper-bound room; MAE≈55–58% co-moves. |
| 3 | **60m** | 50.08 | First primary-reporting scale with dual-window `P(BE)≥50%` and median MFE near fee-floor band; **Micro Entry harvest failure at this horizon still applies as negative evidence under a different entry stack**. |

**Shortlist rule used:** dual-window `P(MFE≥0.20%) ≥ 40%`, exclude infeasible/weak, order by min(A,B) P(BE), cap 3. Holdout unused.

---

## Scope firewall (M5)

| Check | Status |
|-------|--------|
| Micro Entry RESEARCH_FINAL / Phase 3–3b-2 CLOSED | **Untouched** — cite only |
| Mechanism E / soft-trail E1–E3 reopen | **VETO** if attempted |
| Champion soak yaml / trail default | **Untouched** · trail **OFF** |
| P2 architecture matrix compute | **NOT RUN** · **NOT AUTHORIZED** |
| Sealed holdout used for ranking | **NO** |
| Free-harness $ / playbook / ML | **NONE** |

---

## What this memo does **not** authorize

1. Any P2 matrix run (even ≤5 cells) **without** a subsequent Lead-written frozen matrix appendix accepted after this review.  
2. Any claim that 60m / 240m / 1d “works after fees” or is soak-ready.  
3. Any reopen of Micro Entry entry filters or soft-trail bands.  
4. Any champion soak merge, trail ON, or yaml promotion.  
5. Ranking or shortlist revision on sealed holdout.

---

## Recommended next gate (for Lead — not executed here)

If Lead elects to continue (optional; not automatic):

1. Accept this P1 map as frozen phenomenology.  
2. Write a **charter appendix** with ≤5 architecture cells **before** any run (G6), each with: decision TF, manage TF, exit family (**not** E1–E3 soft-% on C0), entry-lock plan (G7), dual-window proceed (G8), fee stress 1.5×/2× (G2).  
3. Prefer cells that **do not** re-litigate Micro Entry soft-trail on champion-like entries.  
4. Holdout remains sealed until confirmatory gate.

If Lead elects **park**: write program FINAL citing infeasible ultra-short scales and harvest-vs-path gap at 60m as standing risk; no further horizon shopping (G9).

**M5 does not green-light either path in this memo.** This is a **stop-and-review** artifact.

---

## Artifacts checklist

| Item | Path | Status |
|------|------|--------|
| Charter | `docs/charters/AGENTS_MULTI_SCALE_PATH_RESEARCH.md` | present |
| Root mission | `AGENTS.md` | present |
| Path map | `logs/multi_scale_path_research/phase1_path_map.md` | present |
| Labels A/B/all | `logs/multi_scale_path_research/labelled/mspr_p1_*` | parquet + csv |
| Window tables | `logs/multi_scale_path_research/phase1_window_tables.json` | present |
| Labeller | `scripts/mspr_phase1_path_phenomenology.py` | present |
| Unit tests | `tests/test_mspr_phase1_path_phenomenology.py` | present |
| This M5 memo | `docs/decisions/MULTI_SCALE_PATH_P1_M5_REVIEW.md` | **this file** |
| Phase status | `logs/multi_scale_path_research/PHASE_STATUS.md` | update with P1 done |

---

## Final declaration

**P1 complete — awaiting M5 authorization for P2.**

- P0 locks + G0–G11 satisfied for first mission.  
- P1 dual-window path map + labels complete.  
- Candidate shortlist ≤3: **1d, 240m, 60m** (upper-bound only).  
- **P2 not started. Champion soak untouched. Micro Entry CLOSED. Trail OFF.**

---

*M5 / Scope Guardian · 2026-07-16 · multi_scale_path_research*
