#!/usr/bin/env python3
"""Live soak funnel vs offline H1 — analyst reconciliation dashboard."""

from __future__ import annotations

import argparse
import json
import sys
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

STATUS_DIR = ROOT / "logs" / "paper_status"
LEDGER_DIR = STATUS_DIR / "ledger"
DEFAULT_H1 = ROOT / "logs" / "simplification" / "d2_harness_spotcheck_harness.json"
SIGNALS_DIR = ROOT / "logs" / "paper_rich" / "champion"


def _load_json(path: Path) -> dict:
    if not path.exists():
        return {}
    try:
        return json.loads(path.read_text())
    except json.JSONDecodeError:
        return {}


def _load_jsonl(path: Path) -> List[dict]:
    if not path.exists():
        return []
    out = []
    for line in path.read_text().splitlines():
        if line.strip():
            try:
                out.append(json.loads(line))
            except json.JSONDecodeError:
                pass
    return out


def _parse_ts(value: Any) -> Optional[datetime]:
    if not value:
        return None
    try:
        dt = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return dt
    except ValueError:
        return None


def _session_signals(soak_start: Optional[str]) -> List[dict]:
    start_dt = _parse_ts(soak_start)
    rows: List[dict] = []
    if not SIGNALS_DIR.exists():
        return rows
    for path in sorted(SIGNALS_DIR.glob("paper_signals_*.jsonl")):
        for row in _load_jsonl(path):
            if start_dt:
                evt = _parse_ts(row.get("event_time"))
                if evt and evt < start_dt:
                    continue
            rows.append(row)
    return rows


def _h1_summary(h1_path: Path) -> Dict[str, Any]:
    data = _load_json(h1_path)
    trades = data.get("closed_trades") or []
    regimes = Counter(str(t.get("regime") or "unknown") for t in trades)
    exits = Counter(str(t.get("exit_reason") or "unknown") for t in trades)
    return {
        "trades": len(trades),
        "regimes": dict(regimes),
        "exit_reasons": dict(exits),
        "pnl": round(
            sum(float(t.get("net_pnl", t.get("pnl", 0)) or 0) for t in trades),
            2,
        ),
    }


def build_report(
    arm: str = "champion",
    h1_path: Path = DEFAULT_H1,
) -> Dict[str, Any]:
    status = _load_json(STATUS_DIR / f"{arm}_status.json")
    ops = _load_json(LEDGER_DIR / f"{arm}_ops_counters.json")
    soak_start = status.get("soak_started_at") or status.get("cumulative_soak_started_at")
    signals = _session_signals(soak_start)

    metrics = status.get("metrics") or {}
    funnel = metrics.get("signal_funnel") or {}

    live = {
        "signals_unique_15m": int(
            funnel.get("signals_unique_15m") or metrics.get("signals_in") or ops.get("signals_in") or 0
        ),
        "signals_poll_batches": int(
            funnel.get("signals_poll_batches") or metrics.get("signals_batches") or 0
        ),
        "entries_opened": int(
            funnel.get("entries_opened") or metrics.get("entries_opened") or ops.get("entries_opened") or 0
        ),
        "session_closes": int(ops.get("session_closed_trades") or 0),
        "session_realized_pnl": float(
            (status.get("ledger") or {}).get("session_realized_pnl")
            or ops.get("session_realized_pnl")
            or 0
        ),
        "jsonl_signal_rows": len(signals),
        "regimes_in_jsonl": dict(
            Counter(
                str((s.get("regime") or {}).get("regime") if isinstance(s.get("regime"), dict) else s.get("regime") or "unknown")
                for s in signals
            )
        ),
    }

    h1 = _h1_summary(h1_path)
    ratio_note = None
    if live["signals_poll_batches"] > live["signals_unique_15m"] * 5:
        ratio_note = (
            f"Poll counter inflated: {live['signals_poll_batches']} batches vs "
            f"{live['signals_unique_15m']} unique 15m signals — use signals_unique_15m for frequency"
        )

    return {
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "arm": arm,
        "soak_started_at": soak_start,
        "live_funnel": live,
        "offline_h1": h1,
        "reconciliation": {
            "live_under_trading": live["session_closes"] < max(3, int(h1["trades"] * 0.01)),
            "regime_diversity_live": len(live["regimes_in_jsonl"]),
            "regime_diversity_h1": len(h1["regimes"]),
            "metric_hygiene_note": ratio_note,
        },
    }


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--arm", default="champion")
    parser.add_argument("--h1", default=str(DEFAULT_H1))
    parser.add_argument("--out", default=None)
    args = parser.parse_args()

    report = build_report(args.arm, Path(args.h1))
    print(json.dumps(report, indent=2))

    if args.out:
        Path(args.out).write_text(json.dumps(report, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())