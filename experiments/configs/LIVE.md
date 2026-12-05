# Live and comparator configs (standing map)

| Field | Value |
|-------|--------|
| **Updated** | 2026-07-22 |
| **Branch** | `champion/soak` |

This file marks **economic identity**. Most files under `experiments/configs/` are research or closed.

---

## Live economic SOT

| Role | Path | Arm |
|------|------|-----|
| **Champion** | `paper_stoch_minimal_v1_bc72h_progress_soak_dynamic_guards.yaml` | `champion_bc72h_progress_dynamic` |

- Launcher: `scripts/launch_d1_soak.sh`
- Status: `logs/paper_status/champion_status.json`
- Ledger: `logs/paper_status/ledger/champion_*`

**Note:** Working tree may be dirty vs git tip. Before restart, confirm yaml on disk is the intended economic identity.

---

## Comparator (not SOT)

| Role | Path | Arm env |
|------|------|---------|
| **Sacred** | `max_volume.yaml` | `PAPER_SOAK_ARM=sacred` |

Never use Sacred PnL as Champion promotion gate.

---

## Research-only (examples — do not point live SOT here)

| Family | Pattern | Risk |
|--------|---------|------|
| Micro entry | `paper_stoch_minimal_v1_micro_entry_*` | May reuse Champion **arm name** — status collision if run in same `logs/paper_status` |
| H-1001 | `H-1001_*.yaml` | Closed program |
| Trail ablations | `trail_ablation_*` | Research |
| Capacity / GRC / RTHI | worktree configs | Parallel soaks |

---

## Root `config.yaml`

Root `config.yaml` is a **default** load surface if `main.py` runs **without** `--config`.  
Always pass the Champion experiment yaml for live SOT work.

---

## Taxonomy (proposed quarantine — optional later)

| Class | Meaning |
|-------|---------|
| `live` | Champion only |
| `comparator` | Sacred / max_volume |
| `research-active` | Intentional parallel soaks |
| `research-closed` | Finished programs (banner or archive) |
| `obsolete` | Safe to archive |
