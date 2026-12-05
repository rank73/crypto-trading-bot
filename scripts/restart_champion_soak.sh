#!/usr/bin/env bash
# Graceful champion soak restart (preserves ledger; no qualification reset).
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"

STATUS="$ROOT/logs/paper_status"
PIDFILE="$STATUS/champion.pid"

_stop_champion() {
  if [[ ! -f "$PIDFILE" ]]; then
    echo "champion not running (no pidfile)"
    return 0
  fi
  local pid
  pid="$(cat "$PIDFILE" 2>/dev/null || true)"
  if [[ -z "$pid" ]]; then
    rm -f "$PIDFILE"
    echo "champion pidfile empty"
    return 0
  fi
  if ! kill -0 "$pid" 2>/dev/null; then
    rm -f "$PIDFILE"
    echo "champion stale pid=$pid"
    return 0
  fi
  echo "stopping champion pid=$pid"
  kill -TERM "$pid" 2>/dev/null || true
  local i
  for i in $(seq 1 90); do
    if ! kill -0 "$pid" 2>/dev/null; then
      rm -f "$PIDFILE"
      echo "champion stopped"
      return 0
    fi
    sleep 0.5
  done
  echo "champion did not exit — sending SIGKILL"
  kill -KILL "$pid" 2>/dev/null || true
  sleep 1
  rm -f "$PIDFILE"
}

_stop_champion
python3 "$ROOT/scripts/archive_soak_status.py" --arm champion --reason "manual_restart" 2>/dev/null || true
bash "$ROOT/scripts/launch_d1_soak.sh" --champion-only --skip-qualification
bash "$ROOT/scripts/restart_champion_signal_watcher.sh" 2>/dev/null || true
bash "$ROOT/scripts/launch_trade_notifier.sh" restart 2>/dev/null || true
bash "$ROOT/scripts/launch_paper_soak_monitoring.sh" status || true