# R5 — Product code architecture & dual paths

**As of:** 2026-07-22T20:48:00Z  
**Agent:** R5  
**Verdict:** **fragmented**  
**Branch tip (SOT):** `champion/soak` @ `aade5c1` (+ large dirty tree)  
**Stance:** Read-only. Report only under this campaign dir.

---

## Scope

What this agent checked:

- Module map under `trading_bot/` (roles, LOC concentration)
- Entry modes in `main.py` (paper / live / backtest / test)
- Dual paths that risk drift (paper vs live vs harness/vectorized; status vs ledger; exit stack)
- Uncommitted product surface (git status names only)
- Broken CLI backtest entry (import verify)
- Coupling hotspots (import fan-in)
- Near-zombie modules (import-style refs ≤1 from other files)

Sources:

- `docs/audits/FILE_SYSTEM_MAP.md`
- `docs/audits/CHAMPION_SOAK_CALL_GRAPH.md`
- `docs/audits/repo-fragmentation-full-2026-07-22/00_ORCHESTRATOR.md`
- `docs/audits/champion-deep-e2e-2026-07-20/D1_architecture_control_flow.md` (seed; re-checked code)
- Live code headers and key gates in `engine.py`, `execution.py`, `harness_execution_bridge.py`, `live_signal_filters.py`, `soak_persistence.py`, `structure_tp.py`, `strategy_factory.py`

Out of scope:

- Strategy redesign, soak restart, code edits
- Full redesign plan (findings only)
- Live process health (R1) or git pollution mass (R2)

---

## Inventory

### Product package snapshot

| Metric | Value |
|--------|------:|
| Product `.py` files (`trading_bot/`, excl. tests/pycache) | ~99 modules + package inits |
| Approx LOC product Python | ~38.5k–40k |
| LOC giants | `execution_helpers.py` ~3393 · `strategies/helpers/strategy_runners.py` ~2721 · `execution.py` ~1723 · `connector.py` ~1461 · `vectorized_backtester.py` ~1279 · `live_signal_filters.py` ~1154 · `intelligence_layer.py` ~1213 · `config.py` ~1092 · `strategy_manager.py` ~1020 · `soak_persistence.py` ~952 |

### Module map (major roles)

| Layer | Modules | Role |
|-------|---------|------|
| **Entry / CLI** | `main.py` | Mode router: `paper` / `live` / broken `backtest` / `test` banner |
| **Runtime spine** | `engine.py`, `execution.py`, `execution_helpers.py`, `signal_processor.py`, `position_manager.py`, `risk_manager.py` | Loop, fills, exits, risk shell |
| **Strategy birth** | `strategy_manager.py`, `strategy_factory.py`, `strategy.py`, `strategies/*`, `strategies/helpers/*` | Presets, aggregation, runners / class strategies |
| **Config & integrity** | `config.py`, `config_schema.py`, `validators.py`, `measurement_integrity.py`, `startup_diagnostics.py` | YAML load, fingerprints, integrity banners |
| **Exchange I/O** | `connector.py`, `websocket.py`, `order_tracker.py`, `rate_limiter.py` | Binance / mock, WS, order spacing |
| **Live filter stack** | `live_signal_filters.py`, `live_execution_adapter.py`, `live_reconcile.py`, `entry_guard_*.py`, `entry_anti_chase_filters.py`, `micro_confirmation.py`, `slot_release.py`, `structure_tp.py` | Pre-exec parity filters, micro 1m, caps, structure TP |
| **Harness / research BT** | `harness_execution_bridge.py`, `harness_signal_pipeline.py`, `vectorized_backtester.py`, `shadow.py` | Shared fill/MTM helpers when parity path on |
| **Regime** | `regime.py`, `regime_hmm.py`, `regime_service.py`, `regime_selector.py`, `selector_runtime.py` | HMM + selector / RAP |
| **Soak measurement** | `soak_persistence.py`, `soak_metrics.py`, `soak_prometheus.py`, `soak_grafana_api.py`, `soak_event_scanner.py`, `soak_bar_recorder.py`, `status_snapshot.py` | Ledger, status, metrics export |
| **Funding / fees** | `funding.py`, `fee_math.py` | Hold-time funding, fee math |
| **Research tags** | `rthi_shadow_tags.py`, `grc_structure.py`, `grc_research_filters.py` | Shadow/research overlays |
| **Data** | `data_loader.py`, `cache.py`, `historical_data_sync.py`, `ohlcv_time.py` | Historical OHLCV, time parse |
| **Notify / ops surface** | `trade_notify.py`, `telegram_client.py`, `lookout_grafana_api.py`, `champion_signals_paths.py`, `observability.py` | Alerts and signal paths |
| **Optimization / portfolio** | `optimization/*`, `portfolio/decision_engine.py`, `run_optimizer.py` | Optuna / train (low live use) |
| **Deprecated** | `backtester.py.deprecated` | Old CLI backtester; **no** importable `trading_bot.backtester` |

### Runtime modes (code truth)

| Mode | Entry | What runs |
|------|-------|-----------|
| **paper** | `config.MODE == "paper"` → `run_paper_trading` → `run_trading` | Unified engine. Connector selected **inside** `TradeEngine` (often `BinanceConnector` + dry-run when live execution model / exchange binance). Soak ledger when paper + ledger guards pass. |
| **live** | `config.MODE == "live"` → `run_live_trading` → `run_trading` | Same engine path. Extra credential + richer-live guard (`LIVE_RICHER_APPROVED` / testnet). |
| **vectorized BT** | tests / scripts import `vectorized_backtester` | Research gold path for sequential sim; **not** CLI `main.py backtest`. |
| **CLI backtest** | `python main.py backtest …` | **Broken** — `from trading_bot.backtester import Backtester` → `ModuleNotFoundError`. |
| **test** | `MODE == "test"` | Prints pytest hints and exits 0. Does **not** run tests. |

### Config-as-switch banners (`main.run_trading`)

| Detection | Banner / path |
|-----------|----------------|
| IL enabled + `regime_adaptive_params` | `[UNIFIED RICHER PATH]` → forces parity/shadow/HMM flags |
| selector + preset `stoch_rsi_ens` | `[CHAMPION SELECTOR LIVE]` (Champion soak) |
| stoch-only allocation, no richer, no selector | `[CHAMPION STOCH-MINIMAL]` |
| else | `[SACRED VOLUME LEGACY BASELINE]` |

Factory presets (`strategy_factory.py`): `legacy_baseline` · `stoch_minimal` · `stoch_rsi_ens` · `modern_runners_rich` (still builds legacy list for safety in Phase 0+ comments).

### Dual execution gate (Champion-relevant)

```text
ExecutionEngine._use_harness_execution_path()
  → harness_execution_enabled(config)
       True if USE_HARNESS_EXECUTION_PATH
       OR   ENABLE_EXECUTION_HELPERS_PARITY   # Champion: true
```

Verified at audit time: parity-on alone enables harness path.

When harness is on:

- MTM / exits go through `harness_execution_bridge` → `vectorized_backtester` helpers
- Classic `check_exit_conditions_for_position` path is bypassed on that branch for incoming-signal exits / mark-to-market
- Status equity uses harness economic identity (`status_snapshot._harness_equity_path`)

When harness is off (Sacred-style legacy):

- Classic `ExecutionEngine` open book + `check_exit_conditions_for_position` per tick

### Exit reason stack (shared helper logic)

Primary implementation: `execution_helpers.check_exit_conditions_for_position` (also used by harness when wired):

| Priority (approx.) | `exit_reason` | Notes |
|--------------------|---------------|--------|
| 1 | `stop_loss` | Intrabar adverse extreme when available |
| 2 | `take_profit` | Intrabar favorable extreme |
| 3 | `trailing_stop` | Only if trail enabled + active |
| 4 | `max_hold` | Hours held ≥ resolved max hold |
| 5 | `no_progress` | Research bear-chop sleeve |
| 6 | `signal` | Opposite signal when `exit_on_opposite_signal` |

**Not an exit reason:** `structure_tp` — entry-time TP clamp / block (`block` / `full` / clamp). Wired in:

- `live_signal_filters._apply_structure_tp_live_filter` (live/paper filter path)
- `execution_helpers` fill-time structure adjust
- Untracked `trading_bot/structure_tp.py` + incident scripts

Ops-only closes also exist: `slot_release`, purge/stale restore tags (ledger contamination concern for S5/R1).

### Status vs ledger accounting

| Surface | Path / module | Role |
|---------|---------------|------|
| **Status JSON** | `status_snapshot.write_status_snapshot` → `logs/paper_status/*_status.json` | Ops telemetry: equity, drift, open book, exit counts, harness flags |
| **Closed ledger** | `soak_persistence.SoakLedger` JSONL | Economic closed-trade SOT for soak research |
| **Open ledger** | open positions ledger under same arm | Restart restore preferred over bare persistence |
| **Ops counters** | soak ops counters store | Session/cumulative slot_release etc. |

Dual-identity risk: status can report session realized from harness state **or** ledger session window; equity formulas differ harness vs non-harness (`harness_economic_equity` vs cash+deploy mark). Drift gauge `equity_drift_usd` is status-derived.

### Uncommitted product surface (names only)

**Modified core (mid-edit economic / measurement path):**

`config.py`, `connector.py`, `engine.py`, `execution.py`, `execution_helpers.py`, `harness_execution_bridge.py`, `live_execution_adapter.py`, `live_signal_filters.py`, `measurement_integrity.py`, `risk_manager.py`, `slot_release.py`, `soak_metrics.py`, `soak_persistence.py`, `status_snapshot.py`, `strategy_manager.py`, `funding.py`, `entry_guard_scale_in.py`, `vectorized_backtester.py`

**Untracked new product modules:**

- `trading_bot/structure_tp.py`
- `trading_bot/rthi_shadow_tags.py`
- `trading_bot/ohlcv_time.py`

**Untracked scripts tied to those subsystems:**  
`amend_champion_structure_tp.py`, `restore_champion_legs_after_structure_tp_incident.py`, `rthi_shadow_tag_ledger.py`, micro-entry / mspr research scripts, matching tests.

**Subsystem clusters mid-edit:**

| Cluster | Signal in git names |
|---------|---------------------|
| **structure_tp** | module + amend/restore scripts + tests |
| **rthi_shadow** | `rthi_shadow_tags.py` + tag ledger script + soak_persistence hooks |
| **slot_release / entry guards** | `slot_release.py`, `entry_guard_scale_in.py`, tests |
| **harness / execution parity** | bridge, execution, vectorized_backtester, harness tests |
| **soak measurement** | soak_persistence, soak_metrics, status_snapshot, funding |
| **watcher / ops** | watch_champion_human, watchdog, launch scripts (ops; R7) |
| **closed research** | mspr_*, micro_entry_* (R8 inventory) |

### Coupling hotspots (import fan-in, approximate)

Across `trading_bot/` + `scripts/` + `tests/` + `main.py` (import-style counts):

| Module | Approx import hits | Why it is a hub |
|--------|-------------------:|-----------------|
| `models` | high | Signal/Position shared types |
| `execution_helpers` | ~34+ files import the name | SL/TP/trail/sizing/filter shared with BT + live |
| `config` | high | Everywhere |
| `live_signal_filters` | ~20+ importers | Live parity stack + many replay scripts |
| `vectorized_backtester` | harness + optimizers + tests | Dual sim path |
| `strategy_manager` / `risk_manager` / `execution` | mid | Runtime spine |
| `soak_persistence` | mid | Ledger + status restore |

**LOC concentration = change risk:** half of product mass sits in a few files (`execution_helpers`, `strategy_runners`, `intelligence_layer`, `execution`, `connector`, `vectorized_backtester`, `config`).

### Near-zombie modules (cheap evidence)

Import-style non-self refs ≤1 (or 0). Present on disk; little/no product wiring:

| Module | Non-self refs | Note |
|--------|--------------:|------|
| `alert_manager.py` | 0 | Unused alert shell |
| `memory_store.py` | 0 | Unused |
| `performance_reporter.py` | 0 | Unused reporter |
| `portfolio/decision_engine.py` | 0 | Thin unused portfolio |
| `run_optimizer.py` | 0 | CLI orphan under package |
| `strategies/retracement.py` | 0 | Strategy not factory-wired |
| `strategies/state_native_ranging.py` | 0 | Research leftover |
| `test_hook_syntax.py` | 0 | Stray test hook in package |
| `optimization/*` optimizers | 1 | Optuna path, not soak path |
| `shadow.py` | 1 | Used only when shadow flag on |
| `harness_signal_pipeline.py` | 1 | Thin / alternate harness surface |
| `strategies/bollinger_bands.py`, `regime_allocator`, `weight_optimizer` | 1 | Not Champion factory list |

**Deprecated:** `backtester.py.deprecated` remains beside broken import target.

---

## Findings

### F-R5-001 — CLI backtest entry is broken

- **Severity:** P1
- **Claim:** `python main.py backtest …` cannot start; it imports a missing module.
- **Evidence:**
  - `main.py` lines 115–117: `from trading_bot.backtester import Backtester`
  - Filesystem: only `trading_bot/backtester.py.deprecated` exists
  - Runtime: `ModuleNotFoundError: No module named 'trading_bot.backtester'` (verified 2026-07-22)
  - Matches `FILE_SYSTEM_MAP.md` §5
- **Impact:** Agents and humans who follow CLI docs hit a dead entry. Research BT correctly uses `vectorized_backtester` / tests, so identity of “the backtester” stays ambiguous.
- **Action:**
  1. Either delete CLI branch and document vectorized entry, or restore a thin wrapper that calls `vectorized_backtester`.
  2. Rename or archive `backtester.py.deprecated` so the name does not imply an importable module.
  3. Update any bootstrap docs that still show `main.py backtest`.

### F-R5-002 — Paper banner claims MockConnector; engine often uses Binance dry-run

- **Severity:** P1
- **Claim:** `main.run_paper_trading` log text says MockConnector, but `TradeEngine` selects `BinanceConnector` when `EXCHANGE_TYPE == "binance"` or `ENABLE_LIVE_EXECUTION_MODEL`.
- **Evidence:**
  - `main.py` ~156–160: `[PAPER MODE] Running with MockConnector...`
  - `engine.py` ~71–94: binance / live-execution-model branch builds `BinanceConnector` with dry-run when public-only and no keys
  - Call graph seed confirms Champion uses Binance public dry-run, not Mock
- **Impact:** Ops and agents misread paper identity. Health checks that grep “MockConnector” lie.
- **Action:**
  1. Change paper banner to print the **actual** connector class after engine init (or log from engine only).
  2. Keep Mock only for explicit `use_mock_connector` / non-binance paper.

### F-R5-003 — Dual execution paths: harness-by-parity vs classic

- **Severity:** P1
- **Claim:** `ENABLE_EXECUTION_HELPERS_PARITY` silently selects harness execution (fills, MTM, exits), not only “filters.”
- **Evidence:**
  - `harness_execution_bridge.harness_execution_enabled`: True if parity flag **or** explicit harness flag
  - Verified: parity-on alone → harness True
  - `execution.py`: `_use_harness_execution_path` gates MTM, `execute_signals`, exit checks
  - Champion YAML intent (call graph): parity ON → Champion runs harness path
- **Impact:** Name “execution helpers parity” understates control-flow switch. Classic vs harness diverge on fill integrity, equity identity, and exit timing. Sacred (parity off) and Champion (parity on) are different machines that share file names.
- **Action:**
  1. Treat harness gate as a first-class identity field in status + startup fingerprint (already partly present as `harness_execution_path`).
  2. Document in spine/runbooks: Champion = harness-on; Sacred = classic.
  3. Avoid toggling parity without an explicit harness decision.

### F-R5-004 — Dual signal birth: class strategies vs vectorized runners

- **Severity:** P1
- **Claim:** Live paper signal generation is not the same code path as research vectorized backtests.
- **Evidence:**
  - Live: `StrategyManager` + class strategies (`StochasticStrategy`, `RSIStrategy` via `stoch_rsi_ens`)
  - Research: `vectorized_backtester` + `strategies/helpers/strategy_runners.py` / `vectorized_runner.py` (large LOC)
  - D1 architecture audit (seed, consistent with wiring): research/backtest birth ≠ live class birth
  - Factory comment still describes `modern_runners_rich` as future; still returns legacy list in places
- **Impact:** Offline “parity” claims can pass helper filters and still miss signal-birth drift. Agents may treat BT PnL as live predictor.
- **Action:**
  1. Label offline reports as **signal-birth path: vectorized | live-class**.
  2. Keep live filters + harness as partial parity only; do not claim full path identity.
  3. Any true unification stays a chartered project — not silent refactors during audit.

### F-R5-005 — Status vs ledger dual accounting surfaces

- **Severity:** P1
- **Claim:** Economic truth for closed trades is ledger JSONL; status equity/realized can use harness session state and alternate equity formulas.
- **Evidence:**
  - `soak_persistence.py` header: append-only closed-trade JSONL for soak survival
  - `status_snapshot.py`: `_equity_source` / `_compute_expected_equity` branches harness vs cash+deploy; `equity_drift_usd` is status field
  - Call graph: “Economic subject for research: ledger JSONL only”
- **Impact:** Grafana/status panels can look healthy while edge sample is ledger-contaminated (or reverse). Agents that promote from status alone are wrong by design.
- **Action:**
  1. Keep ledger as sole edge SOT (spine already says this).
  2. When status and ledger disagree, treat as P0 measurement until reconciled (handoff to R1/S5).
  3. Do not add a third equity writer without an explicit owner decision.

### F-R5-006 — Exit stack + structure_tp dual wiring

- **Severity:** P1
- **Claim:** Exit reasons live in one helper, but structure TP is a second entry-time policy wired in both live filters and execution_helpers; mid-edit uncommitted.
- **Evidence:**
  - Exit order in `check_exit_conditions_for_position` (SL → TP → trail → max_hold → no_progress → signal)
  - `structure_tp.py` (untracked): block/clamp/full on entry geometry
  - Live: `live_signal_filters._apply_structure_tp_live_filter`
  - Fill-time: `execution_helpers` structure apply + `structure_tp_block`
  - Incident scripts: `amend_champion_structure_tp.py`, `restore_champion_legs_after_structure_tp_incident.py`
- **Impact:** Structure TP can change take-profit and block entries without appearing in `exit_reason` mix. Dual call sites can drift if only one path is edited. Dirty tree means live soak may already run code not on `origin/champion/soak` tip.
- **Action:**
  1. Decide commit vs discard for `structure_tp` + related tests before next economic claim.
  2. Keep one canonical apply site if possible; second site must call the same pure function (already shared helpers — keep it that way).
  3. Document structure_tp as **entry policy**, not exit taxonomy.

### F-R5-007 — Large dirty economic path (uncommitted architecture)

- **Severity:** P1
- **Claim:** Core spine modules that define economics and measurement are mid-edit and uncommitted on the working tree.
- **Evidence:** `git status` modified list includes `engine`, `execution`, `execution_helpers`, `harness_execution_bridge`, `live_signal_filters`, `soak_persistence`, `status_snapshot`, `vectorized_backtester`, `slot_release`, `funding`, plus untracked `structure_tp` / `rthi_shadow_tags` / `ohlcv_time`.
- **Impact:** Audit of “repo architecture” and live soak may disagree. Reproducibility from git tip alone is false. Fragmentation is not only historical — it is active WIP on the SOT branch.
- **Action:**
  1. Owner: freeze or commit a **named slice** (measurement-only vs structure_tp vs rthi_shadow).
  2. Do not mix research WIP (mspr/micro) with Champion economic commits.
  3. R2 may track git pollution; R5 flags product identity risk only.

### F-R5-008 — Coupling concentration in mega-modules

- **Severity:** P2
- **Claim:** A few oversized modules are the change bottleneck for almost every feature.
- **Evidence:**
  - LOC: `execution_helpers` ~3.4k, `strategy_runners` ~2.7k, `execution` ~1.7k, `live_signal_filters` ~1.2k
  - ~34 files import `execution_helpers`; many scripts import `live_signal_filters`
  - Harness reuses `vectorized_backtester` from live execution
- **Impact:** Small filter/exit edits have wide blast radius. Tests and soaks share the same fat modules, so “local” changes are not local.
- **Action:**
  1. Prefer extracting pure functions only when an edit already touches a region (incremental, not redesign).
  2. Keep structure_tp-style new policies as separate modules (good pattern) and call them from thin glue.
  3. Defer full modularization until economic WIP is committed and stable.

### F-R5-009 — Near-zombie and research leftovers inside product package

- **Severity:** P2
- **Claim:** Several modules sit in `trading_bot/` with no (or almost no) import graph, which confuses architecture maps.
- **Evidence:** Zero non-self import refs for `alert_manager`, `memory_store`, `performance_reporter`, `portfolio/decision_engine`, `retracement`, `state_native_ranging`, `run_optimizer`, `test_hook_syntax`; optimizers and some strategies at ≤1. (`observability` is live — imported by `engine`, `strategy_manager`, `risk_manager`, `shadow`.)
- **Impact:** Agents inventory “the product” as larger than the live path. Dead imports increase false coupling and doc noise.
- **Action:**
  1. Mark archive candidates under `archive/` or `trading_bot/_legacy/` in a hygiene PR (owner-approved).
  2. Keep factory-wired strategies only in active maps; list others under research inventory (R8).
  3. Do not delete without a reference scan + owner order.

### F-R5-010 — Four identity banners hide one shared `run_trading`

- **Severity:** P2 (info-adjacent)
- **Claim:** Paper and live share one function; “paths” are mostly config banners + flag hygiene, not separate code trees.
- **Evidence:** `run_paper_trading` and `run_live_trading` both call `run_trading`; banners branch on IL/RAP/selector/stoch; richer path mutates config flags in-process.
- **Impact:** Good for maintenance, bad for mental model: agents think four stacks exist. In-process flag mutation for richer can surprise comparison runs.
- **Action:**
  1. Teach agents: one engine, many configs.
  2. Prefer config files that set flags explicitly over runtime auto-enable (richer auto-enable is a known side door).

### F-R5-011 — Paper mode log line vs soak ledger gate

- **Severity:** info
- **Claim:** Soak ledger is gated to paper mode (plus env overrides) and excludes replay connectors.
- **Evidence:** `soak_ledger_enabled` in `soak_persistence.py` — paper mode True; replay mode / `PAPER_SOAK_REPLAY` False; live needs explicit `PAPER_SOAK_LEDGER`.
- **Impact:** Correct design. Document so agents do not expect ledger on live or on offline replay.
- **Action:** Keep as designed. Cross-link R1 when inventorying arms.

---

## Architecture fragmentation (summary, not a redesign)

Fragmentation is **structural and active**:

1. **Entry:** three real runtimes (paper engine, live engine-same, vectorized research) + one broken CLI backtest.  
2. **Execution:** harness-by-parity vs classic open-book.  
3. **Signals:** live class strategies vs vectorized runners.  
4. **Accounting:** status telemetry vs ledger economics.  
5. **Policies:** shared exit helper vs dual-wired structure_tp entry policy.  
6. **Package hygiene:** zombies + optimization + closed research modules still under `trading_bot/`.  
7. **Working tree:** economic spine uncommitted on the SOT branch.

The system **runs** Champion soak with a coherent call graph (see `CHAMPION_SOAK_CALL_GRAPH.md`). It is **not** a single clean architecture for agents who assume one path per name.

---

## Cross-links

| Agent | Overlap |
|-------|---------|
| **R1** | Live soaks, which connector/path actually run, ledger health |
| **R2** | Dirty tree volume, `src/` pollution (not product) |
| **R4** | YAML sprawl driving factory presets and banners |
| **R6** | Test coverage of dual paths / harness / structure_tp |
| **R7** | Watchdog / exporter consumers of status fields |
| **R8** | mspr / micro_entry / closed programs that left modules and scripts |
| **S5 / soak e2e** | Exit mix contamination, trail-off, purge tags |

---

## Open questions

1. Does the **running** Champion process load dirty working-tree modules (usual Python) or an older install path? (R1 process cwd + `python -c` import path.)  
2. Is `structure_tp` enabled in the live Champion YAML right now, or only code-present? (R4/R1.)  
3. Is `rthi_shadow_tags` write-only side channel, or does any consumer change economics?  
4. Should `modern_runners_rich` still claim “modern” while building legacy strategy lists?  
5. Which near-zombies are safe to archive without breaking obscure scripts outside the scanned roots?

---

## Verdict line

**Product architecture is fragmented:** one engine with multiple measurement and signal identities; broken CLI backtest; harness selected by a misnamed parity flag; status ≠ ledger; mid-edit structure_tp/rthi/slot_release on uncommitted economic spine. Suitable for continued paper soak only if identity banners, harness flag, and ledger SOT stay explicit. Not suitable for assuming offline BT ≡ live paper ≡ status panels.

---

**Report path:** `docs/audits/repo-fragmentation-full-2026-07-22/R5_code_architecture.md`
