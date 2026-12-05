#!/usr/bin/env python3
"""
Counterfactual soak replay: what entries/PnL if live_entry_guards were on from soak start?

Uses actual open ledger + closed trades + champion_status MTM. Does not re-simulate exits.
"""

from __future__ import annotations

import argparse
import json
import sys
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from trading_bot.config import Config
from trading_bot.live_signal_filters import apply_live_regime_entry_guards
from trading_bot.models import Position, Signal


STATUS_DIR = ROOT / "logs" / "paper_status"
LEDGER_DIR = STATUS_DIR / "ledger"
DEFAULT_CFG = ROOT / "experiments/configs/paper_stoch_minimal_v1_testnet.yaml"


@dataclass
class EntryRow:
    position_id: str
    opened_at: str
    symbol: str
    side: str
    strategy: str
    regime: str
    entry_price: float
    size: float
    unrealized_pnl: Optional[float] = None
    realized_pnl: Optional[float] = None
    exit_reason: Optional[str] = None
    guard_reason: Optional[str] = None
    allowed: bool = True


def _parse_ts(value: str) -> datetime:
    text = value.replace("Z", "+00:00")
    if " " in text and "T" not in text:
        text = text.replace(" ", "T", 1)
    dt = datetime.fromisoformat(text)
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt


def _load_jsonl(path: Path) -> List[dict]:
    if not path.exists():
        return []
    rows = []
    for line in path.read_text().splitlines():
        if line.strip():
            rows.append(json.loads(line))
    return rows


def _regime_dict(regime: str) -> dict:
    return {"regime": regime}


def _to_open_entry(row: EntryRow) -> dict:
    pos = Position(
        symbol=row.symbol,
        side=row.side,
        size=row.size,
        entry_price=row.entry_price,
    )
    return {
        "id": row.position_id,
        "position": pos,
        "trade": {
            "symbol": row.symbol,
            "side": row.side,
            "entry_timestamp": row.opened_at,
            "regime": _regime_dict(row.regime),
            "strategy": row.strategy,
        },
    }


def _to_signal(row: EntryRow) -> Signal:
    ts = _parse_ts(row.opened_at)
    return Signal(
        symbol=row.symbol,
        side=row.side,
        size=row.size,
        price=row.entry_price,
        timestamp=pd.Timestamp(ts),
        strategy_name=row.strategy,
        confidence=0.8,
    )


def _load_session_entries(soak_start: str) -> List[EntryRow]:
    start_dt = _parse_ts(soak_start)
    open_path = LEDGER_DIR / "champion_open_positions.jsonl"
    closed_path = LEDGER_DIR / "champion_closed_trades.jsonl"

    closes_by_pid = {}
    for row in _load_jsonl(closed_path):
        closes_by_pid[row["position_id"]] = row

    entries: List[EntryRow] = []
    for row in _load_jsonl(open_path):
        if row.get("event") != "open":
            continue
        opened_at = row.get("opened_at") or ""
        if _parse_ts(opened_at) < start_dt:
            continue
        trade = row.get("trade") or {}
        pos = row.get("position") or {}
        regime_raw = trade.get("regime")
        if isinstance(regime_raw, dict):
            regime = str(regime_raw.get("regime") or "unknown")
        else:
            regime = str(regime_raw or "unknown")

        pid = str(row.get("position_id"))
        close = closes_by_pid.get(pid)
        entries.append(
            EntryRow(
                position_id=pid,
                opened_at=opened_at,
                symbol=str(trade.get("symbol") or pos.get("symbol")),
                side=str(trade.get("side") or pos.get("side")),
                strategy=str(trade.get("strategy") or ""),
                regime=regime,
                entry_price=float(trade.get("entry_price") or pos.get("entry_price") or 0),
                size=float(trade.get("size") or pos.get("size") or 0),
                realized_pnl=float(close.get("net_pnl")) if close else None,
                exit_reason=str(close.get("exit_reason")) if close else None,
            )
        )

    entries.sort(key=lambda e: _parse_ts(e.opened_at))
    return entries


def _attach_unrealized(entries: List[EntryRow], status: dict) -> None:
    detail = {d["position_id"]: d for d in status.get("open_positions_detail") or []}
    for e in entries:
        if e.realized_pnl is not None:
            continue
        d = detail.get(e.position_id)
        if d:
            e.unrealized_pnl = float(d.get("unrealized_pnl") or 0)


def _close_times_by_pid() -> Dict[str, datetime]:
    out: Dict[str, datetime] = {}
    for row in _load_jsonl(LEDGER_DIR / "champion_closed_trades.jsonl"):
        pid = str(row.get("position_id") or "")
        closed_at = row.get("closed_at") or row.get("exit_timestamp")
        if pid and closed_at:
            out[pid] = _parse_ts(str(closed_at))
    return out


def _replay_guards(entries: List[EntryRow], config: Any) -> None:
    opens: List[dict] = []
    rejections: List[str] = []
    close_times = _close_times_by_pid()

    class _Metrics:
        def record_rejection(self, reason: str) -> None:
            rejections.append(reason)

    metrics = _Metrics()

    for row in entries:
        entry_ts = _parse_ts(row.opened_at)
        # Book of record: only positions still open at this entry time
        opens = [
            o
            for o in opens
            if close_times.get(o["id"], datetime.max.replace(tzinfo=timezone.utc)) > entry_ts
        ]

        regime_info = _regime_dict(row.regime)
        sig = _to_signal(row)
        kept = apply_live_regime_entry_guards(
            [sig],
            config,
            regime_info=regime_info,
            open_positions=opens,
            soak_metrics=metrics,
        )
        if kept:
            row.allowed = True
            opens.append(_to_open_entry(row))
        else:
            row.allowed = False
            row.guard_reason = rejections[-1] if rejections else "rejected"


def _summarize(entries: List[EntryRow], status: dict) -> dict:
    actual_realized = sum(e.realized_pnl or 0 for e in entries)
    actual_unrealized = sum(e.unrealized_pnl or 0 for e in entries if e.realized_pnl is None)
    cf_realized = sum(e.realized_pnl or 0 for e in entries if e.allowed)
    cf_unrealized = sum(e.unrealized_pnl or 0 for e in entries if e.allowed and e.realized_pnl is None)

    blocked = [e for e in entries if not e.allowed]
    allowed = [e for e in entries if e.allowed]

    return {
        "soak_started_at": status.get("soak_started_at"),
        "status_snapshot_at": status.get("written_at"),
        "entries_total": len(entries),
        "entries_allowed": len(allowed),
        "entries_blocked": len(blocked),
        "actual": {
            "realized_pnl": round(actual_realized, 4),
            "unrealized_pnl": round(actual_unrealized, 4),
            "total_pnl": round(actual_realized + actual_unrealized, 4),
            "equity_vs_initial": round(
                float(status.get("total_balance", 0)) - float(status.get("initial_balance", 10000)),
                4,
            ),
            "open_count": sum(1 for e in entries if e.realized_pnl is None),
            "closed_count": sum(1 for e in entries if e.realized_pnl is not None),
        },
        "counterfactual_guards_on": {
            "realized_pnl": round(cf_realized, 4),
            "unrealized_pnl": round(cf_unrealized, 4),
            "total_pnl": round(cf_realized + cf_unrealized, 4),
            "open_count": sum(1 for e in allowed if e.realized_pnl is None),
            "closed_count": sum(1 for e in allowed if e.realized_pnl is not None),
        },
        "delta_total_pnl": round((cf_realized + cf_unrealized) - (actual_realized + actual_unrealized), 4),
        "delta_realized": round(cf_realized - actual_realized, 4),
        "delta_unrealized": round(cf_unrealized - actual_unrealized, 4),
        "blocked_entries": [
            {
                "position_id": e.position_id,
                "opened_at": e.opened_at,
                "side": e.side,
                "regime": e.regime,
                "strategy": e.strategy,
                "guard_reason": e.guard_reason,
                "avoided_unrealized": e.unrealized_pnl,
                "missed_realized": e.realized_pnl,
            }
            for e in blocked
        ],
        "allowed_entries": [
            {
                "position_id": e.position_id,
                "side": e.side,
                "regime": e.regime,
                "strategy": e.strategy,
                "realized_pnl": e.realized_pnl,
                "unrealized_pnl": e.unrealized_pnl,
            }
            for e in allowed
        ],
    }


def main() -> int:
    global ROOT, STATUS_DIR, LEDGER_DIR
    parser = argparse.ArgumentParser()
    parser.add_argument("--root", default=None, help="Repo root for logs/ledger (default: script parent)")
    parser.add_argument("--config", default=str(DEFAULT_CFG))
    parser.add_argument("--status", default=None)
    parser.add_argument("--out", default=None)
    args = parser.parse_args()

    if args.root:
        ROOT = Path(args.root)
        STATUS_DIR = ROOT / "logs" / "paper_status"
        LEDGER_DIR = STATUS_DIR / "ledger"

    status_path = Path(args.status) if args.status else STATUS_DIR / "champion_status.json"
    status = json.loads(status_path.read_text())
    soak_start = status.get("soak_started_at") or status.get("cumulative_soak_started_at")
    if not soak_start:
        raise SystemExit("No soak_started_at in status")

    entries = _load_session_entries(soak_start)
    _attach_unrealized(entries, status)

    cfg = Config(config_path=args.config)
    _replay_guards(entries, cfg)

    report = _summarize(entries, status)
    out_path = Path(args.out) if args.out else STATUS_DIR / "audit" / "guard_counterfactual_replay.json"
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(report, indent=2))

    print(json.dumps(report, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())