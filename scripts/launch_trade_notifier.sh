#!/usr/bin/env bash
# Tail champion trade events → Telegram (sidecar; champion only appends jsonl).
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"

STATUS="$ROOT/logs/paper_status"
mkdir -p "$STATUS"

PIDFILE="$STATUS/champion_trade_notifier.pid"
LOG="$STATUS/champion_trade_notifier.log"
PYTHON="$("$ROOT/scripts/resolve_python.sh")"

if [[ -f "$ROOT/.env" ]]; then
  set -a
  # shellcheck disable=SC1091
  source "$ROOT/.env"
  set +a
fi

# Cap-block Telegram: one event per 15m bar (dedup in trade_notify); replay scripts force 0.
export TRADE_NOTIFY_CAP_BLOCK="${TRADE_NOTIFY_CAP_BLOCK:-1}"

_stop() {
  if [[ -f "$PIDFILE" ]]; then
    local pid
    pid="$(cat "$PIDFILE" 2>/dev/null || true)"
    if [[ -n "$pid" ]] && kill -0 "$pid" 2>/dev/null; then
      kill "$pid" 2>/dev/null || true
      echo "Stopped trade notifier (pid=$pid)"
    fi
    rm -f "$PIDFILE"
  fi
}

_status() {
  if [[ -f "$PIDFILE" ]]; then
    local pid
    pid="$(cat "$PIDFILE" 2>/dev/null || true)"
    if [[ -n "$pid" ]] && kill -0 "$pid" 2>/dev/null; then
      echo "Trade notifier running pid=$pid log=$LOG"
      return 0
    fi
  fi
  echo "Trade notifier not running"
  return 1
}

case "${1:-start}" in
  --stop|stop)
    _stop
    ;;
  --status|status)
    _status
    ;;
  --restart|restart)
    _stop
    sleep 1
    exec "$0" start
    ;;
  start)
    if _status >/dev/null 2>&1; then
      echo "Trade notifier already running"
      exit 0
    fi
    nohup "$PYTHON" "$ROOT/scripts/champion_trade_notifier.py" >>"$LOG" 2>&1 &
    echo $! >"$PIDFILE"
    sleep 1
    if kill -0 "$(cat "$PIDFILE")" 2>/dev/null; then
      echo "started trade notifier pid=$(cat "$PIDFILE") log=$LOG"
    else
      echo "trade notifier failed — see $LOG" >&2
      exit 1
    fi
    ;;
  once)
    "$PYTHON" "$ROOT/scripts/champion_trade_notifier.py" --once
    ;;
  *)
    echo "Usage: $(basename "$0") {start|stop|restart|status|once}" >&2
    exit 2
    ;;
esac