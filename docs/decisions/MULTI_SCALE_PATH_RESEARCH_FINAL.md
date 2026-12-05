# Multi-Scale Path Research — Final Disposition

| Field | Value |
|-------|--------|
| **Date** | 2026-07-16 |
| **Status** | **FINAL** — Lead accepts P0–P3 + M5 chain; G9 program kill |
| **Program / namespace** | `multi_scale_path_research` |
| **Verdict** | **PARK** further S-dumb close-rule search at 60m/240m · **P4/soak BLOCKED** · path-room → fee-adj harvest **not demonstrated** |
| **Promotion** | **NOT done.** Champion soak / live yaml / trail / paper soak **untouched** |
| **Micro Entry** | Remains **CLOSED** (separate program) |

---

## One-line disposition

> **P1/P2 path room did not convert under any of the six pre-registered P3 close-rule cells on dumb entries; dual-window fee-adj red everywhere including fee stress; G9 kill; park the multi-scale close-rule line; champion soak left alone.**

---

## Program threads

| Thread | Disposition | Primary evidence |
|--------|-------------|------------------|
| P1 path phenomenology (MFE/MAE upper bounds) | **DONE** — descriptive only; not expectancy | `phase1_path_map.md` · P1 M5 |
| P2 architecture matrix (baseline + entry-locked manage) | **DONE** — path scale candidates only; stress-fragile manage | `phase2_matrix_results.md` · P2 M5 |
| P3 hypothesis matrix (6 cells, fee-adj dual-window) | **FAIL all cells** · program line stops | `phase3_hypothesis_results.md` · P3 M5 |
| P4 multi-era / paper soak | **BLOCKED** | G9 — no dual-window green cell |
| Soft-trail 0.40% on S-dumb 60m/240m | **PARK** (do not expand grid) | H3/H6 dual red; H6 single-window residual rejected |
| Soft-trail on C0/champion (E1–E3) | **Still KILL** (Micro Entry FINAL) | G11 firewall; P3 did not reopen C0 stack |
| Champion soak | **Untouched** | Trail OFF; economic SOT unchanged |

---

## Headline locked nets (P3, fee ×1, end 2026-07-08)

Sampler: `S-dumb-decision-grid` N=4 · notional $500 · fee 0.001 RT · entry-locked manage/trail · max concurrent 1.

| cell | decision | rule | A n | B n | A net $ | B net $ | dual green |
|------|----------|------|----:|----:|--------:|--------:|:----------:|
| H1 | 60m | fixed_horizon | 269 | 449 | −243.88 | −411.46 | **no** |
| H2 | 60m | be_mae_time | 269 | 449 | −274.67 | −451.17 | **no** |
| H3 | 60m | soft_trail_040 | 269 | 449 | −274.62 | −450.33 | **no** |
| H4 | 240m | fixed_horizon | 67 | 112 | −48.95 | −120.03 | **no** |
| H5 | 240m | be_mae_time | 67 | 112 | −65.04 | −109.97 | **no** |
| H6 | 240m | soft_trail_040 | 67 | 112 | −8.61 | −109.39 | **no** |

Fee stress 1.5× / 2×: **all cells dual-window red**.  
Sealed holdout: reported for audit; **not used for selection** (no dual-green to confirm); holdout nets also red for H1–H6.

**H6 window-A near-flat residual is not a promote** — window B −$109 (single-window non-promote pattern).

---

## What P1/P2 did and did not prove

| Claim class | Status |
|-------------|--------|
| At 60m/240m, path MFE often clears fee-relevant bands under S-dumb | Descriptive upper bound only (P1/P2) |
| Realized fixed-horizon or dumb manage/trail **harvests** that room after RT fees on dual windows | **Not demonstrated** (P3 all red) |
| Multi-era expectancy / product playbook | **Never authorized** |
| Free-harness re-entry capacity as manage “edge” | **Forbidden** — isolation held; n matched baselines |

---

## Do not

1. Start P4 multi-era validation or any `mspr_*` / multi-scale paper soak.
2. Merge H1–H6 (or nearby trail/manage knobs) to champion soak yaml or live trail ON.
3. Expand the P3 matrix mid-program (new TFs, new trail %, free-harness, horizon shopping).
4. Select or rank on holdout among dual-window red cells.
5. Promote H6 (or any cell) on single-window residual green.
6. Reopen Micro Entry E1–E3 soft-% on C0/champion stack (G11).
7. Relabel MFE clearance as “pays after fees.”

---

## Safe to keep (artifacts only)

- Harness: `scripts/mspr_phase1_path_phenomenology.py`, `mspr_phase2_architecture_matrix.py`, `mspr_phase3_hypothesis_matrix.py`
- Tests: `tests/test_mspr_phase*.py`
- Labels / tables under `logs/multi_scale_path_research/`
- Decision memos P1–P3 M5 + this FINAL
- Charter: `docs/charters/AGENTS_MULTI_SCALE_PATH_RESEARCH.md` (historical SOT; program closed)

Research scripts and labels stay **research-only** — not production policy.

---

## Artifact index

| Item | Path |
|------|------|
| Program FINAL (this file) | `docs/decisions/MULTI_SCALE_PATH_RESEARCH_FINAL.md` |
| P3 M5 memo | `docs/decisions/MULTI_SCALE_PATH_P3_M5_REVIEW.md` |
| P2 M5 memo | `docs/decisions/MULTI_SCALE_PATH_P2_M5_REVIEW.md` |
| P1 M5 memo | `docs/decisions/MULTI_SCALE_PATH_P1_M5_REVIEW.md` |
| Plan M5 | `docs/decisions/MULTI_SCALE_PATH_PLAN_M5_REVIEW.md` |
| P3 results | `logs/multi_scale_path_research/phase3_hypothesis_results.md` |
| P3 tables JSON | `logs/multi_scale_path_research/phase3_window_tables.json` |
| P3 labels | `logs/multi_scale_path_research/labelled/mspr_p3_*` |
| Phase status | `logs/multi_scale_path_research/PHASE_STATUS.md` |
| Charter | `docs/charters/AGENTS_MULTI_SCALE_PATH_RESEARCH.md` |
| Micro Entry FINAL (CLOSED) | `docs/decisions/MICRO_ENTRY_RESEARCH_FINAL.md` |

---

## Optional future research (new charter only)

*Not a continuation of “one more close-rule %” or “try 15m again.”*

1. **Different entry stack** than S-dumb, with dual-window + entry-locked isolation from day one, and a pre-registered close-rule set that is not an E1–E3 reopen.
2. **Different exit family** than soft % trail / BE-or-MAE-or-Time dumb manage (e.g. structure-based or regime-gated exits) under purged multi-window CV.
3. **Accept** that path MFE room at 60m/240m is an upper bound that this close-rule family did not harvest — leave champion baseline alone.

Any such work requires a **new written charter**, frozen matrix appendix, and M5 authorization. It must not write under this program as if P4 were green-lit.

---

## G9 kill criterion (satisfied)

| Trigger | Met? |
|---------|------|
| All pre-registered matrix cells dual-window red after fee stress | **YES** (H1–H6 ×1 / ×1.5 / ×2) |
| Holdout used to rescue red selection | **NO** (correctly unused for selection) |
| Mid-flight matrix expansion | **NO** |

**Lead declaration:** Program **FINAL**. P4/soak **blocked**. Champion soak **untouched**. Micro Entry **CLOSED**.

---

## Process note

Executed under multi-scale path charter roles (Lead · Harness · M5 skeptic · Scope Guardian · Reporter). Autonomy: no human approval wait after success criteria (a) matrix + M5 artifacts and (b) program blocked/closed.

*Lead · 2026-07-16 · `multi_scale_path_research`*
