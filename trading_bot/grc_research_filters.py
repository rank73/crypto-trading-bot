"""
GRC bear-spot research filters — structure gate + defensive rotation.

Gated by grc_research.enabled in config. Spot-only: blocks longs, never opens shorts.
"""

from __future__ import annotations

import logging
from typing import Any, Dict, List, Optional

import pandas as pd

from trading_bot.grc_structure import live_structure_snapshot
from trading_bot.models import Signal

logger = logging.getLogger(__name__)


def grc_research_cfg(config: Any) -> Dict[str, Any]:
    return getattr(config, "GRC_RESEARCH", None) or getattr(config, "grc_research", None) or {}


def grc_research_enabled(config: Any) -> bool:
    cfg = grc_research_cfg(config)
    return bool(cfg.get("enabled", False))


def _is_long(signal: Signal) -> bool:
    return str(signal.side or "").lower() in ("long", "buy")


def _attach_grc_meta(signal: Signal, snapshot: Dict[str, Any], tag: str) -> None:
    meta = getattr(signal, "metadata", None) or {}
    if not isinstance(meta, dict):
        meta = {}
    meta["grc_structure"] = {k: v for k, v in snapshot.items() if k != "ready"}
    meta["grc_filter_tag"] = tag
    signal.metadata = meta


def apply_grc_structure_gate(
    signals: List[Signal],
    config: Any,
    snapshot: Dict[str, Any],
    *,
    soak_metrics: Any = None,
    record_drop: Any = None,
) -> List[Signal]:
    """Block longs at resistance / without support when configured."""
    if not grc_research_enabled(config) or not snapshot.get("ready"):
        return signals

    gate = grc_research_cfg(config).get("structure_gate") or {}
    if not gate.get("enabled", True):
        return signals

    block_res = bool(gate.get("block_buys_in_resistance", True))
    require_sup = bool(gate.get("require_support_for_longs", False))

    kept: List[Signal] = []
    for sig in signals:
        if not _is_long(sig):
            kept.append(sig)
            continue

        veto = False
        reason = ""
        if block_res and snapshot.get("in_resistance_zone"):
            veto, reason = True, "grc_block_resistance"
        elif require_sup and not snapshot.get("in_support_zone"):
            veto, reason = True, "grc_no_support"

        if veto:
            if record_drop:
                record_drop(
                    soak_metrics,
                    reason,
                    symbol=str(sig.symbol or ""),
                    side=str(sig.side or ""),
                    strategy_name=str(getattr(sig, "strategy_name", "") or ""),
                )
            continue

        _attach_grc_meta(sig, snapshot, "structure_pass")
        kept.append(sig)

    return kept


def apply_grc_defensive_rotation(
    signals: List[Signal],
    config: Any,
    snapshot: Dict[str, Any],
    *,
    soak_metrics: Any = None,
    record_drop: Any = None,
) -> List[Signal]:
    """
    Hybrid defensive rotation (D3): skip new longs near resistance in bear structure.

    Modes: skip_buys | hybrid | usdt_ledger (ledger trim is soak-exit layer — entry guard only here).
    """
    if not grc_research_enabled(config) or not snapshot.get("ready"):
        return signals

    rot = grc_research_cfg(config).get("defensive_rotation") or {}
    mode = str(rot.get("mode", "skip_buys")).lower()
    if mode in ("off", "false", "none"):
        return signals

    rsi_min = float(rot.get("rsi_min", 50))
    trend_gate = rot.get("structure_trends", ["bear_trend", "ranging"])

    kept: List[Signal] = []
    for sig in signals:
        if not _is_long(sig):
            kept.append(sig)
            continue

        trend = snapshot.get("structure_trend", "unknown")
        rsi = float(snapshot.get("rsi_14", 50))
        at_res = bool(snapshot.get("in_resistance_zone"))

        veto = False
        if trend in trend_gate and at_res and rsi >= rsi_min:
            veto = True

        if veto:
            reason = "grc_defensive_rotation"
            if record_drop:
                record_drop(
                    soak_metrics,
                    reason,
                    symbol=str(sig.symbol or ""),
                    side=str(sig.side or ""),
                    strategy_name=str(getattr(sig, "strategy_name", "") or ""),
                )
            logger.info(
                "[GRC] defensive_rotation %s veto %s %s trend=%s rsi=%.1f",
                mode,
                sig.symbol,
                sig.side,
                trend,
                rsi,
            )
            continue

        _attach_grc_meta(sig, snapshot, f"defensive_{mode}_pass")
        kept.append(sig)

    return kept


async def fetch_grc_market_window(
    connector: Any,
    config: Any,
    symbol: str,
    *,
    limit: Optional[int] = None,
) -> Optional[pd.DataFrame]:
    """Load 15m OHLCV for structure / anti-chase filters."""
    if connector is None:
        return None
    try:
        tf = getattr(config, "TIMEFRAME", None) or getattr(config, "BACKTEST_INTERVAL", "15m")
        if limit is None:
            anti = getattr(config, "ENTRY_ANTI_CHASE", None) or getattr(config, "entry_anti_chase", None) or {}
            ext = anti.get("extension_guard") or {}
            hours = float(ext.get("rolling_high_hours", 48))
            bar_min = 15 if str(tf).lower() == "15m" else 15
            limit = max(120, int(hours * 60 / bar_min) + 20)
        raw = await connector.fetch_ohlcv(symbol, tf, limit=limit)
        df = pd.DataFrame(raw, columns=["timestamp", "open", "high", "low", "close", "volume"])
        parsed = pd.to_datetime(df["timestamp"], unit="ms", utc=True, errors="coerce")
        if parsed.isna().mean() > 0.5:
            parsed = pd.to_datetime(df["timestamp"], unit="s", utc=True, errors="coerce")
        df["timestamp"] = parsed
        return df
    except Exception as exc:
        logger.debug("[GRC] market window fetch skip: %s", exc)
        return None


def build_grc_snapshot_from_df(df: Optional[pd.DataFrame]) -> Dict[str, Any]:
    if df is None or df.empty:
        return {"ready": False, "reason": "no_data"}
    return live_structure_snapshot(df)


def replay_market_window_limit(config: Any) -> int:
    """Match live fetch_grc_market_window bar count for replay parity."""
    anti = getattr(config, "ENTRY_ANTI_CHASE", None) or getattr(config, "entry_anti_chase", None) or {}
    ext = anti.get("extension_guard") or {}
    hours = float(ext.get("rolling_high_hours", 48))
    tf = getattr(config, "TIMEFRAME", None) or getattr(config, "BACKTEST_INTERVAL", "15m")
    bar_min = 15 if str(tf).lower() == "15m" else 15
    return max(120, int(hours * 60 / bar_min) + 20)


def slice_market_window_for_replay(
    df: Optional[pd.DataFrame],
    signal_ts: Any,
    *,
    limit: Optional[int] = None,
) -> Optional[pd.DataFrame]:
    """Slice historical OHLCV up to signal time for offline GRC / anti-chase filters."""
    if df is None or df.empty or signal_ts is None:
        return None
    work = df.copy()
    if "timestamp" not in work.columns:
        return None
    work["timestamp"] = pd.to_datetime(work["timestamp"], utc=True)
    target = pd.Timestamp(signal_ts)
    if target.tzinfo is None:
        target = target.tz_localize("UTC")
    else:
        target = target.tz_convert("UTC")
    work = work[work["timestamp"] <= target]
    if work.empty:
        return None
    bar_limit = limit if limit is not None else 120
    if len(work) > bar_limit:
        work = work.iloc[-bar_limit:]
    cols = [c for c in ("open", "high", "low", "close", "volume") if c in work.columns]
    if not cols:
        return None
    return work[cols].copy()