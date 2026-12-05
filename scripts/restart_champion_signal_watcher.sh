#!/usr/bin/env bash
# Kill full champion signal watcher pipeline and start a fresh one.
#
# Pidfile holds the bash supervisor (launch_champion_signal_watcher.sh), not a
# python leaf. Restart must kill that supervisor tree plus any orphaned
# watch_champion_human / watch_champion_inconsistencies processes so a relaunch
# cannot leave dual writers on the human / inconsistency logs.
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"

PIDFILE="logs/paper_status/champion_signal_watcher.pid"

_kill_tree() {
  local pid="$1"
  local sig="${2:-TERM}"
  local child
  # Children first so the pipeline drains; then the bash supervisor.
  for child in $(pgrep -P "$pid" 2>/dev/null || true); do
    _kill_tree "$child" "$sig"
  done
  if kill -0 "$pid" 2>/dev/null; then
    kill -s "$sig" "$pid" 2>/dev/null || true
  fi
}

_wait_dead() {
  local pid="$1"
  local i
  for i in $(seq 1 20); do
    if ! kill -0 "$pid" 2>/dev/null; then
      return 0
    fi
    sleep 0.25
  done
  return 1
}

_stop_by_pattern() {
  local pattern="$1"
  local label="$2"
  local sig="${3:-TERM}"
  local pid
  for pid in $(pgrep -f "$pattern" 2>/dev/null || true); do
    # Never kill this restart shell if pattern ever matched our argv.
    if [[ "$pid" -eq "$$" ]]; then
      continue
    fi
    if kill -0 "$pid" 2>/dev/null; then
      kill -s "$sig" "$pid" 2>/dev/null || true
      echo "  ${sig} ${label} pid=${pid}"
    fi
  done
}

echo "=== Stopping champion signal watcher pipeline ==="

# 1) Prefer pidfile → bash supervisor that owns the pipeline.
if [[ -f "$PIDFILE" ]]; then
  spid="$(cat "$PIDFILE" 2>/dev/null || true)"
  if [[ -n "${spid:-}" ]] && kill -0 "$spid" 2>/dev/null; then
    echo "  stopping supervisor tree pid=${spid} (pidfile=bash supervisor)"
    _kill_tree "$spid" TERM
    if ! _wait_dead "$spid"; then
      echo "  supervisor still alive after TERM — SIGKILL tree"
      _kill_tree "$spid" KILL
      sleep 0.5
    fi
  else
    echo "  pidfile present but supervisor not alive (pid=${spid:-empty})"
  fi
  rm -f "$PIDFILE"
else
  echo "  no pidfile"
fi

# 2) Safety net: leftover pipeline components (orphans / dual writers).
_stop_by_pattern 'watch_champion_human.py signals' 'watch_champion_human' TERM
_stop_by_pattern 'watch_champion_inconsistencies.py --stdin' 'inconsistencies' TERM
sleep 1
_stop_by_pattern 'watch_champion_human.py signals' 'watch_champion_human' KILL
_stop_by_pattern 'watch_champion_inconsistencies.py --stdin' 'inconsistencies' KILL
rm -f "$PIDFILE"

echo "=== Starting fresh watcher ==="
bash scripts/launch_champion_signal_watcher.sh

if [[ -f "$PIDFILE" ]]; then
  wpid="$(cat "$PIDFILE")"
  python3 scripts/lookout_stream.py champion_signals \
    --register-pid "$wpid" \
    --source "watch_champion_human.py signals + inconsistencies" 2>/dev/null || true
  echo "  registered lookout champion_signals pid=${wpid}"
fi

echo "=== Health check ==="
python3 scripts/champion_signal_watcher_health.py || true
