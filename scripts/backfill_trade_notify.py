#!/usr/bin/env python3
"""Backfill champion_trade_notify.jsonl from ledgers + soak log, then send via Telegram."""

from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional, Tuple

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from trading_bot.trade_notify import enqueue_event, format_event, resolve_events_path  # noqa: E402
from trading_bot.telegram_client import send_telegram_message, telegram_configured  # noqa: E402

LEDGER_DIR = ROOT / "logs" / "paper_status" / "ledger"
CHAMPION_LOG = ROOT / "logs" / "paper_status" / "champion_soak.log"
SOAK_EVENTS = ROOT / "logs" / "paper_status" / "soak_events.jsonl"

_GUARD_RE = re.compile(
    r"^(?P<date>\d{4}-\d{2}-\d{2}) (?P<time>\d{2}:\d{2}:\d{2}) - trading_bot\.live_signal_filters - WARNING - "
    r"\[LiveEntryGuards\] Reject (?P<symbol>\S+) (?P<side>\S+) — (?P<reason>[^\s(]+)"
    r"(?: \(strategy=(?P<strategy>[^)]+)\))?"
)
_SLOT_RE = re.compile(
    r"^(?P<date>\d{4}-\d{2}-\d{2}) (?P<time>\d{2}:\d{2}:\d{2}) - trading_bot\.execution - INFO - "
    r"Slot release closed (?P<release_id>\S+) @ (?P<price>[\d.]+) before entry on (?P<symbol>\S+)"
)


def _load_env() -> None:
    env_path = ROOT / ".env"
    if not env_path.exists():
        return
    for raw in env_path.read_text().splitlines():
        raw = raw.strip()
        if not raw or raw.startswith("#") or "=" not in raw:
            continue
        key, _, val = raw.partition("=")
        key = key.strip()
        if key and key not in os.environ:
            os.environ[key] = val.strip().strip('"').strip("'")


def _parse_day_ts(raw: str, day: str) -> Optional[datetime]:
    if not raw:
        return None
    try:
        if "T" in raw:
            dt = datetime.fromisoformat(raw.replace("Z", "+00:00"))
        else:
            dt = datetime.strptime(raw.strip()[:19], "%Y-%m-%d %H:%M:%S").replace(tzinfo=timezone.utc)
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        if dt.strftime("%Y-%m-%d") != day:
            return None
        return dt
    except (TypeError, ValueError):
        return None


def _existing_backfill_ids(path: Path) -> set[str]:
    if not path.exists():
        return set()
    seen: set[str] = set()
    for line in path.read_text().splitlines():
        line = line.strip()
        if not line:
            continue
        try:
            row = json.loads(line)
        except json.JSONDecodeError:
            continue
        payload = row.get("payload") or {}
        bid = payload.get("backfill_id")
        if bid:
            seen.add(str(bid))
    return seen


def _iter_open_events(day: str, arm: str = "champion") -> Iterable[Tuple[datetime, Dict[str, Any]]]:
    path = LEDGER_DIR / f"{arm}_open_positions.jsonl"
    if not path.exists():
        return
    for line in path.read_text().splitlines():
        line = line.strip()
        if not line:
            continue
        try:
            row = json.loads(line)
        except json.JSONDecodeError:
            continue
        if row.get("event") != "open":
            continue
        dt = _parse_day_ts(str(row.get("opened_at") or ""), day)
        if dt is None:
            continue
        pos = row.get("position") or {}
        trade = row.get("trade") or {}
        payload = {
            "backfill_id": f"open|{row.get('position_id')}|{row.get('opened_at')}",
            "position_id": row.get("position_id"),
            "symbol": pos.get("symbol") or trade.get("symbol"),
            "side": pos.get("side") or trade.get("side"),
            "size": pos.get("size") or trade.get("size"),
            "entry_price": pos.get("entry_price") or trade.get("entry_price"),
            "stop_loss": pos.get("stop_loss") or trade.get("stop_loss"),
            "take_profit": pos.get("take_profit") or trade.get("take_profit"),
            "confidence": trade.get("confidence"),
            "strategy": trade.get("strategy"),
            "regime": trade.get("regime"),
            "entry_timestamp": trade.get("entry_timestamp"),
            "deployed_notional": row.get("deployed_notional"),
        }
        yield dt, {"kind": "open", "payload": payload}


def _iter_close_events(day: str, arm: str = "champion") -> Iterable[Tuple[datetime, Dict[str, Any]]]:
    path = LEDGER_DIR / f"{arm}_closed_trades.jsonl"
    if not path.exists():
        return
    for line in path.read_text().splitlines():
        line = line.strip()
        if not line:
            continue
        try:
            row = json.loads(line)
        except json.JSONDecodeError:
            continue
        dt = _parse_day_ts(str(row.get("closed_at") or ""), day)
        if dt is None:
            continue
        payload = dict(row)
        payload["backfill_id"] = f"close|{row.get('position_id')}|{row.get('closed_at')}"
        kind = "close"
        yield dt, {"kind": kind, "payload": payload}


def _iter_cap_blocks_from_log(day: str) -> Iterable[Tuple[datetime, Dict[str, Any]]]:
    if not CHAMPION_LOG.exists():
        return
    seen: set[str] = set()
    for line in CHAMPION_LOG.read_text().splitlines():
        if not line.startswith(day):
            continue
        m = _GUARD_RE.match(line)
        if not m or "cap" not in m.group("reason").lower():
            continue
        ts = f"{m.group('date')} {m.group('time')}"
        key = f"cap|{ts}|{m.group('symbol')}|{m.group('reason')}"
        if key in seen:
            continue
        seen.add(key)
        dt = _parse_day_ts(ts, day)
        if dt is None:
            continue
        payload = {
            "backfill_id": key,
            "symbol": m.group("symbol"),
            "side": m.group("side"),
            "reason": m.group("reason"),
            "strategy": m.group("strategy"),
            "regime": {"regime": "unknown"},
            "confidence": 0.0,
        }
        yield dt, {"kind": "cap_block", "payload": payload}


def _iter_slot_releases_from_log(day: str) -> Iterable[Tuple[datetime, Dict[str, Any]]]:
    if not CHAMPION_LOG.exists():
        return
    for line in CHAMPION_LOG.read_text().splitlines():
        if not line.startswith(day):
            continue
        m = _SLOT_RE.match(line)
        if not m:
            continue
        ts = f"{m.group('date')} {m.group('time')}"
        dt = _parse_day_ts(ts, day)
        if dt is None:
            continue
        payload = {
            "backfill_id": f"slot|{ts}|{m.group('release_id')}",
            "release_position_id": m.group("release_id"),
            "release_exit_price": float(m.group("price")),
            "symbol": m.group("symbol"),
            "side": "long",
            "strategy": None,
            "regime": {"regime": "unknown"},
            "confidence": 0.0,
        }
        yield dt, {"kind": "slot_release", "payload": payload}


def _iter_slot_release_closes(day: str, arm: str = "champion") -> Iterable[Tuple[datetime, Dict[str, Any]]]:
    path = LEDGER_DIR / f"{arm}_closed_trades.jsonl"
    if not path.exists():
        return
    for line in path.read_text().splitlines():
        line = line.strip()
        if not line:
            continue
        try:
            row = json.loads(line)
        except json.JSONDecodeError:
            continue
        if row.get("exit_reason") != "slot_release":
            continue
        dt = _parse_day_ts(str(row.get("closed_at") or ""), day)
        if dt is None:
            continue
        payload = {
            "backfill_id": f"slot_close|{row.get('position_id')}|{row.get('closed_at')}",
            "release_position_id": row.get("position_id"),
            "release_exit_price": row.get("exit_price"),
            "symbol": row.get("symbol"),
            "side": row.get("side"),
            "strategy": row.get("strategy"),
            "regime": row.get("regime"),
            "confidence": row.get("confidence"),
            "release_pnl": row.get("net_pnl"),
        }
        yield dt, {"kind": "slot_release", "payload": payload}


def collect_events(day: str, arm: str = "champion") -> List[Tuple[datetime, Dict[str, Any]]]:
    events: List[Tuple[datetime, Dict[str, Any]]] = []
    for src in (
        _iter_open_events(day, arm),
        _iter_close_events(day, arm),
        _iter_cap_blocks_from_log(day),
        _iter_slot_releases_from_log(day),
        _iter_slot_release_closes(day, arm),
    ):
        events.extend(src)
    events.sort(key=lambda item: item[0])
    return events


def backfill(
    day: str,
    *,
    arm: str = "champion",
    dry_run: bool = False,
    send: bool = False,
) -> Dict[str, Any]:
    events_path = resolve_events_path(arm)
    seen = _existing_backfill_ids(events_path)
    collected = collect_events(day, arm=arm)

    queued = 0
    skipped = 0
    for dt, record in collected:
        bid = (record.get("payload") or {}).get("backfill_id")
        if bid and bid in seen:
            skipped += 1
            continue
        record["ts"] = dt.astimezone(timezone.utc).isoformat()
        record["arm"] = arm
        if dry_run:
            print(format_event(record))
            print("---")
            queued += 1
            continue
        with events_path.open("a", encoding="utf-8") as handle:
            handle.write(json.dumps(record, default=str) + "\n")
        if bid:
            seen.add(str(bid))
        queued += 1

    sent = 0
    if send and not dry_run:
        if telegram_configured():
            proc = subprocess.run(
                [sys.executable, str(ROOT / "scripts" / "champion_trade_notifier.py"), "--once"],
                cwd=ROOT,
                check=False,
                capture_output=True,
                text=True,
            )
            sent_line = [ln for ln in (proc.stdout or "").splitlines() if "sent" in ln.lower()]
            if sent_line:
                try:
                    sent = int(sent_line[-1].split()[-2])
                except (IndexError, ValueError):
                    sent = queued
            elif proc.returncode == 0:
                sent = queued
        else:
            print("[backfill] Telegram not configured — events queued only", file=sys.stderr)

    return {
        "day": day,
        "queued": queued,
        "skipped": skipped,
        "sent": sent,
        "events_file": str(events_path),
        "dry_run": dry_run,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description="Backfill trade notify events for a UTC day")
    parser.add_argument("--date", default=datetime.now(timezone.utc).strftime("%Y-%m-%d"))
    parser.add_argument("--arm", default="champion")
    parser.add_argument("--dry-run", action="store_true", help="Print formatted messages only")
    parser.add_argument("--send", action="store_true", help="Append events and run notifier --once")
    args = parser.parse_args()
    _load_env()
    summary = backfill(args.date, arm=args.arm, dry_run=args.dry_run, send=args.send)
    print(json.dumps(summary, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())