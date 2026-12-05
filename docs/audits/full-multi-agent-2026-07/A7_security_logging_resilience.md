# A7 — Security, Logging, Error Handling & Resilience


> **Hierarchy amendment (2026-07-14):** Champion Soak is the **single source of truth for live economics** (promotion/edge). Sacred = secondary comparator only (not peer/gold). Other soaks = exploratory. H1 harness = offline gold standard to beat/explain. See `03_STANDING_RULES_FOR_AGENTS.md`.

**Agent:** A7  
**Campaign:** Full multi-agent audit 2026-07  
**Version:** v0.1  
**Date:** 2026-07-14  
**Scope:** Live champion paper soak ops stack (watchdog, soak_metrics/prometheus, status_snapshot, ledger/persistence, telegram); engine/connector error handling; Jul 9 ops claims re-verify  
**Mode:** Paper only — no real-money trading paths exercised  

---

## Executive summary

| Area | Grade | One-line |
|------|-------|----------|
| Crash / ledger restore | B | Open+closed ledgers + ops counters restore work; session counters still zeroed without recompute |
| Duplicate closes / ID hygiene | C+ | JSONL dedup by full key; same `position_id` can still land multiple closes; reserved IDs discarded on close |
| Stale purge | B+ | Startup purge implemented + unit-tested; non-fatal if price fetch fails |
| Equity / false HALTs | B | **Harness expected_equity fixed** + regression test; historical 1,063 false HALTs residual in events; Grafana≠watchdog thresholds |
| Observability truthfulness | C | Gauges-as-counters, `rejection_rate_pct` >100%, 15m hardcoded bar, event key mismatch |
| Error handling / silent fail | C+ | Connector retries solid; many `except: pass` / non-fatal swallows (status, telegram, notify, ledger init) |
| Security hygiene | B | `.env` gitignored; example empty keys; paper defaults safe; live richer guard present; Telegram secrets missing from `.env.example` |
| Watchdog archives | C | **Still archives sacred status on any champion HALT** when both paths evaluated |

**Bottom line:** Ops stack is **functionally resilient for paper soak** (restart → ledger restore → purge → watchdog) but **session/ops metrics remain untrustworthy for promotion gates**, and several Jul 9 P1/P2 claims **still hold in code**. False equity HALT root cause for harness path is **fixed in code** with a regression test; do not treat historical soak_events counts as current behavior without filtering post-fix timestamps.

---

## Jul 9 re-verification matrix

| Jul 9 ID | Claim | Status in code (2026-07-14) | A7 ref |
|----------|-------|------------------------------|--------|
| **O-P1** | Harness equity HALT when `unrealized_pnl=0` + open positions → **1,063** false HALTs | **Mitigated (harness):** `_expected_equity` uses `initial+realized+unrealized` for `harness_economic_equity`; regression in `trading_bot/tests/test_status_snapshot_equity.py`. Historical events remain in `soak_events.jsonl`. | A7-001 |
| **O-P1** | `champion_trades_closed_total` exported as **gauge** not counter | **Still open** — `MetricSample.metric_type` defaults `"gauge"`; exporter uses `prometheus_client.Gauge` for all series including `*_total` | A7-002 |
| **L-P1** | `session_closed_trades` reset to 0 on restore without recompute | **Still open** — `SoakLedger.restore_into_execution` / `begin_session` force `session_closed_trades = 0` | A7-003 |
| **L-P1** | Duplicate closes per `position_id` | **Partially mitigated** — dedup key is `position_id\|entry_ts\|exit_ts` (identical payload only); no block on re-close of same id with new exit ts | A7-004 |
| **E-P1** | `trailing_params_from_trade()` defaults `enabled=True` when missing | **Still open** — fallback `True` when frozen dict absent | A7-005 |
| **O-P2** | `rejection_rate_pct` can exceed 100% | **Still open** — `total_rej / signals_in` with multi-filter rejections per unique signal | A7-006 |
| **O-P2** | Watchdog archives sacred on champion HALTs | **Still open** when both status paths are archived in halt loop | A7-007 |
| **O-P2** | Grafana equity threshold ($25) ≠ watchdog ($5) | **Still open** — Grafana `params: [25]` vs watchdog `abs(equity_drift) > 5.0` for ≥0.25h | A7-008 |
| **E-P2** | No SL/TP/trailing backfill on ledger restore | **Still open** — restore hydrates trade as stored; missing fields not re-resolved from config | A7-009 |
| P3 | `_PRIMARY_BAR_MINUTES = 15` hardcoded | **Still open** | A7-010 |

---

## Findings

### A7-001
**Severity:** P1 (historical / residual ops noise) → **P2 residual** after harness fix  
**Component:** `trading_bot/status_snapshot.py`, `scripts/paper_soak_watchdog.py`, soak_events history  
**Claim:** Harness expected equity identity was fixed; false equity-drift HALTs should no longer fire for champion harness path when marks are correct. Historical 1,063 events remain a contaminated ops narrative.  

**Evidence:**
- `_expected_equity` for harness sources:
```276:296:trading_bot/status_snapshot.py
def _expected_equity(
    *,
    initial_balance: float,
    realized: float,
    unrealized: float,
    equity_source: str,
    deployed_entry: float,
    deployed_mark: float = 0.0,
) -> float:
    ...
    if equity_source in ("harness_economic_equity", "harness_cash_plus_open_notional"):
        return round(initial_balance + realized + unrealized, 4)
    if equity_source == "cash_plus_deployed_mark":
        mark = deployed_mark if deployed_mark > 0 else deployed_entry + unrealized
        return round(initial_balance + realized + mark, 4)
```
- Execution `_total_equity` uses same economic identity (`initial + realized + unrealized`).
- Regression: `trading_bot/tests/test_status_snapshot_equity.py::test_harness_open_position_no_equity_drift`.
- Watchdog still HALTs if `|equity_drift_usd| > 5` sustained ≥15 minutes (`scripts/paper_soak_watchdog.py` ~690–701).
- Non-harness `cash_plus_deployed_mark` can still diverge if `total_balance` is cash-based while expected adds full mark notional (capacity dashboard even documents post-restore drift quirks).

**Impact on edge validity:** Low for economic edge; **high for ops trust** if historical HALT volume is cited as current instability.  

**Hypothesis / recommendation:**
1. Document cutover commit/date for equity identity fix; filter soak_events equity HALTs before that date when reporting uptime.
2. Align Grafana ($25) with watchdog ($5) or document intentional tiering (alert vs halt).
3. Add soak_events counter for `equity_drift` HALTs post-fix as a Gate D integrity metric.

**Confidence:** high  
**Cross-refs:** Jul 9 O-P1; A7-008  

---

### A7-002
**Severity:** P1  
**Component:** `trading_bot/soak_prometheus.py`, `scripts/champion_prometheus_exporter.py`  
**Claim:** Cumulative / “*_total” series are exported as gauges (point-in-time values rewritten each scrape), not Prometheus counters — rate()/increase() and “never decrease” alerts are flaky or wrong.  

**Evidence:**
- `MetricSample.metric_type: str = "gauge"` default; all `extract_*` helpers call `gauge(...)`.
- `champion_trades_closed_total`, `champion_signals_total`, `champion_positions_opened_total` set as gauges from jsonl scans.
- Exporter `_PrometheusState` constructs only `Gauge` objects for names including `champion_exits_triggered`, `champion_rejections_total`, `champion_cumulative_*`, `champion_trades_closed_total`.

**Impact on edge validity:** Distorts ops promotion dashboards and trailing-dominance alerts; can hide real regressions after restarts (gauge resets look like “drops”).  

**Hypothesis / recommendation:** Export true counters for monotonic totals (or expose only session/cumulative gauges with non-`_total` names); keep gauges for levels (equity, open positions, age). Update Grafana rules to use `last_over_time` for gauges if counters not added soon.  

**Confidence:** high  
**Cross-refs:** Jul 9 O-P1 metrics  

---

### A7-003
**Severity:** P1  
**Component:** `trading_bot/soak_persistence.py` (`SoakLedger`, `OpsCountersStore`), `status_snapshot` ops payload  
**Claim:** On every process restore, `session_closed_trades` is forced to 0 without recomputing closes with `closed_at >= session_started_at`. Session vs ledger vs status disagree after restart until new closes accumulate.  

**Evidence:**
```254:279:trading_bot/soak_persistence.py
def restore_into_execution(self, execution: "ExecutionEngine") -> int:
    ...
    if not self._summary.get("session_started_at"):
        self.begin_session()
    else:
        self._summary["session_closed_trades"] = 0
        self._save_summary()
```
```228:238:trading_bot/soak_persistence.py
def begin_session(self) -> None:
    ...
    self._summary["session_started_at"] = now
    self._summary["session_closed_trades"] = 0
```
- `OpsCountersStore.reset_session_counters()` zeros session_round_trips / session_signals_* on every engine init (`engine.py` ~183).
- Watchdog idle-exit HALT uses `session_closed` / `session_round_trips_trading` (`_resolve_trade_counters`) — **false “zero exits” risk** after restart if signals already elevated but session exits reset.

**Impact on edge validity:** Directly undermines Gate D / “session activity” ops claims; can produce false HALTs (72h zero-exit) or hide real stalls.  

**Hypothesis / recommendation:** On `begin_session` / restore, recompute:
`session_closed_trades = count(closed_trades where closed_at >= session_started_at)`  
and optionally re-seed `session_round_trips_trading` from ledger exit reasons in-window.  

**Confidence:** high  
**Cross-refs:** Jul 9 L-P1  

---

### A7-004
**Severity:** P1  
**Component:** `trading_bot/soak_persistence.py` (`_trade_dedup_key`), `execution._register_closed_trade`  
**Claim:** Ledger dedup only blocks identical `(position_id, entry_ts, exit_ts)` payloads. Dual exit paths or re-close with a new exit timestamp still append multiple closed rows for one logical leg. Reserved IDs are discarded on close, so in-process protection against ID reuse is weak.  

**Evidence:**
```95:110:trading_bot/soak_persistence.py
def _trade_dedup_key(record: dict) -> str:
    ...
    if position_id and entry_ts and exit_ts:
        return f"{position_id}|{entry_ts}|{exit_ts}"
```
```148:157:trading_bot/execution.py
def _register_closed_trade(self, closed_record: dict) -> bool:
    if self.soak_ledger is not None:
        if not self.soak_ledger.append_closed_trade(closed_record):
            return False
    self._realized_pnl += pnl
    self._closed_trades.append(closed_record)
```
- `_record_close_in_ledger` calls `note_round_trip` **before** ledger accept → session_round_trips can count dedup-skipped harness exits (by design comment) while `session_closed_trades` does not — counters diverge by construction.
- `_reserved_position_ids.discard(position_id)` on close (execution.py ~138).

**Impact on edge validity:** Inflated closed-trade counts / ghost historical legs; PnL sum can double-count if dual path produces different exit timestamps with both accepted.  

**Hypothesis / recommendation:**
1. Dedup primarily on `position_id` (one close per id) with optional allow-list for true partials.
2. Keep reserved closed IDs until process exit (or TTL window).
3. Only call `note_round_trip` when ledger append returns True (or split “attempted” vs “persisted” counters).  

**Confidence:** high  
**Cross-refs:** Jul 9 L-P1; orchestrator note on dual-path realized_pnl  

---

### A7-005
**Severity:** P1  
**Component:** `trading_bot/execution_helpers.py` `trailing_params_from_trade`  
**Claim:** Missing `trade["trailing_params"]` defaults trailing **enabled=True**, even when global config has trailing off — risk on restored opens imported without frozen params.  

**Evidence:**
```1748:1773:trading_bot/execution_helpers.py
def trailing_params_from_trade(...):
    frozen = trade.get("trailing_params")
    if isinstance(frozen, dict) and frozen:
        return TrailingStopParams(
            enabled=bool(frozen.get("enabled", True)),
            ...
        )
    return TrailingStopParams(
        enabled=bool(frozen.get("enabled", True)) if isinstance(frozen, dict) else True,
        ...
    )
```
- Champion yaml currently `trailing_stop.enabled: false` and freezes at entry when opens go through helpers (`freeze_trailing_params_on_trade` at open path ~2800).
- Open ledger restore does **not** re-freeze from live config (`OpenPositionsLedger.restore_into_execution`).
- Import from bare `positions.json` builds trade without `trailing_params` (`import_from_persistence_file`).

**Impact on edge validity:** Can reintroduce Jul 7–8 class trailing incident on restored legs if config/ops re-enable trail or restore pre-freeze books.  

**Hypothesis / recommendation:** Default `enabled` from global `TRAILING_STOP_ENABLED` when frozen missing; on restore, call `freeze_trailing_params_on_trade` with current config.  

**Confidence:** high  
**Cross-refs:** Jul 9 E-P1 / E-P0  

---

### A7-006
**Severity:** P2  
**Component:** `trading_bot/soak_metrics.py`  
**Claim:** `rejection_rate_pct = 100 * rejections_total / max(signals_in, 1)` systematically exceeds 100% because rejections count multi-filter attempts while `signals_in` is unique 15m fingerprints. Watchdog alerts on `>50%` for champion become near-permanent noise.  

**Evidence:**
```180:198:trading_bot/soak_metrics.py
signals = max(self.signals_in, 1)
...
"rejection_rate_pct": round(100 * total_rej / signals, 2),
```
- Watchdog: `if arm == "champion" and sig_batches >= 3 and rej_rate > 50` → ALERT.
- Jul 9 documented 420% rejection rate as metric artifact.

**Impact on edge validity:** Noise only for edge math; **material for alert fatigue** and “rejection rate high” ops narratives.  

**Hypothesis / recommendation:** Report `rejections_per_unique_signal` explicitly; gate alerts on `1 - unique_to_entry_pct` or rejections of actionable unique signals only. Cap display or rename field so `*_pct` cannot exceed 100 without definition.  

**Confidence:** high  
**Cross-refs:** Jul 9 O-P2; A7-010  

---

### A7-007
**Severity:** P2  
**Component:** `scripts/paper_soak_watchdog.py` halt archive loop  
**Claim:** On any HALT, watchdog archives **both** champion and sacred status paths (when present), mixing arms and polluting sacred archives with champion halt reasons.  

**Evidence:**
```993:1000:scripts/paper_soak_watchdog.py
if all_halts:
    halt_reason = all_halts[0].replace("HALT: ", "")[:64]
    for arm_path in {champion_path, sacred_path}:
        archive_status_snapshot(
            arm_path,
            reason=f"watchdog_halt_{halt_reason}",
            archive_dir=DEFAULT_DIR / "archive",
        )
```
- Note: default loop often uses `--champion-only` (`start_watchdog_loop.sh`, `launch_d1_soak.sh` champion-only branch) — sacred archive side-effect is reduced in that mode but **code path still archives both paths if files exist** whenever halt fires.
- `archive_status_snapshot` also copies that arm’s ledger files into timestamped dirs under `logs/paper_status/archive/`.

**Impact on edge validity:** None directly; **ops forensics / sacred integrity** — confusing halt artifacts.  

**Hypothesis / recommendation:** Archive only arms implicated in the halt messages; never write champion halt reason onto sacred archives.  

**Confidence:** high  
**Cross-refs:** Jul 9 O-P2  

---

### A7-008
**Severity:** P2  
**Component:** Grafana alerting vs watchdog  
**Claim:** Equity drift thresholds disagree: Grafana `$25` / 10m; watchdog `$5` / 15m sustained.  

**Evidence:**
- `monitoring/grafana/provisioning/alerting/rules.yml` — `ChampionEquityDriftHigh` evaluator `params: [25]`, `for: 10m`.
- Watchdog: `abs(float(equity_drift)) > 5.0` for `eq_h >= 0.25`.

**Impact on edge validity:** Ops split-brain — Grafana may be quiet while watchdog HALTs (or reverse).  

**Hypothesis / recommendation:** Single source of truth thresholds in config; Grafana warn @ $5, critical @ $25 **or** match watchdog.  

**Confidence:** high  

---

### A7-009
**Severity:** P2  
**Component:** `OpenPositionsLedger.restore_into_execution`, trade deserialize  
**Claim:** Restore does not backfill SL/TP/trailing_params from live config when missing on stored trade/position.  

**Evidence:** `_deserialize_position` / `_deserialize_trade_dict` only rehydrate stored fields; `import_from_persistence_file` sets empty regime and may omit SL/TP. Exit path then depends on helpers defaults (see A7-005).  

**Impact on edge validity:** Restored legs may exit differently than continuous-run legs — contaminates soak exit mix vs H1.  

**Hypothesis / recommendation:** On restore, re-resolve SL/TP from `execution_helpers` + freeze trailing from current config; log backfill events.  

**Confidence:** med-high  
**Cross-refs:** Jul 9 E-P2  

---

### A7-010
**Severity:** P3  
**Component:** `trading_bot/soak_metrics.py`  
**Claim:** `_PRIMARY_BAR_MINUTES = 15` hardcoded; `signals_unique_15m` misnames/misbuckets non-15m soaks.  

**Evidence:** line 10 + fingerprint bucketing in `_bar_open_timestamp`.  

**Impact on edge validity:** Blocks truthful 1m experiment metrics; funnel ratios meaningless off-15m.  

**Hypothesis / recommendation:** Pass timeframe from config into `SoakMetrics`.  

**Confidence:** high  

---

### A7-011
**Severity:** P2  
**Component:** `scripts/paper_soak_watchdog.py` `_recent_event_halts`  
**Claim:** Live-reconcile HALT re-scan is **broken by field name mismatch** — looks for `event` / nested `extra.halts` but writers use `type` and flatten extra keys.  

**Evidence:**
- Writers: `_append_event` / `append_soak_event` use `"type": event_type` and `record.update(extra)`.
- Reader:
```822:829:scripts/paper_soak_watchdog.py
if rec.get("event") != event_type:
    continue
...
extra = rec.get("extra") or {}
for msg in extra.get("halts") or []:
```
- For paper, `startup_reconcile(..., dry_run=True)` rarely emits HALTs — latent live-path bug.

**Impact on edge validity:** Silent failure of fail-closed reconcile HALT propagation when `ENABLE_LIVE_EXECUTION_MODEL` + non-dry-run.  

**Hypothesis / recommendation:** Match `type` key; read `halts` from top-level record; add unit test with real event shape.  

**Confidence:** high  

---

### A7-012
**Severity:** P2  
**Component:** engine / status_snapshot / telegram / trade_notify  
**Claim:** Multiple non-fatal swallows hide operational failures; status write failures log at **debug** only.  

**Evidence:**
- `write_status_snapshot` outer `except` → `logger.debug` (status_snapshot.py ~625–626) — stale snapshot may HALT later without root cause in info logs.
- Soak ledger init failure non-fatal (`engine.py` ~184–185) — process can run **without** ledger while appearing “paper soak”.
- `notify_close` / `notify_open` `except Exception: pass` (soak_persistence.py).
- `live_execution_adapter` balance resolve: bare `except: pass` then silent fallback.
- Connector: retries + circuit breaker generally **good** (logged warnings/errors); market data timeout increments `connector_errors` correctly.

**Impact on edge validity:** “Healthy” status file may freeze while engine continues; Telegram silence hides closes.  

**Hypothesis / recommendation:** Promote status write failures to warning + soak_event; fail closed in paper soak if ledger init fails when `PAPER_SOAK_LEDGER` expected; count notify failures.  

**Confidence:** high  

---

### A7-013
**Severity:** P2 (resilience strength with caveats)  
**Component:** crash restart path  
**Claim:** Crash restart design is solid for paper: closed JSONL + open JSONL + ops counters + optional auto-restart; stale restored purge protects aged opens.  

**Evidence:**
- Engine init: restore closed → open ledger → ops base → `reset_session_counters` → run-loop purge (`purge_stale_restored_positions`, default max age 48h).
- Unit test: `trading_bot/tests/test_stale_restored_purge.py`.
- Watchdog `--auto-restart-champion` skips kill-switch / daily-loss / burn-in.
- Launcher archives pre-restart via `archive_soak_status.py`.
- Close order exchange failure: position still removed locally with warning (paper-correct; dangerous if mis-run live).

**Impact on edge validity:** Positive — continuous soak possible; purge exits (`stale_restored_purge`) **contaminate exit mix** vs H1 (not SL/TP/max_hold).  

**Hypothesis / recommendation:** Tag purge closes as non-trading for Gate D economics; keep for ops hygiene. Ensure auto-restart only with champion-only watchdog.  

**Confidence:** high  

---

### A7-014
**Severity:** P3 / INFO (security hygiene)  
**Component:** secrets, `.gitignore`, paper/live guards  
**Claim:** Secret handling is adequate for paper-first ops; a few gaps remain.  

**Evidence (patterns only — no secret values printed):**
| Check | Result |
|-------|--------|
| `.gitignore` contains `.env` | **Yes** (line 2) |
| `.env.example` API key fields | Empty placeholders only |
| `config.yaml` API key fields | Empty strings |
| Telegram vars in `.env.example` | **Missing** (operators use ad-hoc `.env`) |
| Default connector posture in example | `USE_MOCK_CONNECTOR=true`, `USE_PUBLIC_ONLY=true`, `USE_TESTNET=false` |
| Live richer guard | `main.py` requires `USE_TESTNET` or `LIVE_RICHER_APPROVED=1` for IL+RAP live |
| Production key validation | `Config.validate` requires keys when not public-only/testnet |
| `logs/` gitignored | Yes — status/ledger/archives not committed |
| Telegram client | Token only from env; no hardcode |

**Impact on edge validity:** None; reduces accidental key commit / live richer mislaunch risk.  

**Hypothesis / recommendation:** Add `TELEGRAM_BOT_TOKEN` / `TELEGRAM_CHAT_ID` empty keys + comments to `.env.example`; document that paper soak must never set real production keys with `MODE=live` without testnet.  

**Confidence:** high  

---

### A7-015
**Severity:** P3  
**Component:** `resolve_soak_arm` / status path routing  
**Claim:** Non-champion/sacred arms collapse to `champion` ledger/status prefix unless env overrides — experiment collision risk (documented in scalp-1m handoffs).  

**Evidence:** `soak_persistence.resolve_soak_arm` returns `"champion"` for unknown arms; `status_snapshot.resolve_status_path` maps `paper_stoch_minimal*` → champion.  

**Impact on edge validity:** Parallel experiments can corrupt champion ledger if not worktree-isolated.  

**Hypothesis / recommendation:** Require explicit `PAPER_SOAK_ARM` for non-default configs; refuse collapse when arm unknown.  

**Confidence:** high  

---

### A7-016
**Severity:** INFO  
**Component:** connector resilience  
**Claim:** Connector error handling is comparatively mature: retries with backoff, circuit breaker, OHLCV cache fallback, public-only simulated balances, WS reconnect with max attempts.  

**Evidence:** `trading_bot/connector.py` fetch paths log warnings, increment failure counts, use cached data on timeout/HTTP errors.  

**Impact on edge validity:** Positive for soak continuity; cache fallback can mark positions on stale prices → delayed exits (ops should watch `connector_errors` + price age).  

**Confidence:** high  

---

## Resilience flow (as implemented)

```
Crash / stop
  → launcher archive pre_restart (optional)
  → restart main.py paper config
  → SoakLedger.restore_into_execution (closed JSONL → memory + realized)
  → OpenPositionsLedger.restore_into_execution (open JSONL → open book)
  → OpsCountersStore.restore_session (cumulative base) + reset_session_counters
  → purge_stale_restored_positions (age > MAX_RESTORED_POSITION_AGE_HOURS)
  → live_reconcile (paper: alerts only if dry_run)
  → status_snapshot loop (60s)
  → watchdog every ~300s: PID / stale / equity / kill / ledger mirror / behavior audit
  → optional auto_restart_champion on death
```

---

## Observability truthfulness checklist

| Metric / signal | Truthful? | Notes |
|-----------------|-----------|-------|
| `total_balance` vs `expected_equity` (harness) | Yes (post-fix) | Identity matched; drift≈0 expected |
| `champion_trades_closed_total` TYPE | No | Gauge |
| `rejection_rate_pct` | Misleading | Can be ≫100% |
| `signals_unique_15m` | Conditional | Hardcoded 15m |
| `session_closed_trades` after restart | No | Forced 0 |
| `session_round_trips` vs ledger closes | Intentional skew | Counts dedup-skipped |
| `exits_triggered` vs closed_trades | Can disagree | Dual path / session vs cumulative |
| Equity HALT history | Contaminated | Pre-fix false positives |
| Grafana vs watchdog equity | Split thresholds | $25 vs $5 |

---

## Priority fix DAG (A7 view)

```
P1  A7-003 session_closed recompute on restore
P1  A7-004 position_id-level close dedup + note_round_trip only on persist
P1  A7-002 counters (or rename gauges) for *_total / cumulative
P1  A7-005 trailing default from global config + restore freeze
    ↓
P2  A7-007 archive only implicated arm
P2  A7-008 / A7-001 threshold align + post-fix HALT filter
P2  A7-006 rejection rate definition + alert retune
P2  A7-011 event field mismatch
P2  A7-012 elevate silent status/ledger failures
P2  A7-009 restore SL/TP/trailing backfill
    ↓
P3  A7-010 bar minutes from config
P3  A7-014 Telegram keys in .env.example
P3  A7-015 arm routing hard-fail
```

---

## Files reviewed (primary)

| Path | Role |
|------|------|
| `./trading_bot/soak_metrics.py` | Funnel / rejection rate |
| `./trading_bot/soak_prometheus.py` | Metric types |
| `./trading_bot/status_snapshot.py` | Equity identity, status write |
| `./trading_bot/soak_persistence.py` | Ledger, ops counters, archive |
| `./trading_bot/execution.py` | Close register, purge, equity |
| `./trading_bot/engine.py` | Restore orchestration, loop errors |
| `./trading_bot/connector.py` | Retries / CB |
| `./trading_bot/execution_helpers.py` | Trailing defaults |
| `./trading_bot/telegram_client.py` | Secret env usage |
| `./scripts/paper_soak_watchdog.py` | HALT rules, archive |
| `./scripts/champion_prometheus_exporter.py` | Gauge registry |
| `./scripts/launch_d1_soak.sh` | Restart / watchdog spawn |
| `./scripts/start_watchdog_loop.sh` | Detached loop |
| `./monitoring/grafana/provisioning/alerting/rules.yml` | Equity alert threshold |
| `./.env.example`, `.gitignore`, `config.yaml` | Secret hygiene patterns |
| `./docs/diagnostics/CHAMPION_SOAK_E2E_DIAGNOSTIC_2026-07-09.md` | Prior claims |
| `./main.py` | Live richer guard |

---

## Top summary (final)

1. **Harness false equity HALT root cause is fixed in code** with a unit regression; treat the Jul 9 **1,063** count as historical contamination, not proof of current flapping — but **threshold split ($5 vs $25)** and non-harness mark paths remain residual risk (**A7-001, A7-008**).

2. **Session counters still lie after restart** (`session_closed_trades = 0` without ledger recompute) — blocks honest Gate D / idle-exit logic (**A7-003**).

3. **Observability is not promotion-grade:** gauges labeled as counters, rejection rates >100%, hardcoded 15m unique signals (**A7-002, A7-006, A7-010**).

4. **Ledger resilience is real** (open+closed JSONL, purge, auto-restart), but **duplicate closes by position_id** and **trailing default-on when freeze missing** remain P1 integrity bugs (**A7-004, A7-005, A7-013**).

5. **Watchdog still archives sacred alongside champion on HALT** and has a **dead event-field path** for live reconcile HALTs (**A7-007, A7-011**).

6. **Security hygiene is acceptable for paper:** `.env` ignored, empty examples, mock/public defaults, live-richer approval gate; add Telegram placeholders to `.env.example` (**A7-014**).

7. **Silent failures** (status write at debug, ledger init non-fatal, notify `pass`) can leave ops blind while the engine keeps trading paper (**A7-012**).

**A7 v0.1 verdict:** Paper soak **survives crashes** and **harness equity identity is trustworthy post-fix**, but **ops metrics and session counters are not yet ground truth** for promotion or HALT forensics. Fix A7-003 / A7-004 / A7-002 / A7-005 before treating soak uptime and exit counts as economic evidence.
