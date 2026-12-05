# D6 — Live Soak Integrity (status / metrics / watcher / logs vs code)

**Agent:** D6  
**Campaign:** `docs/audits/champion-deep-e2e-2026-07-20/`  
**Root:** `.`  
**Mode:** Read-only (no restarts, no config changes)  
**Snapshot window:** ~2026-07-20 16:47–16:50 UTC (status polled twice; counters advancing)

---

## Overall live integrity verdict: **DEGRADED**

| Layer | Verdict | One-line |
|-------|---------|----------|
| **Ops process health** | GREEN | Champion PID 14524 writing status; lookout/watchdog fresh; kill switch OFF |
| **Economic book identity** | GREEN | Equity drift $0; ledger↔status realized PnL agree; sole open `:32` consistent |
| **Measurement honesty** | RED | `rejection_rate_pct=15000%`; session counter dual-write; gauges-as-counters noise |
| **Watcher / signal path observability** | YELLOW | Watcher path correct; last signal 07:30 UTC (no new unique 15m since); meta lag expected |
| **Sample hygiene (lifetime)** | RED | Canonical exit share 8.6%; trail/purge/manual dominate lifetime book |
| **Session economic sample** | GREEN | Session closes = 0 true; no new trail; hold-only on `:32` |

**Not broken:** the soak is *running* and *marking to market correctly*.  
**Degraded:** observability and sample claims will mislead Grafana/watchdog/humans if taken at face value.

---

## Check matrix (green / yellow / red)

| # | Check | Result | Evidence |
|---|--------|--------|----------|
| C1 | Status file freshness | **GREEN** | `written_at` advanced 16:47:42 → 16:49:41 UTC; lookout `updated_at` tracks |
| C2 | Process PID consistency | **GREEN** | `process_pid=14524` = `champion.pid`; lookout mirrors same |
| C3 | Arm / config / economic subject | **GREEN** | `champion_bc72h_progress_dynamic` · YAML path matches SOT · `economic_subject=champion_soak` |
| C4 | Equity drift / ledger drift | **GREEN** | `equity_drift_usd=0.0`, `ledger_status_drift=false`, realized triple-agree 37.7498 |
| C5 | Kill switch / daily loss | **GREEN** | both false; DD ~0.006% vs 20% limit |
| C6 | Open book `:32` vs ledger open jsonl | **GREEN** | Status detail matches last `open` for `BTC/USDT:32`; subsequent closes only `:28`/`:30` |
| C7 | Ledger summary vs status closed count | **GREEN** | both `closed_trades=35`, `realized_pnl=37.7498` |
| C8 | Session closed trades agreement | **RED** | ops/status `session_closed_trades=2` vs ledger `session_closed_trades=0` (truth: 0) |
| C9 | Session vs lifetime counter clarity | **YELLOW** | Exporter separates `champion_*` session vs `champion_cumulative_*`; status embeds both without labels in places |
| C10 | Rejection rate gauge honesty | **RED** | `rejection_rate_pct=15000` (600 rej / 4 unique); watchdog alerts every ~5m |
| C11 | Poll batch vs unique funnel | **YELLOW** | ratio ~300 expected under 60s poll × 15m bar; watchdog says “restart required for dedupe” — **false operational prescription** |
| C12 | Watcher meta path | **GREEN** | meta watches `…/data-mount/…/paper_signals_20260720.jsonl` (matches expected daily file) |
| C13 | Watcher last_line_ts vs status | **YELLOW** | meta `last_line_ts=07:30:04Z`; status still live — lag is *no new signals*, not dead soak |
| C14 | Human signal log alignment | **GREEN** | last human line = 07:30:04 UTC, matches daily jsonl (4 lines today) |
| C15 | Trail-off sentinel (config + new exits) | **GREEN** | YAML `trailing_stop.enabled: false`; no closed trades after 2026-07-19 13:36; last trail exit 2026-07-13 |
| C16 | Lifetime exit mix cleanliness | **RED** | trail 14 · purge 10 · slot 5 · manual 3 · TP 3 · SL 0 · max_hold 0 → canonical share 0.0857 |
| C17 | Funding fields vs config ON | **YELLOW** | `enable_funding_accrual: true` but all funding_paid_* = 0.0 |
| C18 | `deployed_mark_notional` honesty | **YELLOW** | always 0.0 while open long uPnL/entry notional nonzero (harness path skips mark notional) |
| C19 | Error stream silence this session | **GREEN** | `session_loop_errors=0`, `session_connector_errors=0`; last `champion_errors.jsonl` event 2026-07-19 |
| C20 | Silent / historical error classes | **YELLOW** | RSI min-size spam; binance apiKey on paper order path; stale_purge on restart — pre-session |
| C21 | Watchdog alert hygiene | **RED** | continuous false ALERTs: rejection_rate, poll inflation, promotion_ready |
| C22 | Exporter root path | **GREEN** *(now)* | metrics_exporter.log 2026-07-20 07:15 → `data-mount` (prior restarts used data/data1) |
| C23 | `champion_process_up` semantics | **YELLOW** | gauge = “pid field present”, not OS liveness |
| C24 | Micro confirmation channel | **GREEN** | enabled 1m; BTC pass counts live; last_verdict `micro_confirmed` |

---

## Live snapshot (authoritative fields)

**Identity**

| Field | Value |
|-------|-------|
| PID | 14524 |
| Session start | `2026-07-20T06:15:40.411675+00:00` |
| Cumulative start | `2026-07-04T21:59:26.398540+00:00` |
| Arm | `champion_bc72h_progress_dynamic` |
| Config | `experiments/configs/paper_stoch_minimal_v1_bc72h_progress_soak_dynamic_guards.yaml` |
| Preset / signal_identity | `stoch_rsi_ens` |
| Selector | `bear_trend` · Stochastic=1.0 · RSI=0.0 |
| Primary TF / micro | 15m / 1m `filter_at_close` |

**Economics (~16:49 UTC)**

| Field | Value |
|-------|-------|
| Equity | 10041.57 |
| Realized | +37.7498 (ledger = harness = status) |
| Unrealized | ~+3.82 |
| Open | 1 · `BTC/USDT:32` long · entry 64289.13 · mark ~65421 · age ~28.6h · SL/TP set · trail params disabled at open |
| Equity drift | 0.0 |
| Kill / daily loss | OFF / OFF |

**Session funnel (status.metrics = in-process session)**

| Metric | Value |
|--------|-------|
| unique_15m | 4 |
| poll batches | ~1200 |
| poll:unique | ~300 |
| entries_attempted / opened | 4 / 0 |
| rejections_total | 600 |
| rejection mix | stale_signal 589 · short_disabled 10 · grc_defensive_rotation 1 |
| rejection_rate_pct | **15000.0** |
| session exits | 0 |

**Ops cumulative (ledger/champion_ops_counters.json)**

| Metric | Value |
|--------|-------|
| signals_in / batches | 36 / ~1316 |
| entries_attempted / opened | 36 / 27 |
| exits_triggered | 22 |
| rejections_other / duplicate_side | 3495 / 49 |
| loop_errors / connector_errors | 8 / 49 (lifetime) |
| session_loop / session_connector | 0 / 0 |
| session_closed_trades (file) | **2** (stale — see F-D6-001) |
| last_exit | `stale_restored_purge` @ 2026-07-19T13:36:49Z |

---

## Findings

### F-D6-001 — `session_closed_trades` dual-write lies (ops=2, ledger=0)
- **Severity:** P1  
- **Class:** measurement_lie / bug  
- **Claim:** Status reports two session closes this process session; ledger summary correctly reports zero.  
- **Evidence:**
  - `champion_status.json` → `ops_counters.session_closed_trades: 2` and `ledger.session_closed_trades: 0`
  - `champion_ops_counters.json` → `"session_closed_trades": 2` with `updated_at` current
  - `champion_ledger_summary.json` → `"session_closed_trades": 0`, `"session_started_at": "2026-07-20T06:15:40…"`
  - `champion_closed_trades.jsonl` last close `:30` at `2026-07-19T13:36:49Z` — **before** session start
  - Code bug in `trading_bot/soak_persistence.py` `OpsCountersStore.build_payload`:
    ```python
    "session_closed_trades": int(
        (ledger.summary_dict().get("session_closed_trades") if ledger else None)
        or self._data.get("session_closed_trades")
        or 0
    ),
    ```
    When ledger returns **0**, Python `or` treats it as falsy and falls back to stale `_data` (2).  
  - Exporter surfaces this as gauge `champion_session_closed_trades` (`soak_prometheus.py` ~L309).
- **Impact:** Grafana/session panels claim trading activity that did not happen this session; confuses restart-contamination analysis.  
- **Recommended action:** Use explicit `is not None` for ledger value; zero `session_closed_trades` in `_data` on `reset_session_counters` / session begin. Do **not** restart soak solely for this.

### F-D6-002 — `rejection_rate_pct` is a gauge-as-counter fallacy (15000%)
- **Severity:** P1  
- **Class:** measurement_lie / fallacy  
- **Claim:** Rejection rate is not a meaningful “% of unique signals blocked”; it divides **poll-loop rejection events** by **deduped unique signals**.  
- **Evidence:**
  - `soak_metrics.py` L198: `rejection_rate_pct = 100 * total_rej / max(signals_in, 1)` → 600/4×100 = 15000
  - Session rejections are almost all `stale_signal` (589) — unfinished/re-polled bars, not 150× unique signal failures
  - Watchdog: `ALERT: champion rejection_rate 15000.0% (>50%)` every few minutes (`soak_events.jsonl` ~192088+)
  - Exported as `champion_rejection_rate_pct` gauge
- **Impact:** Alert fatigue; hides real rejection classes; any dashboard “>50% reject” panel is permanently red.  
- **Recommended action:** Define rate as `unique_rejected / unique_15m` or `entries_blocked / entries_attempted`; exclude `stale_signal` poll rejections from the rate, or rename to `rejection_events_per_unique_signal`. Silence watchdog threshold until fixed.

### F-D6-003 — Watchdog “poll batch inflation → restart required” is a false prescription
- **Severity:** P1  
- **Class:** measurement_lie / ops  
- **Claim:** `poll_to_unique_ratio ≈ 300` is **expected** with `market_data_interval_s=60` and 15m signals (≈15 polls per bar × multi-bar session), not evidence of a broken dedupe requiring restart.  
- **Evidence:**
  - Status: `signals_batches≈1200`, `signals_unique_15m=4`, ratio 300
  - Watchdog text: “restart required for dedupe” (`paper_soak_watchdog.py` ~L411)
  - Funnel docs in `soak_metrics.signal_funnel` already label batches as overcount vs unique
- **Impact:** Encourages unnecessary Champion restarts → **more** purge/manual contamination.  
- **Recommended action:** Change alert to informational or threshold only when ratio *increases without* unique growth *and* entries_attempted is not tracking unique; never instruct restart for this alone.

### F-D6-004 — Lifetime economic sample still dominated by contamination
- **Severity:** P1 (sample hygiene; not ops failure)  
- **Class:** design_risk / measurement  
- **Claim:** Lifetime closed book is **not** a clean edge sample; using full 35 for edge claims is invalid.  
- **Evidence:** `exit_reason_counts`: trail 14, purge 10, slot 5, manual 3, TP 3, SL 0, max_hold 0 → `exit_mix_canonical_share=0.0857`  
  - Last trailing_stop close: 2026-07-13 (`:26`)  
  - Last purges: 2026-07-19 restart (`:28`, `:30`)  
  - Session window (from 06:15 UTC today): **zero** closes — only open `:32` (opened Jul 19 12:15, survived restarts)
- **Impact:** Any Grafana PnL/WR over full history mixes restart ops with strategy exits.  
- **Recommended action:** Define clean window post trail-off + post last purge (after 2026-07-19 13:36 for new *closes*; open `:32` still carries pre-session entry). Do not claim edge from contaminated set.

### F-D6-005 — Watcher meta lag is signal-quiet, not soak-dead (with residual risk)
- **Severity:** P2  
- **Class:** ops  
- **Claim:** `champion_signal_watcher.meta.json` last update 07:30 UTC while status is live; this matches empty unique-signal stream after 07:30, not a dead exporter of prices.  
- **Evidence:**
  - Daily file has **exactly 4** lines ending 07:30:04Z
  - Human log ends same four signals
  - Health script only requires human-log freshness when `soak_active && signals_recent` — so “healthy” is possible even when meta is hours old
  - Lookout `champion_signals.json` is external stub (`recent: []`, `updated_at` = process start only)
- **Impact:** Operators reading meta alone may think watcher died; lookout signals panel is blind.  
- **Recommended action:** Heartbeat meta `updated_at` on poll even without new lines; wire lookout signals to real tail.

### F-D6-006 — Historical silent error classes still in fingerprints / stream
- **Severity:** P2  
- **Class:** ops / design_risk  
- **Claim:** Current session is clean of new loop/connector errors, but prior sessions left high-volume silent failure modes in the error stream and watchdog fingerprints.  
- **Evidence (taxonomy from `champion_errors.jsonl` / lookout counters):**
  | Class | Approx | Session active? |
  |-------|--------|-----------------|
  | RSI “Size below minimum 0.001” | thousands (duplicate log lines) | No new since Jul 19 ~11:45 local |
  | binance `apiKey` credential on place order | several | Last on purge restart Jul 19 14:36 |
  | stale_restored_purge | 16 lookout counter | Last Jul 19 |
  | session loop/connector | 0 / 0 | Clean |
- **Impact:** Error volume metrics / fingerprints stay permanently dirty; noise masks real regressions.  
- **Recommended action:** Downgrade RSI min-size to rejection (not ERROR); ensure paper dry-run never hits live connector place path; fingerprint window by session.

### F-D6-007 — `deployed_mark_notional=0` with open position
- **Severity:** P2  
- **Class:** measurement_lie  
- **Claim:** Status field suggests no mark notional while a live long exists with uPnL.  
- **Evidence:** open detail `deployed_notional=216.8078`, `unrealized_pnl≈3.8`, but top-level `deployed_mark_notional: 0.0`; equity still coherent via `equity_source=harness_economic_equity`.  
- **Impact:** Panels using mark notional understate exposure; drift checks that depend on cash+mark path would be wrong (Champion currently uses harness path — OK).  
- **Recommended action:** Populate mark notional from harness market value when open; or omit field when N/A.

### F-D6-008 — Funding ON in config, all funding fields zero
- **Severity:** P2  
- **Class:** measurement_lie / design_risk  
- **Claim:** Config asserts funding accrual; live status never shows funding paid on closed or open.  
- **Evidence:** YAML `enable_funding_accrual: true`; status/ledger `funding_paid_*=0.0` for all 35 closes including multi-day holds.  
- **Impact:** Economics understate/overstate vs live funding reality; offline vs paper parity claims incomplete.  
- **Recommended action:** Verify funding path on paper harness (D4 cross-link); if intentionally zero in dry-run, surface `funding_enabled_effective=false`.

### F-D6-009 — Gauges used for cumulative counters (session vs lifetime confusion)
- **Severity:** P2  
- **Class:** measurement_lie  
- **Claim:** Prometheus path correctly splits session vs cumulative *names*, but all are gauges (not counters), so rate() is wrong and restarts re-set levels without counter semantics.  
- **Evidence:** `soak_prometheus.py` always `metric_type="gauge"` for `champion_signals_in`, cumulative fields, exit_reason counts, etc.  
- **Impact:** Dashboards that `rate(champion_signals_in[5m])` mislead; session fields drop to 0 on restart by design.  
- **Recommended action:** Document as level gauges; prefer `*_session` / `*_cumulative` labels in Grafana; avoid rate() on soak counters.

### F-D6-010 — Status field claims that diverge from ops semantics
- **Severity:** info  
- **Class:** fallacy  
- **Claim:** Several status fields look absolute but are session-scoped or dual-sourced.  
- **Evidence:**
  | Field location | Semantics |
  |----------------|-----------|
  | `metrics.loop_errors` | session (0) |
  | `ops_counters.loop_errors` | cumulative (8) |
  | `metrics.signals_in` | session unique |
  | `ops_counters.signals_in` | cumulative unique |
  | `session_round_trips` | 0 (true) while ops `session_closed_trades` 2 (false) |
  | `champion_process_up` | pid present, not `os.kill` |
  | `ledger_summary.last_updated` | stuck at 2026-07-04 while `updated_at` is live |
- **Impact:** Cross-agent / Grafana misreads if source not named.  
- **Recommended action:** Prefer explicit prefixes in status JSON; fix stale `last_updated` field.

### F-D6-011 — Open position `:32` consistency (positive control)
- **Severity:** info  
- **Class:** ops  
- **Claim:** Live open book is internally consistent across status, open event log, and economics.  
- **Evidence:**  
  - Status: `BTC/USDT:32` long size 0.003372387… entry 64289.1275 SL 61074.6711 TP 66860.6926  
  - Open jsonl line open of `:32` at 2026-07-19T12:15:34Z with same size/entry; trailing_params.enabled false  
  - No subsequent close event for `:32`  
  - After Jul 19 purge of `:28`/`:30`, sole survivor matches `open_positions: 1`  
- **Impact:** None negative — validates economic path for current book.

### F-D6-012 — Exporter path drift history (resolved for this root)
- **Severity:** info / residual P2 ops  
- **Class:** ops  
- **Claim:** Metrics exporter previously scraped other checkout roots; current process targets this tree.  
- **Evidence:** `metrics_exporter.log` history: `data-mount` → `data-mount` → **`data-mount`** (2026-07-20 07:15:46).  
- **Impact:** Historical Prometheus series may mix roots if all shared host:9101; current scrape path is correct.  
- **Recommended action:** Pin exporter unit to absolute SOT root; alert on `config_path` / cwd label change.

---

## Watcher health (script-level assessment without process kill)

`scripts/champion_signal_watcher_health.py` logic (read-only review):

| Check | Expected live state |
|-------|---------------------|
| pidfile 14930 | present |
| watched_file match | **yes** → `paper_signals_20260720.jsonl` under data2 |
| soak_active | yes if PID alive + status age < 60m |
| signals_recent | **no** (last event_time 07:30, age ≫ 30m) |
| human_log_fresh | **skipped** when signals not recent |

**Inferred health:** watcher is **healthy by script definition** if PID alive (cannot `os.kill` from this agent without shell); meta lag alone is **not** failure. Recommend owner run:

```bash
python scripts/champion_signal_watcher_health.py
curl -s http://127.0.0.1:9101/metrics | rg 'champion_(equity|status_age|session_|rejection_rate|exit_|equity_drift)'
```

---

## Restart / contamination still in “live” sample

| Layer | Contaminated? | Notes |
|-------|---------------|-------|
| Lifetime realized PnL (+37.75) | **Yes** | Includes trail, purge, manual, slot |
| Lifetime exit mix gauges | **Yes** | 14 trail / 10 purge still counted |
| Session closed PnL | **No** (true 0) | But ops counter **lies** as 2 |
| Open position `:32` | **Partial** | Entered pre-session (Jul 19); survived restarts; trail off at open |
| Session unique signals (4) | **Clean funnel sample** | All long attempts; 0 opens (likely risk/slot/duplicate/stale path — D2) |

**Clean edge claims:** only future **closes** after 2026-07-19 13:36 with non-ops exit reasons, under trail-off config. Do not promote from n=3 TP lifetime.

---

## Code ↔ claim map (hotspots)

| Claim in status / metrics | Code sets | Honest? |
|---------------------------|-----------|---------|
| `rejection_rate_pct` | `soak_metrics.to_dict` total_rej/signals_in | No (F-D6-002) |
| `ops_counters.session_closed_trades` | `build_payload` `or`-chain | No (F-D6-001) |
| `ledger.session_closed_trades` | ledger summary begin_session / recompute | Yes (=0) |
| `metrics.*` counters | in-process session SoakMetrics | Yes as session |
| `ops_counters.signals_in` | cumulative | Yes as cumulative |
| `equity_drift_usd` | harness_economic_equity path | Yes (~0) |
| `exit_mix_canonical_share` | exit_reason_counts share | Yes (honest bad sample) |
| `deployed_mark_notional` | mark path often skipped | Misleading (F-D6-007) |
| `champion_process_up` | pid field presence | Weak (F-D6-010) |
| `micro_confirmation` | live micro filter | Yes |

---

## Ranked backlog (D6 only)

| Pri | ID | Action (do not execute in audit) |
|-----|-----|----------------------------------|
| P1 | F-D6-001 | Fix session_closed_trades `or 0` bug; realign ops file |
| P1 | F-D6-002 | Redefine rejection_rate; quiet watchdog false ALERT |
| P1 | F-D6-003 | Remove “restart required for dedupe” on normal poll ratio |
| P1 | F-D6-004 | Publish clean-window policy for economic claims |
| P2 | F-D6-005 | Watcher meta heartbeat; lookout signals live tail |
| P2 | F-D6-006 | Demote RSI min-size ERROR; paper apiKey path hygiene |
| P2 | F-D6-007 | Fill or drop deployed_mark_notional |
| P2 | F-D6-008 | Funding accrual truth or effective flag |
| P2 | F-D6-009 | Grafana: no rate() on soak gauges; label session vs life |
| info | F-D6-010–012 | Field semantics docs; exporter root pin |

---

## Method notes / gaps

- **Read-only file-based live checks** on status, ledger, ops, watcher meta, signals daily file, soak log tail, soak_events, lookout, exporter log, config, and code.
- **Not executed in this agent sandbox:** `curl :9101/metrics`, `python scripts/champion_signal_watcher_health.py`, `ps`/`os.kill` PID liveness. Metric values above are reconstructed from status + `soak_prometheus.py` mapping (exporter was last started against this root).
- Cross-links: D2 (stale_signal / funnel), D3 (trail-off / slot / purge), D4 (funding / fees), D5 (regime labels), S2-style observability.

---

## Verdict recap

**DEGRADED** — Champion soak **ops + economic mark** are healthy; **measurement and alert surfaces lie loudly** (session closes, rejection rate, poll-ratio restart advice), and **lifetime sample remains contaminated**. Session itself is a quiet hold on `:32` with zero true closes and zero new unique signals since 07:30 UTC.

**Owner triage (no auto-restart):** fix P1 measurement bugs offline; do **not** restart soak to “clear” poll ratio or rejection_rate ALERTs.
