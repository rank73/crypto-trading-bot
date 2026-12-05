# CHAMPION_SOAK_CALL_GRAPH — Deep module map (live economic path)

| Field | Value |
|-------|--------|
| **Date** | 2026-07-17 |
| **Git** | `aade5c1` on `champion/soak` |
| **Config SOT** | `experiments/configs/paper_stoch_minimal_v1_bc72h_progress_soak_dynamic_guards.yaml` |
| **Arm** | `paper_soak_arm: champion_bc72h_progress_dynamic` |
| **Spine** | `docs/decisions/CHAMPION_PROGRAM_SPINE.md` |
| **Launch** | `scripts/launch_d1_soak.sh` → `python3 main.py --config <champion yaml>` |

This is a **call-graph audit of the champion paper soak only**. Sacred, IL hybrid research, and H-1001 offline are out of scope except where they share modules.

---

## 1. Live identity (effective flags from champion YAML)

| Flag / section | Champion value | Effect |
|----------------|----------------|--------|
| `mode` | `paper` | Soak ledger path |
| `strategy_preset` | **`stoch_rsi_ens`** | Stochastic + RSI instances (not pure S4) |
| `enable_regime_selector` | `true` | Per-regime allocation / RAP hot path |
| `intelligence_layer.enabled` | **false** | No empirical IL / dyn ensemble |
| `enable_execution_helpers_parity` | **true** | Pre-exec filters + sizing adapter |
| `enable_live_hmm_regime` | **true** | HMM regime on live cycle |
| `enable_shadow_mode` | **false** | No ShadowRunner on champion |
| `enable_backtester_parity_mode` | **false** | Not forcing research parity stack |
| `trailing_stop.enabled` | **false** | Trail OFF (post-fix) |
| `micro_confirmation.enabled` | **true** | 1m filter_at_close (by design) |
| `enable_funding_accrual` | **true** | Claimed; historical soak often 0 funding |
| `fee_rate` | `0.001` | Per side |
| `max_hold_hours` | `336` | 14d |
| `watchlist` | `BTC/USDT` | Single symbol |
| `timeframe` | `15m` | Primary |
| `use_public_only` | `true` | Public market data |
| `use_testnet` | `true` | Testnet connector posture |
| `use_mock_connector` | `false` | Real public Binance path (dry-run fills) |
| `enable_live_execution_model` | `true` | Live execution model + reconcile |

**Naming trap:** YAML path says `paper_stoch_minimal_*` but preset is **`stoch_rsi_ens`**. Factory builds Stoch + RSI. Aggregation may emit `Weighted_Vote` labels. Do not equate to pure `_build_stoch_minimal` without reading status.

---

## 2. Process topology (ops)

```mermaid
flowchart LR
  subgraph launch["launch_d1_soak.sh"]
    QUAL["run_soak_qualification.sh"]
    MAIN["main.py --config champion yaml"]
    SAC["optional sacred max_volume"]
    WD["paper_soak_watchdog.py loop 300s"]
  end

  subgraph sidecars["Optional sidecars"]
    EXP["champion_prometheus_exporter.py"]
    NOTIFY["champion_trade_notifier.py"]
    LOOK["lookout_stream.py"]
    GRAF["Grafana + webhooks"]
  end

  subgraph disk["On-disk SOT"]
    STATUS["logs/paper_status/champion_status.json"]
    LEDGER["logs/paper_status/ledger/champion_*"]
    OPEN["open positions ledger"]
    LOG["logs/paper_status/champion_soak.log"]
  end

  QUAL --> MAIN
  MAIN --> STATUS
  MAIN --> LEDGER
  MAIN --> OPEN
  MAIN --> LOG
  WD --> STATUS
  WD --> MAIN
  EXP --> STATUS
  EXP --> LEDGER
  EXP --> GRAF
  NOTIFY --> LEDGER
  LOOK --> GRAF
```

**Economic subject for research:** ledger JSONL only (`champion_*` under `logs/paper_status/ledger/`). Status JSON is ops telemetry, not promotion SOT.

---

## 3. Boot call chain

```
scripts/launch_d1_soak.sh
  └─ python3 main.py --config experiments/configs/paper_stoch_minimal_v1_bc72h_progress_soak_dynamic_guards.yaml

main.main()
  ├─ Config(config_path)                         # trading_bot/config.py
  ├─ config.validate()
  ├─ config_schema.validate_integrity_fields_or_raise
  ├─ config_schema.log_config_fingerprint / write_config_snapshot
  ├─ startup_diagnostics (process/git/host)
  └─ config.MODE == "paper" → run_paper_trading(config)
       └─ run_trading(config, connector=None)

run_trading()
  ├─ RiskManager(...)                            # thin shell; nested getattr for sizing
  ├─ strategy_factory.get_strategies_for_config(
  │      config, risk_manager, preset=strategy_preset)
  │    └─ preset "stoch_rsi_ens"
  │         └─ _build_stoch_rsi_ens
  │              ├─ StochasticStrategy(_stoch_strategy_config)  # OS/OB wired Wave1 PR6
  │              └─ RSIStrategy(...)
  │              both: full_config = config  (RAP attach)
  ├─ banner: [CHAMPION SELECTOR LIVE] if selector+stoch_rsi_ens
  ├─ StrategyManager(watchlist, strategies, cooldown)
  │    strategy_manager.config = config          # full bot Config
  └─ TradeEngine(config, risk_manager, strategy=SM, connector=None)
       └─ asyncio.run(engine.run())
```

### Connector selection (`TradeEngine.__init__`)

Champion: `exchange_type=binance`, `enable_live_execution_model=true` → **`BinanceConnector`** (public_only, testnet flags, dry_run when no keys). Not `MockConnector`.

### Soak wiring (paper only)

```
TradeEngine.__init__
  ├─ ExecutionEngine(...)
  ├─ soak_persistence.ledger_for_config / open_ledger_for_config / ops_counters
  │    ├─ restore_into_execution / begin_session
  │    └─ sync_cash_from_ledger
  ├─ PositionManager + PositionPersistence
  ├─ SignalProcessor(connector, risk, strategy=SM, engine_config=config)
  ├─ MicroConfirmationService(config) if micro enabled
  │    config._micro_confirmation_service = service
  └─ ShadowRunner only if enable_shadow_mode  # champion: OFF
```

### Startup (`TradeEngine.run`)

1. Restore opens from execution open ledger (preferred) or persistence file  
2. `live_reconcile.startup_reconcile` if live execution model  
3. `ExecutionEngine.purge_stale_restored_positions` (ops exits — tag in edge stats)  
4. WebSocket start if enabled  
5. Main loop  

---

## 4. Steady-state loop (per ~1s tick)

```mermaid
sequenceDiagram
  participant TE as TradeEngine.run
  participant CON as BinanceConnector
  participant MC as MicroConfirmationService
  participant SP as SignalProcessor
  participant SM as StrategyManager
  participant HMM as LiveRegimeService / HMM
  participant SEL as selector_runtime
  participant STR as StochasticStrategy + RSIStrategy
  participant FIL as apply_live_pre_execution_filters
  participant ADA as live_execution_adapter
  participant EX as ExecutionEngine
  participant HARN as harness_execution_bridge
  participant LED as SoakLedger

  Note over TE: every market_data_interval (~60s)
  TE->>CON: _fetch_market_data
  TE->>MC: refresh_intrabar(watchlist)
  TE->>TE: _maybe_record_soak_1m_bars

  Note over TE: every strategy_signal_interval (~10s) via SignalProcessor throttle
  TE->>SP: get_strategy_signals(live_regime=SM.current_regime)
  SP->>SM: generate_all_signals(connector, positions, risk, config)
  SM->>CON: fetch_ohlcv(BTC/USDT, 15m)
  SM->>HMM: detect / refresh regime if enable_live_hmm_regime
  SM->>STR: generate_signals per strategy
  SM->>SEL: apply selector weights / RAP if enable_regime_selector
  SM->>SM: aggregate_signals_with_weights → Weighted_Vote?
  SM-->>SP: List[Signal]
  SP-->>TE: signals

  TE->>ADA: apply_regime_sl_tp_to_signal (each)
  TE->>FIL: apply_live_pre_execution_filters (parity ON)
  Note over FIL: freshness → emit-once → research_entry_ctx<br/>blacklist → cooldown → confidence → SMC?<br/>anti-chase → micro → entry_guards → scale-in/cap
  TE->>ADA: apply_execution_helpers_to_signal (Kelly/size/meta)
  TE->>EX: check_exits_for_incoming_signals
  TE->>FIL: apply_allow_short_trading_filter
  TE->>EX: execute_signals
  alt harness path (_use_harness_execution_path)
    EX->>HARN: process_execute_trades / MTM
  else classic
    EX->>EX: _process_entry_signal / _process_exit_signal / slot_release
  end
  EX->>LED: open/close records
  TE->>TE: status_snapshot.write_status_snapshot (interval)
```

**Important wiring note:** `SignalProcessor.get_strategy_signals` is called from the engine **without** `per_candle_context` on champion (shadow off). Dense state is not first-class input to signal birth on this path.

---

## 5. Pre-execution filter stack (order)

Source: `live_signal_filters.apply_live_pre_execution_filters` (only if `enable_execution_helpers_parity`).

| Step | Function / module | Champion typical |
|------|-------------------|------------------|
| 1 | `apply_live_signal_freshness_filter` | Drop stale bar signals |
| 2 | `apply_live_signal_emit_once` | One emit per bar fingerprint |
| 3 | `execution_helpers.apply_research_entry_context_filters` | Research entry context |
| 4 | `filter_signals_by_regime_strategy_blacklist` | Champion blacklist empty |
| 5 | `apply_live_signal_cooldown` | Regime cooldowns (YAML) |
| 6 | `apply_live_regime_confidence_filter` | Per-regime conf floors |
| 7 | `apply_smc_filtering` | Only if SMC enabled |
| 8 | `entry_anti_chase_filters` | reentry ceiling + extension guard (bear_trend) |
| 9 | `micro_confirmation.apply_micro_confirmation_filters` | 1m health / spread / close align |
| 10 | `apply_live_regime_entry_guards` + scale-in / cap-count | Phase F stack |
| 11 | (post filter, engine) `apply_allow_short_trading_filter` | Shorts dropped if disabled |

Then sizing:

| Step | Module |
|------|--------|
| SL/TP by regime | `live_execution_adapter.apply_regime_sl_tp_to_signal` |
| Kelly / helpers size | `apply_execution_helpers_to_signal` → `execution_helpers` |

---

## 6. Strategy birth (champion)

```mermaid
flowchart TB
  YAML["champion YAML<br/>strategy_preset: stoch_rsi_ens"]
  FAC["strategy_factory.get_strategies_for_config"]
  STOCH["StochasticStrategy<br/>k/d + OS/OB from YAML"]
  RSI["RSIStrategy<br/>period + OS/OB"]
  SM["StrategyManager"]
  OHLCV["connector.fetch_ohlcv 15m"]
  HMM["regime_service / HMM pkl"]
  SEL["regime_selector / selector_runtime"]
  AGG["aggregate_signals_with_weights"]
  OUT["Signal list<br/>possibly Weighted_Vote"]

  YAML --> FAC
  FAC --> STOCH
  FAC --> RSI
  STOCH --> SM
  RSI --> SM
  SM --> OHLCV
  SM --> HMM
  HMM --> SEL
  SEL --> STOCH
  SEL --> RSI
  STOCH --> AGG
  RSI --> AGG
  AGG --> OUT
```

### Regime allocation (from YAML `regime_strategy_allocation`)

| Regime | Enabled | Weights |
|--------|---------|---------|
| `default` / `low_vol_ranging` / `bear_trend` / `high_vol_chaos` | stochastic only | stoch 1.0 |
| `bear_chop` | stochastic + **rsi_mean_reversion** | stoch + RSI weights in YAML |

So RSI is in the **factory list always** for `stoch_rsi_ens`, but allocation may disable it outside `bear_chop`. Selector + RAP (`regime_adaptive_params.low_vol_ranging` stoch deltas) further mutate params when wired.

**RAP wiring risk:** territory widen needs regime on signal birth; if `per_candle_regime` / live HMM attach fails, RAP is idle (see OPEN_RISKS R-WIRE-002).

---

## 7. Execution & exits

```mermaid
flowchart TB
  EX["ExecutionEngine.execute_signals"]
  HARN_Q{"_use_harness_execution_path?"}
  H1["harness_execution_bridge<br/>process_execute_trades_signal"]
  CLASSIC["_process_entry_signal / _process_exit_signal"]
  SLOT["_maybe_execute_slot_release"]
  MTM["_run_harness_mark_to_market"]
  EH["execution_helpers<br/>check_exits / trail / max_hold"]
  FEE["fee_math · fee_rate 0.001"]
  FUND["funding.py if accrual ON"]
  LED["soak ledger open/close"]
  MET["soak_metrics"]

  EX --> HARN_Q
  HARN_Q -->|yes| H1
  HARN_Q -->|no| CLASSIC
  EX --> SLOT
  H1 --> MTM
  H1 --> EH
  CLASSIC --> EH
  EH --> FEE
  EH --> FUND
  H1 --> LED
  CLASSIC --> LED
  EX --> MET
```

Champion trail is **OFF** in YAML. Residual trail reactivation was a prior integrity bug (`trailing_params_from_trade` default True when freeze missing) — measurement_integrity freeze addressed research path; soak still needs ops exit taxonomy (purge / slot_release / manual).

---

## 8. Module index (champion-touched)

| Layer | Modules |
|-------|---------|
| Entry | `main.py`, `scripts/launch_d1_soak.sh`, champion YAML |
| Config | `config.py`, `config_schema.py`, `startup_diagnostics.py` |
| Factory | `strategy_factory.py` → `strategies/stochastic.py`, `strategies/rsi.py` |
| Orchestration | `engine.py`, `signal_processor.py`, `strategy_manager.py` |
| Regime | `regime_service.py`, `regime_hmm.py`, `regime_selector.py`, `selector_runtime.py`, `models/hmm_*` |
| Filters | `live_signal_filters.py`, `entry_anti_chase_filters.py`, `entry_guard_*.py`, `micro_confirmation.py`, `slot_release.py` |
| Sizing/exits | `live_execution_adapter.py`, `execution_helpers.py`, `risk_manager.py`, `fee_math.py`, `funding.py` |
| Execution | `execution.py`, `harness_execution_bridge.py`, `connector.py`, `websocket.py` |
| State | `persistence.py`, `position_manager.py`, `soak_persistence.py`, `order_tracker.py` |
| Observability | `status_snapshot.py`, `soak_metrics.py`, `observability.py`, `trade_notify.py` |
| Ops sidecars | `scripts/paper_soak_watchdog.py`, `champion_prometheus_exporter.py`, `lookout_stream.py` |

**Not on champion path:** `intelligence_layer.py` (disabled), `shadow.py` (disabled), `vectorized_backtester.py` (offline), multi-strat runners birth (live uses strategy classes; runners may still share helpers via adapter).

---

## 9. Data flow (I/O)

| I/O | Path |
|-----|------|
| Market 15m OHLCV | Binance public via `connector.fetch_ohlcv` |
| Market 1m / ticks | Micro service + optional WS; soak bar recorder |
| HMM model | `models/hmm_regime_model.pkl` + scaler |
| Open positions | open ledger + `positions.json` persistence |
| Closed trades | `logs/paper_status/ledger/champion_*.jsonl` |
| Status | `logs/paper_status/champion_status.json` |
| Config snapshot | `logs/` fingerprint/snapshot at start |
| Process log | `logs/paper_status/champion_soak.log` |

---

## 10. Offline proxy vs champion (do not conflate)

| Dimension | Champion soak | H-1001 / H1 offline |
|-----------|---------------|---------------------|
| Entry | `main.py` paper loop | `vectorized_backtester` / harness scripts |
| Preset | `stoch_rsi_ens` + selector + guards | frozen pure stoch integrity yaml |
| Micro 1m | **ON by design** | often absent / primary-only |
| Filters | full live stack | harness filter subset |
| Exits | SL/TP + max_hold + ops (purge/slot) | controlled trail-off integrity |
| Economic SOT | **yes (live)** | historical / path honesty only |

H-1001 is **CLOSED** for promotion. Offline gold does not replace champion soak economics.

---

## 11. Call-graph findings (champion-specific)

1. **Identity is ensemble + selector, not pure stoch** — despite `paper_stoch_minimal_*` filename.  
2. **Parity stack is ON** — almost all live filters ride on `enable_execution_helpers_parity`. Turning it off would strip the champion risk stack.  
3. **No per_candle_context into SignalProcessor** on engine loop — state-native / rich birth features idle.  
4. **Shadow OFF** — no parallel IL simulation on soak.  
5. **Harness vs classic execute** — dual close paths remain a fidelity risk for exit-mix analysis.  
6. **Ops exits** (stale purge, slot_release, daily loss flatten) enter ledger and must be tagged out of edge stats.  
7. **Micro 1m is intentional** — treating it as integrity leakage is a category error per Champion spine.

---

## 12. Related

| Doc | Path |
|-----|------|
| File-level tree | `docs/audits/FILE_SYSTEM_MAP.md` |
| Config inventory | `tasks/champion-config-inventory.md` |
| Program spine | `docs/decisions/CHAMPION_PROGRAM_SPINE.md` |
| Research SYSTEM_MAP | research `docs/audit/SYSTEM_MAP.md` |
