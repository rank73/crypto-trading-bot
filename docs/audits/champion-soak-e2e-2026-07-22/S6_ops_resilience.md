# S6 — Ops resilience (watchdog, errors, notifier, systemd)

**As of:** 2026-07-22T20:30Z (Champion status still fresh; watchdog last healthy tick `2026-07-22T20:08:50Z`)  
**Agent:** S6  
**Campaign:** `docs/audits/champion-soak-e2e-2026-07-22/`  
**Scope:** Watchdog loop, `paper_soak_watchdog.py` expectations vs reality, error flood, systemd coverage, signal-watcher/notifier supervision, udisks path rename, git dirty risk  
**Method:** Read-only — pidfiles, `/proc` liveness, logs, lookout, unit files, scripts. **No restarts. No systemd changes.**  
**Verdict:** **broken** (supervision / resilience layer) · economic Champion process still **alive** (not S6 primary subject)

### Verdict summary

| Layer | State | Notes |
|-------|-------|-------|
| Champion `main.py` | **Alive** | PID **340152** `/proc` present; `champion_status.json` `written_at` **2026-07-22T20:30:38Z**; equity_drift $0 |
| Sacred `main.py` | **Alive** | PID **14526** |
| Metrics exporter :9101 | **Alive** | PID **14537**; argv/cwd still `data-mount` |
| Grafana Telegram webhook | **Alive** | PID **14735**; recent `POST /` and `/health` **200** |
| Watchdog loop (bash) | **Zombie-loop** | PID **14528** sleeping; **cannot open** `data-mount/.../watchdog_loop.log` — checks **stopped** after last success **20:08:50Z** |
| Trade notifier | **Dead** | pidfile **340349**; `/proc` missing; log ends in `PermissionError: ... '<local-data-dir>'` |
| Signal watcher | **Dead** | pidfile **340243**; `/proc` missing; human log ends same path `PermissionError` |
| Lookout supervisor / stream PIDs | **Dead / stale** | supervisor.pid **14976** gone; stream JSON last `updated_at` ~**20:10Z** |
| systemd user unit | **Mis-pointed** | enabled; paths still `data-mount` (repo template has `data-mount`) |
| Error telemetry | **Stale archive** | `champion_errors.jsonl` ~**81.5k** lines; last append **2026-07-19** (session quiet vs Jul19 spam) |

**Top operational failure modes (ranked):**

1. **udisks mount rename cascade (P0)** — volume now at `<local-data-dir>`; long-lived absolute paths under `data-mount` fail new opens → watchdog writes die, watcher/notifier/lookout crash; pidfile looks “healthy” while function is dead.  
2. **Supervision blackout (P0)** — no live HALT/ALERT ticks since ~20:09Z; dead notifier/watcher not detected by watchdog while loop cannot run.  
3. **systemd coverage + stale paths (P1)** — unit only covers monitoring sidecars; paths wrong for current mount → boot/restart would fail.  
4. **Chronic false-ALERT noise (P2, improved)** — recent healthy ticks only book-concentration + burn-in promo (size-min / rejection_rate gates tightened); historical jsonl still polluted.  
5. **Git dirty `src/` deletions (info/P2)** — do-not-commit hazard for any ops fix commit.

---

## Live inventory (ops)

| Component | Evidence | Observed |
|-----------|----------|----------|
| Watchdog loop PID | `logs/paper_status/watchdog_loop.pid` → **14528** | `/proc/14528` **bash** State=S; **alive** |
| Watchdog log (current mount) | `logs/paper_status/watchdog_loop.log` | Last block `=== 2026-07-22T20:08:50Z watchdog ===` … `exit=0` |
| Watchdog nohup (path fail) | `logs/paper_status/watchdog_nohup.log` | Repeated: `No such file or directory: .../data-mount/.../watchdog_loop.log` |
| Absolute path rewrite | `<project-root>/...` | **Does not resolve** (read fails); same content readable under `data-mount` |
| Watchdog state | `watchdog_state.json` | Last arm error sync **2026-07-22T20:09:05Z**; champion `loop`/`conn` deltas **0** |
| Soak events | `soak_events.jsonl` last lines | Last alerts **20:09:05Z** (concentration + burn-in); **no further events** |
| Champion PID | `champion.pid` / status **340152** | Alive; session `soak_started_at` **2026-07-21T19:17:07Z** |
| Metrics exporter | `metrics_exporter.pid` **14537** | Alive |
| Trade notifier | `champion_trade_notifier.pid` **340349** | **Dead**; state offset 264940 / `cap_block_disabled: true` |
| Telegram webhook | `telegram_alert_webhook.pid` **14735** | Alive; :9108 |
| Signal watcher meta | `champion_signal_watcher.meta.json` | pid **340243**, `updated_at` **2026-07-22T03:30:09Z**, watched `...data-mount.../paper_signals_20260722.jsonl` |
| Signal watcher human log | `champion_signals_human.log` | Ends **PermissionError** mkdir `<local-data-dir>` |
| systemd (user) | `~/.config/systemd/user/paper-soak-monitoring.service` | Enabled via `default.target.wants/`; **WorkingDirectory/Exec\* = data-mount** |
| systemd (repo template) | `monitoring/systemd/paper-soak-monitoring.service` | Still hardcodes **data-mount** |

---

## Findings

### F-S6-001 — Watchdog bash alive but path-broken: no successful ticks after 20:08:50Z

- **Severity:** **P0**
- **Claim:** Detached watchdog loop PID remains up, but every iteration after the udisks rename fails to append to `watchdog_loop.log` because the loop was started with **absolute** `$ROOT` under `data-mount`. Python checks therefore do not run; operators reading only pidfile/status age get a false “watchdog healthy” impression.
- **Evidence:**
  - `logs/paper_status/watchdog_loop.pid` = **14528**; `/proc/14528/status` Name=bash, State=S.
  - `scripts/start_watchdog_loop.sh` expands `ROOT`/`STATUS` at launch into absolute paths, then `while true; do echo … >> $STATUS/watchdog_loop.log; python3 $ROOT/scripts/paper_soak_watchdog.py … >> log; … sleep 300; done`.
  - Last successful log block: `=== 2026-07-22T20:08:50Z watchdog ===` → ALERTs → `exit=0` (line ~133368–133373 of `watchdog_loop.log` on **data-mount** path).
  - `watchdog_nohup.log` (stdout of outer setsid):  
    `bash: line 3/4/6: ./logs/paper_status/watchdog_loop.log: No such file or directory` (repeated).
  - `watchdog_state.json` and `soak_events.jsonl` freeze at **20:09:05Z**.
  - Rewrite probe: open `data-mount/.../watchdog_loop.log` → **does not exist**; same file under `data-mount/...` exists.
- **Impact:** No HALT if Champion dies, no stale-status detection, no error sweep, no burn-in/concentration refresh. **Silent supervision loss** while soak continues.
- **Recommended action (owner-ordered only):** After audit — restart watchdog via `scripts/start_watchdog_loop.sh` from **current** mount (`data-mount`), or symlink/bind `data-mount` → current volume; reinstall systemd unit with current `$ROOT`. Do **not** restart Champion solely for path cosmetics unless owner wants full sidecar relaunch.

---

### F-S6-002 — Prior to path break: watchdog expectations met; only chronic false ALERTs (not HALTs)

- **Severity:** info / **P2** (noise)
- **Claim:** While still writing (through ~20:08Z), the loop matched design: 300s, `--expect-running --champion-only --max-age-seconds 180`, `exit=0`. Live ALERT set was **narrow** vs Jul-19 flood.
- **Evidence:**
  - Loop flags in `start_watchdog_loop.sh` L22–24.
  - Recent tick pattern (many blocks 19:08–20:08):  
    - `ALERT: champion book concentration (open=4, flags=['one_way_book', 'symbol_side_stack', 'single_regime_book'])`  
    - `ALERT: champion burn-in timer elapsed but promotion_ready=false …`  
    - `exit=0`
  - Code gates that **suppress** prior false ALERTs:
    - `rejection_rate` only if `signals_unique_15m >= 5` (`paper_soak_watchdog.py` ~765–766) — session unique=**1** → no ALERT despite `rejection_rate_pct: 2200.0`.
    - poll/unique inflation ALERT only if `live_unique >= 10` (~419–428) — diagnostic text no longer mandates restart.
  - Auto-restart **off** (no `WATCHDOG_AUTO_RESTART_FLAG` in live loop); last restart attempt state **2026-06-30**.
- **Impact:** When healthy, ops signal was readable (2 ALERTs/tick). Book concentration is **real book geometry** (4 BTC longs / one regime) — not a false positive. Burn-in/promotion ALERT is **stale narrative** (Gate D / promotion_ready not a live economic kill).
- **Recommended action:** Demote or one-shot the burn-in `promotion_ready=false` ALERT after burn-in window; keep concentration as optional advisory. Re-enable tick only after F-S6-001 fix.

---

### F-S6-003 — Signal watcher absent (dead process + path crash); unsupervised

- **Severity:** **P0** (ops observability) / cross-link **S3**
- **Claim:** Champion signal watcher is **not running**. Pidfile/meta are stale leftovers from the Jul-21 session start; process died on udisks path when resolving daily signal file under absolute `data-mount`. Watchdog never HALTs on watcher health even when ticks work.
- **Evidence:**
  - `champion_signal_watcher.pid` = **340243**; `/proc/340243` **missing**.
  - Meta: `started_at=2026-07-21T19:17:08Z`, `watched_file=...data-mount.../paper_signals_20260722.jsonl`, `updated_at=2026-07-22T03:30:09Z` (stale hours before remount).
  - `champion_signals_human.log` terminal traceback: `watch_champion_human.py` → `_ensure_follow_signals_file` → `PermissionError: [Errno 13] Permission denied: '<local-data-dir>'`.
  - `paper_soak_watchdog.py` has **no** check of `champion_signal_watcher.meta.json` / health script (confirmed rules: PID of soak, status age, log patterns, behavior audit, error sweep only).
  - Not covered by `paper-soak-monitoring.service`.
- **Impact:** Human signal stream + daily-file follow broken; funnel/lookout signal UX blackout; does **not** by itself stop paper trading (Champion still iterates).
- **Recommended action:** Owner restart `scripts/restart_champion_signal_watcher.sh` (or launch) from **data-mount** root after path stability; optional watchdog ALERT on dead watcher pidfile / stale meta.

---

### F-S6-004 — Trade notifier dead (same path crash)

- **Severity:** **P1**
- **Claim:** Trade Telegram notifier for Champion closed-trade stream is dead; crash path identical to watcher (mkdir parents under `data-mount`).
- **Evidence:**
  - pidfile **340349**; `/proc/340349` missing.
  - `champion_trade_notifier.log` ends:  
    `FileNotFoundError` / `PermissionError: [Errno 13] Permission denied: '<local-data-dir>'` in `_save_state` (`champion_trade_notifier.py`).
  - State file last `updated_at` unix **1784751058** (~session); `cap_block_disabled: true`.
  - Grafana webhook **14735** still accepts Grafana POSTs (different process) — **not** a substitute for trade-notify stream.
- **Impact:** Missed trade Telegram notifications until restart; economic soak unaffected.
- **Recommended action:** Restart trade notifier from current root (`launch_trade_notifier.sh` / monitoring start); fix absolute ROOT capture or mount alias.

---

### F-S6-005 — Error flood: large historical jsonl; current session quiet

- **Severity:** **P2** (hygiene) / info for current window
- **Claim:** `champion_errors.jsonl` is a large historical noise archive (~81.5k lines, lookout offset ~**27.7 MB**). Dominant historical class is dual-handler **RSI/Stochastic size-below-min 0.001**. Last jsonl appends are **2026-07-19** (size spam + auth credential + stale purge). Current session (`soak_started_at` Jul-21) shows **metrics.loop_errors=0**, **connector_errors=0**; watchdog ticks before death did **not** re-emit size-min ALERT floods.
- **Evidence:**
  - Last lines of `champion_errors.jsonl` (line numbers ~81557–81586): RSI size-below-min at log_ts Jul-19 11:43–11:45; then binance `apiKey` credential ERRORs; startup stale purges Jul-19 14:36.
  - Lookout `champion_errors.json`: counters `error≈81533`, `sev_error≈81534`; recent sample still size-min; `updated_at` **20:10:53Z** (lookout poll, not new errors).
  - Fingerprint set in `watchdog_state.json` is large (500-cap rotation) — sweep dedupes exact lines; unique sizes still create new fingerprints when spam is active.
  - Live status: `selector_enabled_strategies: ["Stochastic"]`, RSI weight 0.0 — may reduce RSI spam path; dual log handlers historically doubled lines.
- **Impact:** Error jsonl unusable as incident timeline without filters; disk/lookout pollution. **Current** ops noise from errors is low because (a) spam quieter, (b) error sweep itself stopped with watchdog path break.
- **Recommended action:** Demote size-below-min to WARNING or template-fingerprint; rotate/archive pre-Jul-21 error jsonl on owner schedule. Not a reason to restart Champion during audit.

---

### F-S6-006 — systemd: monitoring-only, stale mount names (data1 template / data2 installed)

- **Severity:** **P1**
- **Claim:** User systemd unit is enabled but (1) only starts metrics + Telegram webhook + trade notifier, **not** Champion/Sacred main, watchdog, or signal watcher; (2) installed unit still points at **data-mount**; (3) repo template still points at **data-mount** — three successive udisks labels, none matching current `data-mount`.
- **Evidence:**
  - Installed: `~/.config/systemd/user/paper-soak-monitoring.service`  
    `WorkingDirectory` / `ExecStart` / `ExecStop` = `./...`
  - Enabled: `~/.config/systemd/user/default.target.wants/paper-soak-monitoring.service`
  - Repo: `monitoring/systemd/paper-soak-monitoring.service` uses **data-mount**
  - Installer: `scripts/install_paper_soak_monitoring_service.sh` sed-replaces only the **data-mount** token with `$ROOT` — **does not** rewrite `data-mount`/`data-mount` variants if template already drifted.
  - Launch coverage: `launch_paper_soak_monitoring.sh` = metrics + telegram + trade notify only.
- **Impact:** User-session reboot or `systemctl --user restart paper-soak-monitoring` will fail path resolution until unit rewritten; soak mains still unsupervised.
- **Recommended action:** Reinstall unit from current mount (`./scripts/install_paper_soak_monitoring_service.sh` after fixing template to a neutral placeholder); document coverage matrix (below). Optional linger check (`loginctl show-user`) — not re-run this session.

#### Supervision matrix (current truth)

| Component | systemd | Watchdog loop | Manual / launch script |
|-----------|:-------:|:-------------:|------------------------|
| Champion main | No | Yes (when path-healthy) | `launch_d1_soak.sh` / restart scripts |
| Sacred main | No | No (`--champion-only`) | Manual |
| Metrics :9101 | Yes (unit) | No | `launch_metrics_exporter.sh` |
| Telegram Grafana :9108 | Yes | No | `launch_telegram_alert_webhook.sh` |
| Trade notifier | Yes (unit) | No | `launch_trade_notifier.sh` |
| Watchdog loop | No | self | `start_watchdog_loop.sh` |
| Signal watcher | No | No | `launch_champion_signal_watcher.sh` |
| Lookout | No | No | historical supervisor |
| Prom/Grafana Docker | No | No | `monitoring/docker compose` |

---

### F-S6-007 — udisks path debt is now an active outage, not just restart hazard

- **Severity:** **P0** (ops) / known campaign red flag elevated
- **Claim:** Orchestrator seed treated `data-mount` vs `data-mount` as debt/restart hazard. Live evidence shows **runtime** failure mode: processes that open files by **absolute** baked path die or go silent; processes with open FDs / cwd on the volume inode (Champion, exporter, webhook, Sacred) **keep running**.
- **Evidence:**
  - Mount list under `<local-mount>/`: **data-mount** present; **data-mount** not present.
  - Dead/broken: watchdog writes, signal watcher, trade notifier, lookout PIDs.
  - Alive with stale path in argv/history: Champion **340152**, Sacred **14526**, exporter **14537**, webhook **14735**, watchdog bash **14528** (sleep-only).
  - Status still updates on `data-mount/.../champion_status.json` (same volume content).
- **Impact:** Any new open, restart, daily signal rollover, or state save that uses the old absolute path fails hard. Partial death of the ops plane while economics continue → **false sense of full-stack health**.
- **Recommended action:** Owner maintenance window: (1) optional bind/symlink `data-mount` → current mount **or** orderly restart of all sidecars from `data-mount`; (2) reinstall systemd; (3) prefer relative/`Path(__file__)` only after process restart under correct mount. **No soak kill during audit.**

---

### F-S6-008 — Git dirty tree / missing `src/` — do-not-commit risk

- **Severity:** **info / P2**
- **Claim:** Working tree remains dirty with large unrelated `src/` deletions (orchestrator seed). `src/` is **absent** on disk under repo root — consistent with mass deletion / untracked cleanup state. Accidental broad commit during ops fix is still a hazard.
- **Evidence:**
  - Campaign `00_ORCHESTRATOR.md` red flag #6.
  - `list_dir` / read of `…/crypto-trading-bot-clean/src` → does not exist.
  - Branch HEAD: `champion/soak`.
- **Impact:** `git add -A` / commit during “fix watchdog paths” could record massive non-product diffs.
- **Recommended action:** Path-scoped adds only (`docs/audits/champion-soak-e2e-2026-07-22/`); never mix ops restarts with `src/` resolution unless owner charters it.

---

### F-S6-009 — Lookout ops streams frozen at remount boundary

- **Severity:** **P2**
- **Claim:** Lookout consumers that opened `data-mount` sources stopped updating ~**20:10Z**; supervisor PID dead. Raw files under `data-mount` remain the SOT.
- **Evidence:**
  - `lookout/watchdog_loop.json` last event **20:09:02Z**, `updated_at` **20:10:32Z**, source still `data-mount/...`.
  - `lookout/index.json` `updated_at` **20:10:59Z**; supervisor.pid **14976** not in `/proc`.
  - `lookout/watchdog_loop.log` ends with same `PermissionError: ... data-mount`.
- **Impact:** Any UI/API that trusts lookout JSON over raw logs shows frozen ops after remount.
- **Recommended action:** Restart lookout after path fix; document raw `watchdog_loop.log` / pidfiles as SOT during incident.

---

## False ALERT cheat-sheet (this session)

| Pattern | Noise? | Seen on last healthy ticks (20:08Z)? | Watchdog effect when loop works |
|---------|--------|--------------------------------------|----------------------------------|
| Book concentration (4 longs / one_way / single_regime) | **Informative** (true geometry) | **Yes** every tick | ALERT only |
| `promotion_ready=false` after burn-in | **Stale narrative** | **Yes** every tick | ALERT only |
| Size-below-min RSI/Stochastic | Historical chronic noise | **No** (not in 19:00–20:08 blocks) | ALERT via error sweep when new fps |
| `rejection_rate` huge % | Math / small unique sample | **No** (`unique < 5` gate) | Suppressed |
| Poll/unique inflation | Geometry | **No** (`unique < 10` gate) | Suppressed / diagnostic |
| Process dead / status stale | Real | N/A (loop broken) | **HALT** if loop runs |
| Ledger mirror / equity drift | Real | Not firing | **HALT** |
| Watcher/notifier dead | Real ops | **Not checked** | none |

---

## Open questions

1. Exact remount wall-clock that dropped `data-mount` (between last good tick 20:08:50 and nohup errors) — correlate with host udisks logs if needed.  
2. Should owner prefer **bind-mount alias** `data-mount`→current for zero soak restart, vs **ordered sidecar relaunch** only?  
3. Is user linger enabled for monitoring unit without interactive login?  
4. Why `cap_block_disabled: true` on trade notifier state vs launch defaults?  
5. Cross-agent: confirm with **S3** whether any signal human path still works outside pidfile; with **S2** whether Grafana still scrapes exporter despite path argv.

---

## Cross-links

| ID | Link |
|----|------|
| Campaign seed | `docs/audits/champion-soak-e2e-2026-07-22/00_ORCHESTRATOR.md` (udisks, watcher absent, git dirty) |
| Prior S6 | `docs/audits/champion-soak-e2e-2026-07-19/S6_ops_resilience.md` |
| S3 | Signal watcher death / funnel — **F-S6-003** |
| S2 | Exporter :9101 still up; lookout APIs may freeze — **F-S6-009** |
| S1 | Champion process/economics still writing status — not ops-supervised after 20:09 |
| Scripts | `scripts/start_watchdog_loop.sh`, `scripts/paper_soak_watchdog.py`, `scripts/champion_error_sweep.py`, `scripts/launch_paper_soak_monitoring.sh`, `scripts/install_paper_soak_monitoring_service.sh` |
| Units | `monitoring/systemd/paper-soak-monitoring.service` · `~/.config/systemd/user/paper-soak-monitoring.service` |

---

## Ranked backlog (S6 slice for CONS)

| Sev | Item |
|-----|------|
| **P0** | Restore path-stable watchdog writes (restart loop under `data-mount` or mount alias) |
| **P0** | Treat udisks rename as active multi-sidecar outage (watcher, notifier, lookout) |
| **P0** | Confirm signal watcher dead; relaunch only on owner order |
| **P1** | Fix/reinstall systemd unit paths; document supervision matrix |
| **P1** | Relaunch trade notifier under current root |
| **P2** | Demote burn-in promotion ALERT; optional watcher health ALERT |
| **P2** | Archive/filter size-min historical error jsonl |
| **info** | Path-scoped git commits only; resolve `src/` dirt separately |

---

## Reproduction (read-only)

```bash
ROOT=.
# Watchdog pid alive?
cat "$ROOT/logs/paper_status/watchdog_loop.pid"
# Last successful tick vs nohup path errors
tail -n 40 "$ROOT/logs/paper_status/watchdog_loop.log"
cat "$ROOT/logs/paper_status/watchdog_nohup.log"
# Absolute rename fails
ls . 2>&1 | head
# Dead sidecars
for p in champion_signal_watcher champion_trade_notifier; do
  pid=$(cat "$ROOT/logs/paper_status/${p}.pid" 2>/dev/null)
  echo -n "$p pid=$pid "; kill -0 "$pid" 2>/dev/null && echo alive || echo DEAD
done
# systemd unit path
grep -E 'WorkingDirectory|ExecStart' ~/.config/systemd/user/paper-soak-monitoring.service
# Error archive size
wc -l "$ROOT/logs/paper_status/champion_errors.jsonl"
```

---

**S6 complete.** Ops resilience is **broken** at the supervision plane (watchdog function, watcher, notifier, lookout) while Champion/Sacred mains and metrics/webhook still process. Root cause chain is **udisks absolute-path split**, not strategy or ledger integrity.
