# Champion 1m Scalp Paper Simulation — Design Document

**Author:** Systems Architecture (design session)  
**Date:** 2026-07-08  
**Status:** Draft — Phase 0 (design + worktree only)  
**Project:** `.`  
**Worktree branch:** `experiment/champion-scalp-1m`  
**Sacred soak (DO NOT TOUCH):** PID ~3066213 · arm `champion_bc72h_progress_dynamic` · config `experiments/configs/paper_stoch_minimal_v1_bc72h_progress_soak_dynamic_guards.yaml`

> **Note on explorer handoffs:** The three referenced handoff files (`docs/handoffs/champion-scalp-1m-explorer-{timeframe,isolation,economics}.md`) were not present on disk at design time. This document incorporates their reported findings via the task brief and direct codebase verification.

---

## Overview

This design specifies an **isolated experiment** that reuses the champion paper stack (stochastic minimal preset, regime selector, live entry guards, harness execution path) but shifts the **primary decision timeframe from 15m → 1m**, with a **break-even-or-better economic mindset**: fast rotation, exits that clear ~0.2% round-trip fees at `fee_rate: 0.001`.

The experiment is deliberately **parallel and non-invasive**. All implementation work happens in a dedicated git worktree and a new arm namespace (`champion_scalp_1m`). The live champion soak continues untouched on main.

Success is **not** assumed. Phase 1 harness replay is a kill gate. Phase 2 paper soak runs only if Phase 1 is not clearly fee-negative. Phase 3 decides promote, park, or kill.

---

## Background

### Champion stack today (15m)

The production champion soak (`paper_stoch_minimal_v1_bc72h_progress_soak_dynamic_guards.yaml`) runs:

| Layer | Effective setting |
|-------|-------------------|
| Strategy | `stoch_minimal` via `strategy_preset: stoch_rsi_ens` + regime allocation |
| Timeframe | **15m** primary; **1m micro_confirmation** overlay (`filter_at_close`, intrabar health) |
| Regime | `enable_live_hmm_regime: true`, `live_hmm_refresh_bars: 1000` (~10.4d context @ 15m) |
| Execution | `enable_execution_helpers_parity: true` (Kelly + regime SL/TP), harness path in paper |
| Guards | `live_entry_guards` (global caps, stale_rotation, slot_release wired but off) |
| Economics | `fee_rate: 0.001` (0.1%/leg → 0.2% round-trip BE); regime SL/TP **5–20%** (swing-scale) |
| Observability | `enable_rich_observability: true`, arm `champion_bc72h_progress_dynamic` |

H1 harness parity reference (2026-07-08): **171 trades / +$316** on 60d @ 15m with champion v0 exits (trailing off).

### Hypothesis

A 1m primary timeframe may increase trade frequency and improve fee-adjusted rotation **if** exits and guards are rescaled for scalp economics. The champion signal/regime/guard *logic* may transfer; the champion *exit geometry* and *observability assumptions* likely do not.

### Why isolated worktree

Per `AGENTS.md` verification culture and existing worktree charters (`docs/worktrees/GRC_BEAR_SPOT_WORKTREE.md`), parallel experiments must not:

- Restart or share PID/ledger with champion soak
- Collapse into `champion` ledger paths (current `resolve_soak_arm()` behavior)
- Merge to main until ablation + soak evidence supports promotion

---

## Goals & Non-Goals

### Goals

1. **Prove or disprove** fee-adjusted expectancy on 1m primary using the **same harness execution path** as champion paper.
2. **Isolate completely** from champion soak (separate worktree, arm, ledger, status, PID, rich logs).
3. **Reuse** champion stack components without forking strategy logic: stoch minimal, regime selector, live entry guards, `enable_execution_helpers_parity`.
4. **Gate progression**: 60d harness (Phase 1) → 7d paper soak (Phase 2) → decision (Phase 3).
5. **Fix observability gaps** required for meaningful 1m soak metrics (timeframe-aware dedup, arm-respecting persistence).
6. **Document kill criteria** up front to avoid sunk-cost soak runs.

### Non-Goals

- Changing champion 15m config, PID, watchdog targets, or Grafana default arm.
- Promoting 1m scalp to production champion without Phase 3 evidence.
- Multi-symbol expansion (default **BTC/USDT only** unless open question #3 resolves otherwise).
- Rewriting vectorized backtester core or IL/empirical tables stack.
- Enabling `slot_release` on champion as part of this experiment (orthogonal; may be evaluated in scalp config only).
- Live/testnet capital deployment (paper + harness only).

---

## Proposed Design

### Architecture summary

```mermaid
flowchart TB
    subgraph MAIN["Main repo — UNTOUCHED"]
        CS["Champion soak<br/>PID ~3066213<br/>arm: champion_bc72h_progress_dynamic"]
        WD["paper_soak_watchdog<br/>champion-only restart"]
    end

    subgraph WT["Worktree: champion-scalp-1m"]
        CFG["paper_stoch_minimal_v1_scalp_1m.yaml"]
        ENG["TradeEngine + harness path"]
        subgraph STACK["Champion stack reuse"]
            STOCH["Stochastic minimal"]
            REG["Regime selector + HMM"]
            GUARD["live_entry_guards"]
            EXEC["execution_helpers_parity"]
        end
        ARM["arm: champion_scalp_1m"]
        subgraph ARTIFACTS["Isolated artifacts"]
            STATUS["champion_scalp_1m_status.json"]
            LEDGER["ledger/champion_scalp_1m_*"]
            RICH["paper_rich/champion_scalp_1m/"]
        end
    end

    subgraph PHASES["Gated phases"]
        P1["Phase 1: 60d harness<br/>1m vs 15m H1"]
        P2["Phase 2: 7d paper soak"]
        P3["Phase 3: promote / park / kill"]
    end

    CFG --> ENG
    ENG --> STACK
    ENG --> ARM
    ARM --> ARTIFACTS
    P1 -->|"fee-adj expectancy OK"| P2
    P1 -->|"clearly negative"| P3
    P2 --> P3
    CS -.->|"no shared PID/ledger/config"| WT
```

### Worktree layout

| Item | Value |
|------|-------|
| Branch | `experiment/champion-scalp-1m` |
| Path | `../worktrees/champion-scalp-1m` |
| Bootstrap script | `scripts/setup_champion_scalp_1m_worktree.sh` (new) |
| Launch script | `scripts/launch_champion_scalp_1m_soak.sh` (new; **never** called from champion watchdog) |
| Experiment config | `experiments/configs/paper_stoch_minimal_v1_scalp_1m.yaml` |
| Charter | `docs/worktrees/CHAMPION_SCALP_1M_CHARTER.md` |

**Phase 0 rule:** Worktree may be created and documented; **no soak process started** until Phase 1 gate passes.

### Config fork strategy

Base: copy `paper_stoch_minimal_v1_bc72h_progress_soak_dynamic_guards.yaml` → `paper_stoch_minimal_v1_scalp_1m.yaml`.

| Field | Champion (15m) | Scalp experiment (1m) | Rationale |
|-------|----------------|----------------------|-----------|
| `timeframe` | `15m` | `1m` | Primary hypothesis |
| `backtest_interval` | `15m` | `1m` | Harness parity |
| `paper_soak_arm` | `champion_bc72h_progress_dynamic` | `champion_scalp_1m` | Namespace isolation |
| `paper_status_file` | (default champion) | `logs/paper_status/champion_scalp_1m_status.json` | Explicit override |
| `micro_confirmation.enabled` | `true` | **`false`** | Micro layer is 15m-overlay; redundant/conflicting at 1m primary |
| `market_data_interval` | `60` | `60` (keep) | WS tick rate unchanged initially |
| `strategy_signal_interval` | `10` | `10` (keep) | Evaluate poll inflation in Phase 1 |
| `live_hmm_refresh_bars` | `1000` | `1000` initially; ablation `15000` optional | 1000@1m ≈ 17h vs 10.4d@15m — context shrink risk |
| `live_entry_guards.*.min_spacing_minutes` | `15` | `3` (initial) | Scale guard spacing to bar granularity |
| `signal_filtering.cooldowns` | 5–15 min | **÷15** bar-equivalent (min 1 bar) | Prevent 15m cooldown starving 1m signals |
| `max_hold_hours` | `336` | `24`–`48` (initial) | Scalp rotation; avoid 14d swing holds |
| Regime SL/TP | 4–20% | **TBD scalp grid** (Phase 1 ablation) | Swing-scale exits incompatible with 0.2% fee floor |

**Explicit env at launch:**

```bash
PAPER_SOAK_ARM=champion_scalp_1m \
PAPER_STATUS_FILE=logs/paper_status/champion_scalp_1m_status.json \
python3 main.py --config experiments/configs/paper_stoch_minimal_v1_scalp_1m.yaml
```

### Isolation fixes (required before Phase 2)

Three codebase behaviors currently **break** custom-arm isolation:

#### 1. `resolve_soak_arm()` collapses unknown arms → `champion`

```49:63:trading_bot/soak_persistence.py
def resolve_soak_arm(config: Any = None) -> str:
    arm = (...)
    if arm in {"champion", "sacred"}:
        return str(arm)
    ...
    return "champion"  # ← champion_scalp_1m becomes champion ledger
```

**Fix:** Return explicit `paper_soak_arm` when set and not in `{champion, sacred}` legacy bucket. Ledger files become `champion_scalp_1m_closed_trades.jsonl`, etc.

#### 2. `resolve_status_path()` routes custom arms to `champion_status.json`

```36:50:trading_bot/status_snapshot.py
    if arm == "champion":
        return DEFAULT_CHAMPION_STATUS
    ...
    if "paper_stoch_minimal" in config_path:
        return DEFAULT_CHAMPION_STATUS  # ← scalp config would hit champion status
```

**Fix:** Prefer explicit `paper_status_file` / `PAPER_STATUS_FILE`; else `{arm}_status.json` for non-legacy arms.

#### 3. `soak_metrics` hardcodes 15m dedup buckets

```10:10:trading_bot/soak_metrics.py
_PRIMARY_BAR_MINUTES = 15
```

**Fix:** Derive `bar_minutes` from `config.TIMEFRAME` (or `primary_bar_minutes` in micro_confirmation block). Expose `signals_unique_{interval}` alias; keep `signals_unique_15m` for champion backward compat.

#### 4. `ledger_arm_from_status()` collapses `champion_*` prefixes

```31:38:trading_bot/soak_event_scanner.py
    if lowered.startswith("champion") or lowered == "champion":
        return "champion"
```

**Fix:** Only collapse **known legacy** arms (`champion`, `champion_bc72h_progress`, `champion_bc72h_progress_dynamic`). Pass through `champion_scalp_1m` verbatim for rich log resolution.

### Champion stack reuse (unchanged logic paths)

| Component | Reuse | 1m adjustment |
|-----------|-------|---------------|
| `strategy_preset: stoch_rsi_ens` | ✓ | Indicator periods unchanged initially |
| `enable_regime_selector` | ✓ | HMM context window shrinks — monitor regime stability |
| `live_entry_guards` | ✓ | Scale spacing/cooldowns; expect ↑ `duplicate_side` rejections |
| `enable_execution_helpers_parity` | ✓ | **Must** ablate SL/TP grid for scalp economics |
| `enable_live_execution_model` + dry run | ✓ | Same paper/testnet connector |
| `micro_confirmation` | ✗ off | Was 1m-on-15m overlay |
| `trailing_stop` | off (same) | Champion H1 showed regression with trail on |

### Economic model

From `trading_bot/fee_math.py` and `docs/plans/SLOT_RELEASE.md`:

| Concept | @ `fee_rate=0.001` |
|---------|-------------------|
| Round-trip break-even (gross) | **0.20%** |
| Technical win (2× fees) | **0.40%** |
| Champion bear_chop TP | **4.0%** (100× fee floor) |

**Scalp mindset:** Median winning trade should clear **≥0.20% gross**; target holding period **minutes–hours**, not days. Phase 1 must report **fee-adjusted expectancy** (`net_pnl / trades`, mean net per trade, % trades above BE).

Proposed initial scalp exit grid (Phase 1 ablation — not champion defaults):

| Regime | SL (gross %) | TP (gross %) | Notes |
|--------|-------------|-------------|-------|
| bear_chop | 0.35 | 0.45 | Slightly asymmetric for fee clearance |
| bear_trend | 0.50 | 0.60 | Wider but still << champion 5%/4% |
| default | 0.40 | 0.50 | Fallback |

If grid search shows all cells fee-negative on 60d → **kill at Phase 1**.

### Phase 1 — 60d harness gate

**Runs (worktree, both with `--export-csv`):**

```bash
# Baseline reference (15m H1 — already validated)
python tests/test_180day_backtest.py --days 60 --interval 15m --export-csv \
  --config experiments/configs/paper_stoch_minimal_v1_bc72h_progress_soak_dynamic_guards.yaml

# Experiment (1m scalp config)
python tests/test_180day_backtest.py --days 60 --interval 1m --export-csv \
  --config experiments/configs/paper_stoch_minimal_v1_scalp_1m.yaml
```

**Also run** `scripts/run_harness_signal_replay.py --paper` for paper-path parity smoke.

**Mandatory checks (AGENTS.md):**

1. `docs/backtester-invariants.md` smoke pass
2. `backtest_detailed_export: true` on experiment config
3. `/analyze-export` slices: regime × strategy × exit_reason × fee-adjusted mean
4. Compare: trade count, net PnL, SL rate, `duplicate_side` proxy (re-entry blocks), mean hold time

**Kill criteria (Phase 1 → stop):**

| Signal | Threshold |
|--------|-----------|
| Fee-adjusted total PnL | **< −$50** on 60d (clearly negative after fees) |
| Mean net per trade | **< −0.05%** of notional |
| Trade count explosion | **> 15× champion** with worse net/trade (noise churn) |
| Invariant violation | Any lookahead / sizing floor breach |

**Proceed criteria (Phase 1 → Phase 2):**

- Fee-adjusted PnL **≥ 0** OR within **±$30** of zero with **positive technical-win rate > 40%** and improving vs coarse 15m-density baseline
- No invariant failures
- Isolation PRs merged and tested

### Phase 2 — Isolated 7d paper soak

**Preconditions:** Phase 1 not clearly bad; isolation fixes merged; worktree soak launcher tested.

**Launch (worktree only):**

```bash
./scripts/launch_champion_scalp_1m_soak.sh
```

**Hard excludes:**

- `scripts/launch_d1_soak.sh` — champion only
- `scripts/paper_soak_watchdog.py --champion-only` — must not list `champion_scalp_1m`
- `post_burnin_restart.sh` / `restart_d1_after_halt.py` — champion paths only

**Soak duration:** 7d cumulative (segment tally pattern from `tasks/paper-soak-realism-todo.md` D2).

**Daily audit:**

- `scripts/paper_soak_daily.py` with `--arm champion_scalp_1m`
- `scripts/soak_funnel_report.py` — verify `signals_unique_1m` not inflated vs poll batches
- Rejection breakdown: `duplicate_side`, `global_same_side_symbol_cap`, `low_confidence`

### Phase 3 — Decision framework

| Outcome | Criteria | Action |
|---------|----------|--------|
| **Promote learnings** | Phase 2 fee-adj 7d PnL > 0; stable ops; guard/exit insights transferable | Cherry-pick isolation fixes + guard scaling to main; document; optional champion micro-guard tuning |
| **Park as research** | Inconclusive economics but valuable telemetry | Archive worktree; keep configs; no main merge |
| **Kill** | Phase 1 or 2 clearly fee-negative; duplicate_side choke; regime context unusable @ 1m | Close worktree; write postmortem; no further soak |

---

## Alternatives Considered

### A. Run 1m soak on main with env override only

**Rejected.** `resolve_soak_arm()`, `resolve_status_path()`, and watchdog restart would corrupt champion ledger/status. Violates hard constraint.

### B. Shadow-only book (mirror champion signals at 1m)

**Deferred** (open question #5). Lower blast radius but does not test true 1m signal generation or guard interaction. Useful as Phase 2b if independent book too costly.

### C. Keep 15m primary, tighten micro_confirmation only

**Rejected for this experiment.** Tests intrabar filtering, not 1m primary hypothesis. Champion already runs this overlay.

### D. Vectorized backtester-only (skip paper soak)

**Partially accepted.** Phase 1 is harness-only. Paper soak adds connector latency, dedup, WS health, and guard non-stationarity — valuable but only after harness gate.

### E. Immediate SL/TP rewrite in `execution_helpers.py`

**Rejected for Phase 0.** Use config-driven regime overrides first (same path as champion). Code changes only if config grid insufficient.

---

## Risks

| Risk | Severity | Mitigation |
|------|----------|------------|
| **Champion soak disturbance** | Critical | Worktree-only edits; preflight script checks PID ~3066213 + ledger mtime; no shared launch scripts |
| **`resolve_soak_arm()` ledger collision** | High | PR-1 isolation fix + unit tests before Phase 2 |
| **`soak_metrics` 15m dedup** | High | Parameterize bar minutes; dual metric keys during transition |
| **HMM 1000 bars @ 1m ≈ 17h context** | High | Monitor regime flip rate; optional `live_hmm_refresh_bars: 15000` ablation; document in results |
| **`duplicate_side` ~100% at volume (sacred)** | High | Expect amplification at 1m; scale cooldowns; report rejection share; do not weaken dedup without evidence |
| **Swing-scale SL/TP (5–20%)** | High | Phase 1 scalp exit grid ablation; never run 1m with champion default TP |
| **Poll batch inflation** | Medium | Use `signals_unique_{tf}` not `signals_poll_batches`; watchdog rules per-arm |
| **Grafana dashboards hardcode `champion_bc72h_progress_dynamic`** | Medium | Optional dashboard variable; worktree uses exporter with `arm` label |
| **Data volume / harness runtime @ 1m 60d** | Medium | Run worktree with adequate disk; expect ~15× bar count vs 15m |
| **Micro_confirmation disabled → behavior shift** | Medium | Document as intentional; not comparable to champion micro path |
| **Guard spacing still in minutes** | Medium | Convert `min_spacing_minutes` → bar-aware config in follow-up if needed |

---

## Observability

### Status & ledger paths (experiment arm)

| Artifact | Path |
|----------|------|
| Status | `logs/paper_status/champion_scalp_1m_status.json` |
| PID | `logs/paper_status/champion_scalp_1m.pid` |
| Ops counters | `logs/paper_status/ledger/champion_scalp_1m_ops_counters.json` |
| Closed trades | `logs/paper_status/ledger/champion_scalp_1m_closed_trades.jsonl` |
| Rich signals | `logs/paper_rich/champion_scalp_1m/paper_signals_YYYYMMDD.jsonl` |
| Soak log | `logs/paper_status/champion_scalp_1m_soak.log` |

### Key metrics

| Metric | Source | Notes |
|--------|--------|-------|
| `signals_unique_1m` | `soak_metrics.signal_funnel()` | Authoritative signal frequency |
| `poll_to_unique_ratio` | funnel | Alert if > 5× (existing champion rule) |
| `rejections_duplicate_side` | soak_metrics | Expect elevated vs 15m champion |
| Fee-adjusted realized PnL | ledger summary | Primary economic KPI |
| Mean hold time (hours) | closed trades | Should drop vs champion |
| `% trades net > 0` | analyze-export | Technical win rate |
| Regime distribution | rich jsonl | Detect HMM instability @ 1m |
| `last_cap_block_atr_pct` | soak_metrics | Cap pressure indicator |

### Verification commands

```bash
# Phase 1 harness
python tests/test_180day_backtest.py --days 60 --interval 1m --export-csv

# Invariant smoke
python -m pytest tests/test_30day_backtest.py -q

# Isolation tests
python -m pytest tests/test_soak_persistence.py tests/test_observability_arm.py -q

# Phase 2 daily
python scripts/paper_soak_daily.py --arm champion_scalp_1m
python scripts/soak_funnel_report.py --status logs/paper_status/champion_scalp_1m_status.json
```

### Champion protection preflight (run before any worktree soak)

```bash
# Must NOT match worktree PID; ledger files must not be open for write by worktree
ps -p 3066213 -o pid,cmd
ls -la logs/paper_status/champion_status.json logs/paper_status/ledger/champion_*
```

---

## Rollout Plan

### Phase 0 — Design + worktree (current)

| Step | Deliverable | Soak? |
|------|-------------|-------|
| 0.1 | This design doc + charter | No |
| 0.2 | `setup_champion_scalp_1m_worktree.sh` | No |
| 0.3 | Scaffold config `paper_stoch_minimal_v1_scalp_1m.yaml` | No |
| 0.4 | Champion protection preflight script | No |
| 0.5 | PR plan approved | No |

**Exit:** Worktree exists; charter on disk; **zero** new soak processes.

### Phase 1 — 60d harness gate

| Step | Deliverable |
|------|-------------|
| 1.1 | Isolation PRs merged in worktree (arm persistence, status, metrics) |
| 1.2 | Scalp exit grid defined in experiment config |
| 1.3 | 60d harness: 1m experiment + 15m H1 baseline |
| 1.4 | analyze-export report + kill/proceed decision memo |

**Exit:** Proceed to Phase 2 **only** if not clearly fee-negative.

### Phase 2 — Isolated paper soak

| Step | Deliverable |
|------|-------------|
| 2.1 | `launch_champion_scalp_1m_soak.sh` + qualification skip list |
| 2.2 | 7d cumulative soak with daily rollups |
| 2.3 | Watchdog **exclusion** verified (champion restarts unaffected) |
| 2.4 | Mid-soak harness spot-check (60d partial or 7d window replay) |

**Exit:** 7d artifact package for Phase 3 decision.

### Phase 3 — Decision

| Step | Deliverable |
|------|-------------|
| 3.1 | Decision memo: promote / park / kill |
| 3.2 | If promote: cherry-pick PRs to main with governance updates |
| 3.3 | If kill: archive worktree + `tasks/lessons.md` entry |

---

## Open Questions

*User has not answered — listed for Phase 0/1 resolution:*

1. **Harness replay first vs straight live paper?**  
   Design default: **harness first** (Phase 1 gate). Paper soak only if harness not clearly bad.

2. **BE definition: strict 0.2% technical win vs "any green after N minutes"?**  
   Design default: **strict fee math** (`round_trip_fee_pct` @ 0.001 = 0.2% gross BE; technical win = 0.4%). Optional secondary KPI: `% positions green after 30/60m` for rotation quality.

3. **BTC-only vs multi-symbol?**  
   Design default: **BTC/USDT only** (champion parity). Multi-symbol deferred — guard caps and `duplicate_side` interact badly at 1m.

4. **Success bar: fee-adjusted 7d positive vs match champion $/day at higher frequency?**  
   Design default: **fee-adjusted 7d positive** is minimum bar; $/day parity is stretch goal. Report both: `net_pnl/day` and `net_pnl/trade`.

5. **Fully independent book vs shadow-only?**  
   Design default: **fully independent book** in `champion_scalp_1m` arm. Shadow-only retained as fallback if isolation fixes slip schedule.

---

## Key Decisions

| # | Decision | Rationale |
|---|----------|-----------|
| KD-1 | **Isolated git worktree** (`experiment/champion-scalp-1m`) | Only enforceable way to meet hard constraint; matches GRC/opportunity-perception precedent |
| KD-2 | **New arm namespace `champion_scalp_1m`** | Prevents ledger/status collision with `champion_bc72h_progress_dynamic` |
| KD-3 | **Harness-first gating (Phase 1)** | Cheaper kill signal; AGENTS.md verification culture; avoids 7d sunk cost on fee-negative economics |
| KD-4 | **Disable `micro_confirmation` at 1m primary** | Module explicitly documents 15m decision grid + 1m overlay; enabling at 1m primary is undefined |
| KD-5 | **Scalp exit grid via config ablation, not code fork** | Minimal impact; champion swing SL/TP (5–20%) incompatible with 0.2% fee floor |
| KD-6 | **Fix persistence/observability before Phase 2** | `resolve_soak_arm()` and 15m dedup make custom-arm soak metrics unreliable today |
| KD-7 | **Exclude experiment from champion watchdog** | Watchdog calls `launch_d1_soak.sh --champion-only`; experiment must use separate launcher |
| KD-8 | **Initial HMM refresh bars unchanged (1000)** | Control variable for first ablation; context shrink documented as risk with optional follow-up |
| KD-9 | **Kill on clearly negative fee-adjusted expectancy** | Break-even-or-better mindset requires early exit; no "wait for 30d" without positive harness |
| KD-10 | **BTC-only, paper mode, harness execution path on** | Matches champion connector posture; isolates timeframe hypothesis |

---

## PR Plan

### PR-0: Experiment charter + worktree bootstrap (no runtime changes)

**Title:** `docs: champion 1m scalp experiment charter and worktree bootstrap`

**Files/components:**
- `docs/worktrees/CHAMPION_SCALP_1M_CHARTER.md` (new)
- `scripts/setup_champion_scalp_1m_worktree.sh` (new)
- `docs/worktrees/CHAMPION_SCALP_1M_POINTER.md` (new — main-repo pointer, mirrors GRC pattern)

**Dependencies:** None

**Description:** Documents hard constraint, branch/path, champion PID exclusion, and bootstrap script. No soak launched. Main-repo pointer only.

---

### PR-1: Custom arm isolation for soak persistence

**Title:** `fix(soak): preserve custom paper_soak_arm in ledger and status paths`

**Files/components:**
- `trading_bot/soak_persistence.py` — `resolve_soak_arm()`
- `trading_bot/status_snapshot.py` — `resolve_status_path()`, `_sync_arm_pidfile()`
- `trading_bot/soak_event_scanner.py` — `ledger_arm_from_status()`
- `trading_bot/champion_signals_paths.py` — arm passthrough
- `tests/test_soak_persistence.py`, `tests/test_observability_arm.py`, `tests/test_soak_event_scanner.py` (new cases)

**Dependencies:** PR-0

**Description:** When `paper_soak_arm=champion_scalp_1m`, ledger files, status json, pid file, and rich log dirs use that arm verbatim. Legacy `champion` / `sacred` behavior unchanged.

---

### PR-2: Timeframe-aware soak metrics dedup

**Title:** `feat(soak): parameterize signal dedup bar minutes from config timeframe`

**Files/components:**
- `trading_bot/soak_metrics.py` — `_PRIMARY_BAR_MINUTES` → config-driven
- `trading_bot/engine.py` — pass bar minutes into `SoakMetrics` init
- `trading_bot/soak_prometheus.py`, `scripts/champion_prometheus_exporter.py` — optional `signals_unique_1m` label
- `tests/test_soak_behavior_audit.py`

**Dependencies:** PR-1

**Description:** 1m soak reports honest `signals_unique_1m`; champion continues emitting `signals_unique_15m` for backward compatibility.

---

### PR-3: Experiment config scaffold (1m scalp fork)

**Title:** `experiment: add paper_stoch_minimal_v1_scalp_1m.yaml config fork`

**Files/components:**
- `experiments/configs/paper_stoch_minimal_v1_scalp_1m.yaml` (new)
- `experiments/configs/README.md` or `tasks/champion-scalp-1m-inventory.md` (new — effective runtime map)

**Dependencies:** PR-0

**Description:** Fork champion yaml with 1m timeframe, `micro_confirmation: false`, `paper_soak_arm: champion_scalp_1m`, explicit `paper_status_file`, scaled cooldowns/spacing, reduced `max_hold_hours`. Initial scalp SL/TP grid marked `TBD` until PR-4 ablation.

---

### PR-4: Phase 1 harness ablation — scalp exit grid + 60d artifacts

**Title:** `experiment: 1m scalp 60d harness ablation vs 15m H1 baseline`

**Files/components:**
- `experiments/configs/paper_stoch_minimal_v1_scalp_1m.yaml` — finalize exit grid
- `experiments/champion-scalp-1m/phase1_harness/` (new — logs, CSV, decision memo)
- `scripts/run_champion_scalp_1m_phase1.sh` (new — wraps harness + analyze-export)

**Dependencies:** PR-2, PR-3

**Description:** Runs 60d @ 1m and 60d @ 15m baseline with `--export-csv`, invariant smoke, fee-adjusted comparison table, kill/proceed memo. **No paper soak.**

---

### PR-5: Isolated soak launcher + champion protection preflight

**Title:** `feat(scripts): launch_champion_scalp_1m_soak.sh with champion PID guard`

**Files/components:**
- `scripts/launch_champion_scalp_1m_soak.sh` (new)
- `scripts/champion_soak_guard.sh` (new — verifies PID ~3066213 healthy, refuses if ledger collision detected)
- `scripts/paper_soak_watchdog.py` — document/exclude custom arms from restart list

**Dependencies:** PR-1, PR-4 (proceed decision)

**Description:** Detached soak launcher for worktree only. Fails closed if champion PID not running or misconfigured. Not wired into `launch_d1_soak.sh`.

---

### PR-6: Phase 2 soak operations + daily reporting

**Title:** `ops: champion_scalp_1m 7d soak daily rollup and funnel reporting`

**Files/components:**
- `scripts/paper_soak_daily.py` — `--arm champion_scalp_1m` support
- `scripts/soak_funnel_report.py` — timeframe-aware labels
- `tasks/champion-scalp-1m-soak-log.md` (new)

**Dependencies:** PR-5

**Description:** Seven-day cumulative soak with daily artifacts, rejection breakdown, fee-adjusted PnL tracking. Confirms watchdog did not restart champion.

---

### PR-7: Phase 3 decision + promotion cherry-picks (conditional)

**Title:** `docs: champion 1m scalp phase 3 decision and promotion package`

**Files/components:**
- `docs/experiments/champion-scalp-1m-decision-2026-*.md` (new)
- `tasks/lessons.md` (entry if kill or promote)
- Cherry-pick PR-1 + PR-2 to main if promoted

**Dependencies:** PR-6

**Description:** Records promote/park/kill outcome. If promote: isolation fixes merge to main. If kill: worktree archived, no main merge.

---

### PR-8 (optional): Grafana arm template for experiment

**Title:** `monitoring: add champion_scalp_1m dashboard variables`

**Files/components:**
- `monitoring/grafana/dashboards/paper_soak_overview.json`
- `scripts/champion_prometheus_exporter.py`

**Dependencies:** PR-2, PR-6

**Description:** Optional observability; not required for Phase 2 gate. Adds `$champion_arm` option value `champion_scalp_1m`.

---

## References

| Document / artifact | Path |
|---------------------|------|
| Champion soak config (sacred — do not edit for experiment) | `experiments/configs/paper_stoch_minimal_v1_bc72h_progress_soak_dynamic_guards.yaml` |
| Champion config inventory | `tasks/champion-config-inventory.md` |
| Agent verification culture | `AGENTS.md` |
| Fee / technical win math | `trading_bot/fee_math.py`, `docs/plans/SLOT_RELEASE.md` |
| Micro confirmation (15m grid) | `trading_bot/micro_confirmation.py` |
| Soak metrics (15m dedup) | `trading_bot/soak_metrics.py` |
| Arm resolution (ledger collision) | `trading_bot/soak_persistence.py` |
| Status path routing | `trading_bot/status_snapshot.py` |
| Worktree precedent | `docs/worktrees/GRC_BEAR_SPOT_WORKTREE.md` |
| Paper soak realism phases | `tasks/paper-soak-realism-todo.md` |
| Backtest skill / harness | `.grok/skills/backtest/SKILL.md`, `tests/test_180day_backtest.py` |
| Explorer handoffs (referenced, not found on disk) | `docs/handoffs/champion-scalp-1m-explorer-*.md` |

---

*End of design document.*