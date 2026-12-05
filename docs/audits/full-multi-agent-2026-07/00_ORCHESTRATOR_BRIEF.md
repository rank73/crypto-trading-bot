# Full Multi-Agent Audit — Orchestrator Brief

**Campaign:** Full multi-agent component audit of crypto-trading-bot-clean  
**Phase:** 1 — Context load + intake (started 2026-07-14)  
**Orchestrator:** Lead auditor (this session)  
**Repo:** `.`  
**Branch:** `integration/transition-post-batch2`

---

## Mission

1. **Phase 1 (now):** Comprehensive multi-agent audit of every major component; produce a single structured report with evidence, severity, and improvement hypotheses.
2. **Phase 2 (later):** Use the report to iterate, test, and either discover a robust edge or confirm/fix the lack of one.

## Binding hierarchy (2026-07-14 amendment)

> **Champion Soak is the single source of truth for live economics.**  
> Config: `paper_stoch_minimal_v1_bc72h_progress_soak_dynamic_guards.yaml`  
> Only arm that matters for **promotion** and **edge**.  
> **H1 harness** = offline research gold standard to beat/explain.  
> **Sacred** (`max_volume.yaml`) = secondary comparator only — multi-market, different regimes, known issues; **never peer, never gold standard**.  
> Other soaks (GRC, micro, RTHI, …) = exploratory only.  
> Full detail: `01_SCOPE_FREEZE.md`

## Agent roster (planned)

| Agent ID | Domain | Primary focus |
|----------|--------|----------------|
| A1 | Architecture & Code Quality | Module boundaries, dual-path (BT vs paper/live), complexity, test coverage |
| A2 | Data Pipeline & Feature Integrity | OHLCV, regime/HMM, look-ahead, feature leaks, freshness |
| A3 | Strategy & Signal Generation | Stoch champion, RAP, filters, multi-strat legacy, signal quality |
| A4 | Risk & Position Sizing | Kelly, caps, DD kill switch, pre-trade gates, exposure |
| A5 | Execution, Slippage & Infra | Fees, funding, fills, adapter, connector, latency realism |
| A6 | Performance & Statistical Validation | H1 edge significance, soak vs BT, regimes, overfit |
| A7 | Security, Logging, Error Handling & Resilience | Secrets, watchdog, ledger, HALTs, ops metrics |

Shared KB: this directory (`docs/audits/full-multi-agent-2026-07/`).

---

## Loaded project context (orchestrator baseline)

### What the system is

- Python trading stack centered on `trading_bot/` + `main.py`.
- **Research platform** = vectorized backtester + harness (`vectorized_backtester.py`, `tests/test_180day_backtest.py`, execution helpers, IL stack).
- **Paper/live path** = `TradeEngine` + connectors + soak ops; historically lagged research stack; parity work advanced through June–July 2026.
- **Philosophy (research):** volume-first + soft advisory intelligence; hard gates discouraged without proof.
- **Current paper champion (ops):** simplified **stoch-only** ablation winner (S4 lineage), not the full June hybrid IL stack.

### Current production / soak reality (as of 2026-07-14)

| Item | Value |
|------|-------|
| Primary champion process | PID 142845 — `paper_stoch_minimal_v1_bc72h_progress_soak_dynamic_guards.yaml` |
| Sacred parallel | `max_volume.yaml` (PID 10712) |
| Other soaks | GRC bear spot, micro capacity v2, RTHI witness |
| Status snapshot | `closed_trades=27`, `realized_pnl≈+$28`, `uPnL≈−$16`, equity≈$10,012, DD 0.16%, kill switch OFF, equity drift $0 |
| Ledger exit mix (27) | trailing_stop 14, stale_restored_purge 5, TP 3, manual 3, slot_release 2 — **0 stop_loss / max_hold** historically flagged |
| H1 harness baseline | 171 trades, +$316.40, 45% WR (funding ON, max_hold 336h) — paper engine ≡ harness on H1 (D2.2) |
| D2 segments | cumulative_runtime_h **357h** (target 168h met as of 2026-07-08 snapshot) |
| Jul 9 diagnostic | Ops healthy; economic validation weak; trailing incident + exit-path fidelity issues |

### Critical dual-path fact (audit seed)

- Sophisticated IL / dyn ensemble / upstream tags / rich empirical tables live mainly on **backtester research path**.
- **Live champion soak** deliberately runs **simplified** stack: stoch only, IL off, upstream off, RAP territory widen, signal_filtering, Kelly+regime SL/TP via exec helpers, funding, max_hold.
- Ablation memo: IL $0 delta on path; upstream proxies **hurt**; multi-strat no lift post-upstream strip; RAP territory widen material.

### Known prior findings (seed backlog for agents — not final audit conclusions)

From `docs/diagnostics/CHAMPION_SOAK_E2E_DIAGNOSTIC_2026-07-09.md` and AGENTS/startup docs:

- **P0 (fixed):** trailing decimal-as-percent + trail on restored legs.
- **P1 open (as of Jul 9):** session counters, duplicate closes, trailing default on restore, false equity HALTs, gauge-as-counter metrics.
- **Structural concern:** soak exit mix ≠ H1 (SL/TP/max_hold vs trailing/purge).
- **Regime mismatch risk:** live `detect_regime` labels vs 4-state HMM (noted in startup prompt).
- **Accounting:** dual exit path may inflate in-memory realized_pnl; ledger dedup mitigates.
- **Edge hypothesis:** “trades okay” but may lack statistically robust edge after costs/regimes.

### Key code areas (map)

| Area | Paths |
|------|-------|
| Entry | `main.py` |
| Engine | `trading_bot/engine.py`, `harness_signal_pipeline.py`, `harness_execution_bridge.py` |
| Strategies | `trading_bot/strategies/*`, `strategy_factory.py`, `strategy_manager.py` |
| Regime | `regime.py`, `regime_hmm.py`, `regime_service.py`, `regime_selector.py` |
| Risk | `risk_manager.py`, Kelly helpers, entry guards |
| Execution | `execution.py`, `execution_helpers.py`, `live_execution_adapter.py`, `fee_math.py`, `funding.py` |
| Data | `data_loader.py`, `connector.py`, `websocket.py`, `historical_data_sync.py` |
| Backtest | `vectorized_backtester.py` |
| IL / features | `strategies/helpers/intelligence_layer.py`, runners, rich state |
| Ops / soak | `soak_*.py`, `status_snapshot.py`, scripts under `scripts/`, `logs/paper_status/` |
| Configs | `experiments/configs/*`, root `config.yaml` |

### Docs agents must respect

- `AGENTS.md` — verification culture, no hard gates without proof, paper/live lag
- `PRODUCTION.md` — research hybrid vs Phase 5 flip-switch notes
- `NEW_INSTANCE_STARTUP_PROMPT.md` — champion/soak truth for ops
- `docs/backtester-invariants.md`
- `docs/diagnostics/CHAMPION_SOAK_E2E_DIAGNOSTIC_2026-07-09.md`
- `logs/simplification/ablation_decision.md`
- `tasks/paper-soak-summary.md`, `tasks/d2-segmented-gate.md`, `tasks/lessons.md`

---

## Intake status

- [x] Repo structure + AGENTS/PRODUCTION/startup loaded
- [x] Live processes + champion_status + ledger exit mix sampled
- [ ] User answers to Phase-1 intake questionnaire (blocking full agent launch)
- [ ] Agent parallel wave 1
- [ ] Cross-validation + consolidated progress report v0.1

## Severity scale (shared)

| Sev | Meaning |
|-----|---------|
| P0 | Safety / capital / integrity failure; stop or fix immediately |
| P1 | Material edge/validity distortion; blocks promotion claims |
| P2 | Significant quality/ops gap; fix in next iteration |
| P3 | Hygiene, observability, tech debt |
| INFO | Strength or neutral observation |

## Finding template (shared)

```
ID: A{agent}-{nnn}
Severity: P0|P1|P2|P3|INFO
Component: ...
Claim: ...
Evidence: paths / metrics / artifacts
Impact on edge validity: ...
Hypothesis / recommendation: ...
Confidence: high|med|low
Cross-refs: ...
```

---

**Next:** User intake → freeze audit scope → launch A1–A7 in parallel → synthesize.
