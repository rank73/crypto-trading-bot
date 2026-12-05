#!/usr/bin/env bash
# Detached watchdog + error sweep loop (survives agent shell limits).
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
STATUS="$ROOT/logs/paper_status"
PIDFILE="$STATUS/watchdog_loop.pid"
NOHUP_LOG="$STATUS/watchdog_nohup.log"

if [[ -f "$PIDFILE" ]]; then
  old="$(cat "$PIDFILE")"
  if kill -0 "$old" 2>/dev/null; then
    echo "watchdog already running pid=$old"
    exit 0
  fi
fi

mkdir -p "$STATUS"
AUTO_RESTART="${WATCHDOG_AUTO_RESTART_FLAG:-}"
setsid bash -c "
  while true; do
    echo \"=== \$(date -u +%Y-%m-%dT%H:%M:%SZ) watchdog ===\" >> \"$STATUS/watchdog_loop.log\"
    python3 \"$ROOT/scripts/paper_soak_watchdog.py\" --expect-running --champion-only --max-age-seconds 180 \
      $AUTO_RESTART \
      >> \"$STATUS/watchdog_loop.log\" 2>&1
    wd_exit=\$?
    python3 \"$ROOT/scripts/champion_error_sweep.py\" >> \"$STATUS/watchdog_loop.log\" 2>&1 || true
    python3 -c \"from scripts.champion_error_sweep import run_sacred_sweep; run_sacred_sweep()\" >> \"$STATUS/watchdog_loop.log\" 2>&1 || true
    echo \"exit=\$wd_exit\" >> \"$STATUS/watchdog_loop.log\"
    sleep 300
  done
" >>"$NOHUP_LOG" 2>&1 &
new_pid=$!
echo "$new_pid" >"$PIDFILE"
echo "started watchdog pid=$new_pid"