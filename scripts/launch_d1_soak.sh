#!/usr/bin/env bash
# Detached soak launcher — champion (v1 testnet) and optional sacred volume arm.
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
cd "$ROOT"
STATUS="$ROOT/logs/paper_status"
mkdir -p "$STATUS"

CHAMPION_CFG="${CHAMPION_CFG:-experiments/configs/paper_stoch_minimal_v1_bc72h_progress_soak_dynamic_guards.yaml}"
SACRED_CFG="${SACRED_CFG:-experiments/configs/max_volume.yaml}"

CHAMPION_ONLY=0
SKIP_QUALIFICATION=0
BURN_IN=0
while [[ $# -gt 0 ]]; do
  case "$1" in
    --champion-only) CHAMPION_ONLY=1 ;;
    --skip-qualification) SKIP_QUALIFICATION=1 ;;
    --burn-in) BURN_IN=1 ;;
    *) echo "Unknown arg: $1" >&2; exit 2 ;;
  esac
  shift
done

archive_stale_status() {
  local name="$1"
  python3 "$ROOT/scripts/archive_soak_status.py" --arm "$name" --reason "pre_restart" 2>/dev/null || true
}

start_one() {
  local name="$1"
  shift
  local log="$STATUS/${name}_soak.log"
  local pidfile="$STATUS/${name}.pid"
  if [[ -f "$pidfile" ]]; then
    local old
    old="$(cat "$pidfile")"
    if kill -0 "$old" 2>/dev/null; then
      echo "$name already running pid=$old"
      return 0
    fi
    archive_stale_status "$name"
  fi
  nohup "$@" >>"$log" 2>&1 &
  echo $! >"$pidfile"
  echo "started $name pid=$(cat "$pidfile") config=${*: -1}"
}

if [[ "$SKIP_QUALIFICATION" -eq 0 && "$CHAMPION_ONLY" -eq 1 ]]; then
  echo "=== soak qualification (fail-closed) ==="
  bash "$ROOT/scripts/run_soak_qualification.sh"
fi

# L1 RTHI shadow co-tags (observe-only) — does not change trade set
export RTHI_SHADOW_TAGS="${RTHI_SHADOW_TAGS:-1}"
export RTHI_OPPORTUNITIES_DIR="${RTHI_OPPORTUNITIES_DIR:-../worktrees/opportunity-perception-rthi/logs/paper_rich/champion_rthi_witness}"
export RTHI_SHADOW_WINDOW_MINUTES="${RTHI_SHADOW_WINDOW_MINUTES:-30}"

start_one champion env TRADE_NOTIFY_CAP_BLOCK="${TRADE_NOTIFY_CAP_BLOCK:-1}" \
  RTHI_SHADOW_TAGS="${RTHI_SHADOW_TAGS}" \
  RTHI_OPPORTUNITIES_DIR="${RTHI_OPPORTUNITIES_DIR}" \
  RTHI_SHADOW_WINDOW_MINUTES="${RTHI_SHADOW_WINDOW_MINUTES}" \
  python3 main.py --config "$CHAMPION_CFG"

if [[ "$CHAMPION_ONLY" -eq 0 ]]; then
  start_one sacred env PAPER_SOAK_ARM=sacred python3 main.py --config "$SACRED_CFG"
fi

if [[ "$BURN_IN" -eq 1 ]]; then
  echo "burn-in mode: champion auto-restart disabled via set_champion_burn_in.py (run separately if needed)"
fi

if [[ ! -f "$STATUS/watchdog_loop.pid" ]] || ! kill -0 "$(cat "$STATUS/watchdog_loop.pid")" 2>/dev/null; then
  WD_FLAGS="--expect-running --max-age-seconds 180"
  if [[ "$CHAMPION_ONLY" -eq 1 ]]; then
    WD_FLAGS="$WD_FLAGS --champion-only"
  fi
  nohup bash -c '
    while true; do
      echo "=== $(date -u +%Y-%m-%dT%H:%M:%SZ) watchdog ===" >> "'"$STATUS"'/watchdog_loop.log"
      python3 "'"$ROOT"'/scripts/paper_soak_watchdog.py" '"$WD_FLAGS"' \
        >> "'"$STATUS"'/watchdog_loop.log" 2>&1
      echo "exit=$?" >> "'"$STATUS"'/watchdog_loop.log"
      sleep 300
    done
  ' >>"$STATUS/watchdog_nohup.log" 2>&1 &
  echo $! >"$STATUS/watchdog_loop.pid"
  echo "started watchdog pid=$(cat "$STATUS/watchdog_loop.pid")"
else
  echo "watchdog already running pid=$(cat "$STATUS/watchdog_loop.pid")"
fi

if [[ "${START_METRICS_EXPORTER:-1}" != "0" ]]; then
  bash "$ROOT/scripts/launch_metrics_exporter.sh" || echo "metrics exporter launch skipped (non-fatal)" >&2
fi
