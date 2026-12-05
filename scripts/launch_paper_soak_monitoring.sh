#!/usr/bin/env bash
# Start/stop paper soak monitoring sidecars: Prometheus exporter + Telegram alerts.
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"

export PYTHON_BIN="$("$ROOT/scripts/resolve_python.sh")"
export PATH="$(dirname "$PYTHON_BIN"):$PATH"

METRICS="$ROOT/scripts/launch_metrics_exporter.sh"
TELEGRAM="$ROOT/scripts/launch_telegram_alert_webhook.sh"
TRADE_NOTIFY="$ROOT/scripts/launch_trade_notifier.sh"

_usage() {
  cat <<EOF
Usage: $(basename "$0") [start|stop|restart|status]

  start    — metrics (:9101) + Grafana Telegram (:9108) + trade notifier sidecar
  stop     — stop both
  restart  — restart both
  status   — health of both

Logs:
  logs/paper_status/metrics_exporter.log
  logs/paper_status/telegram_alert_webhook.log
  logs/paper_status/champion_trade_notifier.log

Boot autostart:
  ./scripts/install_paper_soak_monitoring_service.sh
EOF
}

_cmd="${1:-start}"
case "$_cmd" in
  start)
    "$METRICS" start
    "$TELEGRAM" start || true
    "$TRADE_NOTIFY" start || true
    sleep 1
    echo "---"
    "$0" status || true
    ;;
  stop)
    "$TRADE_NOTIFY" stop || true
    "$TELEGRAM" stop || true
    "$METRICS" stop
    sleep 1
    ;;
  restart)
    "$0" stop
    sleep 1
    "$0" start
    ;;
  status)
    ok=0
    "$METRICS" status || ok=1
    "$TELEGRAM" status || ok=1
    "$TRADE_NOTIFY" status || ok=1
    exit "$ok"
    ;;
  -h|--help|help)
    _usage
    ;;
  *)
    echo "Unknown command: $_cmd" >&2
    _usage >&2
    exit 2
    ;;
esac