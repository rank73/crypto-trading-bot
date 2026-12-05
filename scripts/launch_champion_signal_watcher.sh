#!/usr/bin/env bash
# Follow champion signals + log inconsistencies. Single-instance via pidfile.
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"

PIDFILE="logs/paper_status/champion_signal_watcher.pid"
METAFILE="logs/paper_status/champion_signal_watcher.meta.json"
LOG_DIR="logs/paper_status"
mkdir -p "$LOG_DIR"

if [[ -f "$PIDFILE" ]]; then
  old_pid="$(cat "$PIDFILE" 2>/dev/null || true)"
  if [[ -n "$old_pid" ]] && kill -0 "$old_pid" 2>/dev/null; then
    echo "Watcher already running (pid=$old_pid). Stop with: kill $old_pid"
    exit 0
  fi
  rm -f "$PIDFILE"
fi

echo "Starting champion signal watcher..."
echo "  human log:    $LOG_DIR/champion_signals_human.log"
echo "  issues log:   $LOG_DIR/inconsistency_watcher.log"
echo "  issues jsonl: $LOG_DIR/champion_inconsistencies.jsonl"
echo "  meta:         $METAFILE"

started_at="$(date -u +%Y-%m-%dT%H:%M:%SZ)"
watched_file="$(python3 -c "
from pathlib import Path
import sys
sys.path.insert(0, str(Path('.').resolve()))
from trading_bot.champion_signals_paths import expected_signals_path
print(expected_signals_path(Path('.').resolve()))
")"

nohup bash -c '
  exec >> "'"$LOG_DIR"'/watcher_supervisor.log" 2>&1
  echo "--- watcher start $(date -u +%Y-%m-%dT%H:%M:%SZ) ---"
  python3 scripts/watch_champion_human.py signals --follow --since soak 2>&1 \
    | tee -a "'"$LOG_DIR"'/champion_signals_human.log" \
    | python3 scripts/watch_champion_inconsistencies.py --stdin 2>&1 \
    | tee -a "'"$LOG_DIR"'/inconsistency_watcher.log"
' &

watcher_pid=$!
echo "$watcher_pid" > "$PIDFILE"

python3 -c "
import json
from pathlib import Path
meta = {
    'pid': $watcher_pid,
    'started_at': '$started_at',
    'watched_file': '$watched_file',
    'last_line_ts': None,
}
Path('$METAFILE').write_text(json.dumps(meta, indent=2) + '\n')
"

echo "Watcher started pid=$(cat "$PIDFILE")"
echo "Tail: tail -f $LOG_DIR/inconsistency_watcher.log"