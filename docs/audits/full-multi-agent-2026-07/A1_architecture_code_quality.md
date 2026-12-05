# A1 Architecture & Code Quality


> **Hierarchy amendment (2026-07-14):** Champion Soak is the **single source of truth for live economics** (promotion/edge). Sacred = secondary comparator only (not peer/gold). Other soaks = exploratory. H1 harness = offline gold standard to beat/explain. See `03_STANDING_RULES_FOR_AGENTS.md`.

**Agent:** A1 — Architecture & Code Quality  
**Date:** 2026-07-14  
**Scope:** Live champion paper path (`paper_stoch_minimal_v1_bc72h_progress_soak_dynamic_guards.yaml`) primary; sacred `max_volume` + research vectorized BT secondary  
**Depth:** v0.1 broad map + high-severity focus  
**Read-only:** code/config untouched; this file is the only write target

---

## Executive summary (5 bullets)

1. **Live champion is a layered hybrid**, not a single path: `main.py` → `TradeEngine` → live **StrategyManager** signals → live-only pre-filters → **harness execution bridge** (`process_execute_trades_signal` / mark-to-market) into shared `execution_helpers` / `vectorized_backtester` exit+entry logic.
2. **Execution parity is real; signal parity is not.** `enable_execution_helpers_parity: true` routes fills/exits through harness helpers (good for H1 comparison), but live still generates signals via object strategies + live guards (caps, micro, anti-chase, slot release) that the pure vectorized BT stack does not run.
3. **Jul 9 diagnostic claims re-verified:** harness parity path still ON; dual protective-exit *loop* is gated off under harness (fixed pattern); residual dual-path risk is restore/accounting (session counters, trailing default-on, arm collapse), not concurrent SL engines.
4. **Complexity hotspots** are `execution_helpers.py`, `vectorized_backtester.py`, `execution.py`, `live_signal_filters.py`, and `soak_persistence.py` — plus ~95 experiment YAMLs and multi-flag path selection (`strategy_preset` / richer / legacy).
5. **Highest-severity architectural risks for ops/edge validity:** live-vs-BT filter divergence, trailing restore default `enabled=True`, open-book restore without guaranteed `trailing_params`/SL/TP completeness, and live-only stacking policy that can starve H1-like SL/TP exit mix.

---

## Architecture map (primary live champion path step-by-step)

**Config:** `experiments/configs/paper_stoch_minimal_v1_bc72h_progress_soak_dynamic_guards.yaml`  
**Key flags (champion soak):**

| Flag | Value | Role |
|------|-------|------|
| `mode` | `paper` | Paper soak |
| `enable_execution_helpers_parity` | `true` | Enables harness exec path + live filter stack |
| `enable_live_execution_model` | `true` | Binance connector path + reconcile |
| `execution_dry_run` | `true` | No real orders |
| `use_public_only` / `use_testnet` | `true` | Public/testnet pricing |
| `enable_live_hmm_regime` | `true` | Live HMM regime service |
| `enable_regime_selector` | `true` | Selector runtime |
| `strategy_preset` | `stoch_rsi_ens` | Stoch + RSI ensemble preset |
| `intelligence_layer.enabled` | `false` | Research IL off |
| `trailing_stop.enabled` | `false` | Global trail off (post Jul 7–8 incident) |
| `paper_soak_arm` | `champion_bc72h_progress_dynamic` | Arm label (ledger collapses — see findings) |
| `timeframe` / `backtest_interval` | `15m` | Primary bar |

### Step-by-step call chain

```
1. CLI
   main.py --config experiments/configs/paper_stoch_minimal_v1_bc72h_progress_soak_dynamic_guards.yaml
   → Config(config_path).validate()
   → MODE=paper → run_paper_trading() → run_trading()

2. Composition (main.run_trading)
   RiskManager(…)
   strategy_factory.get_strategies_for_config()
     # preset=stoch_rsi_ens + ENABLE_REGIME_SELECTOR → selector champion banner
   StrategyManager(strategies=…, config=config)
   TradeEngine(config, risk_manager, strategy=strategy_manager)

3. TradeEngine.__init__
   Connector:
     ENABLE_LIVE_EXECUTION_MODEL or EXCHANGE_TYPE=binance
       → BinanceConnector(public_only, testnet, dry_run)
   ExecutionEngine(connector, risk, persistence, config)
   Paper soak stack (MODE=paper):
     SoakLedger + OpenPositionsLedger + OpsCountersStore
     restore closed ledger → open ledger → optional stale purge later in run()
   SignalProcessor(engine_config=config)
   MicroConfirmationService if micro_confirmation.enabled

4. TradeEngine.run loop (~1s sleep; signal every strategy_signal_interval=10s)
   a. Every market_data_interval (60s):
        execution._fetch_market_data()
          if harness path:
            _run_harness_mark_to_market()  # SL/TP/trail/max_hold via process_harness_mark_to_market
            skip legacy per-position exit loop
          else: legacy check_exit_conditions_for_position per open
        micro_confirmation.refresh_intrabar()
   b. Signal cycle:
        signal_processor.get_strategy_signals(live_regime=strategy.current_regime)
          → StrategyManager.generate_all_signals(connector, positions, risk, config)
             - fetch OHLCV per watchlist
             - LiveRegimeService (HMM) or detect_regime fallback
             - per-strategy generate_signals
             - selector filter + regime aggregation
        apply_regime_sl_tp_to_signal (always)
        if ENABLE_EXECUTION_HELPERS_PARITY:
          apply_live_pre_execution_filters(…)  # freshness, emit-once, cooldown, conf,
                                               # SMC, live_entry_guards, anti-chase,
                                               # micro_confirmation, GRC, …
          apply_execution_helpers_to_signal (Kelly + IL mult if configured)
        check_exits_for_incoming_signals  # NO-OP when harness path
        apply_allow_short_trading_filter
        execution.execute_signals
          → _execute_signals_harness (parity ON)
             fetch OHLCV frame
             optional slot_release close
             process_harness_signal_dict
               → HarnessExecutionBridge.process_signal
                 → vectorized_backtester.process_execute_trades_signal
                   (exits then entries via execution_helpers)
             _record_harness_closed_trade / _sync_harness_open_positions
   c. status_snapshot.write_status_snapshot (periodic)
   d. risk_manager daily loss / kill paths

5. Ops surfaces
   logs/paper_status/champion_status.json (arm collapse → champion)
   logs/paper_status/ledger/champion_closed_trades.jsonl
   soak_metrics / soak_prometheus / watchdog scripts
```

### Module boundary summary (primary path)

| Module | Responsibility on champion path |
|--------|----------------------------------|
| `main.py` | Mode routing, strategy factory, path banners, engine launch |
| `trading_bot/config.py` | YAML → attributes (parity/guards/exit/regime flags) |
| `trading_bot/engine.py` | Loop orchestration, soak restore, filter+exec handoff |
| `trading_bot/signal_processor.py` | Throttled StrategyManager signal fetch |
| `trading_bot/strategy_manager.py` | Multi-strategy gen, live HMM, selector, aggregation |
| `trading_bot/strategy_factory.py` | Preset → strategy instances |
| `trading_bot/strategies/*` | Stoch / RSI (etc.) signal objects |
| `trading_bot/regime*.py` | Legacy detect + HMM service + selector |
| `trading_bot/live_execution_adapter.py` | Signal → helper dict; regime SL/TP; Kelly |
| `trading_bot/live_signal_filters.py` | Live pre-exec filter stack |
| `trading_bot/entry_guard_*.py`, `entry_anti_chase_filters.py`, `slot_release.py`, `micro_confirmation.py` | Live stacking / quality / capacity policy |
| `trading_bot/execution.py` | Engine book, harness bridge, market MTM, ledger hooks |
| `trading_bot/harness_execution_bridge.py` | Incremental `execute_trades` helpers |
| `trading_bot/vectorized_backtester.py` | Shared process_execute_trades_signal / MTM / execute_trades |
| `trading_bot/execution_helpers.py` | Filters, Kelly, SL/TP, trailing, exits, safety rails |
| `trading_bot/risk_manager.py` | Exposure, DD, daily loss, kill switch |
| `trading_bot/connector.py` | Binance public/testnet dry-run prices/OHLCV |
| `trading_bot/soak_persistence.py` | Closed/open ledgers, arm resolve, dedup |
| `trading_bot/status_snapshot.py` | Equity identity + soak status JSON |
| `trading_bot/soak_metrics.py` / `soak_prometheus.py` | Funnel counters + metrics export |

---

## Secondary paths (sacred + research)

### A. Sacred max_volume (paper parallel control)

- Config: `experiments/configs/max_volume.yaml` (referenced throughout docs/main banners).
- Path selection: no IL+RAP richer → `legacy_baseline` 5-oscillator strategies; **parity intentionally OFF**.
- Banner in `main.py`: `[SACRED VOLUME LEGACY BASELINE]`.
- Ledger arm: `resolve_soak_arm` → `"sacred"` when path contains `max_volume`.
- Purpose: volume/N/PnL/WR control; **not** champion economic hypothesis validation.
- Label: **research-only / baseline control** (ops-parallel, not live-champion economics).

### B. Research vectorized backtester / harness replay

```
scripts/run_harness_signal_replay.py | tests/test_180day_backtest.py
  → harness_signal_pipeline.load_harness_dataframe
  → collect_raw_signals (run_all_strategies_vectorized)
  → filter_harness_signals (validate + filter_signals + SMC/IL helpers)
  → execute_trades / process_execute_trades_signal
```

- Rich research stack lives here: IL, dyn ensemble, upstream tags, empirical tables, multi-strat heatmaps (`AGENTS.md` verification culture).
- Champion soak deliberately **disables** IL; research docs still describe hybrid as production baseline in places — **conceptual dual-canon risk**.
- Label: **research-only** for IL/hybrid; **both** for shared `execution_helpers` exit math used by champion harness bridge.

### C. Legacy CLI backtest (`main.py backtest …`)

- Still imports `trading_bot.backtester` (module present as `backtester.py.deprecated` in tree).
- Separate from vectorized harness; treat as **legacy / dead-risk path**.

### Dual-path matrix

| Concern | Live champion soak | H1 / harness BT | Sacred max_volume |
|---------|--------------------|-----------------|-------------------|
| Signal gen | StrategyManager + live HMM + selector | vectorized_runner | StrategyManager legacy 5-osc |
| Pre-filters | live_signal_filters + guards + micro + anti-chase | filter_signals / harness_signal_pipeline | thin / parity off |
| Execution | Harness bridge (`process_execute_trades_signal`) | Same helpers in batch | Legacy ExecutionEngine path |
| Exits (poll) | harness mark-to-market | signal-bar exits in loop | legacy market-data exits |
| IL / dyn ensemble | off | often on for research | off |
| Ledger/soak ops | SoakLedger + status | usually disabled (replay) | separate sacred arm |
| Economic gold standard | target to reproduce | **H1** | volume control only |

---

## Findings

### ID: A1-001
**Severity:** P1  
**Label:** both  
**Component:** live signal stack vs harness/BT signal stack  
**Claim:** Execution is shared (harness bridge), but signal generation and pre-entry policy differ materially between live champion soak and research/H1 harness — so soak economics can diverge even with “parity” flags on.  
**Evidence:**
- Live: `engine.py` → `SignalProcessor` → `StrategyManager.generate_all_signals` (object strategies + live HMM + selector).
- Live filters: `apply_live_pre_execution_filters` in `live_signal_filters.py` (guards, anti-chase, micro, GRC).
- BT/H1: `harness_signal_pipeline.collect_raw_signals` → `run_all_strategies_vectorized` + `filter_harness_signals`; **no** `live_entry_guards` / `entry_anti_chase` / `micro_confirmation` references in `vectorized_backtester.py` or `harness_signal_pipeline.py`.
**Impact:** Soak may under-trade, rotate via slot_release, or block re-entries relative to H1; exit mix (0 SL historically) partly explained by live stacking + open-book hold, not only exit bugs. Blocks “paper ≡ H1” promotion claims.  
**Hypothesis:** Live capacity/anti-chase/micro stack is the dominant structural cause of soak≠H1 entry rate and hold time.  
**Confidence:** high

---

### ID: A1-002
**Severity:** P1  
**Label:** live-champion  
**Component:** `execution_helpers.trailing_params_from_trade` + restore  
**Claim:** Missing `trade["trailing_params"]` defaults `enabled=True`, ignoring global `trailing_stop.enabled: false` — restore path can re-arm trailing (Jul 9 E-P1 still code-true).  
**Evidence:**
- `execution_helpers.py` ~1748–1780: `enabled=… else True` when frozen missing.
- `check_exit_conditions_for_position` ~1251–1298 uses that flag for activate/hit.
- `freeze_trailing_params_on_trade` only on new open (~2800); open ledger serializes trade as-is — pre-freeze / incomplete trades lack params.
- Champion config has `trailing_stop.enabled: false` but restore does not re-merge global off.
**Impact:** Regression path for Jul 7–8 trailing incident if restored legs lack frozen params or trail re-enabled in YAML.  
**Hypothesis:** Any open ledger row without `trailing_params.enabled: false` can trail under harness MTM.  
**Confidence:** high

---

### ID: A1-003
**Severity:** P1  
**Label:** live-champion  
**Component:** soak restore / session counters  
**Claim:** On restore, `session_closed_trades` is hard-reset to 0 without recomputing from JSONL since `session_started_at` (Jul 9 L-P1 still true).  
**Evidence:**
- `soak_persistence.SoakLedger.restore_into_execution` ~275–279 sets `session_closed_trades = 0`.
- `engine.py` ~183: `reset_session_counters()` after restore.
- Status surfaces session counters via ledger/ops (`status_snapshot.py` ~590–607).
**Impact:** Ops/Grafana disagree with cumulative ledger; false “no activity this session” after restart; promotion gates that trust session metrics fail.  
**Hypothesis:** Watchdog/restart frequency amplifies false zeros.  
**Confidence:** high

---

### ID: A1-004
**Severity:** P1  
**Label:** both (manifests live-champion)  
**Component:** open ledger restore completeness  
**Claim:** Restored positions rehydrate SL/TP/trailing only if serialized; no systematic backfill of SL/TP/`trailing_params` from current config/regime on restore (Jul 9 E-P2 still architectural).  
**Evidence:**
- `OpenPositionsLedger.restore_into_execution` ~726–767 deserializes position/trade only.
- `HarnessExecutionBridge.sync_open_positions_from_engine` setdefaults SL/TP from position attrs; does **not** recompute from `exit_strategy` / freeze trailing.
- Import-from-persistence path builds trade with `regime: {}` (~708–716).
**Impact:** Protective exits may never fire (null SL/TP) or trail incorrectly; contributes to soak exit mix skew (purge/slot/manual vs SL/TP).  
**Hypothesis:** Historical 0 SL closes partly from incomplete levels on long-held restored legs.  
**Confidence:** med-high

---

### ID: A1-005
**Severity:** P1  
**Label:** both  
**Component:** dual signal-gen implementations (vectorized vs object)  
**Claim:** Even for “same” stochastic strategy, live object `StochasticStrategy.generate_signals` and BT `vectorized_runner` can diverge on RAP, bar alignment, and emit timing — architecture does not enforce a single signal source for champion.  
**Evidence:**
- Live path: factory builds strategy instances; manager loops strategies on OHLCV frames.
- Research path: `run_all_strategies_vectorized` only.
- Tests exist for stoch-only vectorized (`test_vectorized_runner_stoch_only.py`) and selector wiring, but no continuous live≡vectorized bit-parity gate in engine loop.
**Impact:** Silent edge/ops divergence; debugging “why soak ≠ H1” requires dual RCA.  
**Hypothesis:** Long-term fix is live emit from the same vectorized (or shared) bar-close signal function used by harness.  
**Confidence:** med

---

### ID: A1-006
**Severity:** P2  
**Label:** live-champion  
**Component:** dual exit path residual  
**Claim:** Jul 9 “dual exit path” is **partially mitigated** for harness mode: protective exits single-sourced to harness MTM/signal process; ledger dedup remains as safety net. Residual risk is double-attempted close accounting at edges (identity mapping, race), not two simultaneous exit engines.  
**Evidence:**
- `check_exits_for_incoming_signals` returns immediately when `_use_harness_execution_path()` (`execution.py` ~673–674).
- `_fetch_market_data` runs harness MTM then `continue`s past legacy exit (`execution.py` ~1314–1335).
- Ledger dedup keys document dual-path intent (`soak_persistence.py` ~97–110).
- `_register_closed_trade` skips memory update if ledger rejects duplicate (~148–153).
- Test `test_fetch_market_data_delegates_exits_to_harness_mark_to_market` asserts legacy close not called.
**Impact:** Lower than Jul 9 narrative for concurrent engines; still need identity/position_id mapping correctness (`_harness_position_ids`) to avoid missed or ghost closes.  
**Hypothesis:** Remaining duplicate closes in ledger history are restart/restore bugs more than dual engine loops.  
**Confidence:** high (mitigation), med (root of historical duplicates)

---

### ID: A1-007
**Severity:** P2  
**Label:** live-champion  
**Component:** `resolve_soak_arm`  
**Claim:** Custom `paper_soak_arm` values (e.g. `champion_bc72h_progress_dynamic`) collapse to ledger prefix `champion` — multi-arm soaks can clobber shared ledger/status if not carefully isolated.  
**Evidence:**
- `soak_persistence.resolve_soak_arm` ~49–64: only exact `"champion"`/`"sacred"` preserved; else path heuristic or default `"champion"`.
- Champion YAML sets `paper_soak_arm: champion_bc72h_progress_dynamic`.
**Impact:** Parallel “champion-*” experiments risk shared JSONL/status; ops scripts hardcode champion paths (Jul 9 O-P2 family).  
**Hypothesis:** Intentional simplification; unsafe without process discipline.  
**Confidence:** high

---

### ID: A1-008
**Severity:** P2  
**Label:** both  
**Component:** strategy factory / config identity  
**Claim:** Filename/docs say “stoch_minimal” champion, but YAML uses `strategy_preset: stoch_rsi_ens`, `enable_regime_selector: true`, and `bear_chop` enables `rsi_mean_reversion` — not pure stoch-only.  
**Evidence:**
- Champion YAML ~127–148, ~192–193.
- `_is_stoch_only_allocation` false when bear_chop includes RSI.
- `main.py` selector banner path when `selector_enabled and strategy_preset == stoch_rsi_ens`.
**Impact:** Cognitive load, wrong ablation comparisons, accidental “minimal” claims.  
**Hypothesis:** Config evolved past name; inventory docs partially stale.  
**Confidence:** high

---

### ID: A1-009
**Severity:** P2  
**Label:** both  
**Component:** config surface explosion + dual flags  
**Claim:** Path behavior is controlled by many orthogonal flags and ~95 experiment YAMLs; champion YAML even duplicates `use_mock_connector` (true then false) — last-wins YAML fragility.  
**Evidence:**
- `experiments/configs/` ~95 YAML files.
- Champion YAML ~171 `use_mock_connector: true` then ~197 `false`.
- Flags: `enable_execution_helpers_parity`, `use_harness_execution_path`, `enable_backtester_parity_mode`, `enable_live_execution_model`, `strategy_preset`, IL, RAP, guards, micro, GRC, anti-chase, slot_release, …
**Impact:** High misconfig risk; hard onboarding; silent wrong path without reading banners/logs.  
**Hypothesis:** “Config as master switch” works only with strong lint/schema (partially present in `config.validate`).  
**Confidence:** high

---

### ID: A1-010
**Severity:** P2  
**Label:** research-only (with live confusion risk)  
**Component:** `strategy_factory.modern_runners_rich`  
**Claim:** `modern_runners_rich` still returns `_build_legacy_baseline` — aspirational preset, not a real modern runner path.  
**Evidence:**
- `strategy_factory.py` ~91–97 comments Phase 0 still legacy list.
**Impact:** Docs/banners imply richer native runners; code may still be 5-oscillator baseline under that preset (unless other wiring compensates). Misleads architecture mental model.  
**Hypothesis:** Live “richer” path depends more on IL/exec adapter than factory preset body.  
**Confidence:** high

---

### ID: A1-011
**Severity:** P2  
**Label:** both  
**Component:** complexity hotspots / dead code risk  
**Claim:** Core logic is concentrated in oversized modules; deprecated backtester and multi-strategy calendar strategies inflate surface without champion use.  
**Evidence:**
- Critical shared logic: `execution_helpers.py` (trailing/exits/Kelly/filters), `vectorized_backtester.py` (execute_trades + harness chunks), `execution.py` (live+harness dual API), `live_signal_filters.py`.
- `backtester.py.deprecated` + `main.py` still documents/lazy-imports legacy backtest branch.
- Many `strategies/*` calendar/bias modules unused by champion/sacred primary configs.
**Impact:** Change cost high; regression risk when editing “shared” helpers for research.  
**Hypothesis:** Surgical extraction of harness runtime + trailing/restore policy would cut dual-path bugs.  
**Confidence:** med

---

### ID: A1-012
**Severity:** P3  
**Label:** live-champion  
**Component:** harness bridge lazy init + capital sync  
**Claim:** Bridge is created on first harness entry/MTM (`_ensure_harness_bridge`); restore maps open positions via `sync_open_positions_from_engine` at MTM — correct design, but free-cash estimate before bridge hydrate is best-effort (`_harness_free_cash_estimate`).  
**Evidence:**
- `execution.py` ~493–516, ~451–477.
- Equity tests exist (`test_harness_equity_drift.py`, `test_status_snapshot_equity.py`) showing prior investment in this area.
**Impact:** Brief post-restart sizing/equity edge cases if first ticks race; largely mitigated when economic equity formula used.  
**Hypothesis:** False HALT class (Jul 9 O-P1) partly historical under older equity identity.  
**Confidence:** med

---

### ID: A1-013
**Severity:** INFO  
**Label:** both  
**Component:** harness parity enablement  
**Claim (re-verify Jul 9 “Harness path enable_execution_helpers_parity: true”):** Still true in champion YAML and code path.  
**Evidence:**
- YAML `enable_execution_helpers_parity: true`.
- `harness_execution_enabled`: True if `USE_HARNESS_EXECUTION_PATH` or `ENABLE_EXECUTION_HELPERS_PARITY` (`harness_execution_bridge.py` ~150–157).
- `execute_signals` / `_fetch_market_data` branch on that flag.
**Impact:** Positive: shared exit/entry math with H1 harness.  
**Hypothesis:** Keep parity flag as hard invariant for champion soak.  
**Confidence:** high

---

### ID: A1-014
**Severity:** P3  
**Label:** live-champion  
**Component:** Prometheus / metrics types  
**Claim:** Jul 9 O-P1 gauge-as-counter pattern still structural: `soak_prometheus` exports many series as gauges (including session/trade totals).  
**Evidence:**
- `soak_prometheus.py` uses `gauge(...)` extensively (e.g. session closed trades ~233).
**Impact:** Alert flakiness, rate math wrong; ops not trading logic.  
**Hypothesis:** A7 owns deeper metrics correctness.  
**Confidence:** med

---

## Strengths

1. **Shared execution core:** Champion soak can call the same `process_execute_trades_signal` / `check_exits_for_signal` as research BT — correct long-term architecture for parity.
2. **Explicit path banners** in `main.py` (richer / selector champion / stoch-minimal / sacred) improve operator awareness.
3. **Soak durability stack:** append-only closed JSONL, open ledger, dedup keys, status snapshots, stale restore purge, live reconcile hook — serious ops engineering.
4. **Harness mark-to-market** ensures SL/TP evaluation without waiting for a new strategy signal (critical for quiet books).
5. **Test investment on critical seams:** harness exit path, mark-to-market, equity drift, trailing unit/regime, soak persistence, slot release, micro confirmation, live filters — better than average for a research bot.
6. **Config-driven kill switches** (IL off, trail off, shorts off, dry_run) allow champion simplification without deleting research code.

---

## Test coverage gaps

| Gap | Why it matters | Suggested owner |
|-----|----------------|-----------------|
| **Live StrategyManager signal ≡ vectorized_runner** for champion config (bar-close fingerprints) | A1-001/005 root cause | A3 + A1 follow-up |
| **Restore integration:** open ledger missing SL/TP/`trailing_params` → after MTM, trailing stays off and SL/TP rehydrated from config | A1-002/004 | A4/A5 |
| **Session counter recompute** after restore matches JSONL `closed_at >= session_started_at` | A1-003 | A7 |
| **End-to-end paper engine with champion YAML** (short synthetic bars) asserting ≥1 SL and ≥1 TP close under trail-off | Jul 9 promotion gate #1 | A5/A6 |
| **Live-only filters applied in harness replay** (or documented intentional delta report) | Soak vs H1 fairness | A3/A6 |
| **resolve_soak_arm** multi-arm isolation tests (custom arm must not write champion ledger if policy changes) | A1-007 | A7 |
| **No automated check** that `modern_runners_rich` still aliasing legacy is intentional | A1-010 | A1 hygiene |
| **main.py backtest branch** vs missing non-deprecated backtester module | dead path | A1 cleanup later |

Existing strengths: `tests/test_harness_exit_path.py`, `test_harness_mark_to_market.py`, `test_harness_equity_drift.py`, `test_trailing_stop_*.py`, `test_soak_persistence.py`, `trading_bot/tests/test_live_execution_adapter.py`.

---

## Re-verification of Jul 9 diagnostic architecture claims

| Jul 9 claim | Status 2026-07-14 (code) | Notes |
|-------------|--------------------------|-------|
| Harness path / `enable_execution_helpers_parity: true` | **CONFIRMED** | YAML + `harness_execution_enabled` |
| Dual exit path inflates counters | **PARTIALLY SUPERSEDED** | Harness mode disables legacy exit loops; ledger dedup remains; historical duplicates likely restore/id bugs |
| Trailing default on restore (`trailing_params_from_trade` enabled=True) | **STILL TRUE** | A1-002 |
| Session counters reset on restore | **STILL TRUE** | A1-003 |
| No SL/TP backfill on restore | **STILL TRUE** | A1-004 |
| Exit mix ≠ H1 (structural) | **PLAUSIBLE / STRUCTURAL** | Live-only filters + long holds + trail incident; not pure “broken SL engine” under current harness MTM |
| Arm collapse to champion | **CONFIRMED** | A1-007 |
| Gauge-as-counter | **STILL STRUCTURAL** | A1-014 |

---

## Cross-agent handoffs (questions for A2–A7)

### A2 — Data / features
- Does live HMM refresh window (`live_hmm_refresh_bars` / OHLCV limit) match harness historical labeling for the same bar timestamps?
- Any look-ahead in live OHLCV (incomplete last candle) vs BT closed bars?

### A3 — Strategy / signals
- Quantify live vs vectorized stoch/RSI signal agreement on a fixed 60d window for champion YAML.
- Which live filters kill the most unique 15m signals (caps vs micro vs anti-chase vs conf)?

### A4 — Risk / sizing
- On restore, is Kelly/cash (`_harness_free_cash_estimate`) correct for next entry?
- Cap stack (global 5 / regime 2) interaction with slot_release — any deadlock or chronic full book?

### A5 — Execution / fees / infra
- Confirm harness MTM uses mark suitable for SL/TP (ticker last vs bar high/low); BT uses signal/bar extremes.
- Fee/funding path parity between soak and H1 export.

### A6 — Performance / stats
- After excluding trail-incident + purge closes, does remaining soak edge match any BT slice (regime-conditioned)?
- Minimum sample for SL/TP observation under current caps.

### A7 — Security / logging / resilience
- Implement session counter recompute; counter vs gauge metric types.
- Watchdog archive of wrong arm status (Jul 9 O-P2) still present?
- Duplicate close forensics on current ledger (position_id reuse after restart).

---

## Complexity hotspot shortlist (for later refactor, not v0.1 work)

1. `trading_bot/execution_helpers.py` — exits, trailing, Kelly, filters  
2. `trading_bot/vectorized_backtester.py` — research + live harness runtime  
3. `trading_bot/execution.py` — dual legacy/harness APIs  
4. `trading_bot/live_signal_filters.py` — live-only policy wall  
5. `trading_bot/soak_persistence.py` — multi-ledger restore semantics  
6. `experiments/configs/*` — combinatorial path space  

---

*End A1 v0.1 — Architecture & Code Quality*
