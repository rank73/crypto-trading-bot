# MULTI_SCALE_PATH_P2_M5_REVIEW — Architecture Feasibility (upper bound)

| | |
|--|--|
| **Program** | `multi_scale_path_research` |
| **Phase** | **P2 complete** · M5 feasibility gate (this memo) · **P3/P4 NOT AUTHORIZED** |
| **Date** | 2026-07-16 |
| **Role** | M5 Expectancy Skeptic / Scope Guardian |
| **Inputs** | `logs/multi_scale_path_research/phase2_matrix_results.md` · labelled `mspr_p2_*` · charter Appendix A · root `AGENTS.md` P2 mission |
| **Sampler** | `S-dumb-decision-grid` N=4 on decision TF |
| **Manage family** | `M-dumb-BE_or_MAE_or_horizon` (**not** E1–E3) |
| **Windows** | A = 60d · B = 90d · end **2026-07-08** |
| **Holdout** | 2026-01-01 ≤ t < 2026-04-09 — **sealed, not ranked** |
| **Fee** | primary 0.001; stress 1.5× and 2× (RT floor = 2×fee_rate) |

---

## Verdict (one line)

**Frozen 5-cell matrix is complete and dual-window honest. Path upper-bound room exists at 60m/240m decision scales; entry-locked dumb manage shortens holds but does **not** close the harvest gap after fee stress. No cell is a promote. P3/P4 blocked. Stop.**

**Declaration:** **P2 complete — M5 feasibility review ready. No P3/P4 without a new Lead-authorized charter.**

---

## G4 vocabulary (enforced)

This memo uses **only** architecture-feasibility / path language:

- Allowed: MFE/MAE hit rates, time-to-BE, fee-floor **path clearance**, realized exit clearance rates, harvest gap, isolation integrity, candidate/infeasible **architecture feasibility**.
- **Forbidden as product claims:** expectancy, edge, “pays after fees,” “best cell,” soak readiness, champion merge.

Median “net realized after RT fee” figures below are **descriptive residual path geometry after a frozen dumb exit rule** — not multi-era expectancy and not a tradeable edge claim.

---

## Frozen matrix integrity (G6)

| Check | Status |
|-------|--------|
| Exactly 5 pre-registered cells | **YES** — C1–C5 only |
| Mid-flight cell add/remove | **NO** |
| Dumb entries only | **YES** — S-dumb N=4 |
| Max concurrent 1 | **YES** |
| Manage cells entry-locked | **YES** — no manage-bar re-entry |
| E1–E3 soft-trail | **NOT USED** (G11) |
| Sealed holdout ranked | **NO** |
| Champion soak / trail | **Untouched / OFF** |
| Micro Entry | **CLOSED** — cite only |

---

## Dual-window primary facts

### Path upper bound (full decision-horizon MFE)

| cell | decision | manage | A n | B n | A P(BE) | B P(BE) | A P(TECH) | B P(TECH) | A med t→BE | B med t→BE |
|------|----------|--------|----:|----:|--------:|--------:|----------:|----------:|-----------:|-----------:|
| C1 | 60m | none | 269 | 449 | 57.25 | 56.12 | 31.23 | 28.51 | 15 | 18 |
| C2 | 240m | none | 67 | 112 | 79.10 | 76.79 | 64.18 | 53.57 | 20 | 34 |
| C3 | 1d | none | **11** | **19** | 72.73 | 89.47 | 72.73 | 89.47 | 73 | 23 |
| C4 | 60m | 5m | 269 | 449 | 57.25 | 56.12 | 31.23 | 28.51 | 15 | 18 |
| C5 | 240m | 15m | 67 | 112 | 79.10 | 76.79 | 64.18 | 53.57 | 20 | 34 |

Notes:

- C1≡C4 and C2≡C5 on **path MFE** by construction (same decision horizon path geometry; manage only changes exit timing).
- **C3 n is thin** (11 / 19) under frozen N=4 on the 1d grid → **insufficient** for dual-window architecture claims. Do not rank-select on C3.
- Dual-window P(BE) for C1/C2/C4/C5 is **stable** (gaps ≪ 5 pp on primary 60m; 240m within ~2–3 pp on P(BE)).

### Realized exit path (descriptive harvest gap)

| cell | A med hold | B med hold | A P(real≥RT)×1 | B P(real≥RT)×1 | A P(real≥RT)×2 | B P(real≥RT)×2 |
|------|-----------:|-----------:|---------------:|---------------:|---------------:|---------------:|
| C1 | 60 | 60 | 29.74 | 28.73 | 15.99 | 14.25 |
| C2 | 240 | 240 | 44.78 | 40.18 | 35.82 | 25.89 |
| C3 | 1440 | 1440 | 45.45 | 36.84 | 36.36 | 31.58 |
| C4 | 25 | 30 | 28.62 | 27.17 | **4.46** | **3.12** |
| C5 | 30 | 45 | 29.85 | 28.57 | **5.97** | **5.36** |

### Manage exit mix (isolation arms)

| cell | window | BE capture | MAE stop | horizon |
|------|--------|----------:|---------:|--------:|
| C4 | A | 144 | 71 | 54 |
| C4 | B | 239 | 108 | 102 |
| C5 | A | 47 | 18 | 2 |
| C5 | B | 72 | 35 | 5 |

Entry-lock held: n(C4)=n(C1), n(C5)=n(C2) — manage did **not** inflate n via re-entry (Phase 3b confound avoided).

---

## Feasibility read (not a promote)

### What the matrix supports (upper-bound only)

| Finding | Evidence |
|---------|----------|
| 60m decision path clears BE often enough to be a **candidate architecture scale** | C1 dual-window P(MFE≥0.20%) ≈ 56–57% |
| 240m decision path has **larger** dual-window upper-bound room | C2 ≈ 77–79% P(BE); TECH ≈ 54–64% |
| Entry-locked fine manage **fires** (isolation arm is live) | C4/C5 majority BE-capture or MAE-stop; med hold ≪ decision TF |
| Harvest gap is real under dumb exit families | Realized fee-clearance ≪ MFE clearance on all cells |
| Fee stress is material especially on manage arms | C4/C5 P(real≥RT) collapses to ~3–6% at 2× fee |

### What the matrix does **not** support

| Claim | Why blocked |
|-------|-------------|
| Any cell “works after fees” | Median residual after RT fee negative on all primary cells; no G8-style dual-window fee-adj proceed |
| Manage edge vs baseline | Same path MFE; realized stress clearance on manage is **worse** under 2× fee (scrap / early stop geometry) |
| 1d decision product readiness | n too small under frozen N=4; MAE co-moves ~91–95% |
| Soft-trail / Mechanism E reopen | Explicit G11 veto; not tested; remains **KILL** lineage |
| Free-harness capacity as manage proof | Not run; entry-lock enforced |
| P3 hypotheses or soak | **Not authorized** |

### Cell-level feasibility tags (descriptive)

| cell | Tag | Rationale |
|------|-----|-----------|
| C1 | **candidate path scale** (upper bound) | Dual-window P(BE)≥50%; realized harvest incomplete |
| C2 | **candidate path scale** (upper bound) | Stronger dual-window path room; larger MAE co-move |
| C3 | **underpowered / weak for matrix** | n=11/19; do not promote or kill on sample size alone |
| C4 | **isolation exercised; stress-fragile harvest** | Entry-lock OK; 2× fee realized clearance ~3–4% |
| C5 | **isolation exercised; stress-fragile harvest** | Entry-lock OK; 2× fee realized clearance ~5–6% |

No cell receives a **proceed-to-P3** stamp under G8 spirit (dual-window fee-adj net ≥ 0 vs control). This memo does **not** invent a $ harness expectancy claim from MFE or residual medians.

---

## Scope firewall (M5)

| Check | Status |
|-------|--------|
| Micro Entry FINAL / Phase 3–3b-2 CLOSED | **Untouched** |
| Mechanism E / soft-trail E1–E3 | **VETO** if reopened |
| Champion soak yaml / trail default | **Untouched** · trail **OFF** |
| Sealed holdout used for selection | **NO** |
| Free-harness $ as manage edge | **NONE** |
| P3 / P4 / soak language as deliverable | **NOT AUTHORIZED** |

---

## What this memo does **not** authorize

1. Any P3 hypothesis registration or architecture “winner” selection.  
2. Any claim that 60m/240m/1d or 5m/15m manage “pays after fees.”  
3. Reopening Micro Entry entry filters or soft-trail bands.  
4. Champion soak merge, trail ON, or yaml promotion.  
5. Expanding the matrix, changing N, or shopping manage rules mid-flight.  
6. Ranking or confirmatory claims on sealed holdout.

---

## Recommended next gate (for Lead — **not** executed here)

If Lead elects to continue later (optional; **not** automatic):

1. Accept this P2 map as frozen architecture feasibility.  
2. Either **park/FINAL** the program (honest outcome: path room ≠ harvest under dumb manage + fees), **or** write a **new** charter for a single pre-registered P3 hypothesis with: different exit family (still not E1–E3 on C0), dual-window fee-adj net gates, entry-lock, fee stress, and holdout sealed until confirmatory.  
3. Prefer not to expand decision TF shopping (G9).

If Lead elects **stop**: this memo + `phase2_matrix_results.md` are the terminal P2 artifacts.

**M5 does not green-light P3 in this memo.** This is a **stop-at-M5** artifact per mission AGENTS.

---

## Artifacts checklist

| Item | Path | Status |
|------|------|--------|
| P2 mission SOT | `AGENTS.md` | present |
| Charter + Appendix A | `docs/charters/AGENTS_MULTI_SCALE_PATH_RESEARCH.md` | present |
| Matrix results | `logs/multi_scale_path_research/phase2_matrix_results.md` | present |
| Tables JSON | `logs/multi_scale_path_research/phase2_window_tables.json` | present |
| Labels | `logs/multi_scale_path_research/labelled/mspr_p2_*` | parquet + csv |
| Harness | `scripts/mspr_phase2_architecture_matrix.py` | present |
| Unit tests | `tests/test_mspr_phase2_architecture_matrix.py` | present (8 passed) |
| This M5 memo | `docs/decisions/MULTI_SCALE_PATH_P2_M5_REVIEW.md` | **this file** |
| Phase status | `logs/multi_scale_path_research/PHASE_STATUS.md` | update with P2 done |

---

## Final declaration

**P2 complete — M5 feasibility review ready. Stop. No P3/P4.**

- Frozen 5-cell matrix fully run under G0–G11 + Appendix A.  
- Dual-window tables + fee stress + entry-locked manage isolation delivered.  
- Upper-bound candidate scales remain **60m / 240m**; harvest under dumb manage is stress-fragile.  
- **No promote. Champion soak untouched. Micro Entry CLOSED. Trail OFF.**

---

*M5 / Scope Guardian · 2026-07-16 · multi_scale_path_research*
