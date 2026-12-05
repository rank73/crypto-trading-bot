#!/usr/bin/env python3
"""Restart D1 soak after process death; reschedule 24h daily report."""

from __future__ import annotations

import json
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from trading_bot.soak_persistence import archive_arm_if_present  # noqa: E402

MANIFEST = ROOT / "logs" / "paper_status" / "d1_manifest.json"
STATUS_DIR = ROOT / "logs" / "paper_status"
EVENTS = ROOT / "logs" / "paper_status" / "soak_events.jsonl"
LAUNCHER = ROOT / "scripts" / "launch_d1_soak.sh"


def main() -> int:
    now = datetime.now(timezone.utc)
    for arm in ("champion", "sacred"):
        archive_arm_if_present(arm, reason="d1_restart_after_halt", status_dir=STATUS_DIR)
    manifest = json.loads(MANIFEST.read_text()) if MANIFEST.exists() else {}
    manifest.update(
        {
            "phase": "D1",
            "restart_at": now.isoformat(),
            "restart_reason": "background shell 10h max_runtime kill (champion+sacred+watchdog)",
            "target_end_at": datetime.fromtimestamp(
                now.timestamp() + 48 * 3600, tz=timezone.utc
            ).isoformat(),
            "daily_report_scheduled_at": datetime.fromtimestamp(
                now.timestamp() + 24 * 3600, tz=timezone.utc
            ).isoformat(),
            "daily_report_date_label": datetime.fromtimestamp(
                now.timestamp() + 24 * 3600, tz=timezone.utc
            ).strftime("%Y-%m-%d"),
        }
    )
    MANIFEST.write_text(json.dumps(manifest, indent=2) + "\n")

    evt = {
        "ts": now.isoformat(),
        "type": "d1_restart",
        "message": manifest["restart_reason"],
        "source": "restart_d1_after_halt",
        "phase": "D1",
    }
    with EVENTS.open("a") as f:
        f.write(json.dumps(evt) + "\n")

    # Kill old daily scheduler if still sleeping
    sched_pid = ROOT / "logs" / "paper_status" / "d1_daily_scheduler.pid"
    if sched_pid.exists():
        try:
            subprocess.run(["kill", sched_pid.read_text().strip()], check=False)
        except Exception:
            pass

    subprocess.run(["bash", str(LAUNCHER)], cwd=ROOT, check=True)

    sched = subprocess.Popen(
        [sys.executable, str(ROOT / "scripts" / "schedule_d1_daily_report.py")],
        cwd=ROOT,
        stdout=open(ROOT / "logs/paper_status/d1_daily_scheduler.log", "a"),
        stderr=subprocess.STDOUT,
        start_new_session=True,
    )
    sched_pid.write_text(str(sched.pid))

    print(json.dumps(manifest, indent=2))
    print(f"scheduler pid={sched.pid}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())