"""
Slot release — free cap slots by closing fee-positive, economically idle legs.

Not a take-profit: only closes a position when a new qualified entry would
otherwise be blocked and the leg has cleared the technical-win floor while
remaining below the preserve-winner band.
"""

from __future__ import annotations

from typing import Any, Dict, List, Optional

from trading_bot.entry_guard_cap_count import unrealized_return_pct
from trading_bot.fee_math import technical_win_pct
from trading_bot.live_signal_filters import (
    _entry_timestamp_from_open_entry,
    _regime_from_open_entry,
    _resolve_live_entry_guards_config,
    _side_from_open_entry,
)
from trading_bot.models import Signal


def resolve_slot_release_rules(guards_cfg: Dict[str, Any]) -> Dict[str, Any]:
    global_rules = guards_cfg.get("global") or {}
    rules = global_rules.get("slot_release") or {}
    if not isinstance(rules, dict):
        return {"enabled": False}
    return rules


def _resolve_preserve_return_pct(rules: Dict[str, Any]) -> float:
    """Global winner ceiling — never slot-release at/above this return."""
    return float(rules.get("preserve_return_pct", 0.01))


def _is_regime_slot_release_enabled(
    guards_cfg: Optional[Dict[str, Any]],
    regime_key: str,
) -> bool:
    if not guards_cfg:
        return True
    regime_rules = (guards_cfg.get("regimes") or {}).get(regime_key) or {}
    slot = regime_rules.get("slot_release") or {}
    if isinstance(slot, dict) and "enabled" in slot:
        return bool(slot.get("enabled"))
    return True


def _resolve_regime_preserve_floor(
    rules: Dict[str, Any],
    *,
    guards_cfg: Optional[Dict[str, Any]] = None,
    regime_key: Optional[str] = None,
) -> Optional[float]:
    """
    Per-regime climb floor for runner legs (e.g. low_vol_ranging @ 4%).

    Regime-level preserve_return_pct is a *minimum* return before release is
    allowed — legs still climbing toward the TP/trail zone stay protected.
    """
    if regime_key:
        by_regime = rules.get("preserve_return_pct_by_regime") or {}
        if isinstance(by_regime, dict) and regime_key in by_regime:
            return float(by_regime[regime_key])

        if guards_cfg:
            regime_rules = (guards_cfg.get("regimes") or {}).get(regime_key) or {}
            slot = regime_rules.get("slot_release") or {}
            if isinstance(slot, dict) and "preserve_return_pct" in slot:
                return float(slot["preserve_return_pct"])

    return None


def slot_release_thresholds(
    rules: Dict[str, Any],
    *,
    fee_rate: float,
    guards_cfg: Optional[Dict[str, Any]] = None,
    regime_key: Optional[str] = None,
) -> Dict[str, float]:
    """
    Thresholds for victim eligibility.

    ``victim_min_return``:
      - ``break_even`` (default when set): gross move above round-trip fees (percent points)
      - ``technical_win``: fee_multiplier × break-even (legacy)
      - numeric: explicit percent points (e.g. 0.4 for 0.4%)
    """
    from trading_bot.fee_math import round_trip_fee_pct_display

    multiplier = float(rules.get("fee_multiplier", 2.0))
    tech = float(rules.get("technical_win_pct") or 0.0)
    if tech <= 0:
        tech = technical_win_pct(fee_rate, multiplier=multiplier)
    break_even = round_trip_fee_pct_display(fee_rate)  # e.g. 0.2 for 0.1%/leg

    min_mode = rules.get("victim_min_return", "break_even")
    if isinstance(min_mode, (int, float)):
        victim_min = float(min_mode)
    elif str(min_mode).lower() in ("technical_win", "technical", "tech"):
        victim_min = tech
    else:
        # break_even (owner default 2026-07-20)
        victim_min = break_even

    preserve = _resolve_preserve_return_pct(rules)
    floor = _resolve_regime_preserve_floor(
        rules, guards_cfg=guards_cfg, regime_key=regime_key
    )
    out: Dict[str, float] = {
        "technical_win_pct": tech,
        "break_even_pct": break_even,
        "victim_min_return_pct": victim_min,
        "preserve_return_pct": preserve,
        "min_age_hours": float(rules.get("min_age_hours", 6.0)),
    }
    if floor is not None:
        out["regime_preserve_floor_pct"] = floor
    return out


def _age_hours(entry: dict, *, signal_ts: Any) -> Optional[float]:
    import pandas as pd

    entry_ts = _entry_timestamp_from_open_entry(entry)
    if entry_ts is None:
        return None
    ref = pd.Timestamp(signal_ts)
    if ref.tzinfo is None:
        ref = ref.tz_localize("UTC")
    else:
        ref = ref.tz_convert("UTC")
    return float((ref - entry_ts).total_seconds() / 3600.0)


def _position_id(entry: dict) -> str:
    return str(entry.get("id") or entry.get("position_id") or "")


def _notional(entry: dict) -> float:
    pos = entry.get("position")
    if pos is None:
        return 0.0
    px = float(getattr(pos, "entry_price", 0) or 0)
    sz = float(getattr(pos, "size", 0) or 0)
    return px * sz


def is_release_eligible(
    entry: dict,
    *,
    rules: Dict[str, Any],
    fee_rate: float,
    signal_ts: Any,
    guards_cfg: Optional[Dict[str, Any]] = None,
) -> tuple[bool, str]:
    """Return (eligible, reason) for a single open leg."""
    if not rules.get("enabled"):
        return False, "disabled"

    regime_key = _regime_from_open_entry(entry)
    if not _is_regime_slot_release_enabled(guards_cfg, regime_key):
        return False, "regime_slot_release_disabled"
    thresholds = slot_release_thresholds(
        rules,
        fee_rate=fee_rate,
        guards_cfg=guards_cfg,
        regime_key=regime_key,
    )
    ret = unrealized_return_pct(entry)
    if ret is None:
        return False, "no_mark"

    ret_pct = ret * 100.0
    victim_min = float(
        thresholds.get("victim_min_return_pct", thresholds.get("technical_win_pct", 0.0))
    )
    if ret_pct <= victim_min:
        # Strictly above break-even / configured floor (not "at" BE).
        be = float(thresholds.get("break_even_pct", victim_min))
        reason = (
            "below_break_even"
            if abs(victim_min - be) < 1e-9
            else "below_victim_min"
        )
        return False, reason
    floor = thresholds.get("regime_preserve_floor_pct")
    if floor is not None and ret_pct < floor * 100.0:
        return False, "below_regime_preserve_floor"
    if ret_pct >= thresholds["preserve_return_pct"] * 100.0:
        return False, "preserve_winner"

    age = _age_hours(entry, signal_ts=signal_ts)
    if age is not None and age < thresholds["min_age_hours"]:
        return False, "too_young"

    return True, "eligible"


def select_slot_release_candidate(
    opens: List[dict],
    *,
    symbol: str,
    side_key: str,
    rules: Dict[str, Any],
    fee_rate: float,
    signal_ts: Any,
    guards_cfg: Optional[Dict[str, Any]] = None,
) -> Optional[dict]:
    """
    Pick the best leg to close for slot release.

    Preference: oldest entry, then smallest notional (minimize churn impact).
    """
    if not rules.get("enabled"):
        return None

    candidates: List[dict] = []
    for entry in opens:
        if _side_from_open_entry(entry) != side_key:
            continue
        if getattr(entry.get("position"), "symbol", None) != symbol:
            continue
        ok, _ = is_release_eligible(
            entry,
            rules=rules,
            fee_rate=fee_rate,
            signal_ts=signal_ts,
            guards_cfg=guards_cfg,
        )
        if ok:
            candidates.append(entry)

    if not candidates:
        return None

    def sort_key(entry: dict) -> tuple:
        import pandas as pd

        entry_ts = _entry_timestamp_from_open_entry(entry)
        ts_ord = entry_ts.value if entry_ts is not None else 0
        if entry_ts is not None and hasattr(entry_ts, "value"):
            ts_ord = entry_ts.value
        elif entry_ts is not None:
            ts_ord = pd.Timestamp(entry_ts).value
        return (ts_ord, _notional(entry))

    candidates.sort(key=sort_key)
    return candidates[0]


def _incoming_is_exceptional(
    sig: Signal,
    *,
    rules: Dict[str, Any],
    config: Any,
    opens: List[dict],
    side_key: str,
    signal_ts: Any,
    market_window: Any = None,
) -> bool:
    """Gate slot-release on exceptional incoming quality when configured."""
    if not rules.get("require_exceptional_incoming", False):
        return True
    from trading_bot.entry_guard_scale_in import evaluate_exceptional_entry

    gates = {
        "min_confidence": rules.get("min_confidence", 0.80),
        "max_stoch_k": rules.get("max_stoch_k", 12),
        "min_spacing_minutes": rules.get("min_spacing_minutes", 0),
        "min_atr_pct": rules.get("min_atr_pct"),
        "require_stoch_k": rules.get("require_stoch_k", True),
    }
    # Spacing for *release* is about the new entry quality, not stack spam —
    # default min_spacing 0 unless yaml sets it.
    result = evaluate_exceptional_entry(
        confidence=getattr(sig, "confidence", None),
        market_window=market_window,
        opens=opens,
        symbol=sig.symbol,
        side_key=side_key,
        signal_ts=signal_ts
        if hasattr(signal_ts, "tzinfo")
        else __import__("pandas").Timestamp(signal_ts),
        config=config,
        gates=gates,
    )
    return bool(result.get("qualified"))


def attempt_slot_release_for_signal(
    sig: Signal,
    *,
    config: Any,
    opens: List[dict],
    side_key: str,
    signal_ts: Any,
    market_window: Any = None,
) -> bool:
    """
    When cap blocks a qualified entry, attach slot_release_position_id if a leg
    can be closed. Returns True if the signal should proceed (not cap-rejected).

    With ``require_exceptional_incoming: true``, only exceptional new signals
    may force a break-even+ victim release.
    """
    guards_cfg = _resolve_live_entry_guards_config(config)
    global_rules = guards_cfg.get("global") or {}
    rules = global_rules.get("slot_release") or {}
    if not isinstance(rules, dict) or not rules.get("enabled"):
        return False
    if not rules.get("rotate_only_when_cap_blocked", True):
        return False

    if not _incoming_is_exceptional(
        sig,
        rules=rules,
        config=config,
        opens=opens,
        side_key=side_key,
        signal_ts=signal_ts,
        market_window=market_window,
    ):
        return False

    fee_rate = float(getattr(config, "FEE_RATE", 0.001) or 0.001)
    candidate = select_slot_release_candidate(
        opens,
        symbol=sig.symbol,
        side_key=side_key,
        rules=rules,
        fee_rate=fee_rate,
        signal_ts=signal_ts,
        guards_cfg=guards_cfg,
    )
    if candidate is None:
        return False

    pid = _position_id(candidate)
    if not pid:
        return False
    sig.slot_release_position_id = pid
    return True