#!/usr/bin/env python3
"""
Analyst-grade soak behavior audit — concentration, funnel, regime coverage, exit mix.

Exit 0 = no critical behavior flags; 1 = promotion-blocking concerns.
Writes JSON to logs/paper_status/audit/soak_behavior_<ts>.json
"""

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
AUDIT_DIR = STATUS_DIR / "audit"
SIGNALS_DIR = ROOT / "logs" / "paper_rich" / "champion"

CANONICAL_REGIMES = ("bear_chop", "bear_trend", "high_vol_chaos", "low_vol_ranging")


def _first_int(*values: Any) -> int:
    """Return first value that is not None (0 is valid)."""
    for val in values:
        if val is not None:
            return int(val)
    return 0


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
    rows = []
    for line in path.read_text().splitlines():
        if line.strip():
            try:
                rows.append(json.loads(line))
            except json.JSONDecodeError:
                pass
    return rows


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


def _open_book_from_ledger(arm: str) -> List[dict]:
    path = LEDGER_DIR / f"{arm}_open_positions.jsonl"
    opens: Dict[str, dict] = {}
    for row in _load_jsonl(path):
        pid = str(row.get("position_id") or "")
        if row.get("event") == "open":
            opens[pid] = row
        elif row.get("event") == "close" and pid in opens:
            del opens[pid]
    return list(opens.values())


def _regime_label(raw: Any) -> str:
    if isinstance(raw, dict):
        return str(raw.get("regime") or "unknown")
    if isinstance(raw, str) and raw:
        return raw
    return "unknown"


def _concentration_report(opens: List[dict]) -> Dict[str, Any]:
    by_side = Counter()
    by_regime = Counter()
    by_symbol_side = Counter()
    for row in opens:
        trade = row.get("trade") or {}
        pos = row.get("position") or {}
        side = str(trade.get("side") or pos.get("side") or "unknown").lower()
        regime = _regime_label(trade.get("regime"))
        symbol = str(trade.get("symbol") or pos.get("symbol") or "unknown")
        by_side[side] += 1
        by_regime[regime] += 1
        by_symbol_side[f"{symbol}:{side}"] += 1

    max_side = max(by_side.values()) if by_side else 0
    max_regime = max(by_regime.values()) if by_regime else 0
    max_symbol_side = max(by_symbol_side.values()) if by_symbol_side else 0
    total = len(opens)

    flags: List[str] = []
    if total >= 4 and max_side == total:
        flags.append("one_way_book")
    if max_symbol_side >= 4:
        flags.append("symbol_side_stack")
    if max_regime == total and total >= 3:
        flags.append("single_regime_book")

    return {
        "open_count": total,
        "by_side": dict(by_side),
        "by_regime": dict(by_regime),
        "by_symbol_side": dict(by_symbol_side),
        "max_same_side": max_side,
        "max_same_regime": max_regime,
        "max_symbol_side": max_symbol_side,
        "flags": flags,
        "pass": "one_way_book" not in flags and max_symbol_side < 7,
    }


def _funnel_report(status: dict, ops: dict) -> Dict[str, Any]:
    metrics = status.get("metrics") or {}
    funnel = metrics.get("signal_funnel") or {}

    # Prefer session-scoped ops counters (immune to cumulative pre-fix batch inflation).
    has_session_ops = (
        "session_signals_batches" in ops or "session_signals_in" in ops
    )
    unique = _first_int(
        ops.get("session_signals_in") if has_session_ops else None,
        funnel.get("signals_unique_15m"),
        metrics.get("signals_unique_15m"),
        metrics.get("signals_in"),
        ops.get("signals_in"),
    )
    batches = _first_int(
        ops.get("session_signals_batches") if has_session_ops else None,
        funnel.get("signals_poll_batches"),
        metrics.get("signals_batches"),
        ops.get("signals_batches"),
    )
    opened = _first_int(
        funnel.get("entries_opened"),
        metrics.get("entries_opened"),
        ops.get("entries_opened"),
    )

    inflated = batches > 0 and unique > 0 and (batches / unique) > 5.0
    if unique == 0 and batches == 0:
        inflated = False
    flags: List[str] = []
    if inflated:
        flags.append("signals_in_inflated_vs_unique")
    if unique > 0 and opened == 0 and batches > 50:
        flags.append("zero_conversion")

    return {
        "signals_unique_15m": unique,
        "signals_poll_batches": batches,
        "entries_opened": opened,
        "poll_to_unique_ratio": round(batches / max(unique, 1), 2),
        "unique_to_entry_pct": round(100 * opened / max(unique, 1), 2),
        "inflated_poll_counter": inflated,
        "flags": flags,
        "pass": not inflated,
    }


def _regime_coverage(signals: List[dict], soak_start: Optional[str]) -> Dict[str, Any]:
    start_dt = _parse_ts(soak_start)
    regimes = Counter()
    for row in signals:
        if start_dt:
            evt = _parse_ts(row.get("event_time"))
            if evt and evt < start_dt:
                continue
        regimes[_regime_label(row.get("regime"))] += 1

    distinct = {r for r in regimes if r in CANONICAL_REGIMES}
    flags: List[str] = []
    if len(distinct) < 2 and sum(regimes.values()) >= 5:
        flags.append("low_regime_diversity")

    return {
        "regime_counts": dict(regimes),
        "canonical_regimes_seen": sorted(distinct),
        "flags": flags,
        "pass": "low_regime_diversity" not in flags or sum(regimes.values()) < 5,
    }


def _exit_mix(closed: List[dict], soak_start: Optional[str]) -> Dict[str, Any]:
    start_dt = _parse_ts(soak_start)
    reasons = Counter()
    for row in closed:
        if start_dt:
            closed_dt = _parse_ts(row.get("closed_at") or row.get("exit_timestamp"))
            if closed_dt and closed_dt < start_dt:
                continue
        reasons[str(row.get("exit_reason") or "unknown")] += 1

    total = sum(reasons.values())
    trailing_only = total > 0 and len(reasons) == 1 and "trailing_stop" in reasons
    flags: List[str] = []
    if trailing_only and total >= 3:
        flags.append("trailing_only_exits")

    return {
        "exit_reasons": dict(reasons),
        "total_closes": total,
        "flags": flags,
        "pass": True,
    }


def _ledger_mirror(arm: str, status: dict) -> Dict[str, Any]:
    ledger_opens = _open_book_from_ledger(arm)
    status_opens = int(
        status.get("open_positions")
        or status.get("open_positions_count")
        or status.get("open_count")
        or 0
    )
    ledger_n = len(ledger_opens)
    drift = abs(ledger_n - status_opens)
    return {
        "ledger_open_net": ledger_n,
        "status_open_count": status_opens,
        "drift": drift,
        "pass": drift == 0,
        "flags": ["ledger_status_drift"] if drift > 0 else [],
    }


def _sample_size(status: dict, ops: dict) -> Dict[str, Any]:
    hours = float(
        status.get("soak_runtime_hours")
        or status.get("effective_uptime_h")
        or status.get("cumulative_runtime_h")
        or 0
    )
    closes = int(ops.get("session_closed_trades") or ops.get("closed_trades") or 0)
    flags: List[str] = []
    if hours >= 12 and closes < 3:
        flags.append("under_trading")
    if hours >= 24 and closes < 5:
        flags.append("tiny_sample")

    return {
        "runtime_hours": hours,
        "session_closes": closes,
        "flags": flags,
        "pass": True,
    }


def audit_arm(arm: str = "champion") -> Dict[str, Any]:
    status = _load_json(STATUS_DIR / f"{arm}_status.json")
    ops = _load_json(LEDGER_DIR / f"{arm}_ops_counters.json")
    soak_start = status.get("soak_started_at") or status.get("cumulative_soak_started_at")

    signals: List[dict] = []
    if SIGNALS_DIR.exists():
        for path in sorted(SIGNALS_DIR.glob("paper_signals_*.jsonl")):
            signals.extend(_load_jsonl(path))

    opens = _open_book_from_ledger(arm)
    closed = _load_jsonl(LEDGER_DIR / f"{arm}_closed_trades.jsonl")

    checks = {
        "concentration": _concentration_report(opens),
        "signal_funnel": _funnel_report(status, ops),
        "regime_coverage": _regime_coverage(signals, soak_start),
        "exit_mix": _exit_mix(closed, soak_start),
        "ledger_mirror": _ledger_mirror(arm, status),
        "sample_size": _sample_size(status, ops),
    }

    critical = [
        name
        for name, result in checks.items()
        if not result.get("pass", True)
    ]
    advisories = sorted(
        {
            flag
            for result in checks.values()
            for flag in result.get("flags", [])
        }
    )

    return {
        "arm": arm,
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "soak_started_at": soak_start,
        "checks": checks,
        "critical_failures": critical,
        "advisories": advisories,
        "pass": len(critical) == 0,
        "promotion_ready": len(critical) == 0 and "tiny_sample" not in advisories,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description="Soak behavior audit for analyst review")
    parser.add_argument("--arm", default="champion")
    parser.add_argument("--out", default=None)
    args = parser.parse_args()

    report = audit_arm(args.arm)
    AUDIT_DIR.mkdir(parents=True, exist_ok=True)
    ts = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    out = Path(args.out) if args.out else AUDIT_DIR / f"soak_behavior_{args.arm}_{ts}.json"
    out.write_text(json.dumps(report, indent=2))

    print(json.dumps(report, indent=2))
    return 0 if report["pass"] else 1


if __name__ == "__main__":
    raise SystemExit(main())