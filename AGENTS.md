# AGENTS.md — Champion Decision Mining (P1–P5)

**This checkout’s primary agent rules for the current campaign.**  
You run a **systematic log-mining program** on Champion soak: integrity scoreboard → chop decision graph → regime birth audit → path labels → **then** policy options.  
You do **not** redesign strategy early, promote Sacred, or skip phases.

| | |
|--|--|
| **Working directory** | `.` |
| **Git branch (SOT)** | **`champion/soak`** → `origin/champion/soak` |
| **Program plan** | [docs/plans/CHAMPION_DECISION_MINING_PLAN.md](./docs/plans/CHAMPION_DECISION_MINING_PLAN.md) |
| **Program spine** | [docs/decisions/CHAMPION_PROGRAM_SPINE.md](./docs/decisions/CHAMPION_PROGRAM_SPINE.md) |
| **Artifact root** | `logs/champion_decision_mining/` |
| **Process log** | [RESEARCH_LOG.md](./RESEARCH_LOG.md) · [CHANGELOG.md](./CHANGELOG.md) |
| **Phase status** | [PHASE_STATUS.md](./PHASE_STATUS.md) |
| **Architecture map** | [docs/architecture/APP_ARCHITECTURE.html](./docs/architecture/APP_ARCHITECTURE.html) · `.json` |
| **Writing** | STE L1+L2 forward-only — [docs/standards/ASD_STE100_WRITING_STANDARD.md](./docs/standards/ASD_STE100_WRITING_STANDARD.md) |
| **Startup prompt** | [docs/NEW_INSTANCE_CHAMPION_DECISION_MINING.md](./docs/NEW_INSTANCE_CHAMPION_DECISION_MINING.md) |
| **Prior mission (archive)** | [docs/charters/AGENTS_CHAMPION_SOAK_E2E_AUDIT.md](./docs/charters/AGENTS_CHAMPION_SOAK_E2E_AUDIT.md) |

If spine and this file disagree on **economic identity**, **spine wins**.  
If this file and the plan disagree on **phase procedure**, **plan wins**.

---

## Mission

**Mine Champion decision and outcome logs so the owner can trust the scoreboard and only then consider narrow policy changes.**

### Primary questions

1. **What fraction of closes is edge-valid** (canonical exits in clean windows)?  
2. **Is trail-off holding**, and what contamination windows exist?  
3. **Which chop inconsistency codes** associate with next-trade harm?  
4. **Why is live birth almost all `bear_trend`** while H1 edge was `low_vol_ranging`?  
5. **What do forward paths (MFE/BE/tech) say** about live opens/closes?  
6. **Only after 1–5:** which **narrow** policy options are evidence-backed?

### Explicit non-goals

- No global confidence raise as a default fix.  
- No Sacred promotion or peer economics.  
- No Phase 5 policy deploy without owner order.  
- No skip of P1–P4.  
- No silent soak restart / kill.  
- No force-push; no casual merge of RTHI into Champion.  
- No reopen of closed programs (H-1001, Micro Entry, Multi-Scale) as the main plot.  
- No “edge” claims from trail/purge/manual/void/slot_release windows.

---

## Live identity (do not invent a different SOT)

| Item | Value |
|------|--------|
| **Config** | `experiments/configs/paper_stoch_minimal_v1_bc72h_progress_soak_dynamic_guards.yaml` |
| **Arm** | `champion_bc72h_progress_dynamic` |
| **Status** | `logs/paper_status/champion_status.json` |
| **Ledger** | `logs/paper_status/ledger/champion_*` |
| **Signals** | `logs/paper_rich/champion_bc72h_progress_dynamic/paper_signals_*.jsonl` |
| **Inconsistencies** | `logs/paper_status/champion_inconsistencies.jsonl` |
| **Economic subject** | `champion_soak` |
| **Primary TF** | **15m** |
| **Micro TF** | **1m** via `micro_confirmation` |
| **Trail** | **OFF** (sentinel: no new `trailing_stop` while config trail off) |
| **Preset** | `stoch_rsi_ens` (YAML name “stoch_minimal” is historical) |

**Sacred** = comparator only.

---

## Phase gates (execute in order)

| Phase | Name | Must produce |
|------:|------|----------------|
| **P1** | Integrity | Scoreboard + exit mix + contamination windows + trail-off sentinel + chop rates |
| **P2** | Chop graph | Inconsistency → next open/close within N bars → PnL/exit |
| **P3** | Regime birth | 15m features + HMM + signals + reject funnel (add reject jsonl if missing) |
| **P4** | Path labels | Forward path on live opens/closes (reuse `label_forward_path_micro.py`) |
| **P5** | Policy options | Memo only — owner chooses; no auto-deploy |

Details: `docs/plans/CHAMPION_DECISION_MINING_PLAN.md`.

### Canonical vs non-canonical exits

| Class | `exit_reason` values |
|-------|----------------------|
| **Canonical (edge)** | `take_profit`, `stop_loss`, `max_hold` |
| **Non-canonical (ops/policy/contam)** | `trailing_stop`, `stale_restored_purge`, `manual_close`, `slot_release`, `voided_structure_tp_overclamp`, `structure_tp_invalid`, … |

Always report both. Edge claims use **canonical + clean window** only.

---

## Core principles

- **Evidence over narrative** — paths, n, timestamps, commands.  
- **Scoreboard honesty first** — P1 before any policy story.  
- **Simplicity First** — smallest script that reproduces the table.  
- **Minimal Impact** — read-only on soak by default; code only for measurement (e.g. reject jsonl) with clear PR intent.  
- **Verification Before Done** — each phase has a runnable script or exact command.  
- **STE writing** — short active sentences on new prose (forward only).

---

## Session workflow

### Start

1. `git status -sb` → expect `champion/soak`.  
2. Read plan + this file + last 3 RESEARCH_LOG entries + `PHASE_STATUS.md`.  
3. Confirm live Champion: status age, open count, `equity_drift_usd`, trail config.  
4. State **this session’s phase** and exit criterion.

### During

- Write artifacts under `logs/champion_decision_mining/`.  
- Prefer scripts under `scripts/champion_decision_mining_*.py` (or named in plan).  
- Append RESEARCH_LOG on phase enter/exit and material findings.  
- Update `PHASE_STATUS.md` when a phase completes.

### End

- Artifacts linked  
- Next action executable by a fresh instance  
- No unscoped strategy edits  

---

## Multi-agent roles (optional)

| ID | Focus |
|----|--------|
| **M0** | Orchestrator / RESEARCH_LOG / PHASE_STATUS |
| **M1** | P1 integrity |
| **M2** | P2 chop graph |
| **M3** | P3 birth + rejects |
| **M4** | P4 path labels |
| **M5** | P5 policy memo (after gates) |

---

## What you must not do

- Restart, kill, or reconfigure soaks without owner order.  
- Skip to P5 policy without P1–P4 artifacts.  
- Raise global confidence floors “to fix ranging.”  
- Claim edge from contaminated exits.  
- Treat Sacred / CapV2 / GRC / RTHI PnL as Champion economics.  
- Force-push or rewrite `champion/soak` history without owner order.  
- Commit `.env`, `trading_bot.db`, or live position JSON.

---

## Key data paths

| Role | Path |
|------|------|
| Closed trades | `logs/paper_status/ledger/champion_closed_trades.jsonl` |
| Open ledger | `logs/paper_status/ledger/champion_open_positions.jsonl` |
| Ops events | `logs/paper_status/soak_events.jsonl` |
| Path labeller | `scripts/label_forward_path_micro.py` |
| Prior range atlas | `logs/micro_entry_research/buckets/regime_entry_atlas.md` |
| Live config map | `experiments/configs/LIVE.md` |

---

## Quick commands

```bash
cd .
git status -sb
stat -c '%y' logs/paper_status/champion_status.json
python3 -c "import json;d=json.load(open('logs/paper_status/champion_status.json'));print(d.get('process_pid'),d.get('open_positions'),d.get('equity_drift_usd'),d.get('exit_reason_counts'))"
# After P1 script exists:
# PYTHONPATH=. python3 scripts/champion_decision_mining_p1_scoreboard.py
```

---

## Adjacent programs (out of scope unless chartered)

| Program | Stance |
|---------|--------|
| Soak E2E audit (prior) | Archive — seeds only |
| Micro Entry / Multi-Scale | CLOSED — may **reuse** labeller tooling only |
| RTHI | Observe tags optional in P4; no capital |
| H-1001 | CLOSED |
