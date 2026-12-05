#!/usr/bin/env python3
"""Relay Grafana alerting webhooks to Twilio SMS (UK +44 and other E.164 numbers).

Grafana has no native SMS/MMS contact type. Point a Webhook contact point at this
service; it formats firing/resolved alerts into a short SMS body.

Required env:
  TWILIO_ACCOUNT_SID
  TWILIO_AUTH_TOKEN
  TWILIO_FROM_NUMBER   # E.164, e.g. +447... or a Twilio UK sender
  TWILIO_TO_NUMBER     # E.164 UK mobile, e.g. +447700900123

Optional:
  TWILIO_SMS_WEBHOOK_PORT (default 9109)
  TWILIO_SMS_WEBHOOK_TOKEN — if set, require Authorization: Bearer <token>
"""

from __future__ import annotations

import json
import os
import sys
from http.server import BaseHTTPRequestHandler, HTTPServer
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import Request, urlopen

PORT = int(os.environ.get("TWILIO_SMS_WEBHOOK_PORT", "9109"))
TOKEN = os.environ.get("TWILIO_SMS_WEBHOOK_TOKEN", "").strip()


def _required(name: str) -> str:
    value = os.environ.get(name, "").strip()
    if not value:
        raise SystemExit(f"Missing required env var: {name}")
    return value


def _format_grafana_payload(payload: dict) -> str:
    status = payload.get("status", "firing")
    alerts = payload.get("alerts") or []
    lines: list[str] = []
    if status == "resolved":
        lines.append("Grafana: RESOLVED")
    else:
        lines.append("Grafana: FIRING")
    for alert in alerts[:3]:
        labels = alert.get("labels") or {}
        name = labels.get("alertname") or labels.get("__alert_rule_title__") or "alert"
        summary = (alert.get("annotations") or {}).get("summary") or ""
        line = name if not summary else f"{name}: {summary}"
        lines.append(line[:120])
    if len(alerts) > 3:
        lines.append(f"+{len(alerts) - 3} more")
    body = "\n".join(lines)
    return body[:1500]


def send_twilio_sms(body: str) -> None:
    sid = _required("TWILIO_ACCOUNT_SID")
    token = _required("TWILIO_AUTH_TOKEN")
    from_num = _required("TWILIO_FROM_NUMBER")
    to_num = _required("TWILIO_TO_NUMBER")
    url = f"https://api.twilio.com/2010-04-01/Accounts/{sid}/Messages.json"
    data = urlencode({"From": from_num, "To": to_num, "Body": body}).encode()
    req = Request(url, data=data, method="POST")
    import base64

    auth = base64.b64encode(f"{sid}:{token}".encode()).decode()
    req.add_header("Authorization", f"Basic {auth}")
    req.add_header("Content-Type", "application/x-www-form-urlencoded")
    try:
        with urlopen(req, timeout=30) as resp:
            resp.read()
    except HTTPError as exc:
        detail = exc.read().decode(errors="replace")
        raise RuntimeError(f"Twilio HTTP {exc.code}: {detail}") from exc
    except URLError as exc:
        raise RuntimeError(f"Twilio request failed: {exc}") from exc


class Handler(BaseHTTPRequestHandler):
    def log_message(self, fmt: str, *args) -> None:
        sys.stderr.write(f"[twilio-sms] {self.address_string()} - {fmt % args}\n")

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
            body = _format_grafana_payload(payload)
            send_twilio_sms(body)
        except Exception as exc:  # noqa: BLE001 — webhook must return status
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
    print(f"Grafana → Twilio SMS webhook listening on :{PORT}", flush=True)
    server.serve_forever()


if __name__ == "__main__":
    main()