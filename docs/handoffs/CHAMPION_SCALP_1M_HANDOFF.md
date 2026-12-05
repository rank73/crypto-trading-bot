# Champion 1m Scalp — Grok Build Handoff

**Created:** 2026-07-08  
**Status:** Ready for new Grok Build instance (explore → plan → implement)  
**Sacred constraint:** Do **not** disturb live champion soak (PID ~3066213)

---

## Paste this into a new Grok Build session

```
You are picking up the Champion 1m Scalp paper simulation experiment.

READ FIRST (in order):
1. docs/handoffs/CHAMPION_SCALP_1M_HANDOFF.md  (this file)
2. docs/plans/CHAMPION_SCALP_1M_DESIGN.md
3. docs/handoffs/champion-scalp-1m-explorer-*.md (3 explorer reports)
4. AGENTS.md + tasks/champion-config-inventory.md

HARD CONSTRAINT: Champion soak PID ~3066213, arm champion_bc72h_progress_dynamic,
config experiments/configs/paper_stoch_minimal_v1_bc72h_progress_soak_dynamic_guards.yaml
must keep running unchanged. Never use launch_d1_soak.sh for the scalp arm.

YOUR MISSION (phased):
- Phase 0: Bootstrap worktree experiment/champion-scalp-1m, implement PR-0/PR-1/PR-3
- Phase 1: 60d harness (1m vs 15m) — kill if fee-adjusted expectancy clearly negative
- Phase 2: 7d isolated paper soak (champion_scalp_1m arm) only if Phase 1 passes
- Phase 3: promote / park / kill

Use sub-agents:
- implementer in worktree for code changes
- reviewer after each PR
- /backtest skill for Phase 1 harness

Open questions for user (ask before Phase 2):
1. Harness-first vs straight paper? (default: harness-first)
2. BE definition: strict 0.2% vs green-after-N-minutes?
3. BTC-only vs multi-symbol?
4. Success bar: 7d fee-positive vs champion $/day parity?
5. Independent book vs shadow-only?

Start by reading the design doc PR Plan and reviewer notes in
docs/handoffs/champion-scalp-1m-design-review.md — fix Issue 1 (ledger prefix
mapping) before any soak.
```

---

## What prior session completed

| Deliverable | Path |
|-------------|------|
| Design document (approved draft) | `docs/plans/CHAMPION_SCALP_1M_DESIGN.md` |
| Design summary | `docs/handoffs/champion-scalp-1m-design-summary.md` |
| Design review (18 open issues) | `docs/handoffs/champion-scalp-1m-design-review.md` |
| Explorer: timeframe propagation | `docs/handoffs/champion-scalp-1m-explorer-timeframe.md` |
| Explorer: isolation / launch | `docs/handoffs/champion-scalp-1m-explorer-isolation.md` |
| Explorer: economics / harness | `docs/handoffs/champion-scalp-1m-explorer-economics.md` |

**Not started:** worktree creation, code changes, harness runs, paper soak.

---

## Live production state (do not touch)

| Item | Value |
|------|-------|
| PID | ~3066213 (`logs/paper_status/champion.pid`) |
| Arm | `champion_bc72h_progress_dynamic` |
| Config | `experiments/configs/paper_stoch_minimal_v1_bc72h_progress_soak_dynamic_guards.yaml` |
| Primary TF | 15m + micro_confirmation on 1m |
| Trailing | disabled (post-fix) |
| Status | `logs/paper_status/champion_status.json` |
| Rich signals | `logs/paper_rich/champion_bc72h_progress_dynamic/` |
| Ledger | `logs/paper_status/ledger/champion_*` (collapsed prefix) |
| Metrics | `:9101` (champion + sacred) |
| D2 gate | ~92h cumulative (>168h time gate passed) |

---

## Experiment summary

**Hypothesis:** Reuse champion stack (stoch minimal, regime selector, live entry guards, harness execution) at **1m primary** with break-even-or-better economics (0.2% round-trip fee floor @ `fee_rate: 0.001`).

**Arm name:** `champion_scalp_1m`  
**Worktree:** `../worktrees/champion-scalp-1m`  
**Branch:** `experiment/champion-scalp-1m`

---

## Critical codebase findings (verified)

### P0 — Ledger/status isolation

1. **`resolve_soak_arm()`** (`soak_persistence.py`) collapses custom arms → `"champion"` ledger prefix.
2. **`resolve_status_path()`** (`status_snapshot.py`) routes `paper_stoch_minimal*` configs → `champion_status.json`.
3. **`ledger_arm_from_status()`** (`soak_event_scanner.py`) collapses all `champion_*` → `"champion"`.
4. **Live champion uses arm `champion_bc72h_progress_dynamic` but ledger prefix `champion`** — PR-1 must preserve this mapping while allowing new arms verbatim.

### P1 — Observability

5. **`soak_metrics.py`** hardcodes `_PRIMARY_BAR_MINUTES = 15` — 1m soak metrics misleading until fixed.
6. **`paper_soak_daily.py`** / **`soak_funnel_report.py`** not arm-aware as design assumed.

### P2 — Economics

7. Champion regime SL/TP from `config.yaml`: bear_chop **15% SL / 20% TP** — not scalp-scale.
8. Fee floor: 0.2% round-trip BE, 0.4% technical win (2× fees).
9. Sacred `duplicate_side` ~100% rejections — expect amplification at 1m without policy changes.

### P3 — Timeframe

10. HMM `1000` bars @ 1m ≈ **17h** context vs ~10.4d @ 15m.
11. `micro_confirmation` is 15m-overlay — **disable** at 1m primary.
12. `harness_poll_regimes` is dead config (loaded, not consumed).

---

## PR plan (from design doc — reviewer-adjusted order)

| PR | Title | Phase | Blocker notes |
|----|-------|-------|---------------|
| PR-0 | Charter + worktree bootstrap | 0 | Specify base branch |
| PR-1 | Custom arm isolation (ledger/status) | 0–1 | **Preserve champion_bc72h → champion ledger** |
| PR-3 | Experiment config scaffold | 0–1 | Graft exit_strategy from config.yaml for baseline |
| PR-4 | 60d harness ablation | 1 | Can run parallel with PR-2 |
| PR-2 | Timeframe-aware soak metrics | 1 | Required before Phase 2 soak |
| PR-5 | Isolated soak launcher + PID guard | 2 | After Phase 1 pass |
| PR-6 | 7d soak ops + daily reporting | 2 | Extend daily/funnel scripts |
| PR-7 | Phase 3 decision | 3 | |
| PR-8 | Optional Grafana arm template | 2+ | Port :9103 sidecar |

---

## Suggested sub-agent split for new instance

| Agent | Task | Skill |
|-------|------|-------|
| **Explorer** (if needed) | Re-verify champion PID + ledger mtimes before work | — |
| **Implementer** | PR-0/PR-1 in worktree | execute-plan or manual |
| **Implementer** | PR-3 config + PR-4 harness script | `/backtest` skill |
| **Reviewer** | Audit PR-1 against champion ledger regression | `/review` |
| **Implementer** | PR-2 metrics + PR-5 launcher (Phase 2 only) | — |

---

## Phase 1 harness commands (templates)

```bash
cd ../worktrees/champion-scalp-1m  # after bootstrap

# 15m baseline (champion exits from config.yaml)
PYTHONPATH=. python tests/test_180day_backtest.py \
  --days 60 --interval 15m --export-csv \
  --config experiments/configs/paper_stoch_minimal_v1_bc72h_progress_soak_dynamic_guards.yaml \
  --log-file tests/logs/champion_60d_15m_baseline.json

# 1m experiment (after paper_stoch_minimal_v1_scalp_1m.yaml exists)
PYTHONPATH=. python tests/test_180day_backtest.py \
  --days 60 --interval 1m --export-csv \
  --config experiments/configs/paper_stoch_minimal_v1_scalp_1m.yaml \
  --log-file tests/logs/champion_60d_1m_scalp.json
```

Kill if: fee-adjusted PnL < −$50 on 60d, or mean net/trade < −0.05% notional, or trade count >15× champion with worse net/trade.

---

## Namespace checklist (Phase 2)

- [ ] `paper_soak_arm: champion_scalp_1m`
- [ ] `paper_status_file: logs/paper_status/champion_scalp_1m_status.json`
- [ ] PID: `logs/paper_status/champion_scalp_1m.pid` (not `champion.pid`)
- [ ] Rich: `logs/paper_rich/champion_scalp_1m/`
- [ ] Ledger: `champion_scalp_1m_*` (after PR-1)
- [ ] Metrics sidecar: `:9103` (do not repoint `:9101`)
- [ ] Never `launch_d1_soak.sh` / champion watchdog restart paths

---

## Open questions (user has not answered)

1. Harness replay first vs straight live paper?
2. BE definition: strict 0.2% technical win vs "any green after N minutes"?
3. BTC-only vs multi-symbol?
4. Success bar: fee-adjusted 7d positive vs match champion $/day at higher frequency?
5. Fully independent book vs shadow-only?

Design defaults: harness-first, strict fee math, BTC-only, fee-positive 7d minimum, independent book.

---

## Reviewer top fixes before implementation

See `docs/handoffs/champion-scalp-1m-design-review.md` for full list. Priority:

1. **Issue 1 (critical):** Ledger prefix map — `champion_bc72h_progress_dynamic` → `champion`, new arms → verbatim.
2. **Issue 2 (critical):** PID guard reads `champion.pid` + status cross-check, not hardcoded PID.
3. **Issue 7–8 (high):** Graft `exit_strategy` from `config.yaml`; fix bear_chop TP (20%, not 4%).
4. **Issue 3–4 (high):** Make daily/funnel scripts arm-aware in PR-6.

---

## Key file paths

```
experiments/configs/paper_stoch_minimal_v1_bc72h_progress_soak_dynamic_guards.yaml
config.yaml                                          # canonical exit_strategy
trading_bot/soak_persistence.py
trading_bot/soak_metrics.py
trading_bot/status_snapshot.py
trading_bot/slot_release.py
trading_bot/fee_math.py
scripts/launch_d1_soak.sh
scripts/paper_soak_watchdog.py
.grok/skills/backtest/SKILL.md
AGENTS.md
```

---

*Handoff prepared by prior Grok Build session. Next instance: start with PR-0 + revised PR-1.*