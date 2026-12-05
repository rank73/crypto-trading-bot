"""JSON builders for Grafana tables and annotations (text fields Prometheus cannot carry)."""

from __future__ import annotations

import json
from collections import deque
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Deque, Dict, Iterable, List, Optional, Tuple
from urllib.parse import parse_qs, urlparse

from trading_bot.soak_event_scanner import (
    ledger_arm_from_status,
    open_positions_detail_from_ledger,
)


def _parse_ts_ms(ts: Optional[str]) -> Optional[int]:
    if not ts:
        return None
    try:
        parsed = datetime.fromisoformat(str(ts).replace("Z", "+00:00"))
        if parsed.tzinfo is None:
            parsed = parsed.replace(tzinfo=timezone.utc)
        return int(parsed.timestamp() * 1000)
    except (TypeError, ValueError):
        return None


def _iter_jsonl(path: Path) -> Iterable[dict]:
    if not path.exists():
        return
    try:
        text = path.read_text()
    except OSError:
        return
    for line in text.splitlines():
        line = line.strip()
        if not line:
            continue
        try:
            row = json.loads(line)
        except json.JSONDecodeError:
            continue
        if isinstance(row, dict):
            yield row


def _sl_tp_distance_pct(side: str, mark: float, sl: float, tp: float) -> Tuple[float, float]:
    side_l = str(side or "long").lower()
    sl_dist = 0.0
    tp_dist = 0.0
    if mark > 0 and sl > 0:
        sl_dist = (sl - mark) / mark * 100.0 if side_l == "short" else (mark - sl) / mark * 100.0
        sl_dist = max(0.0, sl_dist)
    if mark > 0 and tp > 0:
        tp_dist = (mark - tp) / mark * 100.0 if side_l == "short" else (tp - mark) / mark * 100.0
        tp_dist = max(0.0, tp_dist)
    return sl_dist, tp_dist


def build_open_book_rows(
    status: Optional[Dict[str, Any]],
    *,
    project_root: Path,
    ledger_arm: Optional[str] = None,
) -> List[Dict[str, Any]]:
    """Open positions table rows with text + numeric columns."""
    if not status:
        return []

    arm = str(status.get("arm") or "champion")
    ledger_arm = ledger_arm or ledger_arm_from_status(arm)
    ledger_dir = project_root / "logs" / "paper_status" / "ledger"
    ledger_opens = open_positions_detail_from_ledger(ledger_dir / f"{ledger_arm}_open_positions.jsonl")

    rows: List[Dict[str, Any]] = []
    for pos in status.get("open_positions_detail") or []:
        if not isinstance(pos, dict):
            continue
        position_id = str(pos.get("position_id") or "")
        ledger_row = ledger_opens.get(position_id) or {}

        entry_px = float(pos.get("entry_price") or ledger_row.get("entry_price") or 0)
        mark_px = float(pos.get("current_price") or entry_px or 0)
        sl_px = float(pos.get("stop_loss") or ledger_row.get("stop_loss") or 0)
        tp_px = float(pos.get("take_profit") or ledger_row.get("take_profit") or 0)
        side = str(pos.get("side") or ledger_row.get("side") or "unknown")
        sl_dist, tp_dist = _sl_tp_distance_pct(side, mark_px, sl_px, tp_px)
        tp_closer = tp_dist <= sl_dist if (tp_dist > 0 or sl_dist > 0) else False
        nearest_exit = "take_profit" if tp_closer else "stop_loss"
        nearest_dist = min(v for v in (sl_dist, tp_dist) if v > 0) if (sl_dist > 0 or tp_dist > 0) else 0.0

        entry_ts = pos.get("entry_timestamp") or ledger_row.get("entry_timestamp")
        strategy = pos.get("strategy") or ledger_row.get("strategy")

        rows.append(
            {
                "position_id": position_id,
                "symbol": pos.get("symbol"),
                "side": side,
                "regime": pos.get("regime") or ledger_row.get("regime"),
                "strategy": strategy,
                "entry_timestamp": str(entry_ts) if entry_ts else None,
                "entry_price": round(entry_px, 4) if entry_px else None,
                "mark_price": round(mark_px, 4) if mark_px else None,
                "stop_loss": round(sl_px, 4) if sl_px else None,
                "take_profit": round(tp_px, 4) if tp_px else None,
                "size": pos.get("size") or ledger_row.get("size"),
                "notional": pos.get("deployed_notional"),
                "unrealized_pnl": pos.get("unrealized_pnl"),
                "confidence": pos.get("confidence") if pos.get("confidence") is not None else ledger_row.get("confidence"),
                "age_hours": pos.get("age_hours"),
                "hold_left_hours": pos.get("hold_hours_remaining"),
                "max_hold_hours": pos.get("max_hold_hours"),
                "sl_dist_pct": round(sl_dist, 2),
                "tp_dist_pct": round(tp_dist, 2),
                "nearest_exit": nearest_exit,
                "nearest_exit_pct": round(nearest_dist, 2),
            }
        )

    rows.sort(key=lambda r: str(r.get("position_id") or ""))
    if not rows:
        return [
            {
                "position_id": "(none)",
                "symbol": "",
                "side": "",
                "regime": "",
                "strategy": "No open positions",
                "entry_timestamp": None,
                "entry_price": None,
                "mark_price": None,
                "stop_loss": None,
                "take_profit": None,
                "size": None,
                "notional": None,
                "unrealized_pnl": None,
                "confidence": None,
                "age_hours": None,
                "hold_left_hours": None,
                "max_hold_hours": None,
                "sl_dist_pct": None,
                "tp_dist_pct": None,
                "nearest_exit": None,
                "nearest_exit_pct": None,
            }
        ]
    return rows


def build_closed_trades_rows(
    *,
    project_root: Path,
    ledger_arm: Optional[str] = None,
    status: Optional[Dict[str, Any]] = None,
    limit: int = 200,
) -> List[Dict[str, Any]]:
    """Closed trade history rows from ledger jsonl."""
    if status and not ledger_arm:
        ledger_arm = ledger_arm_from_status(str(status.get("arm") or "champion"))
    ledger_arm = ledger_arm or "champion"
    path = project_root / "logs" / "paper_status" / "ledger" / f"{ledger_arm}_closed_trades.jsonl"

    rows: List[Dict[str, Any]] = []
    for row in _iter_jsonl(path):
        closed_at = row.get("closed_at") or row.get("exit_timestamp")
        rows.append(
            {
                "position_id": row.get("position_id"),
                "symbol": row.get("symbol"),
                "side": row.get("side"),
                "regime": row.get("regime"),
                "strategy": row.get("strategy"),
                "exit_reason": row.get("exit_reason"),
                "entry_timestamp": row.get("entry_timestamp"),
                "exit_timestamp": row.get("exit_timestamp"),
                "closed_at": closed_at,
                "entry_price": row.get("entry_price"),
                "exit_price": row.get("exit_price"),
                "size": row.get("size"),
                "pnl": row.get("net_pnl", row.get("pnl")),
                "gross_pnl": row.get("gross_pnl"),
                "fees_paid": row.get("fees_paid"),
                "fee_rate": row.get("fee_rate"),
                "funding_paid": row.get("funding_paid"),
                "return_pct": row.get("return_pct"),
                "hold_hours": row.get("hold_hours"),
                "confidence": row.get("confidence"),
            }
        )

    rows.sort(
        key=lambda r: _parse_ts_ms(str(r.get("closed_at") or r.get("exit_timestamp") or "")) or 0,
        reverse=True,
    )
    return rows[: max(1, int(limit))]


_ANNOTATION_TYPE_TAGS: Dict[str, List[str]] = {
    "halt": ["halt", "critical"],
    "alert": ["alert", "warning"],
    "champion_auto_restart": ["restart", "watchdog"],
    "champion_burn_in_passed": ["burn_in", "promotion"],
    "champion_burn_in_behavior_blocked": ["burn_in", "blocked"],
    "champion_burn_in_integrity_passed": ["burn_in", "integrity"],
    "d1_start": ["soak", "milestone"],
    "regime_flip": ["regime", "selector"],
    "slot_release": ["slot_release", "cap_hygiene"],
    "cap_block": ["cap_block", "cap_hygiene"],
}


def _annotation_row(
    *,
    time_ms: int,
    title: str,
    text: str,
    tags: List[str],
) -> Dict[str, Any]:
    return {
        "time": time_ms,
        "title": title,
        "text": text,
        "tags": ",".join(tags),
    }


def load_soak_event_annotations(
    events_path: Path,
    *,
    from_ms: Optional[int] = None,
    to_ms: Optional[int] = None,
    type_filter: Optional[set[str]] = None,
    max_rows: int = 500,
) -> List[Dict[str, Any]]:
    """Annotations from soak_events.jsonl."""
    rows: List[Dict[str, Any]] = []
    for event in _iter_jsonl(events_path):
        event_type = str(event.get("type") or "event")
        if type_filter and event_type not in type_filter:
            continue
        time_ms = _parse_ts_ms(event.get("ts"))
        if time_ms is None:
            continue
        if from_ms is not None and time_ms < from_ms:
            continue
        if to_ms is not None and time_ms > to_ms:
            continue

        message = str(event.get("message") or "")
        source = str(event.get("source") or "")
        tags = list(_ANNOTATION_TYPE_TAGS.get(event_type, [event_type]))
        if source:
            tags.append(source)

        title = event_type.replace("_", " ").upper()
        if event_type == "halt":
            title = "HALT"
        elif event_type == "alert":
            title = "ALERT"

        rows.append(
            _annotation_row(
                time_ms=time_ms,
                title=title,
                text=message,
                tags=tags,
            )
        )

    rows.sort(key=lambda r: int(r["time"]))
    if len(rows) > max_rows:
        rows = rows[-max_rows:]
    return rows


@dataclass
class RegimeFlipTracker:
    """Track selector regime changes between exporter polls."""

    _last_regime_by_arm: Dict[str, str] = field(default_factory=dict)
    _flips: Deque[Dict[str, Any]] = field(default_factory=lambda: deque(maxlen=300))

    def observe_status(self, status: Optional[Dict[str, Any]]) -> None:
        if not status:
            return
        arm = str(status.get("arm") or "champion")
        regime = str(status.get("selector_last_regime") or "").strip()
        if not regime:
            return
        prev = self._last_regime_by_arm.get(arm)
        if prev and prev != regime:
            written_ms = _parse_ts_ms(status.get("written_at")) or int(
                datetime.now(timezone.utc).timestamp() * 1000
            )
            self._flips.append(
                _annotation_row(
                    time_ms=written_ms,
                    title="REGIME FLIP",
                    text=f"{arm}: {prev} → {regime}",
                    tags=["regime", "selector", arm],
                )
            )
        self._last_regime_by_arm[arm] = regime

    def annotations(
        self,
        *,
        from_ms: Optional[int] = None,
        to_ms: Optional[int] = None,
    ) -> List[Dict[str, Any]]:
        out: List[Dict[str, Any]] = []
        for row in self._flips:
            t = int(row["time"])
            if from_ms is not None and t < from_ms:
                continue
            if to_ms is not None and t > to_ms:
                continue
            out.append(row)
        return out


def build_annotations(
    *,
    project_root: Path,
    status: Optional[Dict[str, Any]] = None,
    regime_tracker: Optional[RegimeFlipTracker] = None,
    from_ms: Optional[int] = None,
    to_ms: Optional[int] = None,
    include_types: Optional[Iterable[str]] = None,
) -> List[Dict[str, Any]]:
    """Merged soak events + regime flip annotations for Grafana."""
    events_path = project_root / "logs" / "paper_status" / "soak_events.jsonl"
    type_filter = set(include_types) if include_types else None

    event_rows = load_soak_event_annotations(
        events_path,
        from_ms=from_ms,
        to_ms=to_ms,
        type_filter=type_filter,
        max_rows=500,
    )
    flip_rows = (
        regime_tracker.annotations(from_ms=from_ms, to_ms=to_ms)
        if regime_tracker is not None
        else []
    )

    merged = event_rows + flip_rows
    merged.sort(key=lambda r: int(r["time"]))
    if len(merged) > 600:
        merged = merged[-600:]
    return merged


def parse_annotation_window(path_query: str) -> Tuple[Optional[int], Optional[int]]:
    """Parse Grafana-style from/to query params (ms or ISO)."""
    parsed = urlparse(path_query)
    params = parse_qs(parsed.query)
    from_ms = _coerce_query_ms((params.get("from") or [None])[0])
    to_ms = _coerce_query_ms((params.get("to") or [None])[0])
    return from_ms, to_ms


def _coerce_query_ms(raw: Optional[str]) -> Optional[int]:
    if raw is None or raw == "":
        return None
    try:
        if str(raw).isdigit():
            val = int(raw)
            return val if val > 10_000_000_000 else val * 1000
    except (TypeError, ValueError):
        pass
    return _parse_ts_ms(str(raw))