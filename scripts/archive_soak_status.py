#!/usr/bin/env python3
"""Archive paper soak status (+ ledger) before restart or on demand."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from trading_bot.soak_persistence import archive_arm_if_present, archive_status_snapshot  # noqa: E402

STATUS_DIR = ROOT / "logs" / "paper_status"


def main() -> int:
    parser = argparse.ArgumentParser(description="Archive soak status snapshot")
    parser.add_argument("--arm", choices=["champion", "sacred"], help="Archive one arm")
    parser.add_argument("--status", type=Path, help="Explicit status json path")
    parser.add_argument("--reason", default="manual", help="Archive reason tag")
    parser.add_argument("--status-dir", type=Path, default=STATUS_DIR)
    args = parser.parse_args()

    if args.status:
        dest = archive_status_snapshot(
            args.status,
            reason=args.reason,
            archive_dir=args.status_dir / "archive",
        )
    elif args.arm:
        dest = archive_arm_if_present(
            args.arm,
            reason=args.reason,
            status_dir=args.status_dir,
        )
    else:
        parser.error("Provide --arm or --status")

    if dest is None:
        print("No status file to archive", file=sys.stderr)
        return 1
    print(dest)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())