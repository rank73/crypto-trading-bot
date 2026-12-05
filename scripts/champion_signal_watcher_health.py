#!/usr/bin/env python3
"""Health check for champion signal watcher (RC-L1).

Validates:
  - pid alive (from pidfile)
  - meta watched_file matches expected daily signals path
  - human log mtime fresh when soak is active and signals are recent

Exit 0 = healthy, 1 = unhealthy. Prints JSON summary to stdout.
"""

from __future__ import annotations

import argparse
import json
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from trading_bot.champion_signals_paths import expected_signals_path  # noqa: E402

PIDFILE = ROOT / "logs" / "paper_status" / "champion_signal_watcher.pid"
META_PATH = ROOT / "logs" / "paper_status" / "champion_signal_watcher.meta.json"
HUMAN_LOG = ROOT / "logs" / "paper_status" / "champion_signals_human.log"
CHAMPION_STATUS = ROOT / "logs" / "paper_status" / "champion_status.json"

FRESHNESS_WINDOW_S = 30 * 60


def _utc_now() -> datetime:
    return datetime.now(timezone.utc)


def _parse_ts(raw: Optional[str]) -> Optional[datetime]:
    if not raw:
        return None
    try:
        return datetime.fromisoformat(str(raw).replace("Z", "+00:00"))
    except ValueError:
        return None


def _expected_signals_path() -> Path:
    return expected_signals_path(ROOT)


def _pid_alive(pid: int) -> bool:
    try:
        import os

        os.kill(pid, 0)
        return True
    except OSError:
        return False


def _load_meta() -> Dict[str, Any]:
    if not META_PATH.exists():
        return {}
    try:
        return json.loads(META_PATH.read_text())
    except json.JSONDecodeError:
        return {}


def _load_status() -> Dict[str, Any]:
    if not CHAMPION_STATUS.exists():
        return {}
    try:
        return json.loads(CHAMPION_STATUS.read_text())
    except json.JSONDecodeError:
        return {}


def _mtime_age_s(path: Path) -> Optional[float]:
    if not path.exists():
        return None
    return (_utc_now().timestamp() - path.stat().st_mtime)


def _soak_active(status: Dict[str, Any]) -> bool:
    pid = status.get("process_pid")
    if pid is None:
        return False
    if not _pid_alive(int(pid)):
        return False
    written = _parse_ts(status.get("written_at"))
    if written is None:
        return False
    return (_utc_now() - written).total_seconds() < FRESHNESS_WINDOW_S * 2


def _signals_recent(signals_path: Path) -> bool:
    if not signals_path.exists():
        return False
    age = _mtime_age_s(signals_path)
    if age is not None and age <= FRESHNESS_WINDOW_S:
        return True
    try:
        last_line = ""
        for line in signals_path.read_text().splitlines():
            if line.strip():
                last_line = line
        if not last_line:
            return False
        rec = json.loads(last_line)
        ts = _parse_ts(rec.get("event_time") or rec.get("timestamp"))
        if ts is None:
            return age is not None and age <= FRESHNESS_WINDOW_S
        return (_utc_now() - ts).total_seconds() <= FRESHNESS_WINDOW_S
    except (json.JSONDecodeError, OSError):
        return age is not None and age <= FRESHNESS_WINDOW_S


def check_health() -> Dict[str, Any]:
    reasons: List[str] = []
    checks: Dict[str, Any] = {}

    pid: Optional[int] = None
    if PIDFILE.exists():
        try:
            pid = int(PIDFILE.read_text().strip())
        except ValueError:
            reasons.append("pidfile_invalid")
    else:
        reasons.append("pidfile_missing")

    checks["pid"] = pid
    if pid is None or not _pid_alive(pid):
        checks["pid_alive"] = False
        reasons.append("pid_not_alive")
    else:
        checks["pid_alive"] = True

    meta = _load_meta()
    checks["meta"] = meta
    expected = _expected_signals_path()
    watched_raw = meta.get("watched_file")
    watched = Path(watched_raw) if watched_raw else None
    checks["expected_watched_file"] = str(expected)
    if watched is None:
        checks["watched_file_match"] = False
        reasons.append("meta_missing_watched_file")
    elif watched.resolve() != expected.resolve():
        checks["watched_file_match"] = False
        reasons.append(
            f"watched_file_mismatch: meta={watched.name} expected={expected.name}"
        )
    else:
        checks["watched_file_match"] = True

    status = _load_status()
    soak_on = _soak_active(status)
    signals_path = expected
    signals_recent = _signals_recent(signals_path)
    checks["soak_active"] = soak_on
    checks["signals_recent"] = signals_recent

    human_age = _mtime_age_s(HUMAN_LOG)
    checks["human_log_age_s"] = human_age
    if soak_on and signals_recent:
        if human_age is None:
            checks["human_log_fresh"] = False
            reasons.append("human_log_missing")
        elif human_age > FRESHNESS_WINDOW_S:
            checks["human_log_fresh"] = False
            reasons.append(
                f"human_log_stale: age_s={int(human_age)} threshold={FRESHNESS_WINDOW_S}"
            )
        else:
            checks["human_log_fresh"] = True
    else:
        checks["human_log_fresh"] = None
        checks["human_log_check_skipped"] = True

    healthy = len(reasons) == 0
    return {
        "healthy": healthy,
        "checked_at": _utc_now().isoformat(),
        "checks": checks,
        "reasons": reasons,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description="Champion signal watcher health check")
    parser.add_argument("--quiet", action="store_true", help="Only print JSON on failure")
    args = parser.parse_args()

    result = check_health()
    if result["healthy"] or not args.quiet:
        print(json.dumps(result, indent=2))
    return 0 if result["healthy"] else 1


if __name__ == "__main__":
    raise SystemExit(main())