#!/usr/bin/env python3
"""Incremental champion soak error sweep — logs new ERROR/CRITICAL lines."""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_DIR = ROOT / "logs" / "paper_status"
CHAMPION_LOG = DEFAULT_DIR / "champion_soak.log"
CHAMPION_STATUS = DEFAULT_DIR / "champion_status.json"
SACRED_LOG = DEFAULT_DIR / "sacred_soak.log"
SACRED_STATUS = DEFAULT_DIR / "sacred_status.json"
STATE_FILE = DEFAULT_DIR / "watchdog_state.json"
EVENTS_FILE = DEFAULT_DIR / "soak_events.jsonl"
ERROR_LOG = DEFAULT_DIR / "champion_errors.jsonl"
SACRED_ERROR_LOG = DEFAULT_DIR / "sacred_errors.jsonl"

# Order matters: critical patterns before generic error.
LINE_RULES: Tuple[Tuple[str, str, re.Pattern[str]], ...] = (
    ("critical", "halt", re.compile(r" - CRITICAL - ")),
    ("error", "error", re.compile(r" - ERROR - ")),
    ("traceback", "error", re.compile(r"^Traceback \(most recent call last\)")),
    ("daily_loss", "halt", re.compile(r"DAILY LOSS CIRCUIT BREAKER")),
    ("engine_stopped", "halt", re.compile(r"TradeEngine stopped")),
    ("stale_purge", "warning", re.compile(r"\[Startup\] Purging stale ledger open")),
    ("daily_start_reset", "warning", re.compile(r"Resetting inflated daily_start_balance")),
    ("heartbeat", "warning", re.compile(r"HEARTBEAT TIMEOUT")),
)

MAX_FINGERPRINTS = 500


def _parse_ts(iso: str) -> Optional[datetime]:
    try:
        return datetime.fromisoformat(str(iso).replace("Z", "+00:00"))
    except ValueError:
        return None


def _load_json(path: Path) -> dict:
    if not path.exists():
        return {}
    try:
        return json.loads(path.read_text())
    except json.JSONDecodeError:
        return {}


def _save_state(state: dict) -> None:
    STATE_FILE.parent.mkdir(parents=True, exist_ok=True)
    STATE_FILE.write_text(json.dumps(state, indent=2))


def _append_event(
    event_type: str,
    message: str,
    *,
    extra: Optional[dict] = None,
    source: str = "champion_error_sweep",
) -> None:
    EVENTS_FILE.parent.mkdir(parents=True, exist_ok=True)
    record: Dict[str, Any] = {
        "ts": datetime.now(timezone.utc).isoformat(),
        "type": event_type,
        "message": message,
        "source": source,
    }
    if extra:
        record.update(extra)
    with EVENTS_FILE.open("a") as handle:
        handle.write(json.dumps(record) + "\n")


def _read_log_tail(path: Path, offset: int) -> Tuple[str, int]:
    if not path.exists():
        return "", offset
    size = path.stat().st_size
    if size < offset:
        offset = 0
    with path.open("r", errors="replace") as handle:
        handle.seek(offset)
        return handle.read(), size


def _line_timestamp(line: str) -> Optional[str]:
    match = re.match(r"^(\d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2})", line)
    if match:
        return match.group(1)
    return None


def _fingerprint(line: str) -> str:
    normalized = re.sub(r"\s+", " ", line.strip())
    return hashlib.sha256(normalized.encode("utf-8")).hexdigest()[:16]


def _classify_line(line: str) -> Optional[Tuple[str, str, str]]:
    stripped = line.strip()
    if not stripped:
        return None
    for rule_id, severity, pattern in LINE_RULES:
        if pattern.search(stripped):
            return rule_id, severity, stripped
    return None


def sweep_errors(
    *,
    log_path: Path = CHAMPION_LOG,
    status_path: Path = CHAMPION_STATUS,
    error_log_path: Path = ERROR_LOG,
    events_path: Path = EVENTS_FILE,
    state: Optional[dict] = None,
    offset_key: str = "champion_error_log_offset",
    fingerprint_key: str = "champion_error_fingerprints",
    since_soak_start: bool = True,
    append_events: bool = True,
    source: str = "champion_error_sweep",
) -> Dict[str, Any]:
    """
    Scan new champion log bytes since last offset; append unseen matches to error log.

    Returns summary dict with counts and new records.
    """
    if state is None:
        state = _load_json(STATE_FILE)
    raw_offset = state.get(offset_key)
    if raw_offset is None:
        raw_offset = state.get("champion_log_offset", 0)
    offset = int(raw_offset or 0)
    text, new_offset = _read_log_tail(log_path, offset)
    state[offset_key] = new_offset

    status = _load_json(status_path)
    soak_started = status.get("soak_started_at")
    soak_started_dt = _parse_ts(soak_started) if soak_started else None

    seen = set(state.get(fingerprint_key) or [])
    new_records: List[Dict[str, Any]] = []

    for raw_line in text.splitlines():
        classified = _classify_line(raw_line)
        if classified is None:
            continue
        rule_id, severity, line = classified

        if since_soak_start and soak_started_dt is not None:
            line_ts = _line_timestamp(line)
            if line_ts:
                try:
                    line_dt = datetime.strptime(line_ts, "%Y-%m-%d %H:%M:%S").replace(
                        tzinfo=timezone.utc
                    )
                    if line_dt < soak_started_dt:
                        continue
                except ValueError:
                    pass

        fp = _fingerprint(line)
        if fp in seen:
            continue
        seen.add(fp)
        record = {
            "ts": datetime.now(timezone.utc).isoformat(),
            "log_ts": _line_timestamp(line),
            "severity": severity,
            "rule": rule_id,
            "line": line,
            "soak_started_at": soak_started,
            "source": source,
        }
        new_records.append(record)

    if new_records:
        error_log_path.parent.mkdir(parents=True, exist_ok=True)
        with error_log_path.open("a") as handle:
            for record in new_records:
                handle.write(json.dumps(record) + "\n")
                if append_events:
                    event_type = (
                        "error" if record["severity"] in {"error", "halt"} else "warning"
                    )
                    _append_event(
                        event_type,
                        record["line"],
                        extra={
                            "rule": record["rule"],
                            "log_ts": record.get("log_ts"),
                            "severity": record["severity"],
                        },
                        source=source,
                    )

    if len(seen) > MAX_FINGERPRINTS:
        seen = set(list(seen)[-MAX_FINGERPRINTS:])
    state[fingerprint_key] = sorted(seen)

    summary = {
        "scanned_bytes": len(text.encode("utf-8", errors="replace")),
        "offset": new_offset,
        "new_errors": sum(1 for r in new_records if r["severity"] in {"error", "halt"}),
        "new_warnings": sum(1 for r in new_records if r["severity"] == "warning"),
        "records": new_records,
        "error_log": str(error_log_path),
        "soak_started_at": soak_started,
    }
    return summary


def sweep_sacred_errors(
    *,
    log_path: Path = SACRED_LOG,
    status_path: Path = SACRED_STATUS,
    error_log_path: Path = SACRED_ERROR_LOG,
    state: Optional[dict] = None,
    since_soak_start: bool = True,
    append_events: bool = True,
) -> Dict[str, Any]:
    """Scan sacred soak log for new errors (same rules as champion sweep)."""
    return sweep_errors(
        log_path=log_path,
        status_path=status_path,
        error_log_path=error_log_path,
        state=state,
        offset_key="sacred_error_log_offset",
        fingerprint_key="sacred_error_fingerprints",
        since_soak_start=since_soak_start,
        append_events=append_events,
        source="sacred_error_sweep",
    )


def run_sweep(*, persist_state: bool = True) -> Dict[str, Any]:
    state = _load_json(STATE_FILE)
    summary = sweep_errors(state=state)
    if persist_state:
        _save_state(state)
    return summary


def run_sacred_sweep(*, persist_state: bool = True) -> Dict[str, Any]:
    state = _load_json(STATE_FILE)
    summary = sweep_sacred_errors(state=state)
    if persist_state:
        _save_state(state)
    return summary


def main() -> int:
    parser = argparse.ArgumentParser(description="Sweep champion soak log for errors")
    parser.add_argument("--log", default=str(CHAMPION_LOG))
    parser.add_argument("--status", default=str(CHAMPION_STATUS))
    parser.add_argument("--json-only", action="store_true")
    parser.add_argument(
        "--full-rescan",
        action="store_true",
        help="Reset offset and rescan entire log (still dedupes fingerprints)",
    )
    args = parser.parse_args()

    state = _load_json(STATE_FILE)
    if args.full_rescan:
        state.pop("champion_error_log_offset", None)

    summary = sweep_errors(
        log_path=Path(args.log),
        status_path=Path(args.status),
        state=state,
    )
    _save_state(state)

    if args.json_only:
        payload = {k: v for k, v in summary.items() if k != "records"}
        payload["record_count"] = len(summary.get("records") or [])
        print(json.dumps(payload, indent=2))
    else:
        n_err = summary["new_errors"]
        n_warn = summary["new_warnings"]
        if n_err or n_warn:
            print(f"LOGGED: {n_err} error(s), {n_warn} warning(s) -> {ERROR_LOG}")
            for rec in summary.get("records") or []:
                print(f"  [{rec['severity']}] {rec.get('log_ts') or '?'} {rec['line'][:160]}")
        else:
            print("OK: no new errors since last sweep")

    return 1 if summary.get("new_errors") else 0


if __name__ == "__main__":
    raise SystemExit(main())