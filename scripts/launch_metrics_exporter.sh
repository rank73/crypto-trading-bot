#!/usr/bin/env bash
# Sidecar Prometheus exporter for paper soak status JSON (no champion restart needed).
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
cd "$ROOT"

STATUS="$ROOT/logs/paper_status"
mkdir -p "$STATUS"

PIDFILE="$STATUS/metrics_exporter.pid"
LOG="$STATUS/metrics_exporter.log"
PORT="${METRICS_PORT:-9101}"
CHAMPION_STATUS="${PAPER_STATUS_FILE:-$STATUS/champion_status.json}"
INCLUDE_SACRED="${METRICS_INCLUDE_SACRED:-1}"

_stop() {
  if [[ -f "$PIDFILE" ]]; then
    local pid
    pid="$(cat "$PIDFILE" 2>/dev/null || true)"
    if [[ -n "$pid" ]] && kill -0 "$pid" 2>/dev/null; then
      kill "$pid" 2>/dev/null || true
      echo "Stopped metrics exporter (pid=$pid)"
    fi
    rm -f "$PIDFILE"
  fi
}

_status() {
  if [[ -f "$PIDFILE" ]]; then
    local pid
    pid="$(cat "$PIDFILE" 2>/dev/null || true)"
    if [[ -n "$pid" ]] && kill -0 "$pid" 2>/dev/null; then
      echo "metrics exporter running pid=$pid port=$PORT"
      curl -fsS "http://127.0.0.1:${PORT}/metrics" | head -5 || true
      return 0
    fi
  fi
  echo "metrics exporter not running"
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
    ;;
  *)
    ;;
esac

if [[ "${1:-start}" == "--stop" || "${1:-start}" == "stop" || "${1:-start}" == "--status" || "${1:-start}" == "status" ]]; then
  exit 0
fi

if [[ -f "$PIDFILE" ]]; then
  old="$(cat "$PIDFILE" 2>/dev/null || true)"
  if [[ -n "$old" ]] && kill -0 "$old" 2>/dev/null; then
    echo "metrics exporter already running pid=$old port=$PORT"
    exit 0
  fi
  rm -f "$PIDFILE"
fi

ARGS=(
  --champion-status "$CHAMPION_STATUS"
  --port "$PORT"
)
if [[ "$INCLUDE_SACRED" == "1" || "$INCLUDE_SACRED" == "true" || "$INCLUDE_SACRED" == "yes" ]]; then
  ARGS+=(--include-sacred)
fi

PYTHON="${PYTHON_BIN:-$(command -v python3)}"
nohup "$PYTHON" "$ROOT/scripts/champion_prometheus_exporter.py" "${ARGS[@]}" >>"$LOG" 2>&1 &
echo $! >"$PIDFILE"
ready=0
for _ in $(seq 1 20); do
  if curl -sf "http://127.0.0.1:${PORT}/metrics" >/dev/null; then
    ready=1
    break
  fi
  sleep 0.5
done
if [[ "$ready" == "1" ]]; then
  echo "started metrics exporter pid=$(cat "$PIDFILE") port=$PORT log=$LOG"
else
  echo "metrics exporter started but health check failed — see $LOG"
  exit 1
fi