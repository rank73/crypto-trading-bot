"""Entry-cap counting with stale-loser exemption (winners still count)."""

from __future__ import annotations

from typing import Any, Dict, Optional

from trading_bot.live_signal_filters import (
    _side_from_open_entry,
)


def _mark_from_open_entry(entry: dict) -> Optional[float]:
    pos = entry.get("position")
    if pos is None:
        return None
    for attr in ("current_price", "mark_price", "last_price"):
        val = getattr(pos, attr, None)
        if val is not None and float(val) > 0:
            return float(val)
    return None


def unrealized_return_pct(entry: dict, *, mark_price: Optional[float] = None) -> Optional[float]:
    pos = entry.get("position")
    if pos is None:
        return None
    entry_px = float(getattr(pos, "entry_price", 0) or 0)
    if entry_px <= 0:
        return None
    mark = mark_price if mark_price is not None else _mark_from_open_entry(entry)
    if mark is None or mark <= 0:
        return None
    side = str(getattr(pos, "side", "long")).lower()
    if side == "short":
        return (entry_px - mark) / entry_px
    return (mark - entry_px) / entry_px


def counts_toward_entry_cap(
    entry: dict,
    *,
    rotation_rules: Optional[Dict[str, Any]] = None,
    mark_price: Optional[float] = None,
) -> bool:
    """
    Whether an open leg occupies a scale-in / same-side cap slot.

    When stale_rotation is enabled, underwater legs are exempt so recovery
    scale-ins can fire while winners remain open.
    """
    rules = rotation_rules or {}
    if not rules.get("enabled"):
        return True

    ret = unrealized_return_pct(entry, mark_price=mark_price)
    if ret is None:
        return True

    preserve = float(rules.get("preserve_winner_return_pct", 0.003))
    if ret >= preserve:
        return True

    if rules.get("exempt_losers", True) and ret < 0:
        return False

    return True


def count_same_side_symbol_toward_cap(
    opens: list,
    *,
    symbol: str,
    side_key: str,
    rotation_rules: Optional[Dict[str, Any]] = None,
) -> int:
    total = 0
    for entry in opens:
        if _side_from_open_entry(entry) != side_key:
            continue
        if getattr(entry.get("position"), "symbol", None) != symbol:
            continue
        mark = _mark_from_open_entry(entry)
        if counts_toward_entry_cap(entry, rotation_rules=rotation_rules, mark_price=mark):
            total += 1
    return total