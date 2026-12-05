# S6 — Ops resilience (watchdog, errors, notifier, systemd)

**As of:** 2026-07-19T10:30Z (status/ops snapshot) · artifacts refreshed through watchdog tick `2026-07-19T10:27:30Z`  
**Agent:** S6  
**Scope:** Watchdog loop, error volume/noise, RSI size-spam vs `loop_errors`, trade notifier / Telegram / systemd, restart-script risk, git dirtiness  
**Method:** Read-only — pidfiles, status/ledger, logs, unit files, launcher scripts. **No restarts.**  
**Verdict:** **degraded**

### Verdict summary

| Layer | State | Notes |
|-------|-------|-------|
| Champion process presence (watchdog lens) | **OK** | PID `495496` matches status; ticks `exit=0` under `--champion-only` |
| Watchdog loop | **OK / noisy** | 300s loop alive; pass exit code, but ALERT flood every tick |
| Error telemetry | **Degraded** | ~81k `champion_errors.jsonl` lines; ~100% recent sample is size-below-min noise |
| Notifier / Telegram webhook | **OK with history of flaky sends** | Processes pidfiled; past SSL/429/unreachable failures |
| systemd coverage | **Partial** | Monitoring sidecars only — not main soak, not signal watcher, not watchdog |
| Recovery paths | **Manual / incomplete** | Auto-restart off by default; watcher rollover not supervised |

**Top operational failure modes (ranked):**

1. **Alert/noise drowning** — strategy size-below-min ERROR spam floods soak log → error sweep → watchdog ALERT lines → real ops signal lost.  
2. **Incomplete supervision** — systemd + monitoring unit do **not** own main soak, signal watcher, or watchdog; watcher can stay unhealthy for days without HALT.  
3. **Recovery asymmetry** — `restart_champion_soak.sh` restarts soak+watcher+notifier, but day-to-day watchdog does not auto-restart; watcher daily-file rollover has no tick.  
4. **Git dirty tree** — large unrelated staged `src/` deletions; accidental commit during ops fix is a real integrity risk.  
5. **Historical notifier path failures** — Telegram SSL/429/network blips already observed; not currently blocking soak economics.

---

## Live inventory (ops)

| Component | Path / evidence | Observed |
|-----------|-----------------|----------|
| Watchdog loop PID | `logs/paper_status/watchdog_loop.pid` → **10715** | Loop writes `watchdog_loop.log` every ~300s |
| Watchdog loop script | `scripts/start_watchdog_loop.sh` | `paper_soak_watchdog.py --expect-running --champion-only --max-age-seconds 180` then error sweeps |
| Watchdog state | `logs/paper_status/watchdog_state.json` | Last arm error sync `2026-07-19T10:27:31Z`; champion loop/conn counters `1` / `2` |
| Champion PID | `champion.pid` / status `process_pid` **495496** | Session since `2026-07-14T16:57:57Z` |
| Metrics exporter | `metrics_exporter.pid` **480605** | Listening `:9101` (log boot lines Jul14) |
| Trade notifier | `champion_trade_notifier.pid` **495674** | State offset advanced; log shows clean starts after prior send failures |
| Telegram webhook | `telegram_alert_webhook.pid` **10512** | Log: Grafana POSTs `200`, local `/health` `200` |
| Signal watcher meta | `champion_signal_watcher.meta.json` | **Stale** watched file `paper_signals_20260716.jsonl`; `updated_at` 2026-07-16 (see S3) |
| systemd user unit | `~/.config/systemd/user/paper-soak-monitoring.service` + `default.target.wants/` | **Enabled** for monitoring only |

---

## Findings

### F-S6-001 — Watchdog loop alive; recent ticks pass (`exit=0`); max-age 180s

- **Severity:** info (healthy path) / P2 if auto-restart policy unclear  
- **Claim:** Detached watchdog is running champion-only checks every 300s with `--max-age-seconds 180`. Recent outcomes are **pass** (`exit=0`) with ALERTs only (no HALT). Max-age staleness uses `max(max_age_s, 3 * market_data_interval_s)` → with 60s interval, **stale after 180s**.  
- **Evidence:**
  - `scripts/start_watchdog_loop.sh` lines 19–30: infinite loop, 300s sleep, champion-only, max-age 180, then `champion_error_sweep` + sacred sweep.  
  - `AUTO_RESTART="${WATCHDOG_AUTO_RESTART_FLAG:-}"` — **empty by default** → **no** `--auto-restart-champion`.  
  - `logs/paper_status/watchdog_loop.log` recent blocks:
    - `=== 2026-07-19T10:22:29Z watchdog ===` … `exit=0`
    - `=== 2026-07-19T10:27:30Z watchdog ===` … `exit=0`
  - Typical ALERTs per tick (not HALTs):
    - `ALERT: champion rejection_rate 60200.0% (>50%)` (ratio artifact from unique-signal denominator — S1/S3)
    - `ALERT: champion low_vol open position age ~151h (>48h)`
    - dozens of `ALERT: champion log error — … Size … below minimum 0.001`
    - `ALERT: champion signals_poll_batches inflated vs signals_unique_15m (ratio=941.0) — restart required for dedupe`
    - `ALERT: champion burn-in timer elapsed but promotion_ready=false …`
  - Historical `exit=1` examples (older log head): sacred/champion stale snapshots, missing status files, kill-switch active — **not** seen on recent champion-only ticks.  
  - `paper_soak_watchdog.py` `_snapshot_fresh`: `stale_limit = max(max_age_s, 3 * interval)`.  
- **Impact:** Process liveness + status freshness are supervised for Champion. Sacred HALTs no longer fail the champion-only loop (by design). Auto-restart after death is **off** unless env flag set.  
- **Recommended action:** Keep champion-only. Document that `WATCHDOG_AUTO_RESTART_FLAG=--auto-restart-champion` is the only path to auto-respawn. Consider demoting chronic non-actionable ALERTs (size spam, rejection_rate math, burn-in promo) so HALTs stay visible.

---

### F-S6-002 — `champion_errors.jsonl` ~81k lines; last 5k dominated by size-below-min noise

- **Severity:** P1  
- **Claim:** Error ledger is volume-dominated by repeated `strategy_manager` size-below-minimum ERROR lines. Real incidents exist historically but are buried. Fingerprinting includes full log timestamps, so near-identical messages re-append every occurrence.  
- **Evidence:**
  - File: `logs/paper_status/champion_errors.jsonl`  
  - Last line number observed: **81414** (~81.4k records).  
  - Record schema: `ts`, `log_ts`, `severity`, `rule`, `line`, `soak_started_at`, `source` (`champion_error_sweep`).  
  - Sample of last ~5k (lines ~76415–81414, soak session `2026-07-14…`): **visually 100%**  
    `Error in RSI: Size 0.0009809040488874964 below minimum 0.001`  
    (and earlier in same window / watchdog: Stochastic size variants).  
  - Dual log format doubles volume (logger writes both second-resolution and ms-resolution lines):
    - `2026-07-19 11:24:11 - … ERROR - Error in RSI: …`
    - `2026-07-19 11:24:11,864 - … ERROR - Error in RSI: …`
  - Non-noise categories present in **early** file (historical, not recent sample):
    | Category | Example | When |
    |----------|---------|------|
    | Traceback / TradeEngine | `resolve_account_balance() got an unexpected keyword argument 'execution'` | 2026-07-03 |
    | CRITICAL daily loss CB | `DAILY LOSS CIRCUIT BREAKER` + flatten | 2026-07-03/04 |
    | Auth on paper order | `binance requires "apiKey" credential` | during CB flatten attempts |
    | Connector / market data | max retries / circuit open on fapi ticker | 2026-07-06 |
    | Consecutive-loss CB | `CIRCUIT BREAKER: N consecutive losses` | 2026-07-07–08 |
  - Fingerprint design (`scripts/champion_error_sweep.py` `_fingerprint`): hashes **full normalized line including timestamp** → every new log line is “new”. `MAX_FINGERPRINTS = 500` cannot collapse recurring templates.  
- **Impact:** Ops cannot use error jsonl as an incident timeline without filtering. Watchdog re-emits the same spam as ALERTs every 5 minutes. Disk growth and lookout/error streams are polluted.  
- **Recommended action (do not execute in audit):**  
  1. Fingerprint on **message template** (strip ts + numeric size).  
  2. Rate-limit or downgrade `Size … below minimum` to WARNING / structured rejection metric.  
  3. Optional: rotate/archive `champion_errors.jsonl` with a clean post-fix window marker.

---

### F-S6-003 — RSI/Stochastic size-below-min spam does **not** drive `loop_errors`

- **Severity:** P2 (measurement honesty) / P1 if operator misreads Grafana “loop errors” as clean  
- **Claim:** Size validation failures inside strategy generation are logged as ERROR and continue; they do **not** call `soak_metrics.record_loop_error()`. Session `metrics.loop_errors` remains **1** while thousands of size ERROR lines fire.  
- **Evidence:**
  - `trading_bot/strategy_manager.py` ~463–465:
    ```python
    except Exception as e:
        logger.error(f"Error in {strategy.get_name()}: {e}")
        continue
    ```
    No `record_loop_error()`.  
  - `record_loop_error()` call sites: harness/signal execute exceptions (`execution.py`), strategy-generation **timeout** (`engine.py`) — not min-size validation.  
  - Status (`champion_status.json`):
    - `metrics.loop_errors`: **1** (session)
    - `metrics.connector_errors`: **2**
    - `ops_counters.loop_errors`: **8** (cumulative across sessions)
    - `ops_counters.session_loop_errors`: **1** (`ledger/champion_ops_counters.json`)  
  - Selector: `enabled=['Stochastic']`, `RSI` weight **0.0** — yet **RSI still errors** every loop when its path validates size (dead strategy noise).  
  - Frequency (when spam active, from watchdog + errors jsonl): ~**one ERROR pair every ~10–11s** per strategy (soak market-data interval); dual handlers → **~2 lines/strategy/tick**. Often RSI + Stochastic together → **~20–40 lines per 5 min** into error sweep / watchdog ALERT block.  
  - Watchdog error-burst HALT uses **status** `metrics.loop_errors` / `connector_errors` deltas (`_sync_arm_error_counters`), **not** error-jsonl volume — so size spam **cannot** trip error-burst HALT.  
- **Impact:** Good: soak loop stays up; HALT not flapped by min-size. Bad: ERROR severity is a lie; Grafana/log greps look catastrophic; RSI weight 0 still burns CPU/log.  
- **Recommended action:** Treat min-size as soft rejection (`record_rejection("order_size")` or debug), skip disabled strategies in live selector path, and/or stop dual ERROR handlers for this message.

---

### F-S6-004 — Trade notifier + Telegram webhook + monitoring service: present; notifier send history flaky

- **Severity:** P2  
- **Claim:** Monitoring sidecars are running. Trade notifier tails `ledger/champion_trade_notify.jsonl`. Grafana→Telegram webhook on `:9108` accepts POSTs. Historical trade-notify sends failed (SSL EOF, HTTP 429, network unreachable). State file currently shows cap-block path disabled in notifier state.  
- **Evidence:**
  - PIDs: trade notifier **495674**, telegram webhook **10512**, metrics **480605**.  
  - `champion_trade_notifier.state.json`: `{"offset": 264940, "updated_at": 1784456978.799…, "cap_block_disabled": true}`  
  - `champion_trade_notifier.log` (historical):
    - `PermissionError: … '<local-data-dir>'` (stale path attempt)
    - `Telegram request failed: SSL: UNEXPECTED_EOF_WHILE_READING`
    - `Telegram HTTP 429 … retry after N`
    - `Network is unreachable`
    - Later restarts: clean `[trade-notify] events=…champion_trade_notify.jsonl` banners  
  - `telegram_alert_webhook.log`: repeated `[telegram] 172.18.0.3 - "POST / HTTP/1.1" 200` and `GET /health` 200.  
  - Launch path: `launch_paper_soak_monitoring.sh start` → metrics + telegram + trade_notify.  
- **Impact:** Economic soak does not depend on Telegram. Operator may miss trade/cap alerts during network blips. `cap_block_disabled: true` in state is a config/ops note for S2/S1 (whether cap-block notifies are intentionally off).  
- **Recommended action:** Confirm env `TELEGRAM_*` health; optional retry/backoff already partial; alert if notifier PID dies (not covered by watchdog today).

---

### F-S6-005 — systemd `paper-soak-monitoring.service` covers **sidecars only**

- **Severity:** P1  
- **Claim:** User unit is enabled and starts/stops **metrics exporter (:9101), Grafana Telegram webhook (:9108), trade notifier**. It does **not** supervise: Champion `main.py`, Sacred, signal watcher / daily rollover, watchdog loop, Prometheus/Grafana Docker, or research soaks.  
- **Evidence:**
  - Unit source: `monitoring/systemd/paper-soak-monitoring.service`  
    - `Type=oneshot` + `RemainAfterExit=yes`  
    - `ExecStart=…/launch_paper_soak_monitoring.sh start`  
    - `ExecStop=…/launch_paper_soak_monitoring.sh stop`  
  - Installed copy: `~/.config/systemd/user/paper-soak-monitoring.service` (same content); enabled via `default.target.wants/paper-soak-monitoring.service`.  
  - `launch_paper_soak_monitoring.sh` only wires `launch_metrics_exporter.sh`, `launch_telegram_alert_webhook.sh`, `launch_trade_notifier.sh`.  
  - Watchdog is detached bash (`start_watchdog_loop.sh` / optional spawn from `launch_d1_soak.sh`) — **not** a systemd unit.  
  - Signal watcher is nohup pipeline (`launch_champion_signal_watcher.sh`) — **not** in unit; **no daily rollover supervisor**.  
- **Impact:** Reboot / user-session loss: monitoring may come back (if linger enabled), but Champion soak + watcher + watchdog may not. Watcher unhealthy state (seed/S3) is invisible to this unit.  
- **Recommended action:** Document coverage matrix for operators (below). Optional later: separate oneshot/long-running units for watchdog and watcher **only if owner wants** — out of audit scope to implement.

#### Coverage matrix

| Component | systemd paper-soak-monitoring | Watchdog loop | Manual scripts |
|-----------|------------------------------|---------------|----------------|
| Metrics :9101 | **Yes** | No | `launch_metrics_exporter.sh` |
| Telegram :9108 | **Yes** | No | `launch_telegram_alert_webhook.sh` |
| Trade notifier | **Yes** | No | `launch_trade_notifier.sh` |
| Champion main | **No** | PID/status HALT only | `launch_d1_soak.sh` / `restart_champion_soak.sh` |
| Signal watcher | **No** | **No** | `launch_champion_signal_watcher.sh` / `restart_champion_signal_watcher.sh` |
| Watchdog itself | **No** | self | `start_watchdog_loop.sh` |
| Docker Prom/Grafana | **No** (After=docker.service only) | No | compose/manual |

---

### F-S6-006 — Restart scripts: behavior and risks (document only)

- **Severity:** P1 (risk if misused during audit/ops)  
- **Claim:** Operator restart paths exist and can preserve ledger but still create measurement/session discontinuities and can leave secondary processes wrong if partial failure.  
- **Evidence / behavior:**

#### `scripts/restart_champion_soak.sh`

1. SIGTERM champion pidfile (90×0.5s then SIGKILL).  
2. `archive_soak_status.py --arm champion --reason manual_restart`.  
3. `launch_d1_soak.sh --champion-only --skip-qualification` (starts new main; may also start a **second** watchdog if pidfile dead — see `launch_d1_soak.sh` 65–79).  
4. `restart_champion_signal_watcher.sh` (best-effort).  
5. `launch_trade_notifier.sh restart` (best-effort).  
6. `launch_paper_soak_monitoring.sh status`.  

**Risks:**  
- Interrupts open-book session continuity (new `soak_started_at`, session counters reset).  
- Does **not** reset ledger (by design comment) — good for economics, but exit-mix contamination history remains.  
- SIGKILL after 45s can leave inconsistent mid-write status if freeze hangs.  
- Spawns/restarts watcher+notifier; metrics unit not restarted unless monitoring status-only.  
- **Audit rule:** do not run without owner order.

#### `scripts/launch_champion_signal_watcher.sh` / `restart_champion_signal_watcher.sh`

- Single-instance via pidfile; computes `expected_signals_path` **once at start** into meta `watched_file`.  
- Pipeline: `watch_champion_human.py signals --follow` | inconsistencies.  
- Restart script pkill’s matching processes, rm pidfile, relaunch, optional lookout register + health check.  

**Risks:**  
- **No UTC-day rollover** while running → meta stuck on old daily jsonl (current seed: 20260716 vs 20260719) — cross-link **S3**.  
- `launch_*.sh` exits 0 if pid already alive — cannot fix wrong watched file without restart script.  
- Not under systemd or watchdog.

#### `scripts/launch_d1_soak.sh`

- Default can start sacred unless `--champion-only`.  
- Qualification fail-closed unless `--skip-qualification`.  
- Watchdog spawn **without** error sweeps when started from this path (simpler loop than `start_watchdog_loop.sh`) — dual launcher drift risk.

#### Watchdog auto-restart (`--auto-restart-champion`)

- Calls `launch_d1_soak.sh --champion-only` with **60s timeout**, **10 min cooldown**.  
- Currently **not** enabled on live loop.  
- Does not restart watcher/notifier.

---

### F-S6-007 — Git dirtiness: staged unrelated `src/` deletions

- **Severity:** P1 (ops commit hazard)  
- **Claim:** Working tree is dirty with large unrelated staged deletions under `src/` (TUI pollution, not product soak code). Committing “quick ops fix” risks shipping massive non-soak diffs or partial history damage.  
- **Evidence:**  
  - Campaign orchestrator seed (`00_ORCHESTRATOR.md` red flag #7): *“Git tree dirty with large unrelated `src/` deletions staged — do not mix into soak audit commits.”*  
  - `docs/audits/FILE_SYSTEM_MAP.md`: `src/` ~35M / ~1.9k TS files historical pollution.  
- **Impact:** Accidental `git commit -a` during watchdog/notifier “fix” can stage or include `src/` mass deletions.  
- **Recommended action:** Before any audit-related commit: `git status -sb` + path-scoped add of `docs/audits/champion-soak-e2e-2026-07-19/` only. Never `git add -A` on this tree until `src/` staging is resolved by owner.

---

### F-S6-008 — Watchdog does not supervise signal watcher health

- **Severity:** P1 (ops gap; economic path may still trade)  
- **Claim:** Watcher can be unhealthy (wrong daily file, stale human log) indefinitely while watchdog continues `exit=0`. No HALT rule on `champion_signal_watcher.meta.json` or `champion_signal_watcher_health.py`.  
- **Evidence:**  
  - Meta stuck: `watched_file=…paper_signals_20260716.jsonl`, `updated_at=2026-07-16T18:00:11Z`, `started_at=2026-07-14…`.  
  - Watchdog rules: PID, status age, kill-switch, ledger drift, error bursts from **status metrics**, log patterns (CB / TypeError / engine stop), behavior audit — **no watcher meta check**.  
  - Lookout streams `lookout/watchdog_loop.json` / `watchdog_tick.json` last updated **2026-07-12** (stale lookout consumer).  
- **Impact:** Signal observability blackout without process death. Cross-link **S3**.  
- **Recommended action:** Add optional ALERT (not necessarily HALT) when `champion_signal_watcher_health.py` unhealthy, or cron daily `restart_champion_signal_watcher.sh` at 00:05 UTC — owner decision.

---

### F-S6-009 — Lookout error/watchdog streams lag real loop

- **Severity:** P2  
- **Claim:** Lookout-indexed watchdog counters stopped updating 2026-07-12 even though `watchdog_loop.log` continues growing (128k+ lines, live Jul19 ticks).  
- **Evidence:** `logs/paper_status/lookout/watchdog_loop.json` `updated_at: 2026-07-12T14:46:15Z`; live log still writing 2026-07-19.  
- **Impact:** Any dashboard/operator path that reads lookout JSON instead of raw `watchdog_loop.log` shows stale ops.  
- **Recommended action:** Restart lookout consumer for watchdog presets (owner), or document “raw log is SOT”.

---

## Max-age behavior (detail)

| Input | Value |
|-------|------:|
| CLI `--max-age-seconds` | 180 |
| `market_data_interval_s` (Champion status) | 60 |
| Effective stale limit | `max(180, 3×60) = 180s` |
| On stale + expect-running | **HALT** → exit 1 → loop still continues after sleep |
| Startup grace | 300s after `soak_started_at` (suppresses some stale/missing HALTs) |
| Champion-only mode | Sacred status staleness **not** evaluated for HALT (only error counters synced) |

Recent Champion status `written_at: 2026-07-19T10:28:49Z` — within freshness window at audit sample.

---

## Noise vs real (operator cheat-sheet)

| Pattern | Noise? | Affects `loop_errors`? | Watchdog effect |
|---------|--------|------------------------|-----------------|
| `Error in RSI/Stochastic: Size … below minimum 0.001` | **Yes** (chronic) | **No** | ALERT flood only |
| Dual-handler duplicate lines | Yes | No | Doubles ALERTs |
| `rejection_rate 60200%` | Math/artifact (S3) | No | ALERT every tick |
| `signals_poll_batches inflated … restart required for dedupe` | Real counter hygiene | No | ALERT; restart needed for fix |
| `low_vol open position age >48h` | Real position tenure | No | ALERT |
| `promotion_ready=false` after burn-in | Stale gate narrative | No | ALERT every tick |
| TradeEngine / daily-loss CRITICAL | **Real** | may stop process | HALT patterns |
| Connector max-retries / circuit open | Real transient | connector_errors | ALERT/HALT if burst |
| Ledger mirror drift | Real integrity | n/a | **HALT** |
| Process dead / status stale | Real ops | n/a | **HALT** |

---

## Open questions

1. Is RSI still intentionally invoked with weight 0.0 under `stoch_rsi_ens` preset, or should selector hard-disable the strategy object?  
2. Should size-below-min be demoted without a Champion restart (code change) or accepted as log tax until next ordered restart?  
3. Is user linger enabled for `paper-soak-monitoring.service` boot without login? (`loginctl show-user` not re-run this session.)  
4. Why is `champion_trade_notifier.state.json` `cap_block_disabled: true` while launch script defaults `TRADE_NOTIFY_CAP_BLOCK=1`?  
5. Owner preference: ALERT vs ignore for unhealthy signal watcher?

---

## Cross-links

| ID | Topic |
|----|--------|
| **S1** | Champion process economics, equity drift 0, session counters, rejection_rate |
| **S2** | Grafana/Prometheus truth; exporter metrics for loop_errors vs log ERROR spam |
| **S3** | Signal watcher unhealthy, daily file mismatch, funnel ratio 941 |
| **S5** | Exit mix contamination; restart does not clean historical trail/purge sample |
| **S0** | Inventory seed red flags 5–7 (RSI spam, 81k errors, git dirt) |

---

## Recommended backlog (ops-only; do not execute in audit)

| Priority | Action |
|----------|--------|
| **P0** | None purely ops-blocking economics right now (Champion process up, watchdog exit=0, equity path separate). |
| **P1** | Fix signal watcher daily rollover / restart watcher under owner order (S3+S6). |
| **P1** | Demote or template-fingerprint size-below-min so error jsonl + watchdog ALERTs become usable. |
| **P1** | Keep git commits path-scoped; clear or unstage `src/` deletions before any ops commit. |
| **P1** | Document systemd coverage gap for operators (main/watcher/watchdog out of unit). |
| **P2** | Optional health ALERT for watcher + trade-notifier PID in watchdog. |
| **P2** | Refresh lookout watchdog streams or drop them as SOT. |
| **P2** | Skip disabled strategies (RSI weight 0) in live strategy_manager to cut spam at source. |

---

## Reproduction commands (read-only)

```bash
# Watchdog loop identity + recent outcomes
cat logs/paper_status/watchdog_loop.pid
tail -n 80 logs/paper_status/watchdog_loop.log

# One-shot watchdog (does not write differently than loop; safe)
python3 scripts/paper_soak_watchdog.py --expect-running --champion-only --max-age-seconds 180; echo exit=$?

# Error volume / categories
wc -l logs/paper_status/champion_errors.jsonl
tail -n 20 logs/paper_status/champion_errors.jsonl
# last 5k sample composition (expect size-below-min)
tail -n 5000 logs/paper_status/champion_errors.jsonl | grep -c 'below minimum' || true
tail -n 5000 logs/paper_status/champion_errors.jsonl | grep -c 'Error in RSI' || true
tail -n 5000 logs/paper_status/champion_errors.jsonl | grep -c 'Error in Stochastic' || true

# loop_errors vs spam
python3 -c "import json; d=json.load(open('logs/paper_status/champion_status.json')); print(d['metrics'].get('loop_errors'), d['ops_counters'].get('loop_errors'))"

# Notifier / webhook / systemd
cat logs/paper_status/champion_trade_notifier.pid logs/paper_status/telegram_alert_webhook.pid
tail -n 30 logs/paper_status/champion_trade_notifier.log
tail -n 20 logs/paper_status/telegram_alert_webhook.log
systemctl --user status paper-soak-monitoring.service --no-pager || true

# Watcher (ops gap)
python3 scripts/champion_signal_watcher_health.py || true
cat logs/paper_status/champion_signal_watcher.meta.json

# Git hazard
git status -sb | head -n 50
```

---

**Deliverable path:** `docs/audits/champion-soak-e2e-2026-07-19/S6_ops_resilience.md`  
**End of S6.**
