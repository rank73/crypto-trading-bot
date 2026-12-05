#!/usr/bin/env bash
# Install user systemd unit for paper soak monitoring autostart on boot.
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
UNIT_NAME="paper-soak-monitoring.service"
SRC="$ROOT/monitoring/systemd/$UNIT_NAME"
DEST="${XDG_CONFIG_HOME:-$HOME/.config}/systemd/user/$UNIT_NAME"

if [[ ! -f "$SRC" ]]; then
  echo "Missing $SRC" >&2
  exit 1
fi

mkdir -p "$(dirname "$DEST")"
# udisks may mount the LUKS volume as data-mount, data-mount, data-mount, …
# Always rewrite any of those roots to the current checkout path.
sed -E "s|<local-data-dir>[0-9]*/projects/crypto-trading-bot-clean|$ROOT|g" "$SRC" >"$DEST"

systemctl --user daemon-reload
systemctl --user enable "$UNIT_NAME"
systemctl --user restart "$UNIT_NAME" || systemctl --user start "$UNIT_NAME"

echo "Installed $DEST"
echo "Enabled user service: $UNIT_NAME"
echo ""
systemctl --user status "$UNIT_NAME" --no-pager || true
echo ""
echo "User services run at login by default. For boot without login:"
echo "  sudo loginctl enable-linger $USER"