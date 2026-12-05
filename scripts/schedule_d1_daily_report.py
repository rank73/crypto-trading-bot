#!/usr/bin/env python3
"""Sleep until D1 24h mark, then run paper_soak_daily.py."""

from __future__ import annotations

import json
import subprocess
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
MANIFEST = ROOT / "logs" / "paper_status" / "d1_manifest.json"
EVENTS = ROOT / "logs" / "paper_status" / "soak_events.jsonl"
LOG = ROOT / "logs" / "paper_status" / "d1_daily_scheduler.log"
REPORT_HOURS = 24


def _log(msg: str) -> None:
    line = f"{datetime.now(timezone.utc).isoformat()} {msg}\n"
    LOG.parent.mkdir(parents=True, exist_ok=True)
    with LOG.open("a") as f:
        f.write(line)
    print(line, end="")


def _append_event(event_type: str, message: str, extra: dict | None = None) -> None:
    record = {
        "ts": datetime.now(timezone.utc).isoformat(),
        "type": event_type,
        "message": message,
        "source": "schedule_d1_daily_report",
    }
    if extra:
        record.update(extra)
    with EVENTS.open("a") as f:
        f.write(json.dumps(record) + "\n")


def main() -> int:
    if not MANIFEST.exists():
        _log("ERROR: missing d1_manifest.json")
        return 1

    manifest = json.loads(MANIFEST.read_text())
    anchor = manifest.get("restart_at") or manifest.get("started_at")
    if manifest.get("daily_report_scheduled_at"):
        target_dt = datetime.fromisoformat(manifest["daily_report_scheduled_at"])
        target = target_dt.timestamp()
        report_date = manifest.get("daily_report_date_label") or target_dt.strftime("%Y-%m-%d")
    else:
        started = datetime.fromisoformat(anchor)
        target = started.timestamp() + REPORT_HOURS * 3600
        report_date = datetime.fromtimestamp(target, tz=timezone.utc).strftime("%Y-%m-%d")
    now = datetime.now(timezone.utc).timestamp()
    sleep_s = max(0, target - now)
    if "daily_report_scheduled_at" not in manifest:
        manifest["daily_report_scheduled_at"] = datetime.fromtimestamp(
            target, tz=timezone.utc
        ).isoformat()
        manifest["daily_report_date_label"] = report_date
        MANIFEST.write_text(json.dumps(manifest, indent=2) + "\n")

    _log(
        f"scheduled D1 24h daily report for {report_date} "
        f"(sleep {sleep_s:.0f}s, target={manifest['daily_report_scheduled_at']})"
    )
    _append_event(
        "d1_daily_scheduled",
        f"D1 24h daily report scheduled for {manifest['daily_report_scheduled_at']}",
        {"report_date": report_date, "sleep_seconds": round(sleep_s)},
    )

    if sleep_s > 0:
        time.sleep(sleep_s)

    _log("running paper_soak_daily.py")
    result = subprocess.run(
        [
            sys.executable,
            str(ROOT / "scripts" / "paper_soak_daily.py"),
            "--date",
            report_date,
        ],
        cwd=ROOT,
        capture_output=True,
        text=True,
    )
    LOG.write_text(LOG.read_text() + (result.stdout or "") + (result.stderr or ""))
    if result.returncode != 0:
        _log(f"ERROR: daily report failed exit={result.returncode}")
        _append_event("d1_daily_failed", result.stderr or "unknown error")
        return result.returncode

    _log(f"SUCCESS: daily report written for {report_date}")
    _append_event(
        "d1_daily_complete",
        f"D1 24h daily report complete ({report_date})",
        {"report_date": report_date},
    )
    manifest = json.loads(MANIFEST.read_text())
    manifest["daily_report_completed_at"] = datetime.now(timezone.utc).isoformat()
    manifest["daily_report_date_label"] = report_date
    MANIFEST.write_text(json.dumps(manifest, indent=2) + "\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())