# D1 — Architecture & Control Flow (Champion paper soak)

**Agent:** D1  
**Date:** 2026-07-20  
**Repo:** `.`  
**Branch:** `champion/soak` @ `aade5c1`  
**Mode:** Read-only code audit  
**Config SOT:** `experiments/configs/paper_stoch_minimal_v1_bc72h_progress_soak_dynamic_guards.yaml`

---

## Verdict: **degraded** (architecture honesty)

Control flow is **coherent enough to run** a paper soak: `main → TradeEngine.run → SignalProcessor → StrategyManager → live filters → harness execution → status snapshot`.  
It is **not fully honest** as a measurement system:

1. Research/backtest signal generation is a **different code path** from live paper (vectorized runner vs class strategies + StrategyManager).
2. Execution parity is **partially** achieved via harness bridge, but signals, selector, micro, and live-only filters diverge from offline.
3. Several naming / config / status claims mislead readers (stoch_minimal, MockConnector banner, hard-coded economic subject, duplicate YAML keys).
4. At least one **control-flow bug** (summary timer) and one **post-filter confidence floor** can silently change economics relative to stated YAML thresholds.

Architecture is **not broken** (loop, harness path, status writer, dual-TF micro all wire), but honesty is **degraded**.

---

## 1. Call graph — one paper loop iteration

### Boot (once)

```
main()
  Config(config_path) + validate + integrity fingerprint + startup diagnostics
  MODE == "paper" → run_paper_trading(config)
    run_trading(config, connector=None)
      RiskManager(...)
      get_strategies_for_config(config, preset=STRATEGY_PRESET)  # stoch_rsi_ens → Stoch + RSI
      StrategyManager(watchlist, strategies, cooldown)
      TradeEngine(config, risk_manager, strategy=SM, intervals, connector=None)
        # connector: BinanceConnector (exchange_type=binance + enable_live_execution_model)
        #            dry_run=true, public_only=true — NOT MockConnector
        ExecutionEngine(..., min_signal_confidence=REGIME_CONFIDENCE_HIGH_VOL_STRONG_TREND)
        paper: SoakLedger + OpenPositionsLedger + OpsCounters restore
        SignalProcessor(SM, engine_config=config)
        MicroConfirmationService if micro_confirmation.enabled
      asyncio.run(engine.run())
```

### Steady-state loop (`TradeEngine.run`, ~1 Hz sleep)

```mermaid
flowchart TD
  A[TradeEngine.run while _running] --> B{market_data_interval elapsed?}
  B -->|yes| C[execution._fetch_market_data]
  C --> C1[fetch tickers for open positions]
  C1 --> C2{harness path?}
  C2 -->|yes| C3[_run_harness_mark_to_market → process_harness_mark_to_market]
  C2 -->|no| C4[check_exit_conditions_for_position per open]
  C3 --> C5[update_price only; exits already via harness]
  C4 --> D
  C5 --> D
  B -->|no| D
  D --> E[micro_confirmation.refresh_intrabar if enabled]
  E --> F[signal_processor.get_strategy_signals]
  F --> F1{strategy_signal_interval throttle?}
  F1 -->|skip| G
  F1 -->|run| H[SM.generate_all_signals]
  H --> H1[fetch OHLCV 15m / closed-bar drop]
  H1 --> H2[each strategy.generate_signals]
  H2 --> H3[aggregate_signals_with_weights]
  H3 --> H3a[Live HMM regime + apply_live_selector]
  H3a --> H3b[weighted vote → Weighted_Vote Signal]
  H3b --> I{signals non-empty?}
  I -->|no| G
  I -->|yes| J[apply_regime_sl_tp_to_signal each]
  J --> K{ENABLE_EXECUTION_HELPERS_PARITY?}
  K -->|yes| L[apply_live_pre_execution_filters]
  L --> L1[freshness / emit-once / research ctx / cooldown / conf]
  L1 --> L2[anti-chase / GRC / micro_confirmation / entry guards]
  L2 --> M[apply_execution_helpers_to_signal Kelly+SL/TP]
  K -->|no| N[skip live filter stack]
  M --> O[check_exits_for_incoming_signals]
  N --> O
  O --> O1{harness path? → no-op early return}
  O1 --> P[apply_allow_short_trading_filter]
  P --> Q[execution.execute_signals]
  Q --> Q1{_execute_signals_harness}
  Q1 --> Q2[OHLCV fetch → signal_to_helper_dict]
  Q2 --> Q3[slot_release then process_harness_signal_dict]
  Q3 --> Q4[process_execute_trades_signal in vectorized_backtester]
  Q4 --> Q5[sync open book + ledger close records]
  Q5 --> G
  G --> R{status snapshot interval 60s?}
  R -->|yes| S[status_snapshot.write_status_snapshot]
  R -->|no| T
  S --> T[daily loss check → sleep 1s → next iter]
```

### Key modules and roles

| Module | Role in Champion paper |
|--------|------------------------|
| `main.py` | CLI, config load, MODE route, strategy factory, banners, `TradeEngine` birth |
| `trading_bot/engine.py` | Outer loop, market poll, signal→filter→exec orchestration, status cadence |
| `trading_bot/signal_processor.py` | Wall-clock throttle (`strategy_signal_interval=10s`); calls `generate_all_signals` |
| `trading_bot/strategy_manager.py` | Live OHLCV, closed-bar strip, class strategies, HMM+selector, weighted aggregate |
| `trading_bot/strategy_factory.py` | `stoch_rsi_ens` → Stochastic + RSI instances |
| `trading_bot/selector_runtime.py` | Hot weights/params from **selector cell YAML**, not only soak YAML RSA |
| `trading_bot/live_signal_filters.py` | Live-only stack (stale, emit-once, guards, micro) when helpers parity ON |
| `trading_bot/live_execution_adapter.py` | Signal→helper dict, regime SL/TP, Kelly size |
| `trading_bot/execution.py` | Harness vs native branch; open book; ledger hooks |
| `trading_bot/harness_execution_bridge.py` | Incremental `process_execute_trades_signal` / MTM |
| `trading_bot/vectorized_backtester.py` | Shared **execution** helpers (not live signal generation) |
| `trading_bot/status_snapshot.py` | Status JSON claims (arm, equity, exit mix, preset, harness flag) |

### Champion effective flags (from YAML + code)

| Flag | Value | Architectural effect |
|------|-------|----------------------|
| `mode` | paper | Ledger/status paper path |
| `strategy_preset` | `stoch_rsi_ens` | Stoch + RSI factory |
| `enable_regime_selector` | true | Selector wiring each aggregate |
| `enable_execution_helpers_parity` | true | Live filters + Kelly + **harness path ON** |
| `enable_backtester_parity_mode` | false | No IL size mult in helpers |
| `intelligence_layer.enabled` | false | No IL |
| `micro_confirmation.enabled` | true | 1m dual-TF (by design) |
| `trailing_stop.enabled` | false | Trail OFF sentinel |
| `exchange_type` / LEM / dry_run | binance / true / true | Public Binance OHLCV; simulated fills |
| `paper_soak_arm` | `champion_bc72h_progress_dynamic` | Status arm label |
| `use_mock_connector` | **false** (last key wins; earlier `true` is dead) | |

---

## 2. Dual-path map: research/backtest vs live paper

```
┌─────────────────────────────── SHARED INTENT ───────────────────────────────┐
│ Config YAML (exits, fees, RSA, guards, trail off, funding, max_hold)        │
│ execution_helpers (SL/TP freeze, caps, process_execute_trades_*)            │
└─────────────────────────────────────────────────────────────────────────────┘
                 │                                              │
                 ▼                                              ▼
┌─ RESEARCH / BACKTEST PATH ─────────────┐   ┌─ LIVE PAPER PATH (Champion soak) ──┐
│ vectorized_backtester.run_backtest     │   │ main → TradeEngine loop            │
│   or harness_signal_pipeline:          │   │ SignalProcessor (wall clock)       │
│   DataLoader historical CSV/window     │   │ connector.fetch_ohlcv (live 15m)   │
│   run_all_strategies_vectorized()      │   │ Strategy*.generate_signals()       │
│     (numpy full-history crosses)       │   │   (class strategies, cache by hash)│
│   filter_harness_signals /             │   │ aggregate_signals_with_weights     │
│     execution_helpers filter_signals   │   │   + Live HMM + apply_live_selector │
│   NO emit-once / NO wall freshness     │   │ apply_live_pre_execution_filters   │
│   NO micro_confirmation 1m             │   │   stale · emit-once · guards · micro│
│   NO anti-chase / GRC (unless scripted)│   │ live_execution_adapter Kelly/SLTP  │
│   execute_trades batch over df         │   │ HarnessExecutionBridge incremental │
│                                        │   │   process_execute_trades_signal    │
│ PnL = offline capital sim              │   │ + soak ledger / open ledger / status│
└────────────────────────────────────────┘   └────────────────────────────────────┘

                    DIVERGENCE BOUNDARY (signals) ──────────────┐
                    CONVERGENCE BOUNDARY (exec helpers) ─────────┘
```

### Where they diverge (structural)

| Layer | Backtest / harness pipeline | Live paper | Honesty impact |
|-------|----------------------------|------------|----------------|
| **Signal generation** | `run_all_strategies_vectorized` | `StochasticStrategy` / `RSIStrategy` async classes | Different bar math, warmup, caching; not bit-identical |
| **Aggregation** | Dict stream + timestamps | `aggregate_signals_with_weights` → `Weighted_Vote(...)` | Live collapses multi-strategy into one named vote |
| **Regime** | Often static/offline labels in vectorized path | Live HMM service + selector hot-reload of **cell YAML** | Selector can override soak-YAML RSA weights |
| **Filters** | cooldown/confidence/SMC/IL via helpers | Plus freshness, emit-once, entry guards, anti-chase, GRC, **1m micro** | Live is stricter / different; offline understates filters |
| **Throttle** | Every bar once | `strategy_signal_interval=10` + emit-once | Live re-polls; emit-once is the bar gate |
| **Execution** | Full `execute_trades` over series | Incremental harness bridge on live signals | **Closest parity** (intentionally) |
| **MTM / exits** | Per-bar in backtest loop | Harness MTM on market_data_interval (60s) via tickers | Exit timing not identical to 15m bar path |
| **Accounting** | In-memory capital | Ledger JSONL + status equity identity | Dual books require drift fields (present) |

### Explicit non-divergence (by design)

- **1m micro on paper only** is program intent (spine dual-TF), not accidental leakage — but offline “primary-only” comparisons must be labeled as partial proxies.
- **Harness execution path** is ON because `enable_execution_helpers_parity: true` → `harness_execution_enabled()` returns true even without `use_harness_execution_path`.

---

## 3. Findings

### F-D1-001 — YAML name `stoch_minimal` vs live preset `stoch_rsi_ens`
- **Severity:** P1  
- **Class:** fallacy  
- **Claim:** Filename / historical “stoch_minimal” implies pure S4 stochastic-only; live identity is Stochastic **+ RSI** ensemble with regime selector.  
- **Evidence:**  
  - Config header + `strategy_preset: stoch_rsi_ens` in `experiments/configs/paper_stoch_minimal_v1_bc72h_progress_soak_dynamic_guards.yaml`  
  - `strategy_factory._build_stoch_rsi_ens` builds two strategies  
  - `main.py` Champion banner: “NOT pure S4 stoch-only” when selector + stoch_rsi_ens  
  - Spine documents the same naming trap  
- **Impact:** Agents/readers compare paper economics to pure-stoch offline vessels (H-1001-class) and misread sample.  
- **Recommended action:** Keep naming discipline in status (`strategy_preset` already honest); rename file only under owner order; never treat path string as identity.

### F-D1-002 — Research signal path ≠ live signal path (parity is execution-only)
- **Severity:** P1  
- **Class:** design_risk  
- **Claim:** “Harness parity” / `enable_execution_helpers_parity` does **not** unify signal generation; offline uses vectorized runners, live uses StrategyManager + live-only filters.  
- **Evidence:**  
  - Live: `strategy_manager.generate_all_signals` → class `generate_signals`  
  - Research: `harness_signal_pipeline.collect_raw_signals` → `run_all_strategies_vectorized`  
  - Shared: `harness_execution_bridge` → `process_execute_trades_signal`  
  - Live-only: `apply_live_pre_execution_filters` (freshness, emit-once, micro, guards)  
- **Impact:** Backtest “what Champion would have done” systematically misestimates live funnel; high `stale_signal` / zero entries can be live-path-only.  
- **Recommended action:** Label offline runs as **signal-proxy** unless a paper-replay harness uses StrategyManager + the same filter stack; D2 owns funnel detail.

### F-D1-003 — Post-filter global confidence floor uses wrong constant
- **Severity:** P1  
- **Class:** bug  
- **Claim:** After regime-aware confidence filtering, harness/native `execute_signals` still rejects `confidence < min_signal_confidence`, where engine sets  
  `min_signal_confidence = config.REGIME_CONFIDENCE_HIGH_VOL_STRONG_TREND`  
  which loads YAML key `trending_high_vol` (default **0.35**). Champion YAML sets `bear_trend: 0.25` but **not** `trending_high_vol`, so bear_trend signals with conf ∈ [0.25, 0.35) can pass live conf filter then die at execution.  
- **Evidence:**  
  - `engine.py` ExecutionEngine ctor: `min_signal_confidence=self.config.REGIME_CONFIDENCE_HIGH_VOL_STRONG_TREND`  
  - `config.py` maps that attr from `confidence_thresholds.trending_high_vol` default 0.35  
  - Champion YAML: `bear_trend: 0.25`, no `trending_high_vol`  
  - `execution.py` `_execute_signals_harness` lines: `if signal.confidence < self.min_signal_confidence`  
- **Impact:** Silent second gate; undermines stated regime thresholds; may suppress low-conf bear entries.  
- **Recommended action:** Set min floor to 0.0 when live regime conf filter already ran, or use regime-resolved threshold; record rejections as `exec_min_confidence` (do not change live without owner order).

### F-D1-004 — Duplicate YAML keys; last-wins connector identity
- **Severity:** P2  
- **Class:** fallacy  
- **Claim:** Champion YAML declares `use_mock_connector: true` then later `use_mock_connector: false` (+ `enable_live_execution_model: true`, `execution_dry_run: true`). Effective identity is **Binance public dry-run**, not MockConnector. `main.py` still logs `[PAPER MODE] Running with MockConnector...`.  
- **Evidence:**  
  - YAML lines ~177 vs ~201–203 (duplicate keys)  
  - `engine.py` connector selection: `EXCHANGE_TYPE == "binance"` or LEM → `BinanceConnector`  
  - `main.py` paper branch message always claims MockConnector  
- **Impact:** Ops/docs assume mock path; actual is dry-run live execution model with public OHLCV.  
- **Recommended action:** Deduplicate YAML; fix paper banner to report actual connector class + dry_run.

### F-D1-005 — Selector loads allocation from cell YAML, not soak YAML RSA alone
- **Severity:** P2  
- **Class:** design_risk  
- **Claim:** With `enable_regime_selector: true`, `apply_live_selector` loads `regime_to_best_cell` pick’s config path and applies **that** preset’s `regime_strategy_allocation` + stoch params. Champion soak YAML RSA can be partially decorative.  
- **Evidence:** `selector_runtime.apply_live_selector` → `get_best_for_regime` → `load_preset_yaml(chosen_config_path)` → weights/enabled set.  
- **Impact:** Status `selector_last_config` is the real allocation SOT mid-run; audits that only read soak YAML mis-describe enabled strategies.  
- **Recommended action:** Always cite `selector_*` status fields; document cell map as live allocation authority when selector ON.

### F-D1-006 — `_last_summary_time` dual-use disables 10-minute summary
- **Severity:** P2  
- **Class:** bug  
- **Claim:** Same field gates market-data polling (`>= market_data_interval`) and “periodic summary every 600s”. Market poll resets the timer every ~60s, so `>= 600` never holds; `_print_summary` is dead in production paper loop.  
- **Evidence:** `engine.py` `run()` — both branches assign `self._last_summary_time = current_time`.  
- **Impact:** Ops lose console summary; low severity for economics (status JSON is independent).  
- **Recommended action:** Separate `_last_market_data_time` and `_last_summary_time`.

### F-D1-007 — Status hard-codes `economic_subject: "champion_soak"`
- **Severity:** P2  
- **Class:** measurement_lie  
- **Claim:** `write_status_snapshot` always sets `"economic_subject": "champion_soak"` regardless of arm. Shared writer would mislabel Sacred/other arms if used.  
- **Evidence:** `status_snapshot.py` payload construction.  
- **Impact:** Multi-arm consumers that trust this field conflate subjects; Champion-only use is OK by ops convention but the field is not derived.  
- **Recommended action:** Derive from `paper_soak_arm` / config path; Sacred → non-economic comparator label.

### F-D1-008 — Aggregation strips strategy identity to `Weighted_Vote(...)`
- **Severity:** P2  
- **Class:** design_risk  
- **Claim:** After multi-strategy vote, emitted `Signal.strategy_name` becomes `Weighted_Vote(long=...)`, losing Stochastic vs RSI provenance for downstream filters/ledger.  
- **Evidence:** `strategy_manager.aggregate_signals_with_weights` constructs new Signal with rewritten `strategy_name`.  
- **Impact:** Filter taxonomy / rejection reasons / ledger strategy fields become opaque; ensemble weight debugging harder.  
- **Recommended action:** Preserve `source_strategies` / winning strategy on Signal metadata.

### F-D1-009 — `resolve_status_path` arm match is incomplete
- **Severity:** info  
- **Class:** ops  
- **Claim:** Explicit arm match is only `"champion"` or `"sacred"`. Live arm `champion_bc72h_progress_dynamic` relies on config path containing `paper_stoch_minimal` / `minimal`, or env `PAPER_STATUS_FILE`.  
- **Evidence:** `status_snapshot.resolve_status_path`.  
- **Impact:** Fragile if config renamed; launch scripts must keep env/path hygiene.  
- **Recommended action:** Treat `arm.startswith("champion")` as champion status, or always set `paper_status_file` in YAML.

### F-D1-010 — Harness MTM exits on ticker interval, not closed 15m bar only
- **Severity:** info  
- **Class:** design_risk  
- **Claim:** With harness path, `check_exits_for_incoming_signals` is a no-op; exits run via `_run_harness_mark_to_market` during market_data_interval ticker polls (~60s).  
- **Evidence:** `execution.check_exits_for_incoming_signals` early return if harness; `_fetch_market_data` harness branch.  
- **Impact:** Protective exits can fire mid-bar vs offline bar-aligned exits; intentional realism, not identical to pure 15m next-open sim.  
- **Recommended action:** Document in measurement notes; do not claim bar-identical exit timing vs offline.

### F-D1-011 — Dual confidence stacks inside aggregation itself
- **Severity:** info  
- **Class:** fallacy  
- **Claim:** `aggregate_signals_with_weights` still applies legacy `vol_state`/`trend_state` confidence disables (e.g. disable “Stoch” on high-vol strong trend) **before** live pre-execution filters apply YAML `signal_filtering.confidence_thresholds`. Two different regime vocabularies coexist.  
- **Evidence:** `strategy_manager.py` aggregation block using `REGIME_CONFIDENCE_*` and disabled strategy name substrings.  
- **Impact:** Rare regimes may double-suppress; harder to reason about “which threshold killed the signal.”  
- **Recommended action:** D2 map rejection taxonomy; long-term retire legacy vol_state gates when selector+HMM path is SOT.

---

## 4. Explicit fallacies (summary list)

| Fallacy | Reality |
|---------|---------|
| “stoch_minimal config ⇒ pure stochastic” | Preset is `stoch_rsi_ens`; RSI participates when selector enables it |
| “paper mode ⇒ MockConnector” | Banner says mock; Champion uses BinanceConnector dry-run + public API |
| “execution helpers parity ⇒ full backtest parity” | Execution helpers converge; **signals/filters/micro/selector** do not |
| “soak YAML RSA is always live allocation” | Selector may override from cell YAML |
| “YAML first key wins” | Duplicate keys; **last** `use_mock_connector: false` wins |
| “status economic_subject is per-arm truth” | Hard-coded `champion_soak` |
| “regime conf thresholds in YAML are the only gate” | Global `min_signal_confidence` (trending_high_vol default 0.35) after filters |
| “closed-bar primary only” | Primary 15m closed-bar yes; 1m micro intentional second channel |

---

## 5. One-iteration sequence (ordered, Champion-shaped)

1. **Sleep / heartbeat** (~1s).  
2. Every **60s**: ticker MTM → harness protective exits / mark prices; refresh 1m micro window.  
3. Every **10s** (if throttle allows): fetch 15m OHLCV → drop incomplete bar → run Stoch (+ RSI if weight>0) → HMM regime → selector weights → weighted vote.  
4. If signals: attach regime SL/TP → live filter stack (stale/emit-once/guards/micro/…) → Kelly size.  
5. Harness: optional slot_release → `process_execute_trades_signal` → ledger open/close.  
6. Every **60s**: write `logs/paper_status/champion_status.json` (path via env/config/path heuristic).  
7. Daily loss kill switch check → loop.

---

## 6. Cross-links for other agents

| Domain | Agent | Why |
|--------|-------|-----|
| Funnel / stale / micro / selector fallacies | **D2** | Live filter stack + emit-once + confidence double gates |
| SL/TP/hold/trail/slot_release | **D3** | Exit grafts in YAML + harness MTM path |
| Fees/funding/ledger dual books | **D4** | Harness bridge + soak ledger |
| HMM vs labels | **D5** | Live HMM + selector vs vectorized offline |
| Status/metrics honesty | **D6** | economic_subject, arm resolution, drift fields |

---

## 7. Architecture honesty verdict (final)

| Dimension | Grade | Note |
|-----------|-------|------|
| Loop structure | sound | Clear orchestration; timeouts; non-fatal hooks |
| Execution path identity | sound (with caveats) | Harness ON via helpers parity; status exposes `harness_execution_path` |
| Signal path honesty vs research | **degraded** | Dual generators; live-only stack |
| Config/name honesty | **degraded** | stoch_minimal, mock banner, duplicate keys |
| Status claims | mostly sound | Good exit mix / drift fields; hard-coded economic_subject is a lie for multi-arm |
| Silent economic gates | **degraded** | F-D1-003 confidence floor |

**Overall: degraded** — run it, trust ops liveness more than offline-vs-live economic equivalence; fix confidence floor and naming honesty before treating paper≡research.

---

## Top 5 findings (for orchestrator / CONS)

1. **F-D1-002 (P1 design_risk)** — Signal dual-path: vectorized offline ≠ live StrategyManager+filters.  
2. **F-D1-003 (P1 bug)** — Global min_signal_confidence 0.35 after regime-aware YAML thresholds.  
3. **F-D1-001 (P1 fallacy)** — stoch_minimal name vs stoch_rsi_ens identity.  
4. **F-D1-004 (P2 fallacy)** — MockConnector narrative vs Binance dry-run + duplicate YAML keys.  
5. **F-D1-005 (P2 design_risk)** — Selector cell YAML overrides soak RSA as live allocation SOT.
