# MULTI_SCALE_PATH_P3_M5_REVIEW — Hypothesis Matrix (fee-adj dual-window)

| | |
|--|--|
| **Program** | `multi_scale_path_research` |
| **Phase** | **P3 complete** · M5 **ACCEPTED** · program **FINAL** · **P4/soak NOT AUTHORIZED** |
| **Lead acceptance** | **YES** — see `docs/decisions/MULTI_SCALE_PATH_RESEARCH_FINAL.md` |
| **Date** | 2026-07-16 |
| **Role** | M5 Expectancy Skeptic / Scope Guardian |
| **Inputs** | `logs/multi_scale_path_research/phase3_hypothesis_results.md` · `mspr_p3_*` labels · root P3 `AGENTS.md` · charter Appendix B |
| **Sampler** | `S-dumb-decision-grid` N=4 |
| **Windows** | A=60d · B=90d · end **2026-07-08** · holdout 2026-01-01≤t<2026-04-09 |
| **Fee** | primary 0.001; stress 1.5× / 2× · notional $500 · RT fee = 2×fee×notional |
| **Matrix** | Exactly 6 cells H1–H6 (60m & 240m only) |

---

## Verdict (one line)

**All 6 pre-registered cells are dual-window red at primary fee and under 1.5×/2× fee stress. No cell is a candidate for holdout confirmation selection. P4/soak blocked. Program hypothesis line stops here under G9 spirit.**

**Declaration:** **P3 complete — dual-window fee-adj conversion failed for all frozen close-rule families. No promote. No P4.**

---

## Vocabulary (enforced)

- Allowed: fee-adj net $, P(+), median trade $, max DD, dual-window red/green, holdout confirm-only, feasibility / candidate.
- **Forbidden:** edge, promote, playbook, soak readiness, “pays after fees” as product claim.

Soft-trail H3/H6 are **dumb-entry close rules** pre-registered in P3 — **not** a reopen of E1–E3 on C0/champion stack (G11).

---

## Frozen matrix integrity

| Check | Status |
|-------|--------|
| Exactly 6 cells | **YES** — H1–H6 |
| Mid-flight add/remove | **NO** |
| Dumb entries only | **YES** |
| Manage/trail entry-locked | **YES** (H2/H3/H5/H6) |
| Max concurrent 1 | **YES** |
| Holdout used for selection | **NO** |
| Champion soak / trail | **Untouched / OFF** |
| Micro Entry | **CLOSED** |

---

## Dual-window primary facts (fee ×1)

| cell | decision | rule | A n | B n | A net $ | B net $ | A P(+) | B P(+) | dual green |
|------|----------|------|----:|----:|--------:|--------:|-------:|-------:|:----------:|
| H1 | 60m | fixed_horizon | 269 | 449 | −243.88 | −411.46 | 29.74 | 28.73 | **no** |
| H2 | 60m | be_mae_time | 269 | 449 | −274.67 | −451.17 | 28.62 | 27.17 | **no** |
| H3 | 60m | soft_trail_040 | 269 | 449 | −274.62 | −450.33 | 26.02 | 25.39 | **no** |
| H4 | 240m | fixed_horizon | 67 | 112 | −48.95 | −120.03 | 44.78 | 40.18 | **no** |
| H5 | 240m | be_mae_time | 67 | 112 | −65.04 | −109.97 | 29.85 | 28.57 | **no** |
| H6 | 240m | soft_trail_040 | 67 | 112 | −8.61 | −109.39 | 50.75 | 31.25 | **no** |

### Fee stress

| cell | dual green ×1.5 | dual green ×2 |
|------|:---------------:|:-------------:|
| H1–H6 | **all no** | **all no** |

All cells more negative under higher fee multipliers (fee drag, not a rank to optimize).

### Sealed holdout (confirm-only — no dual-green to confirm)

| cell | H n | H net ×1 | note |
|------|----:|---------:|------|
| H1 | 588 | −613.74 | red; not used for selection |
| H2 | 588 | −578.24 | red |
| H3 | 588 | −577.18 | red |
| H4 | 147 | −181.39 | red |
| H5 | 147 | −117.62 | red |
| H6 | 147 | −165.81 | red |

No dual-window green at primary fee → holdout is **not** a confirmatory gate for any cell. Reported for audit completeness only.

---

## Interpretation (mandatory)

1. **P1/P2 path room did not convert** under any of the three frozen close-rule families on S-dumb entries at 60m or 240m.
2. **Fixed-horizon baselines (H1/H4)** lose dual-window after RT fees — path MFE clearance is not harvest.
3. **BE-or-MAE-or-Time (H2/H5)** shortens holds but remains dual-window red; isolation held (n matched baselines).
4. **Soft-trail 0.40% band (H3/H6)** remains dual-window red. H6 window A is near-flat residual (−$8.61, P(+)≈51%, med≈+$0.02) with **window B −$109** — classic single-window non-promote (Micro Entry E1 pattern).
5. **G9 spirit:** all pre-registered matrix cells dual-window red after fee stress → stop; do not expand close-rule grid or horizon shopping mid-program.
6. **G11:** still vetoes reopening E1–E3 soft-% on C0/champion entries. P3 soft-trail was dumb-entry only and still failed dual-window.

---

## What this memo does **not** authorize

1. P4 multi-era validation or paper soak.  
2. Champion yaml merge / trail ON.  
3. Expanding matrix (new TFs, new trail %, free-harness).  
4. Selecting H6 (or any cell) on single-window residual green.  
5. Holdout ranking or post-hoc rule shopping.  
6. Reopening Micro Entry knobs.

---

## Program disposition

| Item | Status |
|------|--------|
| P3 matrix compute | **DONE** |
| Dual-window fee-adj conversion | **FAIL all 6 cells** |
| Holdout confirmation of a green cell | **N/A** (none dual-green) |
| P4 / soak | **BLOCKED** |
| Promote / playbook | **NO** |
| Recommended Lead action | Accept this memo as **P3 terminal**; write program FINAL or park further multi-scale close-rule search on S-dumb at 60m/240m |

**M5 does not green-light P4.** Success criterion (b) of mission AGENTS applies: program blocked (documented) at M5 gate.  
**Lead accepted 2026-07-16** → program FINAL under G9: `docs/decisions/MULTI_SCALE_PATH_RESEARCH_FINAL.md`.

---

## Artifacts checklist

| Item | Path | Status |
|------|------|--------|
| Mission SOT | `AGENTS.md` | P3 charter present |
| Charter Appendix B | `docs/charters/AGENTS_MULTI_SCALE_PATH_RESEARCH.md` | present |
| Results | `logs/multi_scale_path_research/phase3_hypothesis_results.md` | present |
| Tables JSON | `logs/multi_scale_path_research/phase3_window_tables.json` | present |
| Labels | `logs/multi_scale_path_research/labelled/mspr_p3_*` | parquet + csv |
| Harness | `scripts/mspr_phase3_hypothesis_matrix.py` | present |
| Tests | `tests/test_mspr_phase3_hypothesis_matrix.py` | 7 passed |
| This memo | `docs/decisions/MULTI_SCALE_PATH_P3_M5_REVIEW.md` | **this file** |

---

## Final declaration

**P3 complete — M5 hypothesis review ready. Stop. No P4/soak.**

- Frozen 6-cell matrix fully run with dual-window + holdout tables.  
- **Zero** dual-window green cells at primary or stressed fees.  
- Path-room → fee-adj harvest conversion **not demonstrated** under pre-registered close rules.  
- **Champion soak untouched. Micro Entry CLOSED. Trail OFF.**

---

*M5 / Scope Guardian · 2026-07-16 · multi_scale_path_research*
