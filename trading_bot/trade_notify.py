"""Champion trade notifications — append-only event log + Telegram formatting."""

from __future__ import annotations

import json
import logging
import os
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, Optional, Set

import pandas as pd

logger = logging.getLogger(__name__)

DEFAULT_EVENTS_PATH = Path("logs/paper_status/ledger/champion_trade_notify.jsonl")
_CAP_BLOCK_BAR_MINUTES = 15
_cap_block_seen: Set[str] = set()


def _replay_mode() -> bool:
    """Offline replay/backtest — never append to live notify ledgers."""
    return os.environ.get("PAPER_SOAK_REPLAY", "").strip().lower() in {
        "1",
        "true",
        "yes",
        "on",
    }


def reset_cap_block_notify_dedup() -> None:
    """Test helper — clear in-process cap-block dedup state."""
    _cap_block_seen.clear()


def _cap_block_bar_key(ts: Any) -> Optional[str]:
    if ts is None:
        return None
    try:
        parsed = pd.Timestamp(ts)
        if parsed.tzinfo is None:
            parsed = parsed.tz_localize("UTC")
        else:
            parsed = parsed.tz_convert("UTC")
        minute_bucket = (parsed.minute // _CAP_BLOCK_BAR_MINUTES) * _CAP_BLOCK_BAR_MINUTES
        bar_open = parsed.replace(
            minute=minute_bucket, second=0, microsecond=0, nanosecond=0
        )
        return bar_open.isoformat()
    except Exception:
        return None


def _cap_block_dedup_key(
    *,
    symbol: str,
    side: str,
    reason: str,
    signal_ts: Any = None,
) -> Optional[str]:
    bar_key = _cap_block_bar_key(signal_ts)
    if not bar_key:
        return None
    return f"{symbol}|{side}|{reason}|{bar_key}"


def cap_block_notify_enabled() -> bool:
    """True when cap-block ledger events (and Telegram relay) are allowed."""
    raw = os.environ.get("TRADE_NOTIFY_CAP_BLOCK", "0").strip().lower()
    return raw in ("1", "true", "yes", "on")


def _cap_block_notify_enabled() -> bool:
    return cap_block_notify_enabled()


def _events_enabled() -> bool:
    raw = os.environ.get("TRADE_NOTIFY_EVENTS", "1").strip().lower()
    return raw not in ("0", "false", "no", "off")


def resolve_events_path(arm: str = "champion") -> Path:
    override = os.environ.get("TRADE_NOTIFY_EVENTS_FILE", "").strip()
    if override:
        return Path(override)
    return Path("logs/paper_status/ledger") / f"{arm}_trade_notify.jsonl"


def _fmt_ts(raw: Any) -> str:
    if not raw:
        return datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC")
    try:
        dt = datetime.fromisoformat(str(raw).replace("Z", "+00:00"))
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return dt.astimezone(timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC")
    except (TypeError, ValueError):
        return str(raw)


def _fmt_price(val: Any) -> str:
    if val is None:
        return "—"
    try:
        return f"${float(val):,.2f}"
    except (TypeError, ValueError):
        return str(val)


def _fmt_money(val: Any, *, signed: bool = False) -> str:
    if val is None:
        return "—"
    try:
        n = float(val)
    except (TypeError, ValueError):
        return str(val)
    return f"{n:+,.2f}" if signed else f"{n:,.2f}"


def _regime_label(regime: Any) -> str:
    if isinstance(regime, dict):
        return str(regime.get("regime") or regime.get("name") or "unknown")
    return str(regime or "unknown")


def _side_action(side: str) -> str:
    s = str(side or "").lower()
    if s == "long":
        return "BUY"
    if s == "short":
        return "SELL"
    return s.upper() or "?"


def _distance_pct(entry: float, target: Optional[float], side: str) -> Optional[float]:
    if not entry or target is None:
        return None
    try:
        entry_f = float(entry)
        target_f = float(target)
    except (TypeError, ValueError):
        return None
    if entry_f <= 0:
        return None
    side_l = str(side or "long").lower()
    if side_l == "long":
        return (target_f - entry_f) / entry_f * 100.0
    return (entry_f - target_f) / entry_f * 100.0


def _sl_tp_lines(
    entry: float,
    side: str,
    stop_loss: Any,
    take_profit: Any,
) -> list[str]:
    lines: list[str] = []
    if stop_loss is not None:
        sl_dist = _distance_pct(entry, stop_loss, side)
        lines.append(f"SL: {_fmt_price(stop_loss)}" + (f" ({sl_dist:+.2f}%)" if sl_dist is not None else ""))
    else:
        lines.append("SL: —")
    if take_profit is not None:
        tp_dist = _distance_pct(entry, take_profit, side)
        lines.append(f"TP: {_fmt_price(take_profit)}" + (f" ({tp_dist:+.2f}%)" if tp_dist is not None else ""))
    else:
        lines.append("TP: —")
    return lines


def enqueue_event(kind: str, payload: Dict[str, Any], *, arm: str = "champion") -> None:
    """Append one notification event (non-blocking, no network)."""
    if _replay_mode():
        return
    if not _events_enabled():
        return
    record = {
        "kind": kind,
        "ts": datetime.now(timezone.utc).isoformat(),
        "arm": arm,
        "payload": payload,
    }
    path = resolve_events_path(arm)
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open("a", encoding="utf-8") as handle:
            handle.write(json.dumps(record, default=str) + "\n")
    except OSError as err:
        logger.debug("[TradeNotify] event append failed: %s", err)


def format_event(record: Dict[str, Any]) -> str:
    kind = str(record.get("kind") or "event")
    payload = record.get("payload") or {}
    ts = _fmt_ts(record.get("ts"))

    if kind == "open":
        return _format_open(ts, payload)
    if kind == "close":
        return _format_close(ts, payload)
    if kind == "cap_block":
        return _format_cap_block(ts, payload)
    if kind == "slot_release":
        return _format_slot_release(ts, payload)
    return f"Champion {kind}\n{ts}\n{json.dumps(payload, default=str)[:500]}"


def _format_open(ts: str, p: Dict[str, Any]) -> str:
    side = str(p.get("side") or "long")
    entry = float(p.get("entry_price") or 0)
    lines = [
        "🟢 OPEN",
        ts,
        f"{p.get('position_id')} · {p.get('symbol')} · {_side_action(side)}",
        f"Entry: {_fmt_price(entry)} · Size: {float(p.get('size') or 0):.6f}",
        f"Notional: ${_fmt_money(p.get('deployed_notional'))}",
        f"Conf: {float(p.get('confidence') or 0):.3f} · Regime: {_regime_label(p.get('regime'))}",
        f"Strategy: {p.get('strategy') or '—'}",
    ]
    lines.extend(_sl_tp_lines(entry, side, p.get("stop_loss"), p.get("take_profit")))
    if p.get("open_slots"):
        lines.append(f"Book: {p.get('open_slots')}/{p.get('max_slots') or '?'} open")
    return "\n".join(lines)


def _format_close(ts: str, p: Dict[str, Any]) -> str:
    reason = str(p.get("exit_reason") or "close")
    icon = "✅" if reason == "take_profit" else "🔴" if reason == "stop_loss" else "📤"
    if reason == "slot_release":
        icon = "♻️"
    side = str(p.get("side") or "long")
    entry = float(p.get("entry_price") or 0)
    exit_px = float(p.get("exit_price") or 0)
    lines = [
        f"{icon} CLOSE · {reason.upper()}",
        ts,
        f"{p.get('position_id')} · {p.get('symbol')} · {_side_action(side)}",
        f"Entry: {_fmt_price(entry)} → Exit: {_fmt_price(exit_px)}",
        f"Net PnL: {_fmt_money(p.get('net_pnl'), signed=True)} · Return: {float(p.get('return_pct') or 0):+.2f}%",
        f"Hold: {float(p.get('hold_hours') or 0):.1f}h · Conf: {float(p.get('confidence') or 0):.3f}",
        f"Regime: {_regime_label(p.get('regime'))} · Strategy: {p.get('strategy') or '—'}",
    ]
    lines.extend(_sl_tp_lines(entry, side, p.get("stop_loss"), p.get("take_profit")))
    return "\n".join(lines)


def _format_cap_block(ts: str, p: Dict[str, Any]) -> str:
    lines = [
        "⛔ CAP BLOCK",
        ts,
        f"{p.get('symbol')} · {_side_action(str(p.get('side') or 'long'))} blocked",
        f"Reason: {p.get('reason') or 'cap'}",
        f"Conf: {float(p.get('confidence') or 0):.3f} · Regime: {_regime_label(p.get('regime'))}",
        f"Strategy: {p.get('strategy') or '—'}",
    ]
    if p.get("open_slots") is not None:
        lines.append(f"Book: {p.get('open_slots')}/{p.get('max_slots') or '?'} open")
    if p.get("atr_pct") is not None:
        lines.append(f"ATR%: {float(p['atr_pct']) * 100:.3f}%")
    return "\n".join(lines)


def _format_slot_release(ts: str, p: Dict[str, Any]) -> str:
    lines = [
        "♻️ SLOT RELEASE",
        ts,
        f"Release: {p.get('release_position_id')} @ {_fmt_price(p.get('release_exit_price'))}",
        f"For entry: {p.get('symbol')} · {_side_action(str(p.get('side') or 'long'))}",
        f"Conf: {float(p.get('confidence') or 0):.3f} · Regime: {_regime_label(p.get('regime'))}",
        f"Strategy: {p.get('strategy') or '—'}",
    ]
    if p.get("release_pnl") is not None:
        lines.append(f"Released leg uPnL est: {_fmt_money(p.get('release_pnl'), signed=True)}")
    return "\n".join(lines)


def notify_open(
    *,
    position_id: str,
    position: Any,
    trade: Dict[str, Any],
    deployed_notional: Optional[float] = None,
    open_slots: Optional[int] = None,
    max_slots: Optional[int] = None,
    arm: str = "champion",
) -> None:
    regime = trade.get("regime")
    enqueue_event(
        "open",
        {
            "position_id": position_id,
            "symbol": getattr(position, "symbol", trade.get("symbol")),
            "side": getattr(position, "side", trade.get("side")),
            "size": getattr(position, "size", trade.get("size")),
            "entry_price": getattr(position, "entry_price", trade.get("entry_price")),
            "stop_loss": getattr(position, "stop_loss", None) or trade.get("stop_loss"),
            "take_profit": getattr(position, "take_profit", None) or trade.get("take_profit"),
            "confidence": trade.get("confidence"),
            "strategy": trade.get("strategy") or trade.get("strategy_name"),
            "regime": regime,
            "entry_timestamp": trade.get("entry_timestamp"),
            "deployed_notional": deployed_notional,
            "open_slots": open_slots,
            "max_slots": max_slots,
        },
        arm=arm,
    )


def notify_close(record: Dict[str, Any], *, arm: str = "champion") -> None:
    enqueue_event("close", dict(record), arm=arm)


def notify_cap_block(
    signal: Any,
    reason: str,
    *,
    atr_pct: Optional[float] = None,
    open_slots: Optional[int] = None,
    max_slots: Optional[int] = None,
    arm: str = "champion",
) -> None:
    if _replay_mode() or not _cap_block_notify_enabled():
        return
    signal_ts = getattr(signal, "timestamp", None) or datetime.now(timezone.utc)
    dedup_key = _cap_block_dedup_key(
        symbol=str(getattr(signal, "symbol", "") or ""),
        side=str(getattr(signal, "side", "") or ""),
        reason=str(reason),
        signal_ts=signal_ts,
    )
    if dedup_key is not None:
        if dedup_key in _cap_block_seen:
            return
        _cap_block_seen.add(dedup_key)
    enqueue_event(
        "cap_block",
        {
            "symbol": getattr(signal, "symbol", ""),
            "side": getattr(signal, "side", ""),
            "reason": reason,
            "confidence": getattr(signal, "confidence", None),
            "strategy": getattr(signal, "strategy_name", None),
            "regime": getattr(signal, "regime", None),
            "atr_pct": atr_pct,
            "open_slots": open_slots,
            "max_slots": max_slots,
        },
        arm=arm,
    )


def notify_slot_release(
    *,
    release_position_id: str,
    release_exit_price: float,
    signal: Any,
    release_pnl: Optional[float] = None,
    arm: str = "champion",
) -> None:
    enqueue_event(
        "slot_release",
        {
            "release_position_id": release_position_id,
            "release_exit_price": release_exit_price,
            "symbol": getattr(signal, "symbol", ""),
            "side": getattr(signal, "side", ""),
            "confidence": getattr(signal, "confidence", None),
            "strategy": getattr(signal, "strategy_name", None),
            "regime": getattr(signal, "regime", None),
            "release_pnl": release_pnl,
        },
        arm=arm,
    )