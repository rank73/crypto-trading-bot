# Champion Decision Mining — Practical Plan (P1–P5)

| Field | Value |
|-------|--------|
| **Status** | **ACTIVE** (plan frozen for execution) |
| **Updated** | 2026-07-23 |
| **Branch** | `champion/soak` |
| **Agent rules** | Root `AGENTS.md` (this program) |
| **Startup prompt** | `docs/NEW_INSTANCE_CHAMPION_DECISION_MINING.md` |
| **Artifact root** | `logs/champion_decision_mining/` |
| **Writing** | STE L1+L2 forward-only (`docs/standards/ASD_STE100_WRITING_STANDARD.md`) |

---

## Why this program exists

Champion soak looks weak since inception, but:

1. **Exit mix is contaminated** (trail / purge / slot_release / void structure_tp).
2. Live birth is almost all **`bear_trend`**, while H1 PnL was concentrated in **`low_vol_ranging`**.
3. **Chop decision wiring** shows heavy inconsistency (`bear_chop_stoch_only_vote`, etc.).
4. Ledger lacks path labels (MFE/BE/tech).

This program **mines logs systematically** before any range-specific policy change.

---

## Binding constraints

| Rule | Detail |
|------|--------|
| Economic SOT | Champion soak only — spine wins |
| Sacred | Comparator only — never peer economics |
| Soak restarts | **Owner order only** |
| Strategy redesign | **Blocked until Phase 5 gate** |
| Global conf raise | **Forbidden** as a default “fix” |
| Promotion | No Sacred promote; no H-ID romance |
| Evidence | Paths, commands, n-counts, windows — always |

---

## Phase overview

| Phase | Name | Goal | Exit gate |
|------:|------|------|-----------|
| **P1** | Integrity scoreboard | Clean measurement truth | Scoreboard report + contamination windows |
| **P2** | Chop decision graph | Inconsistency → next trade outcome | Graph tables + severity ranking |
| **P3** | Regime birth audit | Why few low_vol / how labels form | Birth funnel + reject taxonomy |
| **P4** | Path labels on live | MFE/BE/tech on Champion opens/closes | Parquet/CSV + KPI memo |
| **P5** | Policy options only | Narrow, evidence-backed policy candidates | Owner decision memo — **not auto-deploy** |

**Do not skip phases.** P5 requires P1–P4 artifacts linked in RESEARCH_LOG.

---

## Phase 1 — Integrity (days)

### Deliverables

| ID | Artifact |
|----|----------|
| P1-A | `logs/champion_decision_mining/P1_scoreboard.md` |
| P1-B | `logs/champion_decision_mining/P1_exit_mix.csv` (or jsonl summary) |
| P1-C | `logs/champion_decision_mining/P1_contamination_windows.json` |
| P1-D | Script: `scripts/champion_decision_mining_p1_scoreboard.py` (preferred) |

### Work items

1. **Exit mix** from `logs/paper_status/ledger/champion_closed_trades.jsonl`  
   - Counts, sum/avg PnL, WR by `exit_reason`  
   - Split **canonical** `{take_profit, stop_loss, max_hold}` vs **non-canonical**
2. **Contamination windows**  
   - Trail-on era vs trail-off  
   - Structure_tp void window  
   - Purge / restart / manual clusters  
   - Slot_release as separate policy KPI (not edge)
3. **Trail-off sentinel**  
   - Config: `trailing_stop.enabled: false`  
   - Ledger: no **new** `trailing_stop` after sentinel timestamp  
   - Status/exporter agreement
4. **Chop inconsistency rates**  
   - From `logs/paper_status/champion_inconsistencies.jsonl`  
   - Rate by `code` × `regime` × day  
   - Not yet joined to PnL (that is P2)
5. **Scoreboard rules** (document in P1-A)  
   - Edge claims only on clean windows + canonical exits  
   - Ops PnL may include non-canonical (label clearly)

### Exit criterion

- P1-A answers: *What fraction of closes is edge-valid? Where did contamination start/stop? Is trail-off holding? How noisy is chop voting?*  
- Owner can read one page and trust numbers.

### Non-goals (P1)

- No strategy code changes  
- No reject jsonl pipeline yet  
- No path labelling yet  

---

## Phase 2 — Chop decision graph

### Deliverables

| ID | Artifact |
|----|----------|
| P2-A | `logs/champion_decision_mining/P2_chop_decision_graph.md` |
| P2-B | `logs/champion_decision_mining/P2_inconsistency_to_trade.csv` |
| P2-C | Script: `scripts/champion_decision_mining_p2_chop_graph.py` |

### Work items

1. Load inconsistencies: `code`, `logged_at` / `signal_ts`, `confidence`, `regime`, `side`, `strategy`, `message`
2. Join to next **open** and/or **close** within **N bars** (default: N ∈ {1, 2, 4} × 15m = 15–60m look-ahead; also event-time ±30/60/120m)
3. Attach close fields: `exit_reason`, `net_pnl`, `hold_hours`, `position_id`
4. Tables:
   - code → outcome distribution  
   - `bear_chop_stoch_only_vote` vs co-voting bars (if detectable)  
   - inflated weights / dual-side contention outcomes  
5. Severity rank: which codes co-occur with worst clean-window outcomes

### Exit criterion

- Clear statement: *Which inconsistency codes are associated with bad next trades vs noise?*  
- Recommendations deferred to P5 (list only).

### Non-goals (P2)

- Do not skip stoch-only votes in live code yet  
- Do not change selector weights  

---

## Phase 3 — Regime birth audit

### Deliverables

| ID | Artifact |
|----|----------|
| P3-A | `logs/champion_decision_mining/P3_regime_birth_audit.md` |
| P3-B | `logs/champion_decision_mining/P3_signal_regime_funnel.csv` |
| P3-C | Structured reject stream (if missing): design + implement  
| | Preferred: `logs/paper_rich/<arm>/paper_rejects_YYYYMMDD.jsonl`  
| | Schema: ts, symbol, side, regime, conf, filter_step, reason, fingerprint |
| P3-D | Script(s): birth audit + optional reject emitter (behind config flag, default on for Champion soak only if owner approves code change) |

### Work items

1. Inventory signal birth: `logs/paper_rich/champion_bc72h_progress_dynamic/paper_signals_*.jsonl`
2. Align **15m OHLCV features** (vol, range, ATR%) with **HMM label** at bar close
3. Compare: feature-implied range vs HMM `low_vol_ranging` / `bear_chop` / `bear_trend`
4. Map filter stack steps that drop candidates (from code + logs)
5. If rejects are only free-text in soak log: **add structured reject jsonl** (P3-C) — measurement only, no strategy change
6. Answer: *Why so few low_vol signals live vs H1?* (label / market / filter / birth)

### Exit criterion

- Funnel with n at each stage  
- Explicit root-cause hypothesis with evidence for low_vol scarcity  
- Reject schema live or documented gap with owner-approved patch plan

### Non-goals (P3)

- No RAP/policy change  
- No global conf raise  

---

## Phase 4 — Path labels on live

### Deliverables

| ID | Artifact |
|----|----------|
| P4-A | `logs/champion_decision_mining/P4_path_labels.md` |
| P4-B | `logs/champion_decision_mining/labelled/champion_forward_path.{parquet,csv}` |
| P4-C | KPI table: P_BE / P_tech / med t→BE by regime × exit_class at 15m / 60m / 1d |
| P4-D | Reuse/extend `scripts/label_forward_path_micro.py` (Champion ledger source) |

### Work items

1. Build open/close events from Champion ledger (+ open book)
2. Run forward-path labeller on **1m** history under `data/historical/` (or soak 1m if available)
3. Horizons: **15m, 60m, 1d** (and optional 4h)
4. KPIs: MFE, MAE, P(BE clear ≥ fee band), P(tech win), time-to-BE  
5. Slice by: regime, conf band, inconsistency code (if P2 join keys), RTHI co-tag (optional)
6. Separate **canonical exit** paths from contaminated exits

### Exit criterion

- Path KPIs for live Champion sample with clear n  
- Statement: does live path match “wins need multi-day hold”?

### Non-goals (P4)

- No policy deploy  
- Do not reopen Micro Entry program  

---

## Phase 5 — Policy options (only then)

### Deliverables

| ID | Artifact |
|----|----------|
| P5-A | `docs/decisions/CHAMPION_DECISION_MINING_P5_POLICY_OPTIONS.md` |
| P5-B | Ranked options with **evidence links to P1–P4** |

### Allowed option classes (examples — only if supported)

| Option | When allowed |
|--------|----------------|
| Skip / downweight **stoch-only chop votes** | P2 shows harm on clean outcomes |
| Optional **low_vol RAP** tweak | P3 shows low_vol births exist or should; P4 path supports |
| Measurement-only fixes | Always (reject jsonl, scoreboard exporters) |
| Structure_tp / capacity docs | Only if path evidence |

### Forbidden as default “fixes”

- Global confidence raise  
- Sacred promotion  
- Trail re-on without ablation  
- Mass strategy redesign / new H-IDs without owner charter  

### Exit criterion

- Owner chooses: adopt / paper A-B / reject each option  
- No silent yaml change without owner order  

---

## Multi-agent split (recommended)

| Agent | Phase focus | Output |
|-------|-------------|--------|
| M0 | Orchestrator | PHASE_STATUS + RESEARCH_LOG |
| M1 | P1 integrity | P1_* |
| M2 | P2 chop graph | P2_* |
| M3 | P3 birth + rejects | P3_* |
| M4 | P4 path labels | P4_* |
| M5 | P5 policy memo | P5_* (after gates) |

Parallel: M1 alone first. M2 can start after P1 windows defined. M3/M4 after P1 scoreboard. M5 last.

---

## Data sources (canonical)

| Source | Path |
|--------|------|
| Closed ledger | `logs/paper_status/ledger/champion_closed_trades.jsonl` |
| Open ledger | `logs/paper_status/ledger/champion_open_positions.jsonl` |
| Status | `logs/paper_status/champion_status.json` |
| Signals | `logs/paper_rich/champion_bc72h_progress_dynamic/paper_signals_*.jsonl` |
| Inconsistencies | `logs/paper_status/champion_inconsistencies.jsonl` |
| Soak events | `logs/paper_status/soak_events.jsonl` |
| Config | `experiments/configs/paper_stoch_minimal_v1_bc72h_progress_soak_dynamic_guards.yaml` |
| Path labeller | `scripts/label_forward_path_micro.py` |
| Prior atlas | `logs/micro_entry_research/buckets/regime_entry_atlas.md` |
| Architecture | `docs/architecture/APP_ARCHITECTURE.json` |

---

## Definition of done (program)

1. P1–P4 artifacts exist and are linked in RESEARCH_LOG.  
2. P5 memo lists options with evidence — **no forced deploy**.  
3. Clean scoreboard is reproducible by script.  
4. Champion soak left running unless owner ordered otherwise.  

---

## Related (superseded for mission)

| Doc | Role now |
|-----|----------|
| `docs/charters/AGENTS_CHAMPION_SOAK_E2E_AUDIT.md` | Prior soak audit charter (archive) |
| Soak e2e audit folders | Historical evidence seeds only |
