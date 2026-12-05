"""
Price/structure-aware entry filters — block post-TP chase and extended highs.

Gated by entry_anti_chase.enabled in config.
"""

from __future__ import annotations

import json
import logging
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional

import pandas as pd

from trading_bot.grc_structure import compute_rsi
from trading_bot.models import Signal
from trading_bot.soak_persistence import DEFAULT_LEDGER_DIR, resolve_soak_arm
from trading_bot.strategies.helpers.regime_utils import normalize_regime_key_for_sizing

logger = logging.getLogger(__name__)


def anti_chase_cfg(config: Any) -> Dict[str, Any]:
    return getattr(config, "ENTRY_ANTI_CHASE", None) or getattr(config, "entry_anti_chase", None) or {}


def anti_chase_enabled(config: Any) -> bool:
    return bool(anti_chase_cfg(config).get("enabled", False))


def _is_long(signal: Signal) -> bool:
    return str(signal.side or "").lower() in ("long", "buy")


def _closed_trades_path(config: Any) -> Path:
    arm = resolve_soak_arm(config)
    ledger_dir = getattr(config, "_ledger_dir", None) or DEFAULT_LEDGER_DIR
    return Path(ledger_dir) / f"{arm}_closed_trades.jsonl"


def _parse_ts(value: Any) -> Optional[pd.Timestamp]:
    if value is None:
        return None
    try:
        ts = pd.Timestamp(value)
        if ts.tzinfo is None:
            ts = ts.tz_localize("UTC")
        else:
            ts = ts.tz_convert("UTC")
        return ts
    except Exception:
        return None


def resolve_tp_reference_price(
    config: Any,
    *,
    symbol: str,
    lookback_hours: float = 48.0,
    use_max_in_lookback: bool = True,
    now: Optional[pd.Timestamp] = None,
) -> Optional[float]:
    """
    Reference TP exit price for re-entry ceiling.

    Uses max (or most recent) take_profit exit for matching symbol longs within lookback.
    """
    path = _closed_trades_path(config)
    if not path.is_file():
        return None

    ref_now = now or pd.Timestamp.now(tz="UTC")
    cutoff = ref_now - pd.Timedelta(hours=lookback_hours)
    cache_key = (str(path), lookback_hours, use_max_in_lookback, ref_now.floor("min").isoformat())
    cached = getattr(config, "_anti_chase_tp_cache", None)
    if cached and cached[0] == cache_key:
        return cached[1]

    prices: List[float] = []
    try:
        for line in path.read_text().splitlines():
            line = line.strip()
            if not line:
                continue
            row = json.loads(line)
            if str(row.get("exit_reason", "")).lower() != "take_profit":
                continue
            if str(row.get("side", "")).lower() not in ("long", "buy"):
                continue
            if symbol and str(row.get("symbol", "")) != symbol:
                continue
            closed_at = _parse_ts(row.get("closed_at") or row.get("exit_timestamp"))
            if closed_at is not None and closed_at < cutoff:
                continue
            exit_price = row.get("exit_price")
            if exit_price is None:
                continue
            prices.append(float(exit_price))
    except (OSError, json.JSONDecodeError, TypeError, ValueError) as exc:
        logger.debug("[AntiChase] ledger scan skip: %s", exc)
        return None

    result: Optional[float] = None
    if prices:
        result = max(prices) if use_max_in_lookback else prices[-1]

    setattr(config, "_anti_chase_tp_cache", (cache_key, result))
    return result


def _proposed_entry_price(
    signal: Signal,
    *,
    market_window: Optional[pd.DataFrame] = None,
    snapshot: Optional[Dict[str, Any]] = None,
) -> Optional[float]:
    if signal.price is not None:
        return float(signal.price)
    if snapshot and snapshot.get("close") is not None:
        return float(snapshot["close"])
    if market_window is not None and not market_window.empty and "close" in market_window.columns:
        return float(market_window["close"].iloc[-1])
    return None


def _regime_key(regime_info: Optional[Dict[str, Any]]) -> str:
    if not regime_info:
        return "default"
    raw = regime_info.get("regime") if isinstance(regime_info.get("regime"), str) else regime_info.get("regime")
    if isinstance(raw, dict):
        raw = raw.get("regime")
    return normalize_regime_key_for_sizing(str(raw or "default"))


def apply_reentry_ceiling_filter(
    signals: List[Signal],
    config: Any,
    *,
    market_window: Optional[pd.DataFrame] = None,
    snapshot: Optional[Dict[str, Any]] = None,
    soak_metrics: Any = None,
    record_drop: Any = None,
    now: Optional[pd.Timestamp] = None,
) -> List[Signal]:
    """
    Veto long entries at/above recent TP exit band.

    entry >= reference_tp * min_below_last_tp_ratio → reentry_above_tp_band
    """
    if not anti_chase_enabled(config) or not signals:
        return signals

    rules = anti_chase_cfg(config).get("reentry_ceiling") or {}
    if not rules.get("enabled", True):
        return signals

    lookback_hours = float(rules.get("lookback_hours", 48))
    use_max = bool(rules.get("use_max_tp_in_lookback", True))
    ratio = float(rules.get("min_below_last_tp_ratio", 0.995))

    kept: List[Signal] = []
    for sig in signals:
        if not _is_long(sig):
            kept.append(sig)
            continue

        ref_tp = resolve_tp_reference_price(
            config,
            symbol=str(sig.symbol or ""),
            lookback_hours=lookback_hours,
            use_max_in_lookback=use_max,
            now=now,
        )
        if ref_tp is None or ref_tp <= 0:
            kept.append(sig)
            continue

        entry_px = _proposed_entry_price(sig, market_window=market_window, snapshot=snapshot)
        if entry_px is None:
            kept.append(sig)
            continue

        ceiling = ref_tp * ratio
        if entry_px >= ceiling:
            if record_drop:
                record_drop(
                    soak_metrics,
                    "reentry_above_tp_band",
                    symbol=str(sig.symbol or ""),
                    side=str(sig.side or ""),
                    strategy_name=str(getattr(sig, "strategy_name", "") or ""),
                )
            logger.info(
                "[AntiChase] reentry_above_tp_band veto %s entry=%.2f ceiling=%.2f ref_tp=%.2f",
                sig.symbol,
                entry_px,
                ceiling,
                ref_tp,
            )
            continue

        kept.append(sig)

    return kept


def apply_extension_guard_filter(
    signals: List[Signal],
    config: Any,
    *,
    market_window: Optional[pd.DataFrame] = None,
    snapshot: Optional[Dict[str, Any]] = None,
    regime_info: Optional[Dict[str, Any]] = None,
    soak_metrics: Any = None,
    record_drop: Any = None,
) -> List[Signal]:
    """
    Block new longs when price is extended near rolling highs with elevated RSI.
    """
    if not anti_chase_enabled(config) or not signals:
        return signals

    rules = anti_chase_cfg(config).get("extension_guard") or {}
    if not rules.get("enabled", True):
        return signals

    if market_window is None or market_window.empty or "high" not in market_window.columns:
        return signals

    regimes = {normalize_regime_key_for_sizing(str(r)) for r in (rules.get("regimes") or ["bear_trend"])}
    current_regime = _regime_key(regime_info)
    if current_regime not in regimes:
        return signals

    hours = float(rules.get("rolling_high_hours", 48))
    tf_min = 15
    bars = max(10, int(hours * 60 / tf_min))
    work = market_window.tail(bars)
    rolling_high = float(work["high"].max())
    price = float(work["close"].iloc[-1])
    if snapshot and snapshot.get("close") is not None:
        price = float(snapshot["close"])
    rsi = float(snapshot.get("rsi_14")) if snapshot and snapshot.get("rsi_14") is not None else compute_rsi(work["close"])

    high_ratio = float(rules.get("rolling_high_ratio", 0.98))
    rsi_min = float(rules.get("rsi_min", 55))
    extended = price >= rolling_high * high_ratio and rsi >= rsi_min

    if not extended:
        return signals

    kept: List[Signal] = []
    for sig in signals:
        if not _is_long(sig):
            kept.append(sig)
            continue
        if record_drop:
            record_drop(
                soak_metrics,
                "extension_guard",
                symbol=str(sig.symbol or ""),
                side=str(sig.side or ""),
                strategy_name=str(getattr(sig, "strategy_name", "") or ""),
            )
        logger.info(
            "[AntiChase] extension_guard veto %s price=%.2f roll_high=%.2f rsi=%.1f regime=%s",
            sig.symbol,
            price,
            rolling_high,
            rsi,
            current_regime,
        )
    return kept