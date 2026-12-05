# New Instance Startup Prompt

> **SUPERSEDED (2026-07-22; mission updated 2026-07-23)** — Do **not** use this file as bootstrap.
>
> | Use instead | Path |
> |-------------|------|
> | **Agent rules (current)** | `AGENTS.md` — **Champion Decision Mining P1–P5** |
> | **Startup prompt (current)** | `docs/NEW_INSTANCE_CHAMPION_DECISION_MINING.md` |
> | **Program plan** | `docs/plans/CHAMPION_DECISION_MINING_PLAN.md` |
> | **Phase board** | `PHASE_STATUS.md` |
> | **Economic SOT** | `docs/decisions/CHAMPION_PROGRAM_SPINE.md` |
> | **Live Champion config** | `experiments/configs/paper_stoch_minimal_v1_bc72h_progress_soak_dynamic_guards.yaml` |
> | **Branch** | `champion/soak` |
> | **Writing** | `docs/standards/ASD_STE100_WRITING_STANDARD.md` |
>
> Content below is **historical (2026-06 Gate D / integration lane)**. Wrong branch, wrong yaml, wrong mission.

**Last updated**: 2026-06-25 (historical) · **Banner**: 2026-07-22  
**Repo**: `.`  
**Primary branch (stale)**: `integration/transition-post-batch2` → use **`champion/soak`**

Paste the **lane block** at the bottom into a new Grok session. Read `AGENTS.md` for verification culture and planning rules.

---

## 1. Pick your lane (do not mix)

| | **Integration instance** | **Research instance** |
|---|--------------------------|------------------------|
| **Purpose** | Gate D soak, live parity, watchdog ops | Next-champion discovery, ablations, HMM/strategy experiments |
| **Path** | Main repo (above) | `../worktrees/next-champion-research` |
| **Branch** | `integration/transition-post-batch2` | `research/next-champion-discovery` |
| **Champion yaml** | Run only — **do not edit** | Copy to `experiments/configs/research/` — **never edit v0** |
| **Sacred** | `max_volume.yaml` parallel — **never edit** | Paired harness compare only |
| **Soak** | Owns D2 accumulation + daily cron | No soak duty |
| **Start doc** | This file + `tasks/d2-segmented-gate.md` | `INSTANCE_MANDATE.md` + `tasks/next-champion-research-charter.md` §3 |

---

## 2. Current state (integration lane)

| Item | Value |
|------|--------|
| **Champion** | `experiments/configs/paper_stoch_minimal_v0.yaml` (S4 stoch-minimal + Lane 3 realism) |
| **H1 baseline** | 171 trades, +$316.40, 45% WR (funding ON, max_hold 336h) |
| **D1** | CONDITIONAL PASS |
| **D2** | IN PROGRESS — **~33h / 168h** cumulative (`tasks/d2-segmented-gate.md`) |
| **D2.2 harness** | Harness ≡ paper engine on H1 (171t / +$316.40) — PASS |
| **Sacred** | `max_volume.yaml` running independently |
| **Soak launcher** | Always use `bash scripts/launch_d1_soak.sh` — **not** agent background shells (10h `max_runtime` kill) |
| **Persistence** | Closed-trade ledger: `logs/paper_status/ledger/{arm}_closed_trades.jsonl`; archives on halt/restart |
| **Open issue** | Live log uses `detect_regime` (`sideways_down`); H1 uses 4-state HMM (`low_vol_ranging`, etc.). `LiveRegimeService` parity work belongs on **integration**, not research soak edits. |
| **Known bug** | Dual exit path may inflate in-memory `realized_pnl` (harness + `check_exits`); ledger dedup mitigates going forward |

Check live snapshot: `logs/paper_status/champion_status.json`

---

## 3. Champion stack (what the soak actually runs)

Ablation winner (**S4**). Not the full iter1/iter3 refinement pipeline.

| Layer | Status | Notes |
|-------|--------|-------|
| Strategy | **Stoch only**, all 4 HMM regimes | Not S5 low_vol-only gate |
| Territory widen RAP | **On** (`bad_regime_*_delta ±5`, low_vol k/OB/OS) | S6 showed −$72 without |
| IL + empirical tables | **Off** | S0 ≡ S1 ($0 delta on H1) |
| Upstream yaml proxies | **Stripped** | S2 **+$18** vs iter1 |
| Shadow / parity_il | **Off** | |
| `signal_filtering` | **On** (per-regime conf + cooldown) | |
| Exec helpers + harness path | **On** (Kelly, regime SL/TP) | |
| Funding + max_hold 336 + cap 8 | **On** (Lane 3) | |
| Rich observability | **On** (jsonl audit) | Does not filter trades |

**Original refinement process** (volume → enrich → bucket → upstream → IL): use as **offline diagnosis** and **one-knob ablations** on the research lane — not as the default factory. See research charter §3.

---

## 4. Non-negotiable rules (both lanes)

1. **Never modify** `experiments/configs/max_volume.yaml`
2. **Never in-place edit** `experiments/configs/paper_stoch_minimal_v0.yaml` — new champion → new yaml name after promotion gate
3. **Evidence-first**: harness `--export-csv` + compare artifacts before claiming wins
4. **One change per ablation** when testing strategy/config (S1–S6 discipline)
5. **Volume sacred**: paired `max_volume.yaml` on harness compares
6. Follow `AGENTS.md` — `todo_write`, plan mode for non-trivial work, verify before done

---

## 5. Reading order

### Integration instance (first 15 min)

1. This file  
2. `tasks/champion-config-inventory.md` — effective champion knobs  
3. `tasks/d2-segmented-gate.md` + `tasks/paper-soak-summary.md`  
4. `tasks/d2-parallel-work-plan.md` — parallel work while D2 runs  
5. `logs/simplification/ablation_decision.md` — why IL/upstream are off  
6. `AGENTS.md` — verification culture  

### Research instance (first 15 min)

1. `INSTANCE_MANDATE.md`  
2. `tasks/next-champion-research-charter.md` — **§3 Active vs removed**  
3. `tasks/research-lineage-audit.md` — fill Phase 0 table  
4. `tasks/SIMPLIFICATION_TRIAL_PLAN.md` — ablation ladder  
5. `logs/simplification/ablation_decision.md`  

### Archaeology only (do not treat as current ops)

- `STRATEGY_REFINEMENT_WORKTREE_PLAN.md` — iter1/iter3 era, 6-phase cell matrix  
- `docs/onboarding-prompt.md` — **stale** (Phase 0); prefer this file  
- `PRODUCTION.md` — hybrid/iter3 baseline; champion soak supersedes for Gate D  

---

## 6. Commands

### Integration — launch / restart soak (detached, survives 10h+)

```bash
cd .
bash scripts/launch_d1_soak.sh   # champion + sacred + watchdog loop
```

### Integration — daily soak habit (~5 min)

```bash
cd .
bash scripts/paper_soak_daily_cron.sh
python3 scripts/paper_soak_watchdog.py --expect-running --max-age-seconds 180
python3 scripts/paper_soak_segments.py   # D1/D2 cumulative hours
```

### Integration — champion status

```bash
python3 -c "import json; print(json.dumps(json.load(open('logs/paper_status/champion_status.json')), indent=2))"
```

### Harness — champion H1 repro (both lanes)

```bash
python3 tests/test_180day_backtest.py \
  --start-date 2026-01-01 --end-date 2026-06-06 \
  --data-file data/historical/BTCUSDT_1m_2026.csv \
  --config experiments/configs/paper_stoch_minimal_v0.yaml \
  --export-csv --log-file logs/simplification/champion_h1_repro.json
```

### Research — variant under test

```bash
cd ../worktrees/next-champion-research
mkdir -p logs/research
# configs only under experiments/configs/research/
# logs only under logs/research/
```

### Skills (diagnosis / ablation)

- `/backtest` — harness runs  
- `/analyze-export` — trade/regime diagnosis on closed-trade artifacts  
- `/ablation-study` — one-knob comparisons  

---

## 7. Key artifacts

| Path | Purpose |
|------|---------|
| `logs/paper_status/champion_status.json` | Live soak snapshot (overwritten ~60s) |
| `logs/paper_status/ledger/champion_closed_trades.jsonl` | Append-only closed-trade ledger (survives restart) |
| `logs/paper_status/archive/` | Status+ledger snapshots on halt/pre-restart |
| `logs/paper_status/d2_segments.json` | D2 cumulative runtime (gitignored) |
| `logs/simplification/d2_harness_spotcheck_harness.json` | H1 harness parity reference |
| `logs/simplification/soak_vs_h1_regime_compare.md` | Live vs H1 regime mismatch |
| `logs/simplification/ablation_summary.md` | S0–S6 numbers |
| `logs/paper_rich/paper_signals_*.jsonl` | Rich observability (audit) |

---

## 8. Promotion gate (research → integration)

Before swapping champion yaml on integration:

- [ ] Beat H1 +$316.40 (or documented Sharpe + regime rationale)  
- [ ] Walk-forward + Monte Carlo pass (`scripts/run_walkforward_minimal.py`, `scripts/run_monte_carlo_minimal.py`)  
- [ ] Regime×exit memo in `logs/research/promotion_regime_exit.md`  
- [ ] New yaml name (e.g. `paper_stoch_minimal_v1.yaml`)  

---

## 9. Paste prompts for new sessions

### Integration instance

```text
You are the INTEGRATION instance for crypto-trading-bot.

Repo: .
Branch: integration/transition-post-batch2

Read NEW_INSTANCE_STARTUP_PROMPT.md (integration lane) + AGENTS.md.

Own: D2 soak to 168h, watchdog, live parity (LiveRegimeService), Gate D summary.
Do NOT edit paper_stoch_minimal_v0.yaml or max_volume.yaml.
Do NOT run next-champion ablations here — that is the research worktree.

Daily: bash scripts/paper_soak_daily_cron.sh
```

### Research instance

```text
You are the RESEARCH instance for crypto-trading-bot.

Worktree: ../worktrees/next-champion-research
Branch: research/next-champion-discovery

Read INSTANCE_MANDATE.md and tasks/next-champion-research-charter.md §3 (active vs removed).

Baseline = S4 champion (paper_stoch_minimal_v0), NOT iter1 IL stack.
Configs: experiments/configs/research/ only. Logs: logs/research/ only.

Do NOT touch soak, paper_stoch_minimal_v0.yaml, or max_volume.yaml.
Start: Phase 0 lineage audit → H-A (regime wiring) + H-B (S5 repro).
```

---

## 10. Changelog

| Date | Change |
|------|--------|
| 2026-06-25 | Soak persistence: ledger JSONL + archive on halt; launch_d1_soak.sh required for 168h D2 |
| 2026-06-24 | Full rewrite: dual-lane bootstrap; removed ~300 lines stale 2026-06-14 iter3 session logs |
| 2026-06-24 | Added research worktree + simplification champion context |
| 2026-06-14 | (archived) iter3 lean-promote campaign — see `STRATEGY_REFINEMENT_WORKTREE_PLAN.md` |

Update this file when champion, gate status, or lane boundaries change.