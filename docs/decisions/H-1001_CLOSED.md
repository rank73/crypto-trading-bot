# H-1001 — CLOSED RESEARCH (final status)

| Field | Value |
|-------|--------|
| **Date (UTC)** | 2026-07-16 |
| **H-ID** | **H-1001** |
| **Status** | **CLOSED** — research complete; **KILL for promotion** stands |
| **Decision** | Finish the H-1001 foray. Do not continue offline hypothesis theater on this ID. |
| **Live program** | **Champion soak** (not H-1001) — see `docs/decisions/CHAMPION_PROGRAM_SPINE.md` |

---

## Official close stamp

> **H-1001 is closed research (2026-07-16).**  
> Integrity-frozen offline stoch-minimal vessel; full protocol completed; **KILL for promotion** — not multi-regime promotion-grade under that offline bar. Shared measurement plumbing (trail default OFF, fill helpers, closed primary-bar helpers, startup dumps, unit tests) is **retained in bot code**. H-1001 is **not** the live economic program and must not be treated as a reset of the champion timeline.  
> **Champion soak** remains the sole live economic source of truth. Further strategy / regime / dual-TF iteration happens on Champion (or in newly disclosed side experiments), **not** by resurrecting H-1001.

---

## What was answered (and finished)

| Question | Answer | Artifact |
|----------|--------|----------|
| Can we measure a minimal stoch path under honest fills/trail? | **Yes** | Integrity freeze + H-1001 YAML |
| Is that offline vessel promotion-grade multi-regime alpha? | **No — KILL** | `H-1001_VALIDATION.md` |
| Should H-1001 replace Champion as economic SOT? | **No** | this closeout + Champion spine |

Validation already complete (2026-07-15). This document does **not** re-run tests; it **closes the foray** and fixes narrative hierarchy.

---

## What stays (paid-for value)

Keep in code / process (serves Champion and any future work):

- Trail default OFF + explicit trail-off discipline  
- Next-open fill helpers for offline / harness honesty  
- Closed **primary** bar helpers where applicable  
- Startup effective-param logging  
- `tests/test_measurement_integrity.py` and related contract tests  
- Fee / funding / max-hold disclosure habits  

These are **infrastructure and measurement hygiene**, not an open H-1001 campaign.

---

## What is forbidden without a new charter

- Reopening **H-1001** for promotion on the same design  
- Treating H-1001 kill language as “Champion program dead”  
- Replacing champion YAML with `H-1001_integrity_frozen_stoch_minimal.yaml`  
- Disabling champion **1m micro_confirmation** “for H-1001 purity”  
- New H-10xx batteries that only re-litigate the same minimal offline vessel without material design change  

Any future offline trial needs a **new H-ID**, a **disclosed design delta**, and must not hijack Champion identity.

---

## Relation to Champion (do not conflate)

| | H-1001 (closed) | Champion (live) |
|--|-----------------|-----------------|
| Role | Offline measurement vessel | Live multi-regime paper program |
| LVR concentration | Offline robustness failure mode | Known **starting phase**; then transfer to bear |
| Bear exits / guards | Not the vessel’s program | Core hard-won work (e.g. bc4 graft) |
| 1m micro | Not the story | **By design** dual-TF |
| Economic SOT | Never | **Yes** |

---

## Links

| Doc | Path |
|-----|------|
| Validation + kill | `docs/decisions/H-1001_VALIDATION.md` |
| Integrity freeze (code retained) | `docs/decisions/INTEGRITY_FREEZE.md` |
| Frozen YAML (archive vessel only) | `experiments/configs/H-1001_integrity_frozen_stoch_minimal.yaml` |
| Champion spine | `docs/decisions/CHAMPION_PROGRAM_SPINE.md` |
| Research hypothesis | `crypto-trading-research/docs/hypotheses/H-1001-integrity-frozen-stoch-minimal.md` |
