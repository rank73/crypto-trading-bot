#!/usr/bin/env python3
"""Check paper/live status snapshot freshness (Lane 1 soak helper)."""

from __future__ import annotations

import argparse
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_STATUS = ROOT / "logs" / "paper_status" / "status.json"


def main() -> int:
    parser = argparse.ArgumentParser(description="Check paper status snapshot freshness")
    parser.add_argument(
        "--status-file",
        default=str(DEFAULT_STATUS),
        help="Path to status.json (default: logs/paper_status/status.json)",
    )
    parser.add_argument(
        "--max-age-seconds",
        type=int,
        default=180,
        help="Fail if snapshot is older than this (default: 180s)",
    )
    args = parser.parse_args()

    path = Path(args.status_file)
    if not path.exists():
        print(f"STALE: status file missing ({path})", file=sys.stderr)
        return 2

    data = json.loads(path.read_text())
    written_at = data.get("written_at")
    if not written_at:
        print("STALE: status file has no written_at", file=sys.stderr)
        return 2

    ts = datetime.fromisoformat(written_at.replace("Z", "+00:00"))
    age_s = (datetime.now(timezone.utc) - ts).total_seconds()
    if age_s > args.max_age_seconds:
        print(
            f"STALE: last snapshot {age_s:.0f}s ago (limit {args.max_age_seconds}s)",
            file=sys.stderr,
        )
        return 1

    print(
        f"OK: age={age_s:.0f}s | mode={data.get('mode')} | "
        f"iter={data.get('iteration_count')} | closed={data.get('closed_trades')} | "
        f"open={data.get('open_positions')} | pnl=${data.get('realized_pnl')} | "
        f"balance=${data.get('total_balance')}"
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())