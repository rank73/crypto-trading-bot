# Micro Entry Research — Final Disposition

| Field | Value |
|-------|--------|
| **Date** | 2026-07-16 |
| **Status** | **FINAL** — Lead accepts M3/M5 chain; decisions below are authoritative |
| **Program** | Micro Entry Research (phases 0–5) |
| **Verdict** | **PARK** entry-only · **KILL** soft-trail on C0 stack · Phase 4 **blocked** |
| **Promotion** | **NOT done.** Champion soak / live yaml / paper soak untouched |

---

## One-line disposition

> **PARK entry-only micro filters; KILL soft-trail overlay adoption on the C0/champion stack; Phase 4 blocked; champion soak left alone.**

---

## Program threads

| Thread | Disposition | Primary evidence |
|--------|-------------|------------------|
| Entry-only micro filters (F2–F4 / playbook knobs) | **PARK / do not promote** | Phase 3 M5 — no dual-window green |
| Soft-trail exit overlay (E1/E2/E3 free harness) | **PARK** adoption claims | Phase 3b M5 — S2 fail; 90d confounded |
| Soft-trail pure-exit (entry-locked) | **KILL** adoption | Phase 3b-2 M5 — dual-window FAIL all arms; re-entry confound confirmed |
| Phase 4 paper / micro_entry soak | **Blocked** | M5 chain (3 → 3b → 3b-2) |
| Champion soak | **Untouched** | Trail default OFF; swing SL/TP baseline |

---

## Headline locked nets (entry-locked, end 2026-07-08)

| policy | 60d net | 90d net | n | Dual-window |
|--------|--------:|--------:|--:|-------------|
| C0 baseline | −6.04 | +0.04 | 69 / 106 | control |
| E1 soft_climb | +5.40 | −6.91 | same | **FAIL** |
| E2 be_lock | −8.03 | −7.60 | same | **FAIL** |
| E3 tight_climb | −17.27 | −8.84 | same | **FAIL** |

Free-harness 90d E3 +$37 / E2 +$19 / E1 +$13 **do not survive** entry lock (re-entry capacity, not pure-exit edge).

---

## Do not

1. Merge E1/E2/E3 or nearby soft-trail bands to champion soak.
2. Launch Phase 4 `micro_entry_*` paper arm.
3. Reopen free-harness 90d overlay $ as validated exit research.
4. Promote single-window locked E1 60d green.
5. Run another trail-% grid on C0 without a **new** pre-registered thesis.

---

## Safe to keep (artifacts only)

- `scripts/entry_locked_pure_exit.py`, labellers, KPI scripts
- Harness JSON/reports under `logs/micro_entry_research/`
- Research yamls under research names (not production policy)
- Decision memos listed in Artifact index

---

## Artifact index

| Item | Path |
|------|------|
| Phase 3 entry park | `docs/decisions/MICRO_ENTRY_PHASE3_M5_MEMO.md` |
| Phase 3b exit park | `docs/decisions/MICRO_ENTRY_PHASE3B_EXIT_M5_MEMO.md` |
| Phase 3b-2 entry-locked KILL | `docs/decisions/MICRO_ENTRY_PHASE3B2_ENTRY_LOCKED_M5_MEMO.md` |
| M3 free-harness | `logs/micro_entry_research/harness/exit_overlay/M3_EXIT_OVERLAY_REPORT.md` |
| M3 entry-locked | `logs/micro_entry_research/harness/exit_overlay/entry_locked/M3_ENTRY_LOCKED_REPORT.md` |
| Entry-locked runner | `scripts/entry_locked_pure_exit.py` |
| Phase status | `logs/micro_entry_research/PHASE_STATUS.md` |
| Charter | `docs/charters/AGENTS_MICRO_ENTRY_RESEARCH.md` |

---

## Optional future research (new charter only)

*Not a continuation of “try another trail %.”*

1. Different exit family than soft % trail, entry-locked from day one.
2. Path-conditioned entry with purged multi-window CV.
3. Accept C0 flat/near-flat as honest soak baseline.

---

## Exit overlay recommendation (S4)

**Do not adopt soft % trail as default on champion entries.**  
Path atlas still shows fee-clearance opportunity at micro horizons; harvesting it requires a **different** product thesis (new pre-registered design), not E1–E3 trail knobs. Champion trail remains **OFF**.

## What not to merge to champion soak

See “Do not” above. Research yamls and scripts stay research-only.

## Process note

This program was executed with charter sub-agents (M3/M4/M5/M7) for Phase 3b onward. Lead integrates only.
