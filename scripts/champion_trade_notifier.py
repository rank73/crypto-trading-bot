#!/usr/bin/env python3
"""Tail champion_trade_notify.jsonl and relay events to Telegram."""

from __future__ import annotations

import argparse
import json
import os
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from trading_bot.telegram_client import send_telegram_message, telegram_configured  # noqa: E402
from trading_bot.trade_notify import (  # noqa: E402
    cap_block_notify_enabled,
    format_event,
    resolve_events_path,
)


def _load_state(path: Path) -> dict:
    if not path.exists():
        return {"offset": 0}
    try:
        data = json.loads(path.read_text())
        return data if isinstance(data, dict) else {"offset": 0}
    except (json.JSONDecodeError, OSError):
        return {"offset": 0}


def _save_state(path: Path, state: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(state))
    tmp.replace(path)


def _process_new_lines(events_path: Path, state_path: Path, *, once: bool = False) -> int:
    state = _load_state(state_path)
    offset = int(state.get("offset") or 0)
    if not events_path.exists():
        return 0

    sent = 0
    with events_path.open("r", encoding="utf-8") as handle:
        handle.seek(offset)
        while True:
            line_start = handle.tell()
            line = handle.readline()
            if not line:
                break
            stripped = line.strip()
            if not stripped:
                offset = handle.tell()
                continue
            try:
                record = json.loads(stripped)
            except json.JSONDecodeError:
                offset = handle.tell()
                continue
            if not telegram_configured():
                offset = handle.tell()
                continue
            kind = str(record.get("kind") or "")
            if kind == "cap_block" and not cap_block_notify_enabled():
                offset = handle.tell()
                continue
            try:
                send_telegram_message(format_event(record))
                sent += 1
                offset = handle.tell()
            except Exception as exc:  # noqa: BLE001
                print(f"[trade-notify] send failed: {exc}", file=sys.stderr, flush=True)
                offset = line_start
                break

    state["offset"] = max(0, offset)
    state["updated_at"] = time.time()
    _save_state(state_path, state)
    return sent


def main() -> int:
    parser = argparse.ArgumentParser(description="Champion trade Telegram notifier")
    parser.add_argument("--arm", default="champion")
    parser.add_argument("--poll", type=float, default=2.0, help="Poll interval seconds")
    parser.add_argument("--once", action="store_true", help="Process backlog and exit")
    parser.add_argument(
        "--state-file",
        default="",
        help="Offset state file (default: logs/paper_status/champion_trade_notifier.state.json)",
    )
    args = parser.parse_args()

    if Path(ROOT / ".env").exists():
        for raw in (ROOT / ".env").read_text().splitlines():
            raw = raw.strip()
            if not raw or raw.startswith("#") or "=" not in raw:
                continue
            key, _, val = raw.partition("=")
            key = key.strip()
            if key and key not in os.environ:
                os.environ[key] = val.strip().strip('"').strip("'")

    events_path = resolve_events_path(args.arm)
    if args.state_file:
        state_path = Path(args.state_file)
    else:
        state_path = ROOT / "logs" / "paper_status" / f"{args.arm}_trade_notifier.state.json"

    if not telegram_configured():
        print(
            "[trade-notify] TELEGRAM_BOT_TOKEN / TELEGRAM_CHAT_ID not set — tailing only",
            flush=True,
        )

    print(f"[trade-notify] events={events_path} state={state_path}", flush=True)

    if args.once:
        n = _process_new_lines(events_path, state_path, once=True)
        print(f"[trade-notify] sent {n} message(s)", flush=True)
        return 0

    while True:
        _process_new_lines(events_path, state_path)
        time.sleep(max(0.5, float(args.poll)))


if __name__ == "__main__":
    raise SystemExit(main())