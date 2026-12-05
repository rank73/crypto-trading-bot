#!/usr/bin/env bash
# Print TELEGRAM_CHAT_ID after you have tapped Start on your bot in Telegram.
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
if [[ -f "$ROOT/.env" ]]; then
  set -a
  # shellcheck disable=SC1091
  source "$ROOT/.env"
  set +a
fi

: "${TELEGRAM_BOT_TOKEN:?Set TELEGRAM_BOT_TOKEN in .env}"

resp="$(curl -sf "https://api.telegram.org/bot${TELEGRAM_BOT_TOKEN}/getUpdates")"
chat_id="$(python3 - <<'PY' "$resp"
import json, sys
data = json.loads(sys.argv[1])
ids = []
for item in data.get("result", []):
    msg = item.get("message") or item.get("edited_message") or {}
    chat = msg.get("chat") or {}
    cid = chat.get("id")
    if cid is not None:
        ids.append(int(cid))
if not ids:
    sys.exit(1)
print(ids[-1])
PY
)"

echo "TELEGRAM_CHAT_ID=$chat_id"
if grep -q '^TELEGRAM_CHAT_ID=' "$ROOT/.env" 2>/dev/null; then
  sed -i "s/^TELEGRAM_CHAT_ID=.*/TELEGRAM_CHAT_ID=${chat_id}/" "$ROOT/.env"
  echo "Updated $ROOT/.env"
fi