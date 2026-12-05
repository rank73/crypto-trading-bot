"""Scan soak jsonl artifacts (signals, ledger) for Prometheus event metrics."""

from __future__ import annotations

import json
from collections import defaultdict
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, DefaultDict, Dict, Iterable, List, Optional, Tuple


@dataclass
class SoakEventScan:
    """Aggregated signal/trade counts from jsonl ledgers."""

    signals_by_regime_side: Dict[Tuple[str, str], int] = field(default_factory=dict)
    signals_total: int = 0
    last_signal_unix: float = 0.0
    last_signal_confidence: float = 0.0
    last_signal_regime: str = ""
    last_signal_side: str = ""
    opens_by_regime_side: Dict[Tuple[str, str], int] = field(default_factory=dict)
    opens_total: int = 0
    closes_by_regime_exit_side: Dict[Tuple[str, str, str], int] = field(default_factory=dict)
    closes_total: int = 0
    closed_pnl_by_regime: Dict[str, float] = field(default_factory=dict)
    closed_pnl_total: float = 0.0


def ledger_arm_from_status(arm: str) -> str:
    """Map soak status arm name to ledger/rich log subdirectory."""
    lowered = str(arm or "").lower()
    if lowered.startswith("champion") or lowered == "champion":
        return "champion"
    if lowered.startswith("sacred") or lowered == "sacred":
        return "sacred"
    return lowered.split("_")[0] if "_" in lowered else lowered or "champion"


def _parse_event_unix(ts: Optional[str]) -> float:
    if not ts:
        return 0.0
    try:
        parsed = datetime.fromisoformat(str(ts).replace("Z", "+00:00"))
        if parsed.tzinfo is None:
            parsed = parsed.replace(tzinfo=timezone.utc)
        return parsed.timestamp()
    except (TypeError, ValueError):
        return 0.0


def _regime_name(raw: Any) -> str:
    if isinstance(raw, dict):
        return str(raw.get("regime") or raw.get("name") or "unknown")
    return str(raw or "unknown")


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


def signal_jsonl_paths(
    project_root: Path,
    *,
    soak_arm: Optional[str] = None,
    ledger_arm: str = "champion",
) -> List[Path]:
    """Daily paper signal logs for the active soak arm.

    Prefer the arm-specific rich log dir (e.g. champion_bc72h_progress_dynamic/)
    from champion status — not the legacy logs/paper_rich/champion/ tree, which
    can be days stale after an arm path migration.
    """
    from trading_bot.champion_signals_paths import resolve_signals_dir

    arm_key = soak_arm or ledger_arm
    signals_dir = resolve_signals_dir(project_root, arm=arm_key)
    if signals_dir.is_dir():
        paths = sorted(signals_dir.glob("paper_signals_*.jsonl"))
        if paths:
            return paths

    # Legacy fallback for older soaks / tests without arm subdirs.
    legacy_dir = project_root / "logs" / "paper_rich" / ledger_arm
    if legacy_dir.is_dir():
        return sorted(legacy_dir.glob("paper_signals_*.jsonl"))
    root_dir = project_root / "logs" / "paper_rich"
    if root_dir.is_dir():
        return sorted(root_dir.glob("paper_signals_*.jsonl"))
    return []


def scan_paper_signals(paths: Iterable[Path]) -> Tuple[Dict[Tuple[str, str], int], int, float, float, str, str]:
    counts: DefaultDict[Tuple[str, str], int] = defaultdict(int)
    total = 0
    last_unix = 0.0
    last_conf = 0.0
    last_regime = ""
    last_side = ""

    for path in paths:
        for row in _iter_jsonl(path):
            side = str(row.get("side") or "unknown").lower()
            regime = _regime_name(row.get("regime"))
            counts[(regime, side)] += 1
            total += 1
            event_unix = _parse_event_unix(row.get("event_time") or row.get("timestamp"))
            if event_unix >= last_unix:
                last_unix = event_unix
                last_conf = float(row.get("confidence") or 0.0)
                last_regime = regime
                last_side = side

    return dict(counts), total, last_unix, last_conf, last_regime, last_side


def open_positions_detail_from_ledger(path: Path) -> Dict[str, Dict[str, Any]]:
    """Latest open event per position_id from ledger jsonl."""
    opens: Dict[str, Dict[str, Any]] = {}
    for row in _iter_jsonl(path):
        if str(row.get("event") or "").lower() != "open":
            continue
        position_id = str(row.get("position_id") or "")
        if not position_id:
            continue
        trade = row.get("trade") or {}
        opens[position_id] = {
            "stop_loss": trade.get("stop_loss"),
            "take_profit": trade.get("take_profit"),
            "strategy": trade.get("strategy"),
            "confidence": trade.get("confidence"),
            "entry_timestamp": trade.get("entry_timestamp"),
            "entry_price": trade.get("entry_price"),
            "size": trade.get("size"),
            "side": trade.get("side"),
            "regime": _regime_name(trade.get("regime")),
        }
    return opens


def scan_open_positions_ledger(path: Path) -> Tuple[Dict[Tuple[str, str], int], int]:
    counts: DefaultDict[Tuple[str, str], int] = defaultdict(int)
    total = 0
    for row in _iter_jsonl(path):
        if str(row.get("event") or "").lower() != "open":
            continue
        trade = row.get("trade") or {}
        side = str(trade.get("side") or row.get("side") or "unknown").lower()
        regime = _regime_name(trade.get("regime") or row.get("regime"))
        counts[(regime, side)] += 1
        total += 1
    return dict(counts), total


def scan_closed_trades_ledger(path: Path) -> Tuple[Dict[Tuple[str, str, str], int], Dict[str, float], int, float]:
    counts: DefaultDict[Tuple[str, str, str], int] = defaultdict(int)
    pnl_by_regime: DefaultDict[str, float] = defaultdict(float)
    total = 0
    pnl_total = 0.0
    for row in _iter_jsonl(path):
        side = str(row.get("side") or "unknown").lower()
        regime = _regime_name(row.get("regime"))
        exit_reason = str(row.get("exit_reason") or "unknown")
        counts[(regime, exit_reason, side)] += 1
        pnl = float(row.get("net_pnl") or row.get("pnl") or 0.0)
        pnl_by_regime[regime] += pnl
        pnl_total += pnl
        total += 1
    return dict(counts), dict(pnl_by_regime), total, pnl_total


def scan_soak_events(
    project_root: Path,
    *,
    ledger_arm: str,
    soak_arm: Optional[str] = None,
    ledger_dir: Optional[Path] = None,
) -> SoakEventScan:
    """Build event aggregates for one soak arm."""
    ledger_dir = ledger_dir or (project_root / "logs" / "paper_status" / "ledger")
    result = SoakEventScan()

    signal_paths = signal_jsonl_paths(
        project_root,
        soak_arm=soak_arm,
        ledger_arm=ledger_arm,
    )
    (
        result.signals_by_regime_side,
        result.signals_total,
        result.last_signal_unix,
        result.last_signal_confidence,
        result.last_signal_regime,
        result.last_signal_side,
    ) = scan_paper_signals(signal_paths)

    opens_path = ledger_dir / f"{ledger_arm}_open_positions.jsonl"
    result.opens_by_regime_side, result.opens_total = scan_open_positions_ledger(opens_path)

    closes_path = ledger_dir / f"{ledger_arm}_closed_trades.jsonl"
    (
        result.closes_by_regime_exit_side,
        result.closed_pnl_by_regime,
        result.closes_total,
        result.closed_pnl_total,
    ) = scan_closed_trades_ledger(closes_path)

    return result