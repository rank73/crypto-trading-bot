# R7 — Ops, monitoring, mount/path resilience

**As of:** 2026-07-22T20:50Z (probe window ~20:45–20:50 UTC)  
**Agent:** R7  
**Campaign:** `docs/audits/repo-fragmentation-full-2026-07-22/`  
**Stance:** Read-only. No restarts. No unit changes.  
**Verdict:** **broken** (ops supervision + Champion scrape truth) · Docker Prom/Grafana **up** · Champion `main.py` **alive** and status-fresh

---

## Scope

Checked:

- Mount reality (`data-mount` vs `data-mount` / `data-mount`)
- Live PIDs, `pwdx` / `PWD` / cmdline absolute paths
- systemd unit (repo template + user install)
- Prometheus exporters :9101–:9105, Prometheus :9090, Grafana :3000
- Watchdog, signal watcher, trade notifier, Telegram webhook
- Launch scripts path capture risk
- Alert rules vs live series (do they fire on real failure?)
- Multiple start paths for the same services

Seeds re-verified (not copied as truth):

- `docs/audits/champion-soak-e2e-2026-07-22/S2_observability_grafana.md`
- `docs/audits/champion-soak-e2e-2026-07-22/S6_ops_resilience.md`
- `docs/runbooks/INFRA_HARDENING_OPS.md` (present; path guidance not re-run)

---

## Inventory

### Mount reality

| Path | State | Evidence |
|------|-------|----------|
| `<local-data-dir>` | **Mounted** (current) | `findmnt` → `/dev/mapper/luks-a8381ba0-…` ext4; `df` ~50% used |
| `<local-data-dir>` | **Absent** | `stat` / `ls` → No such file |
| `<local-data-dir>` | **Absent** | `stat` → No such file |

**Rename timeline (journal, this boot):**

| Time (local BST) | Event |
|------------------|-------|
| Jul 20 07:14:29 | udisks mounted volume at **`data-mount`** |
| Jul 22 21:11:00 | udisks cleaned **`data-mount`** (`device not mounted`) |
| Jul 22 21:15:21 | `pkexec rm -rf` empty mountpoint dirs incl. `data-mount*` |
| Jul 22 21:15:27 | volume remounted at **`data-mount`** |

Mount labels change across reboots/unlocks: exporter start log shows `data-mount` (Jul 14) → `data-mount` (Jul 19) → `data-mount` (Jul 20) → **now** `data-mount` again.

### Process / path map (Champion host tree)

| PID | Role | Alive | Absolute path in argv/PWD | Notes |
|----:|------|:-----:|---------------------------|-------|
| **340152** | Champion `main.py` (SOT) | yes | `PWD=…/data-mount/…` | cwd dentry still open; status file **fresh** under current mount |
| **14526** | Sacred `main.py` | yes | `PWD=…/data-mount/…` | comparator only |
| **14537** | :9101 exporter | yes | argv status path **`…/data-mount/…/champion_status.json`** | path **missing** → empty gauges |
| **14528** | Watchdog bash loop | yes | hardcodes **`data-mount`** in loop | **zombie-loop**: ticks fail; sleep continues |
| **14735** | Grafana Telegram webhook | yes | script path under `data-mount` | HTTP still serves (open fds) |
| **340243** (pidfile) | Signal watcher | **no** | meta watched `…data-mount…/paper_signals_*.jsonl` | dead; meta stale |
| **340349** (pidfile) | Trade notifier | **no** | log ends `PermissionError: …/data-mount` | dead |
| 16472 / 16474 | CapV2 exporter + main | yes | worktree `../worktrees/…/champion-scalp-1m` | :9103 **healthy samples** |
| 16821 / 16493 | GRC exporter + main | yes | worktree `…/grc-bear-spot` | :9104 healthy |
| 16617 / 16603 | RTHI exporter + main | yes | worktree `…/opportunity-perception-rthi` | :9102 up |
| — | Breakout :9105 | no | n/a | expected down |

Champion status (current mount, live):

- Path: `./logs/paper_status/champion_status.json`
- `written_at` ~**2026-07-22T20:47:49Z**, age ~tens of seconds
- `process_pid` **340152**, `open_positions` **4**, `equity_drift_usd` **0.0**, `total_balance` ~**10049.47**
- Arm: `champion_bc72h_progress_dynamic`

### Ports / scrape

| Endpoint | HTTP / health | Notes |
|----------|---------------|-------|
| :9101 `/metrics` | **200**, body HELP/TYPE only | **0 sample lines**; `up{job=champion_soak}=1` is a lie of liveness only |
| :9102 | listening | RTHI |
| :9103 `/metrics` | samples present | CapV2 series in Prometheus |
| :9104 | samples present | GRC |
| :9105 | down | breakout inactive |
| :9090 Prometheus | container **up** 2d | targets: champion/rthi/cap/grc **up**, breakout **down** |
| :3000 Grafana | container **up** 2d | admin defaults in compose (known) |

Prometheus live query:

- `champion_status_age_seconds` returns **CapV2 + GRC only** — **no** Champion/Sacred arm from :9101
- Active alerts: **0** (all rules inactive)

### systemd

| Unit location | Paths | Installed? | Enabled? | Active state |
|---------------|-------|------------|----------|--------------|
| Repo template `monitoring/systemd/paper-soak-monitoring.service` | **`data-mount`** | n/a (source) | n/a | — |
| User unit `~/.config/systemd/user/paper-soak-monitoring.service` | **`data-mount`** | yes | yes (`default.target.wants`) | **active (exited)** since Jul 20 07:16 BST |
| System-wide `/etc/systemd/system/` | none for paper-soak | no | — | — |

Coverage of unit: metrics exporter + Telegram webhook + trade notifier only. **Does not** start Champion/Sacred mains, watchdog, signal watcher, or docker compose.

Install helper `scripts/install_paper_soak_monitoring_service.sh` sed-replaces only:

```text
. → $ROOT
```

Template uses **`data-mount`**, so install **does not rewrite** the template path. Fresh install from current template stays on a **dead** mount name.

### Docker monitoring stack

- Compose: `monitoring/docker-compose.yml` — Prometheus v2.53 + Grafana 11.1, `host.docker.internal:host-gateway`
- Containers: `paper_soak_prometheus`, `paper_soak_grafana` (Up ~2 days)
- Scrape config: `monitoring/prometheus.yml` jobs on :9101–:9105
- Alerts: `monitoring/alerts.yml` (ChampionExporterDown, StatusStale, KillSwitch, EquityDrift, LoopErrors + RTHI set)

### Launch-script path model

| Script | Path strategy | Hardcode risk |
|--------|---------------|---------------|
| `scripts/launch_d1_soak.sh` | `ROOT="$(cd …/.. && pwd)"` | Safe **at invoke time**; bakes `$ROOT` into detached strings |
| `scripts/launch_paper_soak_monitoring.sh` | same | Same |
| `scripts/launch_metrics_exporter.sh` | same | Same |
| `scripts/start_watchdog_loop.sh` | embeds `$STATUS`/`$ROOT` into `setsid bash -c "…"` | **High** — absolute paths frozen for process lifetime |
| `scripts/restart_champion_signal_watcher.sh` / `launch_champion_signal_watcher.sh` | ROOT-relative | Safe if restarted from current mount |
| `monitoring/systemd/paper-soak-monitoring.service` | absolute mount name | **High** — udisks renames break unit |
| Cron daily (journal) | `cd <local-data-dir>/projects/…` | Currently matches mount; will break on next rename |

---

## Findings

### F-R7-001 — udisks mount rename broke absolute `data-mount` sidecars

- **Severity:** **P0**
- **Claim:** Volume is live only as `<local-data-dir>`. Long-lived processes still bind absolute **`data-mount`** paths that no longer exist. New file opens fail; open dentries keep some processes “alive” without correct path names.
- **Evidence:**
  - `ls <local-data-dir>` → No such file; `findmnt` only `data-mount`.
  - Journal: unmount/cleanup **21:11 BST**, remount as `data-mount` **21:15:27 BST** (2026-07-22).
  - PIDs 14537/14528/14735/340152/14526: `PWD=…/data-mount/…` or argv under that prefix.
  - Exporter start log line `2026-07-20 07:15:46` status path under `data-mount`.
  - Trade notifier / human signal logs: `PermissionError: … '<local-data-dir>'`.
- **Impact:** Supervision and scrape path fail while Champion trading continues. Operators who trust pidfiles or `up==1` get false green.
- **Action:** Owner-ordered only — (1) restart sidecars from **current** repo root (`data-mount`); (2) reinstall user systemd unit after template fix; (3) optional stable mount: udev/fstab label or symlink `data-mount` → current mount **only if** policy allows; prefer **no absolute mount labels** in units.

### F-R7-002 — Champion :9101 exporter serves empty metrics (scrape “up”, gauges gone)

- **Severity:** **P0**
- **Claim:** :9101 responds HTTP 200 but publishes **only HELP/TYPE lines** (no gauge samples). Prometheus marks `up{job="champion_soak"}=1` while Champion arm series are absent. Grafana Paper Soak Overview cannot show live Champion equity/drift/status age from Prom.
- **Evidence:**
  - `curl http://127.0.0.1:9101/metrics`: **214** lines, **0** non-comment sample lines.
  - Compare :9103: full sample set (`champion_equity{arm="champion_micro_15m_cap_v2"}` etc.).
  - Prom query `champion_status_age_seconds` → CapV2 + GRC only.
  - Exporter argv: `--champion-status <project-root>/.../champion_status.json` (missing).
  - Live status under `data-mount` is fresh; economic file is healthy — **binding** is wrong.
  - Seed S2 predicted silent freeze/empty; this probe **confirms empty**.
- **Impact:** Measurement plane for **sole economic SOT** is dark in Prom/Grafana. Alerts that need gauges never evaluate.
- **Action:** Restart exporter via `scripts/launch_metrics_exporter.sh` (or monitoring start) from current `ROOT`. Verify:

```bash
curl -s http://127.0.0.1:9101/metrics | awk '!/^#/ && NF' | head
# expect champion_equity{arm="champion_bc72h_progress_dynamic",…} and status_age low
```

### F-R7-003 — Watchdog zombie-loop: PID alive, checks dead since ~20:08:50Z

- **Severity:** **P0**
- **Claim:** Watchdog bash PID **14528** still runs, but every cycle fails to open `data-mount/.../watchdog_loop.log` and cannot exec the absolute `paper_soak_watchdog.py` path. No successful tick after **2026-07-22T20:08:50Z**.
- **Evidence:**
  - Last good block in `logs/paper_status/watchdog_loop.log` ends at `=== 2026-07-22T20:08:50Z watchdog ===` … `exit=0`.
  - `watchdog_nohup.log` repeats:  
    `bash: line …: <project-root>/.../watchdog_loop.log: No such file or directory`
  - `start_watchdog_loop.sh` freezes `$ROOT`/`$STATUS` into the detached `bash -c` body at start.
  - Pidfile reports ALIVE → false sense of supervision.
- **Impact:** No HALT/ALERT on Champion death, stale status, or error sweep. Silent supervision loss.
- **Action:** Stop stale loop (owner order), start `scripts/start_watchdog_loop.sh` from current mount. Confirm new blocks every ~300s on **current** `watchdog_loop.log`.

### F-R7-004 — Signal watcher and trade notifier dead; meta/pidfiles stale

- **Severity:** **P0** (watcher ops signal) / **P1** (trade Telegram)
- **Claim:** Signal watcher and trade notifier are **not running**. Pidfiles and meta still point at dead PIDs and `data-mount` paths. Health script reports `healthy: false`.
- **Evidence:**
  - `champion_signal_watcher.pid` **340243** → `/proc` missing.
  - Meta `updated_at` **2026-07-22T03:30:09Z**; `watched_file` under `data-mount`.
  - `python scripts/champion_signal_watcher_health.py` → `pid_not_alive`, `watched_file_mismatch` (path prefix).
  - Trade notifier pid **340349** dead; log `PermissionError` on `<local-data-dir>`.
  - Telegram Grafana webhook **14735** still up — **not** a substitute for trade-notify or signal follow.
- **Impact:** Human signal stream and trade Telegram blackout. Does not stop paper trading.
- **Action:** Owner restart `scripts/restart_champion_signal_watcher.sh` and trade notifier launch from current root; clear or rewrite stale pid/meta.

### F-R7-005 — Alerts do not fire on this failure mode (lag / blind)

- **Severity:** **P1**
- **Claim:** Prometheus alert rules assume gauges exist. With empty :9101 body, `ChampionStatusStale`, `ChampionKillSwitchActive`, `ChampionEquityDrift`, and `ChampionLoopErrors` stay **inactive**. `ChampionExporterDown` stays inactive because HTTP scrape still succeeds (`up==1`).
- **Evidence:**
  - `monitoring/alerts.yml`: `ChampionExporterDown` = `up{job="champion_soak"} == 0`; StatusStale uses `champion_status_age_seconds > 180`.
  - `/api/v1/alerts` → `n_alerts 0`; all paper_soak rules state **inactive**.
  - Real failure: missing status path / empty registry — **not** modeled.
- **Impact:** Grafana/Telegram will not page on the actual outage class (empty exporter). Operators see green `up` and silent panels.
- **Action:** After exporter restart, add or extend alert: e.g. `absent(champion_status_age_seconds{arm="champion_bc72h_progress_dynamic"})` or `champion_process_up == 0` with arm filter; treat empty scrape body as critical. Do not rely on `up` alone.

### F-R7-006 — systemd unit paths wrong (template `data1`, install `data2`, live `data`)

- **Severity:** **P1**
- **Claim:** Three successive mount names exist in ops artifacts; none match a durable contract. User unit is enabled but points at dead `data-mount`. Repo template points at dead `data-mount`. Install sed does not rewrite `data-mount`.
- **Evidence:**
  - `~/.config/systemd/user/paper-soak-monitoring.service` → WorkingDirectory/Exec* under **data-mount**.
  - Repo `monitoring/systemd/paper-soak-monitoring.service` → **data-mount**.
  - `systemctl --user status` → active (exited) Jul 20; would **203/EXEC** on restart after path loss (journal shows 203/EXEC on earlier boots before path fixed).
  - Installer L17 only substitutes bare `data-mount` path token.
- **Impact:** Boot/login autostart of monitoring fails after udisks rename. Unit does not cover watchdog or soak mains.
- **Action:** Change template to placeholder (e.g. `@REPO_ROOT@`) and install script replace that token; reinstall unit; document coverage matrix (what the unit starts vs what it does not).

### F-R7-007 — Ops fragmentation: many start paths for the same services

- **Severity:** **P2**
- **Claim:** The same monitoring pieces can start from systemd, compose, launch_* scripts, d1 soak launch, and ad-hoc nohup. No single inventory of “who owns PID X”.
- **Evidence:**
  - Metrics: `launch_metrics_exporter.sh` · `launch_paper_soak_monitoring.sh` · user systemd · optional call from `launch_d1_soak.sh`.
  - Watchdog: `start_watchdog_loop.sh` · embedded loop in older d1 launch variants (live cmdline shows inline `while true` under `data-mount`, not necessarily current `start_watchdog_loop.sh` body with error sweep).
  - Prom/Grafana: `docker compose` under `monitoring/` only (not systemd).
  - Signal watcher: separate launch/restart scripts; not in monitoring unit.
- **Impact:** Agents and humans restart the wrong layer or leave zombie pidfiles. Path freeze multiplies across entrypoints.
- **Action:** One runbook table: service → canonical start command → pidfile → port → unit (or “none”). Prefer ROOT-relative launch only; ban absolute mount strings in committed units.

### F-R7-008 — Parallel worktree exporters healthy; Champion host exporter is the outlier

- **Severity:** **info** / contrast for CONS
- **Claim:** CapV2 (:9103) and GRC (:9104) exporters under `../worktrees/...` still emit full metrics. Failure is concentrated on **host-tree processes started under the renameable udisks path**, not on Prom/Grafana themselves.
- **Evidence:** Prom targets up for 9103/9104; sample metrics present; worktree paths lack `data-mount*` prefix.
- **Impact:** Dashboard fragments look “half alive” (research soaks green, Champion dark) → misread as strategy issue.
- **Action:** None for worktrees in this campaign; fix Champion host sidecars first.

### F-R7-009 — Chronic ALERT noise (pre-break) is separate from path break

- **Severity:** **P2** / info
- **Claim:** While watchdog still wrote (until 20:08Z), ticks exited 0 with repeated book-concentration and burn-in `promotion_ready=false` ALERTs — ops noise, not HALT.
- **Evidence:** `watchdog_loop.log` blocks 19:xx–20:08Z.
- **Impact:** Alert fatigue when supervision returns.
- **Action:** Demote burn-in promotion ALERT after policy decision; keep concentration as advisory (R1/S6 domain).

---

## Cross-links

| ID | Domain |
|----|--------|
| **R1** | Champion economic SOT process health (status/ledger) — process **alive**; R7 says scrape/supervision **broken** |
| **R2** | Worktrees under `../worktrees/` (CapV2, GRC, RTHI paths) |
| **S2 / S6** (2026-07-22 soak e2e) | Seeds; R7 **confirmed** empty :9101 samples + zombie watchdog + dead watcher/notifier |
| **CONS** | Rank P0 path cascade + empty Champion metrics as first defrag/ops slice |

---

## Open questions

1. Should owner set a **stable mountpoint** (fstab UUID → fixed path) vs always resolve `ROOT` at start and refuse absolute mount labels?
2. Live watchdog cmdline lacks `--champion-only` and error-sweep lines from current `start_watchdog_loop.sh` — which launcher created PID 14528 (older d1 variant vs script drift)?
3. Did any Grafana panels cache last good TSDB points for Champion (stale green) vs pure NoData after series dropped?
4. Is Telegram webhook still able to POST alert bodies after path rename (open-code path), or only health OK?

---

## Reproduction commands (read-only)

```bash
# Mount
ls <local-mount>/ | grep encrypt
findmnt -T <local-data-dir>

# Broken vs live path
test -e <local-data-dir> && echo data2_yes || echo data2_no
stat -c '%y' ./logs/paper_status/champion_status.json

# Exporter empty body
curl -s http://127.0.0.1:9101/metrics | awk '!/^#/ && NF' | wc -l   # expect 0 while broken
curl -s http://127.0.0.1:9103/metrics | awk '!/^#/ && NF' | head

# Prom
curl -s http://127.0.0.1:9090/api/v1/targets | python3 -m json.tool | head
curl -s 'http://127.0.0.1:9090/api/v1/query?query=up' 
curl -s 'http://127.0.0.1:9090/api/v1/alerts'

# PIDs / PWD
pgrep -af 'champion_prometheus_exporter|paper_soak_watchdog|watch_champion|main.py'
tr '\0' '\n' < /proc/14537/environ | grep PWD
tr '\0' ' ' < /proc/14537/cmdline; echo

# Watchdog failure surface
tail -20 logs/paper_status/watchdog_nohup.log
tail -5 logs/paper_status/watchdog_loop.log

# Watcher health
python3 scripts/champion_signal_watcher_health.py

# systemd
systemctl --user status paper-soak-monitoring.service --no-pager
cat ~/.config/systemd/user/paper-soak-monitoring.service
```

---

## Verdict summary

| Layer | State |
|-------|-------|
| Champion paper process + status JSON | **Healthy** (alive, fresh, drift $0) |
| Docker Prometheus + Grafana | **Up** |
| Parallel worktree exporters :9102–:9104 | **Up** with samples |
| Champion :9101 scrape truth | **Broken** (empty gauges; `up=1`) |
| Watchdog supervision | **Broken** (zombie-loop) |
| Signal watcher / trade notifier | **Dead** |
| systemd autostart paths | **Stale** (`data2` install / `data1` template) |
| Alert firing on this class of failure | **Blind** |

**Top path/ops findings for CONS:** F-R7-001 (mount rename cascade) → F-R7-002 (empty Champion metrics) → F-R7-003 (watchdog zombie) → F-R7-004 (watcher/notifier) → F-R7-005/006 (alert blind spot + systemd path debt).

**First owner slice (recommend only):** restart metrics exporter + watchdog + signal watcher + trade notifier from `.`; reinstall user unit after template/install fix; verify Prom series for `arm="champion_bc72h_progress_dynamic"`. Do **not** restart Champion solely for path cosmetics unless owner orders full relaunch.
