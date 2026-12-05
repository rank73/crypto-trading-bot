#!/usr/bin/env bash
# Install daily soak rollup cron (08:00 UTC). Idempotent.
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
LINE="0 8 * * * cd ${ROOT} && bash scripts/paper_soak_daily_cron.sh >> logs/paper_status/daily/cron.log 2>&1"
MARKER="# crypto-trading-bot soak daily"

existing="$(crontab -l 2>/dev/null || true)"
if echo "$existing" | grep -qF "paper_soak_daily_cron.sh"; then
  echo "Soak crontab already installed"
  exit 0
fi

{
  echo "$existing"
  echo "$MARKER"
  echo "$LINE"
} | crontab -
echo "Installed: $LINE"