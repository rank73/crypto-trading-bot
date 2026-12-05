#!/usr/bin/env python3
"""Backfill champion_inconsistencies.jsonl from paper_signals since soak start (RC-L6).

Scans paper_signals_*.jsonl from champion soak_started_at, runs inconsistency
rules, and appends only missing records (dedupe by signal_ts + code fingerprint).
"""

from __future__ import annotations

import argparse
import json
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional, Set, Tuple

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from scripts.watch_champion_inconsistencies import (  # noqa: E402
    CHAMPION_STATUS,
    DEFAULT_LOG,
    DEFAULT_SIGNALS_DIR,
    InconsistencyWatcher,
    _load_status,
    _parse_ts,
    _record_from_json,
)

DEFAULT_SINCE = "soak"


def _fingerprint(signal_ts: Any, code: str) -> str:
    return f"{signal_ts}|{code}"


def _load_existing_fingerprints(log_path: Path) -> Set[str]:
    fps: Set[str] = set()
    if not log_path.exists():
        return fps
    for line in log_path.read_text().splitlines():
        line = line.strip()
        if not line:
            continue
        try:
            rec = json.loads(line)
        except json.JSONDecodeError:
            continue
        fp = _fingerprint(rec.get("signal_ts"), str(rec.get("code") or ""))
        if rec.get("signal_ts") and rec.get("code"):
            fps.add(fp)
    return fps


def _since_dt(since: str) -> Optional[datetime]:
    if since == DEFAULT_SINCE:
        st = _load_status()
        raw = st.get("soak_started_at")
        return _parse_ts(raw)
    return _parse_ts(since)


def _iter_signal_files() -> Iterable[Path]:
    if not DEFAULT_SIGNALS_DIR.exists():
        return
    for path in sorted(DEFAULT_SIGNALS_DIR.glob("paper_signals_*.jsonl")):
        yield path


def _record_since_ok(rec: Dict[str, Any], since: Optional[datetime]) -> bool:
    if since is None:
        return True
    ts = _parse_ts(rec.get("event_time") or rec.get("timestamp"))
    if ts is None:
        return True
    if ts.tzinfo is None:
        ts = ts.replace(tzinfo=timezone.utc)
    return ts >= since


class BackfillWatcher(InconsistencyWatcher):
    def __init__(self, *, log_path: Path, existing_fps: Set[str]) -> None:
        super().__init__(log_path=log_path)
        self.existing_fps = existing_fps
        self.added = 0
        self.skipped = 0

    def _emit(
        self,
        code: str,
        severity: str,
        message: str,
        record: Dict[str, Any],
        extra: Optional[Dict[str, Any]] = None,
    ) -> None:
        fp = _fingerprint(record.get("ts"), code)
        if fp in self.existing_fps:
            self.skipped += 1
            return
        super()._emit(code, severity, message, record, extra=extra)
        self.existing_fps.add(fp)
        self.added += 1


def run_backfill(
    *,
    since: str,
    log_path: Path,
    dry_run: bool = False,
) -> Dict[str, Any]:
    since_dt = _since_dt(since)
    existing_fps = _load_existing_fingerprints(log_path)
    initial_fp_count = len(existing_fps)
    watcher = BackfillWatcher(log_path=log_path, existing_fps=existing_fps)

    scanned = 0
    files_scanned: List[str] = []
    for path in _iter_signal_files():
        for line in path.read_text().splitlines():
            line = line.strip()
            if not line:
                continue
            try:
                raw = json.loads(line)
            except json.JSONDecodeError:
                continue
            if not _record_since_ok(raw, since_dt):
                continue
            scanned += 1
            if not dry_run:
                watcher.check(_record_from_json(raw))
        files_scanned.append(path.name)

    if not dry_run:
        watcher.check_status_book()

    return {
        "since": since_dt.isoformat() if since_dt else None,
        "files_scanned": files_scanned,
        "signals_scanned": scanned,
        "existing_fingerprints": initial_fp_count,
        "added": watcher.added,
        "skipped_duplicates": watcher.skipped,
        "dry_run": dry_run,
        "log_path": str(log_path),
    }


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Backfill champion inconsistency records from paper_signals jsonl"
    )
    parser.add_argument(
        "--since",
        default=DEFAULT_SINCE,
        help="ISO timestamp or 'soak' (default: soak_started_at from champion_status)",
    )
    parser.add_argument("--log", default=str(DEFAULT_LOG), help="Output jsonl path")
    parser.add_argument("--dry-run", action="store_true", help="Scan only; do not write")
    args = parser.parse_args()

    summary = run_backfill(since=args.since, log_path=Path(args.log), dry_run=args.dry_run)
    print(json.dumps(summary, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())