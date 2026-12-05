#!/usr/bin/env bash
# Grafana → Telegram alert relay (stdlib Python, no extra deps).
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"

STATUS="$ROOT/logs/paper_status"
mkdir -p "$STATUS"

PIDFILE="$STATUS/telegram_alert_webhook.pid"
LOG="$STATUS/telegram_alert_webhook.log"
PORT="${TELEGRAM_WEBHOOK_PORT:-9108}"

if [[ -f "$ROOT/.env" ]]; then
  set -a
  # shellcheck disable=SC1091
  source "$ROOT/.env"
  set +a
fi

_stop() {
  if [[ -f "$PIDFILE" ]]; then
    local pid
    pid="$(cat "$PIDFILE" 2>/dev/null || true)"
    if [[ -n "$pid" ]] && kill -0 "$pid" 2>/dev/null; then
      kill "$pid" 2>/dev/null || true
      echo "Stopped Telegram webhook (pid=$pid)"
    fi
    rm -f "$PIDFILE"
  fi
}

_status() {
  if [[ -f "$PIDFILE" ]]; then
    local pid
    pid="$(cat "$PIDFILE" 2>/dev/null || true)"
    if [[ -n "$pid" ]] && kill -0 "$pid" 2>/dev/null; then
      echo "Telegram webhook running pid=$pid port=$PORT"
      curl -fsS "http://127.0.0.1:${PORT}/health" || true
      return 0
    fi
  fi
  echo "Telegram webhook not running"
  return 1
}

case "${1:-start}" in
  --stop|stop)
    _stop
    exit 0
    ;;
  --status|status)
    _status
    exit $?
    ;;
  --restart|restart)
    _stop
    sleep 1
    ;;
  *)
    ;;
esac

if [[ -z "${TELEGRAM_BOT_TOKEN:-}" || -z "${TELEGRAM_CHAT_ID:-}" ]]; then
  echo "Telegram webhook skipped: set TELEGRAM_BOT_TOKEN and TELEGRAM_CHAT_ID in $ROOT/.env"
  exit 0
fi

# Retire legacy /tmp pidfile from earlier installs.
LEGACY_PIDFILE="${TMPDIR:-/tmp}/grafana_telegram_webhook.pid"
if [[ -f "$LEGACY_PIDFILE" ]]; then
  legacy_pid="$(cat "$LEGACY_PIDFILE" 2>/dev/null || true)"
  if [[ -n "$legacy_pid" ]] && kill -0 "$legacy_pid" 2>/dev/null; then
    kill "$legacy_pid" 2>/dev/null || true
    echo "Stopped legacy Telegram webhook (pid=$legacy_pid)"
  fi
  rm -f "$LEGACY_PIDFILE"
fi

if curl -sf "http://127.0.0.1:${PORT}/health" >/dev/null 2>&1; then
  live_pid=""
  if command -v ss >/dev/null 2>&1; then
    live_pid="$(ss -ltnp "sport = :${PORT}" 2>/dev/null | sed -n 's/.*pid=\([0-9]*\).*/\1/p' | head -1)"
  fi
  if [[ -n "$live_pid" ]]; then
    echo "$live_pid" >"$PIDFILE"
    echo "Telegram webhook already listening pid=$live_pid port=$PORT"
    exit 0
  fi
fi

if [[ -f "$PIDFILE" ]]; then
  old="$(cat "$PIDFILE" 2>/dev/null || true)"
  if [[ -n "$old" ]] && kill -0 "$old" 2>/dev/null; then
    echo "Telegram webhook already running pid=$old port=$PORT"
    exit 0
  fi
  rm -f "$PIDFILE"
fi

PYTHON="${PYTHON_BIN:-$(command -v python3)}"
nohup "$PYTHON" "$ROOT/scripts/grafana_telegram_webhook.py" >>"$LOG" 2>&1 &
echo $! >"$PIDFILE"
sleep 0.5
if curl -sf "http://127.0.0.1:${PORT}/health" >/dev/null; then
  echo "started Telegram webhook pid=$(cat "$PIDFILE") port=$PORT log=$LOG"
else
  echo "Telegram webhook failed health check — see $LOG"
  _stop
  exit 1
fi