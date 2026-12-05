#!/usr/bin/env python3
"""Relay Grafana alerting webhooks to a Telegram chat via Bot API.

Setup (one-time, on your phone):
  1. Install Telegram and create an account.
  2. In Telegram, open @BotFather → /newbot → follow prompts → copy the bot token.
  3. Start a chat with your new bot (tap Start).
  4. Discover your chat id:
       curl "https://api.telegram.org/bot<TOKEN>/getUpdates"
     Look for "chat":{"id":123456789} — that number is TELEGRAM_CHAT_ID.

Required env:
  TELEGRAM_BOT_TOKEN
  TELEGRAM_CHAT_ID

Optional:
  TELEGRAM_WEBHOOK_PORT (default 9108)
  TELEGRAM_WEBHOOK_TOKEN — if set, require Authorization: Bearer <token>
"""

from __future__ import annotations

import json
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
from http.server import BaseHTTPRequestHandler, HTTPServer
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import Request, urlopen

PORT = int(os.environ.get("TELEGRAM_WEBHOOK_PORT", "9108"))
TOKEN = os.environ.get("TELEGRAM_WEBHOOK_TOKEN", "").strip()


def _required(name: str) -> str:
    value = os.environ.get(name, "").strip()
    if not value:
        raise SystemExit(f"Missing required env var: {name}")
    return value


def _format_grafana_payload(payload: dict) -> str:
    status = payload.get("status", "firing")
    alerts = payload.get("alerts") or []
    icon = "🔴" if status == "firing" else "✅"
    lines: list[str] = [f"{icon} Grafana: {status.upper()}"]
    for alert in alerts[:5]:
        labels = alert.get("labels") or {}
        name = labels.get("alertname") or labels.get("__alert_rule_title__") or "alert"
        severity = labels.get("severity", "")
        summary = (alert.get("annotations") or {}).get("summary") or ""
        desc = (alert.get("annotations") or {}).get("description") or ""
        prefix = f"[{severity}] " if severity else ""
        detail = summary or desc or name
        lines.append(f"• {prefix}{detail}")
    if len(alerts) > 5:
        lines.append(f"… +{len(alerts) - 5} more")
    return "\n".join(lines)[:4000]


def send_telegram_message(text: str) -> None:
    from trading_bot.telegram_client import send_telegram_message as _send

    _required("TELEGRAM_BOT_TOKEN")
    _required("TELEGRAM_CHAT_ID")
    _send(text)


class Handler(BaseHTTPRequestHandler):
    def log_message(self, fmt: str, *args) -> None:
        sys.stderr.write(f"[telegram] {self.address_string()} - {fmt % args}\n")

    def _auth_ok(self) -> bool:
        if not TOKEN:
            return True
        header = self.headers.get("Authorization", "")
        return header == f"Bearer {TOKEN}"

    def do_POST(self) -> None:
        if not self._auth_ok():
            self.send_response(401)
            self.end_headers()
            return
        length = int(self.headers.get("Content-Length", "0"))
        raw = self.rfile.read(length)
        try:
            payload = json.loads(raw.decode() or "{}")
        except json.JSONDecodeError:
            self.send_response(400)
            self.end_headers()
            self.wfile.write(b"invalid json")
            return
        try:
            send_telegram_message(_format_grafana_payload(payload))
        except Exception as exc:  # noqa: BLE001
            self.send_response(502)
            self.end_headers()
            self.wfile.write(str(exc).encode())
            return
        self.send_response(200)
        self.end_headers()
        self.wfile.write(b"ok")

    def do_GET(self) -> None:
        if self.path.rstrip("/") == "/health":
            self.send_response(200)
            self.end_headers()
            self.wfile.write(b"ok")
            return
        self.send_response(404)
        self.end_headers()


def main() -> None:
    server = HTTPServer(("0.0.0.0", PORT), Handler)
    print(f"Grafana → Telegram webhook listening on :{PORT}", flush=True)
    server.serve_forever()


if __name__ == "__main__":
    main()