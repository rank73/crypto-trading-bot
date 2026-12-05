# Remediation runbook — signal watcher / lookout / optional Champion reload

**Campaign:** `docs/audits/champion-soak-e2e-2026-07-19/`  
**Repo root:** `.`  
**Branch (SOT):** `champion/soak`  
**Mode:** Owner-ordered ops only. Do **not** restart during audit without explicit order.  
**Scope of this runbook:** post-code-fix restarts for watcher/lookout (and optional soak reload if strategy_manager needs process load).  
**Non-goals:** strategy redesign, Sacred economics, force-push, silent identity changes.

---

## Preconditions (orchestrator)

1. Watcher / strategy code fixes have landed and tests pass on `champion/soak`.
2. Confirm branch and no surprise dirty state you care about:

```bash
cd .
git status -sb
# expect: champion/soak
```

3. Snapshot before touch (evidence):

```bash
stat -c '%y %n' \
  logs/paper_status/champion_status.json \
  logs/paper_status/champion_signal_watcher.pid \
  logs/paper_status/champion_signal_watcher.meta.json \
  logs/paper_status/lookout/index.json 2>/dev/null || true
python3 scripts/champion_signal_watcher_health.py || true
python3 -c "
import json
s=json.load(open('logs/paper_status/champion_status.json'))
print('written_at', s.get('written_at'))
print('process_pid', s.get('process_pid'))
print('open_positions', s.get('open_positions'))
print('equity_drift_usd', s.get('equity_drift_usd'))
"
```

---

## A. Restart signal watcher only (no Champion kill)

**When:** watcher rollover / meta path / follow-path fix is in tree; Champion main is fine.  
**Does not:** stop `main.py`, touch ledger, change open book.  
**Does:** kill bash **supervisor** tree (pidfile) + orphaned pipeline leaves; relaunch; re-register lookout `champion_signals`.

```bash
cd .

# Single command (preferred)
bash scripts/restart_champion_signal_watcher.sh
```

### What the script does

| Step | Behavior |
|------|----------|
| Pidfile | `logs/paper_status/champion_signal_watcher.pid` → **bash supervisor** (not a python leaf) |
| Kill | TERM process tree under that PID (bash → python/tee children); wait; SIGKILL if needed |
| Safety net | `pgrep` TERM/KILL for `watch_champion_human.py signals` and `watch_champion_inconsistencies.py --stdin` |
| Start | `scripts/launch_champion_signal_watcher.sh` (rewrites meta `watched_file` to expected daily path) |
| Lookout | `lookout_stream.py champion_signals --register-pid <new>` |
| Health | prints `champion_signal_watcher_health.py` JSON (exit non-zero still allowed at end of restart) |

### Manual equivalent (if script unavailable)

```bash
# Stop supervisor tree from pidfile
PIDFILE=logs/paper_status/champion_signal_watcher.pid
if [[ -f "$PIDFILE" ]]; then
  SPID=$(cat "$PIDFILE")
  # children first
  pkill -TERM -P "$SPID" 2>/dev/null || true
  kill -TERM "$SPID" 2>/dev/null || true
  sleep 1
  pkill -KILL -P "$SPID" 2>/dev/null || true
  kill -KILL "$SPID" 2>/dev/null || true
  rm -f "$PIDFILE"
fi
pkill -f 'watch_champion_human.py signals' 2>/dev/null || true
pkill -f 'watch_champion_inconsistencies.py --stdin' 2>/dev/null || true
sleep 1
bash scripts/launch_champion_signal_watcher.sh
```

**Do not** use only `launch_champion_signal_watcher.sh` if an old supervisor is still alive — launch is single-instance and will exit 0 with “already running” without fixing a stuck watcher.

---

## B. Restart lookout streams

**When:** `logs/paper_status/lookout/index.json` frozen / streams `alive=false` (S3/S2).  
**Idempotent start is not enough** if pidfiles look “alive” but index/summary is stale: workers keep old state.

### Preferred: stop then start (or `--restart`)

```bash
cd .

# Option 1 — explicit stop + start (clears index alive flags, drops pidfiles)
bash scripts/launch_lookout.sh --stop
sleep 1
bash scripts/launch_lookout.sh

# Option 2 — same in one shot
bash scripts/launch_lookout.sh --restart
```

### Status / dashboards

```bash
bash scripts/launch_lookout.sh --status
# or:
python3 scripts/lookout_status.py
python3 scripts/lookout_status.py --alerts
```

### Notes

| Behavior | Detail |
|----------|--------|
| Idempotent start | `_start_one` skips streams whose pidfile PID is still alive — **will not refresh stale workers** |
| Stale index | Use **`--stop` then start** or **`--restart`** so index marks streams dead then new workers re-register |
| Signal watcher | `_ensure_signal_watcher` health-checks and may relaunch watcher if unhealthy; if watcher was just fixed via §A, lookout only re-registers |
| Streams | champion_status, sacred_status, soak_events, champion_errors, champion_inconsistencies, champion_soak, sacred_soak, watchdog_loop, champion_positions, champion_ledger, watchdog_tick + external champion_signals |

**Lookout restart does not restart Champion main.**

---

## C. Optional Champion soak restart (process reload only)

**When (and only when):** a fix requires Champion process to load new code (e.g. `strategy_manager` / engine path) — **not** for watcher-only or lookout-only fixes.  
**Preserves ledger** via `restart_champion_soak.sh` (no qualification reset).  
**Side effects:** new session counters; status archive with reason `manual_restart`; brief status-age blip; open positions restored from persistence (confirm post-restart count).

```bash
cd .

# Graceful stop → archive status → launch_d1 --champion-only --skip-qualification
# → restart_champion_signal_watcher → trade notifier restart → monitoring status
bash scripts/restart_champion_soak.sh
```

### What it chains

1. SIGTERM champion pidfile (`logs/paper_status/champion.pid`), wait up to ~45s, then SIGKILL  
2. `archive_soak_status.py --arm champion --reason manual_restart`  
3. `launch_d1_soak.sh --champion-only --skip-qualification`  
4. `restart_champion_signal_watcher.sh`  
5. `launch_trade_notifier.sh restart`  
6. `launch_paper_soak_monitoring.sh status` (status only — does not imply metrics unit rewrite)

**Still optional after soak restart:** lookout §B if multi-stream index remains stale.

**Do not** use soak restart to “force trades” or clean historical trail/purge contamination (S5).

---

## D. Exporter / Prometheus / Grafana

| Question | Answer |
|----------|--------|
| Restart exporter after watcher restart? | **Usually no.** Exporter polls status/meta/pidfile every **~15s** (`METRICS_POLL_SECONDS`, default 15) and recomputes `champion_signal_watcher_*` via `evaluate_signal_watcher_health` / `extract_lookout_metric_samples`. |
| Restart exporter after lookout restart? | **Usually no.** `lookout_streams_alive` / `lookout_streams_total` read `logs/paper_status/lookout/index.json` on each poll. |
| When to restart exporter | Only if exporter process is down, scrape target DOWN, or code change landed **inside** `champion_prometheus_exporter.py` / metric contract that is not hot-reloaded. |

```bash
# Optional confirm exporter is serving (no restart)
curl -s http://127.0.0.1:9101/metrics | rg 'champion_signal_watcher_|lookout_streams_|champion_status_age|champion_open_positions|champion_equity_drift'
```

---

## E. Validation commands (run after §A / §B / §C)

### 1. Watcher health (exit 0 = healthy)

```bash
python3 scripts/champion_signal_watcher_health.py
# Expect: "healthy": true
# Expect: watched_file_match true; pid_alive true
# Expect: expected_watched_file ends with today's UTC paper_signals_YYYYMMDD.jsonl under champion arm
```

### 2. Metrics (exporter poll; wait ≤20s after watcher restart)

```bash
curl -s http://127.0.0.1:9101/metrics | rg 'champion_signal_watcher_healthy|champion_signal_watcher_signals_recent|champion_signal_watcher_last_signal_age|lookout_streams_'
# Expect after healthy watcher:
#   champion_signal_watcher_healthy{...} 1
# signals_recent may be 0 on quiet days (no emit) — that is not by itself a watcher failure
```

### 3. Status age + open positions (Champion must stay up for §A/§B)

```bash
python3 -c "
import json, time
from datetime import datetime, timezone
from pathlib import Path
p = Path('logs/paper_status/champion_status.json')
s = json.loads(p.read_text())
written = s.get('written_at')
age = None
if written:
    ts = datetime.fromisoformat(written.replace('Z','+00:00'))
    age = (datetime.now(timezone.utc) - ts).total_seconds()
print('written_at', written)
print('status_age_s', round(age,1) if age is not None else None)
print('process_pid', s.get('process_pid'))
print('open_positions', s.get('open_positions'))
print('equity_drift_usd', s.get('equity_drift_usd'))
print('kill_switch', s.get('kill_switch'))
"
# Expect (watcher-only / lookout-only): same process_pid as pre-restart, status_age_s low (<< 180),
# open_positions unchanged, equity_drift_usd ~ 0
```

### 4. Pipeline process map

```bash
WPID=$(cat logs/paper_status/champion_signal_watcher.pid)
echo "supervisor=$WPID"
ps -o pid,ppid,wchan:20,cmd --forest -g $(ps -o sid= -p "$WPID" | tr -d ' ') 2>/dev/null \
  || ps -ef | grep -E 'watch_champion_human|watch_champion_inconsistencies|champion_signal_watcher' | grep -v grep
# Expect: one bash supervisor; one watch_champion_human; one inconsistencies; tees as needed
# Expect: NOT multiple competing human watchers
```

### 5. Meta vs expected path

```bash
python3 -c "
from pathlib import Path
import json, sys
sys.path.insert(0,'.')
from trading_bot.champion_signals_paths import expected_signals_path
meta=json.loads(Path('logs/paper_status/champion_signal_watcher.meta.json').read_text())
exp=expected_signals_path(Path('.').resolve())
print('meta.watched_file', meta.get('watched_file'))
print('expected', exp)
print('match', Path(meta['watched_file']).resolve()==exp.resolve())
print('started_at', meta.get('started_at'))
"
```

### 6. Lookout index freshness (after §B)

```bash
python3 -c "
import json
from pathlib import Path
from datetime import datetime, timezone
idx=json.loads(Path('logs/paper_status/lookout/index.json').read_text())
print('updated_at', idx.get('updated_at'))
streams=idx.get('streams') or {}
alive=sum(1 for s in streams.values() if s.get('alive'))
print('alive', alive, 'total', len(streams))
for name,s in sorted(streams.items()):
    print(f\"  {name}: alive={s.get('alive')} updated={s.get('updated_at')}\")
"
```

### 7. Optional infra scripts

```bash
PYTHONPATH=. python3 scripts/infra_health_check.py || true
```

---

## F. Recommended order after tests pass

| Order | Action | Command | Kill Champion? |
|------:|--------|---------|----------------|
| 1 | Restart **signal watcher only** | `bash scripts/restart_champion_signal_watcher.sh` | **No** |
| 2 | Validate watcher | `python3 scripts/champion_signal_watcher_health.py` + curl metrics | No |
| 3 | Restart **lookout** (if index stale) | `bash scripts/launch_lookout.sh --stop && sleep 1 && bash scripts/launch_lookout.sh` | **No** |
| 4 | Validate lookout | `python3 scripts/lookout_status.py` | No |
| 5 | **Only if** process reload required | `bash scripts/restart_champion_soak.sh` | **Yes** (ledger preserved) |
| 6 | Re-validate status age, open_positions, drift, watcher | §E | — |
| 7 | Exporter restart | **Skip** unless exporter code changed or target DOWN | No |

---

## G. Failure triage (short)

| Symptom | Likely cause | Action |
|---------|--------------|--------|
| health: `pid_not_alive` | launch failed | `tail -50 logs/paper_status/watcher_supervisor.log`; relaunch §A |
| health: `watched_file_mismatch` | old meta / stuck pre-fix watcher | §A again; confirm code on branch |
| health: `human_log_stale` while soak_active + signals_recent | pipeline not consuming | process map §E.4; §A |
| Grafana watcher still 0 after healthy=true | scrape lag / wrong arm label | wait 20s; check `arm=` on series; S2 arm labeling |
| lookout still frozen after start-only | idempotent skip on live pidfiles | **`--stop` then start** |
| open_positions changed after §A only | unexpected | **stop** — investigate; §A must not touch book |
| dual human watchers | incomplete kill | re-run hardened §A; confirm single supervisor |

---

## H. Explicit do-nots

- Do not restart Champion solely for watcher/lookout instrumentation.
- Do not conflate Sacred PnL with Champion validation.
- Do not claim edge from post-restart windows without S5 hygiene.
- Do not force-push or merge RTHI/integration into `champion/soak`.
- Do not commit `.env`, `trading_bot.db`, or live position JSON.

---

**Author:** S-ops prep (lookout/watcher remediation)  
**Last updated:** 2026-07-19  
**Scripts touched for this prep:** `scripts/restart_champion_signal_watcher.sh` (supervisor tree kill)
