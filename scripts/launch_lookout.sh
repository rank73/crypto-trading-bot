#!/usr/bin/env bash
# Lookout — launch all live diagnostic streams as separate persistent processes.
# Each stream gets its own nohup worker writing to logs/paper_status/lookout/.
#
# Usage:
#   ./scripts/launch_lookout.sh          # start all (idempotent)
#   ./scripts/launch_lookout.sh --stop   # stop all streams
#   ./scripts/launch_lookout.sh --status # show running state
#
# Dip in:
#   python3 scripts/lookout_status.py
#   python3 scripts/lookout_status.py champion_status
#   python3 scripts/lookout_status.py --alerts
#   python3 scripts/lookout_status.py --context
#   tail -f logs/paper_status/lookout/champion_soak.log

set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"

LOOKOUT_DIR="logs/paper_status/lookout"
SUPERVISOR_PIDFILE="$LOOKOUT_DIR/supervisor.pid"
mkdir -p "$LOOKOUT_DIR"

STREAMS=(
  "champion_status"
  "sacred_status"
  "soak_events"
  "champion_errors"
  "champion_inconsistencies"
  "champion_soak"
  "sacred_soak"
  "watchdog_loop"
  "champion_positions"
  "champion_ledger"
  "watchdog_tick"
)

_stop_one() {
  local name="$1"
  local pidfile="$LOOKOUT_DIR/${name}.pid"
  if [[ -f "$pidfile" ]]; then
    local pid
    pid="$(cat "$pidfile" 2>/dev/null || true)"
    if [[ -n "$pid" ]] && kill -0 "$pid" 2>/dev/null; then
      kill "$pid" 2>/dev/null || true
      echo "Stopped $name (pid=$pid)"
    fi
    rm -f "$pidfile"
  fi
}

_stop_all() {
  for name in "${STREAMS[@]}"; do
    _stop_one "$name"
  done
  if [[ -f "$SUPERVISOR_PIDFILE" ]]; then
    spid="$(cat "$SUPERVISOR_PIDFILE" 2>/dev/null || true)"
    if [[ -n "$spid" ]] && kill -0 "$spid" 2>/dev/null; then
      kill "$spid" 2>/dev/null || true
    fi
    rm -f "$SUPERVISOR_PIDFILE"
  fi
  python3 -c "
import fcntl
import json
from datetime import datetime, timezone
from pathlib import Path

index_path = Path('${LOOKOUT_DIR}/index.json')
lock_path = Path('${LOOKOUT_DIR}/index.lock')
if not index_path.exists():
    raise SystemExit(0)

def utc_now():
    return datetime.now(timezone.utc).isoformat()

with lock_path.open('w') as lock_f:
    fcntl.flock(lock_f.fileno(), fcntl.LOCK_EX)
    try:
        index = json.loads(index_path.read_text())
    except json.JSONDecodeError:
        index = {'streams': {}}
    index.setdefault('streams', {})
    now = utc_now()
    for stream in index['streams'].values():
        stream['alive'] = False
        stream['updated_at'] = now
    index['updated_at'] = now
    tmp = index_path.with_suffix('.tmp')
    tmp.write_text(json.dumps(index, indent=2))
    tmp.replace(index_path)
    fcntl.flock(lock_f.fileno(), fcntl.LOCK_UN)
" 2>/dev/null || true
  echo "Lookout stopped."
}

_status() {
  python3 scripts/lookout_status.py
}

_start_one() {
  local name="$1"
  local pidfile="$LOOKOUT_DIR/${name}.pid"
  local logfile="$LOOKOUT_DIR/${name}.log"

  if [[ -f "$pidfile" ]]; then
    local old_pid
    old_pid="$(cat "$pidfile" 2>/dev/null || true)"
    if [[ -n "$old_pid" ]] && kill -0 "$old_pid" 2>/dev/null; then
      echo "  $name already running (pid=$old_pid)"
      return 0
    fi
    rm -f "$pidfile"
  fi

  nohup python3 scripts/lookout_stream.py "$name" --preset "$name" \
    >> "$logfile" 2>&1 &
  echo $! > "$pidfile"
  echo "  started $name pid=$(cat "$pidfile")"
}

_ensure_signal_watcher() {
  local watcher_pidfile="logs/paper_status/champion_signal_watcher.pid"
  local supervisor_log="logs/paper_status/watcher_supervisor.log"
  local wpid=""
  local reason=""
  local needs_restart=0

  if [[ -f "$watcher_pidfile" ]]; then
    wpid="$(cat "$watcher_pidfile" 2>/dev/null || true)"
    if [[ -n "$wpid" ]] && kill -0 "$wpid" 2>/dev/null; then
      local health_json health_rc
      health_json="$(python3 scripts/champion_signal_watcher_health.py 2>/dev/null || true)"
      health_rc=$?
      if [[ $health_rc -eq 0 ]]; then
        python3 scripts/lookout_stream.py champion_signals \
          --register-pid "$wpid" \
          --source "watch_champion_human.py signals + inconsistencies" 2>/dev/null || true
        echo "  champion_signals healthy (pid=$wpid)"
        return 0
      fi
      reason="$(python3 -c "
import json, sys
try:
    d = json.loads(sys.argv[1])
    print('; '.join(d.get('reasons') or ['health_check_failed']))
except Exception:
    print('health_check_failed')
" "$health_json" 2>/dev/null || echo "health_check_failed")"
      echo "  champion_signals unhealthy (pid=$wpid): $reason"
      echo "$(date -u +%Y-%m-%dT%H:%M:%SZ) restart reason: $reason (pid=$wpid)" >> "$supervisor_log"
      kill "$wpid" 2>/dev/null || true
      sleep 1
      rm -f "$watcher_pidfile"
      needs_restart=1
    else
      reason="pid_not_alive"
      rm -f "$watcher_pidfile"
      needs_restart=1
    fi
  else
    reason="not_running"
    needs_restart=1
  fi

  if [[ $needs_restart -eq 1 ]]; then
    echo "  champion_signals launching watcher (reason: ${reason:-startup})..."
    if [[ -n "$reason" ]]; then
      echo "$(date -u +%Y-%m-%dT%H:%M:%SZ) launch reason: $reason" >> "$supervisor_log"
    fi
    ./scripts/launch_champion_signal_watcher.sh
    if [[ -f "$watcher_pidfile" ]]; then
      wpid="$(cat "$watcher_pidfile")"
      python3 scripts/lookout_stream.py champion_signals \
        --register-pid "$wpid" \
        --source "watch_champion_human.py signals + inconsistencies" 2>/dev/null || true
      echo "  champion_signals registered (pid=$wpid)"
    fi
  fi
}

_start_all() {
  echo "=== Lookout Supervisor ==="
  echo "Root: $ROOT"
  echo "State: $LOOKOUT_DIR/"
  echo ""

  for name in "${STREAMS[@]}"; do
    _start_one "$name"
  done

  _ensure_signal_watcher

  echo $$ > "$SUPERVISOR_PIDFILE"
  echo ""
  echo "Supervisor shell pid=$$"
  echo ""
  echo "Dashboard:  python3 scripts/lookout_status.py"
  echo "Alerts:     python3 scripts/lookout_status.py --alerts"
  echo "Agent ctx:  python3 scripts/lookout_status.py --context"
  echo ""
  echo "Per-stream logs:"
  echo "  tail -f $LOOKOUT_DIR/<stream>.log"
}

case "${1:-start}" in
  --stop|stop)
    _stop_all
    ;;
  --status|status)
    _status
    ;;
  --restart|restart)
    _stop_all
    sleep 1
    _start_all
    ;;
  *)
    _start_all
    ;;
esac