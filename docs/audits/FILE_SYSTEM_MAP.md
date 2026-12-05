# FILE_SYSTEM_MAP — Production bot (file-level)

| Field | Value |
|-------|--------|
| **Date** | 2026-07-17 |
| **Bot path** | `.` |
| **Git** | `aade5c1` on `champion/soak` |
| **Scope** | Filesystem + module layout only (AGENTS.md ignored) |
| **Companion** | `docs/audits/CHAMPION_SOAK_CALL_GRAPH.md` · research `docs/audit/SYSTEM_MAP.md` |

---

## 1. What this tree is

| Layer | Role | Primary path |
|--------|------|----------------|
| **Product** | Python Binance paper/live trading core | `trading_bot/` (~38k LOC, 112 `.py`) |
| **CLI** | Mode router paper / live / (broken) backtest | `main.py` |
| **Config** | Default + experiment overlays | `config.yaml` + `experiments/configs/` (~106 YAML) |
| **Research ops** | Ablations, soak, harness, closed programs | `scripts/` (~143 py/sh) |
| **Verification** | Active pytest + package tests | `tests/` · `trading_bot/tests/` |
| **Ops** | Prometheus / Grafana / systemd | `monitoring/` |
| **Pollution** | Grok/Claude TUI source (not product) | `src/` (~35 M; gitignored for new work, still tracked) |

**Disk:** ~5.7 G total — `logs/` 2.7 G · `data/` 1.9 G · `.git` 837 M · product code small relative to artifacts.

`requirements.txt` is sparse (tabulate + prometheus_client). Core runtime deps are environment-implicit, not pinned at root.

---

## 2. Top-level tree (conceptual)

```
crypto-trading-bot-clean/
├── main.py                        # CLI: paper | live | backtest (import broken)
├── config.yaml                    # default paper surface (~48KB)
├── requirements.txt               # sparse
├── .env / .env.example
│
├── trading_bot/                   # ★ PRODUCT (~38k LOC)
├── scripts/                       # ops + research drivers
├── experiments/
│   ├── configs/                   # 106 experiment YAMLs
│   ├── champion-scalp-1m/
│   ├── tp_phase_viability/
│   └── ablation_upstream_20260704/
│
├── tests/                         # 59 active + tests/OLD/ (gitignored)
├── data/                          # 1.9G mostly gitignored
│   ├── historical/                # BTCUSDT 1m + futures um
│   ├── per_candle_* / shadow_*
│   └── persistence/ funding/
│
├── models/                        # hmm_regime_model.pkl + scaler
├── monitoring/                    # docker-compose, grafana, alerts, systemd
├── docs/                          # architecture, audits, decisions, runbooks
├── logs/                          # 2.7G runtime / research dumps
├── tasks/ lessons/ memory/
├── archive/ diagnostic-team/
├── multi_scale_path_research/     # closed program pointer
├── .worktrees/hybrid-wiring-spike/
│
└── src/                           # ⚠ TUI pollution (not trading bot)
```

---

## 3. Product package (`trading_bot/`)

```
trading_bot/                          # ~38,138 LOC
│── # Runtime spine
├── engine.py                         # TradeEngine + run_bot
├── execution.py                      # ExecutionEngine
├── execution_helpers.py              # ★ 3296 LOC SL/TP/trail/sizing
├── signal_processor.py
├── position_manager.py
├── risk_manager.py
├── strategy_manager.py
├── strategy_factory.py               # presets: legacy / stoch_minimal / stoch_rsi_ens / modern
├── strategy.py / base.py
├── connector.py                      # Binance + Mock
├── websocket.py
├── persistence.py / order_tracker.py
│
│── # Config & integrity
├── config.py / config_schema.py
├── validators.py / safe_ops.py
├── startup_diagnostics.py
├── measurement_integrity.py
│
│── # Regime
├── regime.py / regime_hmm.py / regime_service.py
├── regime_selector.py / selector_runtime.py
│
│── # Live/paper filters & parity
├── live_signal_filters.py
├── live_execution_adapter.py
├── live_reconcile.py
├── entry_guard_*.py / entry_anti_chase_filters.py
├── micro_confirmation.py
├── slot_release.py
├── shadow.py
├── harness_signal_pipeline.py / harness_execution_bridge.py
│
│── # Soak / observability
├── soak_persistence.py / soak_metrics.py / soak_prometheus.py
├── soak_grafana_api.py / soak_event_scanner.py / soak_bar_recorder.py
├── status_snapshot.py / observability.py
├── lookout_grafana_api.py / champion_signals_paths.py
├── trade_notify.py / telegram_client.py / alert_manager.py
│
│── # Data & backtest
├── data_loader.py / data_loader_optimization.py / cache.py
├── historical_data_sync.py
├── vectorized_backtester.py          # active research BT
├── backtester.py.deprecated          # main.py CLI still imports missing module
├── fee_math.py / funding.py
│
│── # Strategies
├── strategies/
│   ├── ma_crossover / rsi / stochastic / stochrsi / macd
│   ├── bollinger_bands / retracement
│   ├── state_native / state_native_ranging
│   ├── regime_allocator / kelly_position_sizer / weight_optimizer
│   └── helpers/
│       ├── strategy_runners.py       # ★ 2721 LOC
│       ├── intelligence_layer.py     # 1213 LOC
│       ├── vectorized_runner.py / signal_filters.py
│       ├── phase0_optimizer.py / batch2_rich.py / rich_state_lookup.py
│       ├── smc_proxies.py / atr_calculator.py / regime_utils.py
│       └── strategy_performance_tracker.py
│
│── # Optimization / portfolio
├── optimization/                     # optuna, train_pipeline
├── portfolio/decision_engine.py      # thin
└── tests/                            # 11 package tests
```

**LOC concentration:** `execution_helpers` + `strategy_runners` + `intelligence_layer` + `execution` + `connector` + `vectorized_backtester` + `config` ≈ half the product.

---

## 4. Mermaid — repo domains

```mermaid
flowchart TB
  subgraph entry["Entry & config"]
    MAIN["main.py"]
    CFG["config.yaml"]
    EXP["experiments/configs/*.yaml ×106"]
    ENV[".env"]
  end

  subgraph product["Product: trading_bot/"]
    ENG["engine.py"]
    SM["strategy_manager.py"]
    SF["strategy_factory.py"]
    EX["execution.py"]
    EH["execution_helpers.py"]
    CON["connector.py"]
    STRAT["strategies/* + helpers/*"]
    REG["regime_*"]
    VB["vectorized_backtester.py"]
    SOAK["soak_* / status_snapshot"]
  end

  subgraph drivers["scripts/"]
    LAUNCH["launch_*.sh"]
    HARNESS["harness / per_candle_replay"]
    RES["mspr_* / ablations / HMM train"]
    OPS["paper_soak_watchdog / exporters"]
  end

  subgraph artifacts["On-disk state (mostly gitignored)"]
    DATA["data/historical 1.8G"]
    LOGS["logs/ 2.7G"]
    MODELS["models/*.pkl"]
    PERSIST["data/persistence"]
  end

  subgraph ops["monitoring/"]
    PROM["prometheus.yml"]
    GRAF["grafana dashboards"]
    SYS["systemd units"]
  end

  subgraph noise["Non-product"]
    SRC["src/ TUI pollution ~35M"]
    ARCH["archive/ + diagnostic-team/"]
    DOCS["docs/ 153 files"]
  end

  MAIN --> CFG
  MAIN --> EXP
  MAIN --> ENG
  CFG --> ENV
  ENG --> SM
  ENG --> EX
  SM --> SF
  SM --> STRAT
  EX --> EH
  ENG --> CON
  STRAT --> REG
  HARNESS --> VB
  HARNESS --> STRAT
  LAUNCH --> MAIN
  OPS --> SOAK
  SOAK --> PROM
  CON --> DATA
  VB --> DATA
  ENG --> LOGS
  ENG --> PERSIST
  REG --> MODELS
```

---

## 5. Runtime modes

| Mode | Entry | Notes |
|------|--------|------|
| **paper** | `python main.py --config …` `mode: paper` | Champion soak; ledger when enabled |
| **live** | `mode: live` | Richer blocked unless testnet / `LIVE_RICHER_APPROVED` |
| **vectorized BT** | `tests/test_180day_backtest.py` / scripts | Research gold path |
| **CLI backtest** | `main.py backtest …` | **Broken** — imports missing `trading_bot.backtester` |
| **test** | `mode: test` | Pytest hints only |

### Config-as-switch banners (`main.run_trading`)

| Detection | Path |
|-----------|------|
| IL + RAP | UNIFIED RICHER (`modern_runners_rich` intent) |
| selector + `stoch_rsi_ens` | CHAMPION SELECTOR LIVE |
| stoch-only allocation | CHAMPION STOCH-MINIMAL |
| else | SACRED VOLUME LEGACY |

---

## 6. Scripts (by role)

| Role | Examples |
|------|----------|
| Launch soak | `launch_d1_soak.sh`, `launch_lookout.sh`, `launch_champion_*` |
| Soak health | `paper_soak_watchdog.py`, `audit_soak_integrity.py`, `analyze_soak_jsonl.py` |
| Metrics / alerts | `champion_prometheus_exporter.py`, `grafana_*_webhook.py` |
| Ablation / BT drivers | `run_lane3_ablation.py`, `run_simplification_ablation.py`, `run_monte_carlo_minimal.py` |
| Data | `consolidate_btcusdt_1m*.py`, `train_hmm*.py`, `generate_per_candle_state.py` |
| Closed research | `mspr_phase{1,2,3}_*.py`, `entry_locked_pure_exit.py` |

`scripts/` file count **exceeds** the product package — it is the research/ops control plane.

---

## 7. Tests

| Location | Count | Role |
|----------|------:|------|
| `tests/test_*.py` | 59 | Harness, soak, guards, MSPR, integrity |
| `tests/OLD/` | 24 | Archaeology (gitignored) |
| `trading_bot/tests/` | 11 | Package unit tests |

---

## 8. Data & models

| Path | Role | Git |
|------|------|-----|
| `data/historical/BTCUSDT_1m*.csv/parquet` | Offline OHLCV SOT | ignored |
| `data/historical/futures/um/` | Futures dumps | ignored |
| `data/per_candle_*`, `shadow_reference` | Research state | ignored |
| `data/persistence/`, `funding/` | Soak runtime | ignored |
| `models/hmm_regime_*.pkl` | Live HMM | tracked |

---

## 9. Monitoring tree

```
monitoring/
├── docker-compose.yml
├── prometheus.yml / alerts.yml
├── systemd/paper-soak-monitoring.service
└── grafana/
    ├── dashboards/          # champion_lookout, paper_soak, sacred, grc, …
    └── provisioning/        # datasources + alerting
```

---

## 10. File-level findings

1. **CLI backtest dead** — `main.py` imports `trading_bot.backtester`; only `backtester.py.deprecated` exists. Use `vectorized_backtester` / harness.
2. **`src/` pollution** — ~1903 TS files tracked historically; `.gitignore` documents exclusion for new work.
3. **God modules** — `execution_helpers.py`, `strategy_runners.py` dominate change risk.
4. **Dual paths** — live/paper engine vs vectorized research; many scripts exist only to measure gaps.
5. **`portfolio/decision_engine.py` thin** — architecture gap docs still accurate.
6. **Narrative lag** — `PRODUCTION.md` (2026-06 hybrid IL) vs July decisions (Champion SOT, H-1001 closed, MSPR killed). Prefer `docs/decisions/CHAMPION_PROGRAM_SPINE.md`.
7. **Positive** — clear package vs scripts vs monitoring split; soak instrumentation first-class; thoughtful `.gitignore` for bulk data.

---

## 11. Scoreboard

| Asset | Count / size |
|--------|----------------|
| `trading_bot/**/*.py` | 112 · ~38k LOC |
| `scripts/` py+sh | ~143 |
| Active tests | 59 (+11 package) |
| Experiment YAMLs | 106 |
| Docs files | 153 |
| `src/` pollution | ~1.9k TS tracked |
| Logs / historical data | 2.7 G / ~1.8 G |
| Full tree | ~5.7 G |

---

## 12. Related artifacts

| Doc | Path |
|-----|------|
| Champion call graph (this audit B) | `docs/audits/CHAMPION_SOAK_CALL_GRAPH.md` |
| Multi-agent audit v0.1 | `docs/audits/full-multi-agent-2026-07/` |
| Champion spine | `docs/decisions/CHAMPION_PROGRAM_SPINE.md` |
| Research Phase 0 maps | research repo `docs/audit/{SYSTEM_MAP,EDGE_CLAIMS,OPEN_RISKS}.md` |
