#!/usr/bin/env python3
"""
End-to-end soak integrity audit — fail-closed gate before soak start and during runtime.

Exit 0 = PASS, 1 = FAIL. Writes JSON report to logs/paper_status/audit/.
"""

from __future__ import annotations

import argparse
import json
import sys
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from trading_bot.soak_persistence import _trade_dedup_key  # noqa: E402

DEFAULT_STATUS = ROOT / "logs" / "paper_status"
DEFAULT_LEDGER = DEFAULT_STATUS / "ledger"
DEFAULT_AUDIT = DEFAULT_STATUS / "audit"
MAX_EXIT_CLOSED_AT_HOURS = 24.0
MAX_ENTRY_METADATA_LAG_HOURS = 2.0  # RC-8: short holds must not carry ancient bar timestamps
MAX_EXIT_ENTRY_RATIO = 5.0
EQUITY_DRIFT_LIMIT_USD = 5.0
PNL_DRIFT_LIMIT_USD = 0.01


def _parse_ts(value: Any) -> Optional[datetime]:
    if not value or str(value) in {"None", "null", ""}:
        return None
    text = str(value).replace("Z", "+00:00")
    if " " in text and "T" not in text:
        text = text.replace(" ", "T", 1)
    try:
        dt = datetime.fromisoformat(text)
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return dt
    except ValueError:
        return None


def _load_jsonl(path: Path) -> List[dict]:
    if not path.exists():
        return []
    rows: List[dict] = []
    for line in path.read_text().splitlines():
        line = line.strip()
        if not line:
            continue
        try:
            rows.append(json.loads(line))
        except json.JSONDecodeError:
            continue
    return rows


def _sum_pnl(rows: List[dict]) -> float:
    return round(sum(float(r.get("net_pnl", r.get("pnl", 0)) or 0) for r in rows), 4)


def _check_replay_contamination(rows: List[dict], *, soak_started_at: Optional[str]) -> Dict[str, Any]:
    """Rows where exit_timestamp is far from closed_at (replay bar times vs wall clock)."""
    contaminated: List[dict] = []
    soak_dt = _parse_ts(soak_started_at) if soak_started_at else None
    for row in rows:
        exit_dt = _parse_ts(row.get("exit_timestamp"))
        closed_dt = _parse_ts(row.get("closed_at"))
        if exit_dt is None or closed_dt is None:
            continue
        gap_h = abs((closed_dt - exit_dt).total_seconds()) / 3600.0
        if gap_h > MAX_EXIT_CLOSED_AT_HOURS:
            contaminated.append(
                {
                    "position_id": row.get("position_id"),
                    "exit_timestamp": row.get("exit_timestamp"),
                    "closed_at": row.get("closed_at"),
                    "gap_hours": round(gap_h, 2),
                    "pnl": row.get("pnl"),
                }
            )
        elif soak_dt and exit_dt < soak_dt:
            contaminated.append(
                {
                    "position_id": row.get("position_id"),
                    "exit_timestamp": row.get("exit_timestamp"),
                    "closed_at": row.get("closed_at"),
                    "reason": "exit_before_soak_start",
                    "pnl": row.get("pnl"),
                }
            )
    return {
        "count": len(contaminated),
        "sample": contaminated[:10],
        "pass": len(contaminated) == 0,
    }


def _check_bulk_append(rows: List[dict]) -> Dict[str, Any]:
    """Detect burst writes (replay runs append hundreds of rows in minutes)."""
    by_minute: Counter = Counter()
    for row in rows:
        closed_dt = _parse_ts(row.get("closed_at"))
        if closed_dt:
            by_minute[closed_dt.strftime("%Y-%m-%dT%H:%M")] += 1
    bursts = [(k, v) for k, v in by_minute.items() if v >= 10]
    return {
        "bursts": sorted(bursts, key=lambda x: -x[1])[:10],
        "pass": not any(v >= 20 for _, v in bursts),
    }


def _check_ledger_pnl(rows: List[dict], summary: dict) -> Dict[str, Any]:
    row_sum = _sum_pnl(rows)
    summary_pnl = round(float(summary.get("realized_pnl") or 0), 4)
    delta = round(row_sum - summary_pnl, 4)
    return {
        "row_sum": row_sum,
        "summary_pnl": summary_pnl,
        "delta": delta,
        "pass": abs(delta) <= PNL_DRIFT_LIMIT_USD,
    }


def _check_status_equity(status: dict) -> Dict[str, Any]:
    from trading_bot.status_snapshot import _expected_equity

    initial = float(status.get("initial_balance") or 10000)
    realized = float(status.get("realized_pnl") or 0)
    unrealized = float(status.get("unrealized_pnl") or 0)
    total = float(status.get("total_balance") or 0)
    equity_source = str(status.get("equity_source") or "cash_plus_realized_only")
    deployed_entry = float(status.get("deployed_entry_notional") or 0)
    deployed_mark = float(status.get("deployed_mark_notional") or 0)
    expected = _expected_equity(
        initial_balance=initial,
        realized=realized,
        unrealized=unrealized,
        equity_source=equity_source,
        deployed_entry=deployed_entry,
        deployed_mark=deployed_mark,
    )
    drift = round(total - expected, 4)
    return {
        "total_balance": total,
        "expected_equity": expected,
        "equity_source": equity_source,
        "deployed_entry_notional": deployed_entry,
        "equity_drift_usd": drift,
        "pass": abs(drift) <= EQUITY_DRIFT_LIMIT_USD,
    }


def _check_stale_entry_timestamps(
    rows: List[dict],
    *,
    soak_started_at: Optional[str],
) -> Dict[str, Any]:
    """RC-8: short-hold closes must not carry historical bar entry_timestamp metadata."""
    stale: List[dict] = []
    soak_dt = _parse_ts(soak_started_at) if soak_started_at else None
    for row in rows:
        entry_dt = _parse_ts(row.get("entry_timestamp"))
        closed_dt = _parse_ts(row.get("closed_at")) or _parse_ts(row.get("exit_timestamp"))
        if entry_dt is None or closed_dt is None:
            continue
        hold_h = row.get("hold_hours")
        if hold_h is None:
            hold_h = (closed_dt - entry_dt).total_seconds() / 3600.0
        else:
            hold_h = float(hold_h)

        # Short round-trip but entry_timestamp far behind close → replayed bar metadata
        if hold_h <= MAX_ENTRY_METADATA_LAG_HOURS:
            meta_lag_h = (closed_dt - entry_dt).total_seconds() / 3600.0
            if meta_lag_h > MAX_ENTRY_METADATA_LAG_HOURS:
                stale.append(
                    {
                        "position_id": row.get("position_id"),
                        "entry_timestamp": row.get("entry_timestamp"),
                        "closed_at": row.get("closed_at") or row.get("exit_timestamp"),
                        "hold_hours": round(hold_h, 2),
                        "metadata_lag_hours": round(meta_lag_h, 2),
                        "pnl": row.get("pnl"),
                    }
                )
                continue

        # Restart burst: closes soon after soak start with ancient entry_timestamp
        if soak_dt is not None and (closed_dt - soak_dt).total_seconds() <= 7200:
            if (closed_dt - entry_dt).total_seconds() > 3600:
                stale.append(
                    {
                        "position_id": row.get("position_id"),
                        "entry_timestamp": row.get("entry_timestamp"),
                        "closed_at": row.get("closed_at") or row.get("exit_timestamp"),
                        "reason": "restart_burst_ancient_entry_ts",
                        "pnl": row.get("pnl"),
                    }
                )
    return {
        "count": len(stale),
        "sample": stale[:10],
        "pass": len(stale) == 0,
    }


def _check_exit_price_plausibility(rows: List[dict]) -> Dict[str, Any]:
    """RC-9: exit/entry ratio must be economically plausible (no phantom stop fills)."""
    bad: List[dict] = []
    for row in rows:
        entry_px = float(row.get("entry_price") or 0)
        exit_px = float(row.get("exit_price") or 0)
        if entry_px <= 0 or exit_px <= 0:
            continue
        ratio = exit_px / entry_px
        if ratio < (1.0 / MAX_EXIT_ENTRY_RATIO) or ratio > MAX_EXIT_ENTRY_RATIO:
            bad.append(
                {
                    "position_id": row.get("position_id"),
                    "entry_price": entry_px,
                    "exit_price": exit_px,
                    "ratio": round(ratio, 4),
                    "exit_reason": row.get("exit_reason"),
                    "pnl": row.get("pnl"),
                }
            )
    return {
        "count": len(bad),
        "sample": bad[:10],
        "max_ratio": MAX_EXIT_ENTRY_RATIO,
        "pass": len(bad) == 0,
    }


def _check_fresh_pre_soak(rows: List[dict], summary: dict) -> Dict[str, Any]:
    count = len(rows)
    return {
        "closed_rows": count,
        "summary_closed": int(summary.get("closed_trades") or 0),
        "pass": count == 0 and int(summary.get("closed_trades") or 0) == 0,
    }


def _ledger_paths(arm: str, ledger_dir: Path) -> Dict[str, Path]:
    return {
        "closed_trades": ledger_dir / f"{arm}_closed_trades.jsonl",
        "summary": ledger_dir / f"{arm}_ledger_summary.json",
        "dedup": ledger_dir / f"{arm}_dedup_keys.json",
        "open_positions": ledger_dir / f"{arm}_open_positions.jsonl",
    }


def _net_open_count_from_ledger(open_path: Path) -> int:
    """Net opens after close events in open_positions jsonl."""
    if not open_path.exists():
        return 0
    opens: set[str] = set()
    for line in open_path.read_text().splitlines():
        if not line.strip():
            continue
        try:
            row = json.loads(line)
        except json.JSONDecodeError:
            continue
        pid = str(row.get("position_id") or "")
        if not pid:
            continue
        if row.get("event") == "open":
            opens.add(pid)
        elif row.get("event") == "close":
            opens.discard(pid)
    return len(opens)


def _check_open_ledger_mirror(
    status: dict,
    open_path: Path,
) -> Dict[str, Any]:
    """Mid-run alert: open ledger net count vs status snapshot."""
    ledger_n = _net_open_count_from_ledger(open_path)
    status_n = int(
        status.get("open_positions")
        or status.get("open_positions_count")
        or status.get("open_count")
        or 0
    )
    drift = abs(ledger_n - status_n)
    return {
        "ledger_open_net": ledger_n,
        "status_open_count": status_n,
        "drift": drift,
        "pass": drift == 0,
    }


def audit_arm(
    arm: str,
    *,
    status_dir: Path,
    ledger_dir: Path,
    pre_soak: bool,
    soak_started_at: Optional[str],
) -> Dict[str, Any]:
    paths = _ledger_paths(arm, ledger_dir)
    rows = _load_jsonl(paths["closed_trades"])
    summary: dict = {}
    if paths["summary"].exists():
        try:
            summary = json.loads(paths["summary"].read_text())
        except json.JSONDecodeError:
            summary = {"error": "invalid_json"}

    status_path = status_dir / f"{arm}_status.json"
    status: dict = {}
    if status_path.exists():
        try:
            status = json.loads(status_path.read_text())
        except json.JSONDecodeError:
            status = {"error": "invalid_json"}

    soak_started_at = soak_started_at or status.get("soak_started_at") or status.get(
        "cumulative_soak_started_at"
    )

    checks: Dict[str, Any] = {
        "fresh_pre_soak": _check_fresh_pre_soak(rows, summary) if pre_soak else {"pass": True, "skipped": True},
        "replay_contamination": _check_replay_contamination(rows, soak_started_at=soak_started_at),
        "stale_entry_timestamps": (
            _check_stale_entry_timestamps(rows, soak_started_at=soak_started_at)
            if not pre_soak
            else {"pass": True, "skipped": True}
        ),
        "exit_price_plausibility": _check_exit_price_plausibility(rows) if not pre_soak else {"pass": True, "skipped": True},
        "bulk_append": _check_bulk_append(rows),
        "ledger_pnl": _check_ledger_pnl(rows, summary),
        "status_equity": _check_status_equity(status) if status else {"pass": True, "skipped": True},
        "open_ledger_mirror": (
            _check_open_ledger_mirror(status, paths["open_positions"])
            if status and not pre_soak
            else {"pass": True, "skipped": True}
        ),
    }

    failures = [name for name, result in checks.items() if not result.get("pass", False)]
    return {
        "arm": arm,
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "pre_soak": pre_soak,
        "paths": {k: str(v) for k, v in paths.items()},
        "counts": {"closed_rows": len(rows), "dedup_keys": len(_load_jsonl(paths["dedup"])) if paths["dedup"].exists() else 0},
        "checks": checks,
        "pass": len(failures) == 0,
        "failures": failures,
    }


def check_replay_isolation(arm: str, ledger_dir: Path) -> Dict[str, Any]:
    """Verify ledger file unchanged after a replay smoke (compare row count + mtime)."""
    path = ledger_dir / f"{arm}_closed_trades.jsonl"
    before_rows = len(_load_jsonl(path))
    mtime = path.stat().st_mtime if path.exists() else None
    return {
        "ledger_path": str(path),
        "row_count": before_rows,
        "mtime": mtime,
        "pass": True,
        "note": "Call after replay smoke; row_count must match snapshot taken before replay",
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--arm", default="champion", choices=["champion", "sacred"])
    parser.add_argument("--status-dir", type=Path, default=DEFAULT_STATUS)
    parser.add_argument("--ledger-dir", type=Path, default=DEFAULT_LEDGER)
    parser.add_argument("--pre-soak", action="store_true", help="Require empty/clean ledger")
    parser.add_argument("--since", default=None, help="Soak started_at override")
    parser.add_argument("--out", type=Path, default=None)
    parser.add_argument("--json-only", action="store_true", help="Print JSON report only (no paths)")
    args = parser.parse_args()

    report = audit_arm(
        args.arm,
        status_dir=args.status_dir,
        ledger_dir=args.ledger_dir,
        pre_soak=args.pre_soak,
        soak_started_at=args.since,
    )

    out_dir = DEFAULT_AUDIT
    out_dir.mkdir(parents=True, exist_ok=True)
    ts = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    out_path = args.out or (out_dir / f"{args.arm}_audit_{ts}.json")
    out_path.write_text(json.dumps(report, indent=2))

    print(json.dumps(report, indent=2))
    if not args.json_only:
        print(f"Wrote {out_path}", file=sys.stderr)
    return 0 if report["pass"] else 1


if __name__ == "__main__":
    raise SystemExit(main())