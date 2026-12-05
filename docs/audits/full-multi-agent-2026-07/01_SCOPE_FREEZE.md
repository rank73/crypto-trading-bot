# Audit Scope Freeze — 2026-07-14

User confirmed: proceed with defaults + clarifications below.

**Amendment (same day):** running-soak hierarchy — Champion is the **sole** live economic source of truth for promotion/edge. See §Scope hierarchy.

---

## Scope hierarchy (binding for all agents & Wave 1+)

| Rank | System | Config | Role |
|------|--------|--------|------|
| **1 — SOLE PRIMARY** | **Champion Soak** | `experiments/configs/paper_stoch_minimal_v1_bc72h_progress_soak_dynamic_guards.yaml` | **Single source of truth for live economics.** Only arm that matters for **promotion** and **edge** decisions. Ledger: `logs/paper_status/ledger/champion_*.jsonl` + `champion_status.json`. |
| **2 — Research gold (offline)** | **H1 harness baseline** | Same champion lineage (historically `paper_stoch_minimal_v0` / champion yaml) | Offline economic gold standard to beat or explain: **2026-01-01→2026-06-06**, 171t / +$316.40 / 45% WR. Not a live process. |
| **3 — Secondary comparator only** | **Sacred** | `experiments/configs/max_volume.yaml` | **Strictly comparator / volume baseline.** **Not** a peer, **not** a gold standard, **not** used for promotion. |
| **4 — Secondary exploratory** | GRC bear spot, micro capacity v2, RTHI witness, other research arms | various | Exploratory only; out of promotion scope. |
| **5 — Research stack (offline)** | Hybrid IL / dyn ensemble / upstream / rich tables | research configs | Label **research-only**; do not mix into champion promotion claims. |

### Sacred — why it must never be treated as peer or gold standard

Sacred is **inherently flawed for direct comparison** to Champion:

1. **Universe:** multi-market (not BTC-only 15m like live paper champion).
2. **Regimes:** operates under different regime dynamics / allocations.
3. **Known issues:** carries its own defects; findings may not transfer.

→ Treat Sacred findings as **secondary / reference only**. Never rank Sacred PnL, WR, or exit mix against Champion as a like-for-like contest. Never use Sacred as promotion gate.

### Standing rule (quote in every agent output and fix plan)

> **Champion Soak is the single source of truth for live economics.**  
> H1 harness is the offline research gold standard to beat or explain.  
> Sacred and all other arms are secondary/reference/exploratory only.

---

## Scope (original labels, still valid)

| Label | Subject | Role |
|-------|---------|------|
| **PRIMARY / live-champion** | Champion soak yaml + champion ledger + H1 harness baseline | **Only** path for promotion/edge |
| **SECONDARY / sacred-comparator** | Sacred `max_volume.yaml` | Reference only; flawed comparator |
| **SECONDARY / research-only** | Full research stack (IL / dyn / upstream) + other soak arms | Exploratory / research-only |

Universe primary: **BTC-only 15m**. Multi-symbol/TF = extension notes only (and explains why Sacred ≠ peer).

## Goals (ranked)

1. **Engineering correctness & operational robustness** on **Champion** (parity, risk gates, execution fidelity, no leaks, no false HALTs)
2. **Edge robustness** on **Champion** (skill vs luck after fees+funding+slippage; hold-out/WF; kill-switch realism; ~100–150 trades min significance)

## Ground truth

- Jul 9 soak diagnostic = authoritative **Champion** narrative until new evidence
- **Champion** ledger JSONL trusted; session counters / Grafana gauges suspect
- Contaminated: Jul 7–8 trailing + purge/replay — flag, don't discard unless material impact proven
- **H1 harness** = offline economic gold standard to beat or explain (**not** Sacred)

## Edge bar

Net expectancy after realistic costs; WF/hold-out stability; max DD + kill-switch realism; ~100–150 trades with significance — all measured on **Champion** (clean subset preferred).

## Phase 2 risk posture (later)

Shorts disabled; conservative DD; position caps. Applies to **Champion** evolution only.

## Access

- Read-only live logs/ledgers/status: YES (Champion primary; others optional context)
- Offline harness/backtests/stats: YES
- Paper only; no live keys / real money
- Build on Jul 9 + ablations; **re-verify every high-severity claim**

## Depth

v0.1 = broad map + high-severity findings  
v0.2 = deep dive on red flags  
Wave 1 fix plan = **Champion-only** P1 engineering

## User intuition (to test, not assume)

- Strong: risk gates, harness stability (**Champion**)  
- Weak: exit fidelity vs H1, economic validation after costs/slippage (**Champion**)
