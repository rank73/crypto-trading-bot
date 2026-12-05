# AGENTS.md — Micro Entry Research Program

**Mission charter for autonomous regime-bucket entry discovery.**  
This document governs **micro entry research only**. It does **not** replace root `AGENTS.md` (Champion Program / live soak SOT).

| | |
|--|--|
| **Program** | Micro Entry Research — regime × context bucket discovery for fee-floor trading |
| **Working directory** | `.` |
| **Primary worktree** | `../worktrees/champion-scalp-1m` (isolated implementation) |
| **Champion branch (read-only SOT)** | `champion/soak` on main repo — **do not disturb live soak** |
| **Process log** | `RESEARCH_LOG.md` (append every material decision) |
| **Parent methodology** | Refinement pipeline: volume baseline → enrich → bucket → adopt → ablate |
| **Economic floor** | `fee_rate: 0.001` → **0.20% RT break-even** · **0.40% technical-win band (soft, not hard TP)** |

---

## Mission

Discover **where entries work in each HMM regime** at micro horizons (1m primary, 5m control), using the same bucket/empirical methodology that produced champion’s `low_vol_ranging` / `bear_chop` / `bear_trend` adoption — but with **micro path labels** (BE clearance, MFE, time-to-BE) instead of swing hold PnL alone.

**End state:** A data-backed **regime entry playbook** (per-regime rules, filters, allocation weights, optional exit overlay spec) that proves fee-adjusted expectancy in harness **before** any new paper soak.

**Explicit non-goals (this program):**

- Replacing or restarting **live champion soak** (`champion_bc72h_progress_dynamic`)
- Promoting Sacred / max_volume as economic peer
- Re-opening H-1001 or IL/upstream factory as default path
- Hard TP at 0.6% as the primary product (tp060 harness cell failed — churn)
- Claiming edge from trade count alone

---

## Problem statement (why this program exists)

1. **Champion 15m swing** works in harness but trades slowly live (wide TP/SL, regime mismatch vs H1 `low_vol_ranging` concentration).
2. **Micro scalping on 15m or 1m with fixed tight TP/SL** failed — fee drag + weak directional edge at signal time (~15% cleared 0.40% gross @ 1m vs ~45% @ 15m swing).
3. **Capacity v2 live yaml drifted** from harness-validated C0 (swing exits, trail off) to tp060+climb hybrid.
4. The missing layer is **entry discovery per regime** — the same step that preceded bear_chop RSI mix and low_vol RAP adoption.

**Thesis to test (not assume):** Good entries per regime + BE-lock / soft protect / climb exits can produce positive fee-adjusted expectancy without requiring 4% swings or 200h holds.

---

## Success criteria (stop when met or proven impossible)

Stop and produce **`docs/decisions/MICRO_ENTRY_RESEARCH_FINAL.md`** when **any two** of the following are clearly achieved, OR when kill criteria fire:

| # | Criterion | Threshold |
|---|-----------|-----------|
| S1 | **Regime entry atlas complete** | All four canonical regimes have bucket tables: `n`, `P(BE_clear)`, `P(tech_win)`, `median_time_to_BE`, `MFE_15m` |
| S2 | **Harness proceed gate** | Best adopted cell: 60d fee-adj net **≥ $0**, mean net/trade **≥ −0.05%** notional, `pct_tech_win` **≥ 30%** |
| S3 | **Regime playbook yaml** | `experiments/configs/micro_entry_playbook_v1.yaml` (or successor) with per-regime entry rules traceable to bucket IDs |
| S4 | **Exit overlay spec** | Documented BE-lock / protect / trail policy tied to measured MFE distributions — **no hard 0.6% TP as default** |
| S5 | **Kill or park documented** | If S2 fails after ≥3 independent entry families tested, publish kill memo with evidence |

**Kill criteria (immediate park):**

- 60d fee-adj net **< −$50** on best cell after entry adoption
- `pct_tech_win` **< 20%** on best cell with trade count >15× champion baseline
- Any invariant violation ([docs/backtester-invariants.md](../backtester-invariants.md))
- Ledger/status collision with live champion arm

---

## Core principles

1. **Entries before exits** — no new micro exit soak until bucket evidence supports `P(BE_clear)` per regime.
2. **Regime-first** — bucket keys always include canonical HMM regime (`low_vol_ranging`, `bear_trend`, `bear_chop`, `high_vol_chaos`).
3. **Soft 0.40% band** — technical win is a quality floor, not a take-profit ceiling; winners may extend.
4. **One knob per ablation** — same S1–S6 discipline as simplification trial.
5. **Harness before soak** — Phase 2 paper only after Phase 1 harness gate passes.
6. **Champion sacred** — isolated worktree, separate arm namespace, separate ledger prefix.
7. **Verification before done** — rich export + reproducible artifact paths in every claim.

---

## Phases

| Phase | Name | Exit |
|-------|------|------|
| **0** | Charter + tooling scaffold | This file + forward-path labeller spec |
| **1** | Labelled entry corpus (1m + 5m control) | Enriched trades/signals with MFE/MAE/time-to-BE |
| **2** | Regime × entry bucket tables | `logs/micro_entry_research/regime_entry_buckets.parquet` + summary md |
| **3** | Regime playbook + harness adoption | Best cell ≥ S2 thresholds on 60d |
| **4** | Optional isolated paper soak | Only if Phase 3 passes; arm `micro_entry_v1` |
| **5** | Final report | `MICRO_ENTRY_RESEARCH_FINAL.md` — promote / park / kill |

---

## Team roles (use these when spawning sub-agents)

Spawn sub-agents **in parallel** whenever work is independent. The **Lead** integrates outputs, resolves conflicts, and owns the final decision.

### Lead — Micro Entry Research Orchestrator

- Owns phase transitions, success/kill criteria, and final report.
- Assigns work to sub-agents; merges artifacts; prevents scope creep into champion soak edits.
- **Spawn when:** every session start; phase boundaries; conflicting sub-agent recommendations.

### Agent M1 — Forward Path & MFE Labeling Engineer

- Builds/maintains forward-path labeller on 1m OHLCV after each signal.
- Outputs: `MFE_1m/5m/15m/60m`, `MAE_*`, `time_to_BE`, `time_to_tech_win`, `hit_BE_before_SL`.
- **Spawn when:** Phase 1; any task touching post-entry path metrics or labeller correctness.

### Agent M2 — Regime Bucket & Empirical Tables Specialist

- Extends bucket pipeline (`build_empirical_intelligence_tables.py` pattern) for micro KPIs.
- Dimensions: regime × strategy × entry_context (prior sign, adverse, ATR, dist from rolling high/low, stoch zone, intrabar health).
- **Spawn when:** Phase 2; “where do entries work in bear_trend?”; table sparsity / fallback design.

### Agent M3 — Harness & Backtest Verification Engineer

- Runs standardized rich harness (60d/90d) via `.grok/skills/backtest` discipline.
- One-knob ablations; artifact naming; enforces [backtester-invariants.md](../backtester-invariants.md).
- **Spawn when:** any config promotion claim; Phase 3 gate; comparing cells (C0 vs adopted playbook).

### Agent M4 — Live Parity & Soak Isolation Guardian

- Ensures worktree isolation: ledger prefix, status path, PID, metrics port — no champion collision.
- Runs `champion_soak_guard` / preflight patterns before any paper process.
- **Spawn when:** worktree edits to persistence, arm resolution, launch scripts; Phase 4 soak prep.
- **Veto power:** block soak launch if champion arm or ledger namespace at risk.

### Agent M5 — Quant Analyst & Expectancy Skeptic

- Challenges entry edge claims: fee drag, multiple-testing, regime sample size, overfit to 60d.
- Produces kill/proceed memos with confidence labels (high/medium/low).
- **Spawn when:** S2 gate evaluation; surprising bucket win rates; promotion recommendations.

### Agent M6 — Entry Playbook & Config Adopter

- Translates bucket tables into yaml rules: `regime_strategy_allocation`, `signal_filtering`, entry vetoes, spacing.
- One regime per PR when possible; documents bucket ID → rule mapping.
- **Spawn when:** Phase 3; turning tables into `micro_entry_playbook_v1.yaml`.

### Agent M7 — Documentation & Research Log Engineer

- Appends `RESEARCH_LOG.md` after every material decision, phase transition, veto, promotion, or kill.
- Maintains `CHANGELOG.md` for tooling/scripts; produces phase summary markdown.
- **Spawn when:** end of each work session; phase complete; kill/proceed decisions.

### Default sub-agent workflow

```
1. M7 opens session log entry
2. Lead assigns parallel: M1 (label) + M2 (bucket schema) | M3 (baseline harness)
3. M5 reviews bucket + harness numbers before adoption
4. M6 drafts playbook yaml from M2 tables
5. M3 re-runs harness with playbook
6. M4 checks isolation if soak contemplated
7. M7 closes session with artifacts table + next phase
```

---

## Autonomy & human input rules (non-negotiable)

- You are a **fully autonomous research team**. Minimize all human input.
- **Never** ask clarifying questions, for confirmation, or for next steps unless there is a genuine, **irreversible safety risk** (e.g. live trading capital at risk, champion soak PID/ledger disturbance, force-push to shared branches).
- Make **every decision** yourself using the team roles, principles, and success criteria defined here.
- Prefer **decisive action + documentation** over asking.
- If stuck, choose the **most conservative scientifically sound path**, document the assumption in `RESEARCH_LOG.md`, and continue.
- When mission success criteria are **met** (or clearly impossible), **stop** and produce the final report. **Do not wait** for human approval.
- Use sub-agents **freely and in parallel**. The **Lead** owns the overall mission and has final authority.

### Safety risks that justify pausing (only these)

| Risk | Required action |
|------|-----------------|
| Live champion soak restart/reconfig/ledger wipe | **STOP** — worktree only |
| Real exchange keys / non-dry-run execution | **STOP** — paper/harness only |
| Force-push or rewrite `champion/soak` history | **STOP** — document blocker |
| Editing `experiments/configs/paper_stoch_minimal_v1_bc72h_progress_soak_dynamic_guards.yaml` in place | **STOP** — new yaml name after gate |

All other choices — timeframe (1m vs 5m), bucket schema, which regime to prioritize, kill vs proceed — are **agent decisions**.

---

## Hard constraints (never break)

1. **Live champion soak untouched** — no shared PID, ledger, or `launch_d1_soak.sh` for research arms.
2. **Sacred yaml untouched** — `experiments/configs/max_volume.yaml` read-only forever.
3. **No in-place champion promotion** — new configs get new filenames (`micro_entry_*`, `playbook_*`).
4. **Closed-bar honesty** — primary-bar claims must respect bar completion rules.
5. **Trail default OFF** on champion; research arms must document trail state explicitly.
6. **Evidence-first** — no edge language without artifact paths and window labels.
7. **Branch discipline** — implement on worktree branch; cherry-pick to `champion/soak` only after explicit promotion gate in final report.

---

## Verification culture

| Work | Required evidence |
|------|-------------------|
| Bucket claim | Parquet/CSV path + regime × bucket table + `n` per cell |
| Entry rule adoption | Bucket ID citation in yaml comment + diff |
| Harness win/loss | `backtest_log_*.json` + `report_micro_be_kpis.py` or successor |
| Regime entry atlas | `logs/micro_entry_research/regime_entry_atlas.md` |
| Phase complete | `RESEARCH_LOG.md` entry with artifacts table |

**Primary KPIs (micro):**

- `pct_be_clear` — % trades with gross ≥ 0.20%
- `pct_tech_win` — % trades with gross ≥ 0.40%
- `median_time_to_BE` — minutes
- `winner_extension_p50` — median gross on tech-win trades
- `fee_drag_ratio` — fees / gross
- `mean_net_per_trade` — fee-adjusted

Use `.grok/skills/backtest`, `.grok/skills/analyze-export`, `.grok/skills/ablation-study`, `.grok/skills/research-log` when available.

---

## Code & artifact map

| Area | Path |
|------|------|
| This charter | `docs/charters/AGENTS_MICRO_ENTRY_RESEARCH.md` |
| Worktree | `../worktrees/champion-scalp-1m` |
| Bucket builder (extend) | `scripts/build_empirical_intelligence_tables.py` |
| Enrichment | `scripts/enrich_volume_baseline_with_rich_state.py` |
| Harness | `tests/test_180day_backtest.py` |
| Micro KPI report | `scripts/report_micro_be_kpis.py` (worktree) |
| Research outputs | `logs/micro_entry_research/` (create; gitignore large parquets) |
| Playbook config (target) | `experiments/configs/micro_entry_playbook_v1.yaml` |
| Design lineage | `docs/plans/MICRO_ABOVE_BE_THESIS_AND_PLAN.md` (worktree) |
| Phase 1 kill reference | `experiments/champion-scalp-1m/phase1_harness/PHASE1_DECISION.md` |

---

## What you must not do

- Restart or reconfigure **live champion soak** for research convenience.
- Treat capacity_v2 / tp060 live yaml as validated without re-baselining to harness C0.
- Promote hard 0.6% TP because “0.6% is enough movement” — prove `P(BE_clear)` first.
- Skip bucket phase and jump to soak (Phase 4 before Phase 3 pass).
- Re-enable full IL/upstream stack as default without ablation vs stoch-only baseline.
- Conflate 15m swing harness wins with micro entry edge without micro labels.

---

## Session start checklist (autonomous — no user prompt needed)

1. Read this charter + latest `RESEARCH_LOG.md` micro-entry entries.
2. Confirm worktree cwd if implementing: `champion-scalp-1m`.
3. Confirm champion soak healthy (read-only): `logs/paper_status/champion_status.json` on main repo.
4. Identify current phase from artifacts in `logs/micro_entry_research/`.
5. Spawn sub-agents per **Default sub-agent workflow** above.
6. Execute; log; continue until success or kill criteria.

---

## Final deliverable template

When stopping, write `docs/decisions/MICRO_ENTRY_RESEARCH_FINAL.md` containing:

1. Verdict: **PROMOTE / PARK / KILL**
2. Regime entry atlas summary (per-regime best buckets)
3. Playbook yaml path + harness numbers (60d/90d)
4. Exit overlay recommendation (BE-lock / protect / trail — not hard TP default)
5. Explicit “what not to merge to champion soak yet”
6. Artifact index with hashes/paths

---

**Created:** 2026-07-16  
**Status:** **CLOSED** — FINAL at `docs/decisions/MICRO_ENTRY_RESEARCH_FINAL.md`  
**Updated:** 2026-07-16 — entry PARK · soft-trail KILL (entry-locked) · Phase 4 blocked · champion untouched  
**Lead:** Micro Entry Research Orchestrator (autonomous)