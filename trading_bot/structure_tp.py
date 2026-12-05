"""
Structure take-profit / extended-entry policy.

Intent (2026-07-21, revised after over-tight clamp incident):
  Block *silly* TPs on **extended** entries (price already above last N-day highest
  close). Do **not** clamp healthy 4% geo TPs when entry is still *inside* the
  N-day close range — that force-closed multi-day legs (:32–:34) at artificial TP.

Default mode ``extended_only`` (recommended):
  - entry ≤ structure  → FULL geo (no clamp)
  - entry > structure  → BLOCK if geo TP > ceiling, else FULL;
    ceiling = structure * (1 + headroom_pct); if room to ceiling < min_room → BLOCK

Legacy mode ``hybrid`` (strict; not champion default):
  - FULL / CLAMP-to-structure / BLOCK by room vs min_tp (old behavior)

Reference: prior N *completed* daily highest closes (no look-ahead).
"""

from __future__ import annotations

import logging
from dataclasses import dataclass
from typing import Any, Dict, Optional

import pandas as pd

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class StructureTpConfig:
    enabled: bool = False
    lookback_days: int = 30
    reference: str = "close"
    mode: str = "extended_only"  # extended_only | hybrid | clamp | block
    min_room_pct: Optional[float] = None
    clamp_epsilon_pct: float = 0.0
    # Allow TP this far above structure when entry is extended (default = bc4 4%).
    headroom_pct: float = 0.04
    # entry > structure * (1 + tol) counts as extended (0 = strict).
    entry_extension_tol_pct: float = 0.0


@dataclass(frozen=True)
class StructureTpResult:
    action: str  # full | clamp | block | skip
    take_profit: Optional[float]
    structure_px: Optional[float]
    room_pct: Optional[float]
    reason: str
    ceiling_px: Optional[float] = None


def structure_tp_cfg(config: Any) -> StructureTpConfig:
    raw: Dict[str, Any] = {}
    if config is None:
        return StructureTpConfig()
    if isinstance(config, dict):
        raw = config.get("structure_tp") or config.get("STRUCTURE_TP") or {}
        exit_cfg = config.get("exit_strategy") or {}
        default_min = exit_cfg.get("min_take_profit_pct")
        if default_min is None:
            default_min = config.get("EXIT_MIN_TAKE_PROFIT_PCT", 0.02)
    else:
        raw = getattr(config, "STRUCTURE_TP", None) or getattr(config, "structure_tp", None) or {}
        default_min = getattr(config, "EXIT_MIN_TAKE_PROFIT_PCT", 0.02)
    if not isinstance(raw, dict):
        raw = {}
    min_room = raw.get("min_room_pct")
    if min_room is None:
        min_room = default_min
    try:
        min_room_f = float(min_room) if min_room is not None else 0.02
    except (TypeError, ValueError):
        min_room_f = 0.02
    try:
        n = int(raw.get("lookback_days", 30))
    except (TypeError, ValueError):
        n = 30
    try:
        eps = float(raw.get("clamp_epsilon_pct", 0.0) or 0.0)
    except (TypeError, ValueError):
        eps = 0.0
    try:
        headroom = float(raw.get("headroom_pct", 0.04) or 0.0)
    except (TypeError, ValueError):
        headroom = 0.04
    try:
        ext_tol = float(raw.get("entry_extension_tol_pct", 0.0) or 0.0)
    except (TypeError, ValueError):
        ext_tol = 0.0
    # Default mode: extended_only (looser). Explicit hybrid preserves old strict path.
    mode = str(raw.get("mode") or "extended_only").lower()
    return StructureTpConfig(
        enabled=bool(raw.get("enabled", False)),
        lookback_days=max(1, n),
        reference=str(raw.get("reference", "close") or "close").lower(),
        mode=mode,
        min_room_pct=min_room_f,
        clamp_epsilon_pct=max(0.0, eps),
        headroom_pct=max(0.0, headroom),
        entry_extension_tol_pct=max(0.0, ext_tol),
    )


def _to_utc_ts(value: Any) -> Optional[pd.Timestamp]:
    if value is None:
        return None
    try:
        ts = pd.Timestamp(value)
        if ts.tzinfo is None:
            return ts.tz_localize("UTC")
        return ts.tz_convert("UTC")
    except Exception:
        return None


def prior_nday_max_close_from_ohlcv(
    df: Optional[pd.DataFrame],
    *,
    lookback_days: int = 30,
    asof: Any = None,
    timestamp_col: str = "timestamp",
    close_col: str = "close",
) -> Optional[float]:
    """Max of last ``lookback_days`` completed daily closes strictly before asof's UTC day."""
    if df is None or len(df) == 0:
        return None
    if timestamp_col not in df.columns or close_col not in df.columns:
        return None

    work = df[[timestamp_col, close_col]].copy()
    work[timestamp_col] = pd.to_datetime(work[timestamp_col], utc=True, errors="coerce")
    work[close_col] = pd.to_numeric(work[close_col], errors="coerce")
    work = work.dropna()
    if work.empty:
        return None

    ref = _to_utc_ts(asof) or pd.Timestamp.now(tz="UTC")
    day_floor = ref.normalize()
    work = work[work[timestamp_col] < day_floor]
    if work.empty:
        return None

    daily = (
        work.set_index(timestamp_col)[close_col]
        .resample("1D")
        .last()
        .dropna()
    )
    if daily.empty:
        return None
    window = daily.tail(int(lookback_days))
    if window.empty:
        return None
    return float(window.max())


def prior_nday_max_close_from_daily_closes(
    closes: Any,
    *,
    lookback_days: int = 30,
) -> Optional[float]:
    if closes is None:
        return None
    try:
        series = pd.to_numeric(pd.Series(list(closes)), errors="coerce").dropna()
    except Exception:
        return None
    if series.empty:
        return None
    return float(series.tail(int(lookback_days)).max())


def apply_structure_tp_hybrid(
    *,
    side: str,
    entry_price: float,
    geo_take_profit: float,
    structure_max_close: float,
    min_room_pct: float = 0.02,
    clamp_epsilon_pct: float = 0.0,
    mode: str = "extended_only",
    headroom_pct: float = 0.04,
    entry_extension_tol_pct: float = 0.0,
) -> StructureTpResult:
    """Apply structure / extended-entry policy for long (shorts: inverted)."""
    try:
        entry = float(entry_price)
        geo = float(geo_take_profit)
        structure = float(structure_max_close)
        min_room = float(min_room_pct)
        eps = float(clamp_epsilon_pct or 0.0)
        headroom = float(headroom_pct or 0.0)
        ext_tol = float(entry_extension_tol_pct or 0.0)
    except (TypeError, ValueError):
        return StructureTpResult("skip", geo_take_profit, None, None, "bad_inputs")

    if entry <= 0 or geo <= 0 or structure <= 0:
        return StructureTpResult("skip", geo_take_profit, structure, None, "non_positive")

    side_l = str(side or "long").lower()
    is_long = side_l in ("long", "buy")
    mode_l = (mode or "extended_only").lower()

    if is_long:
        ceiling = structure * (1.0 + headroom) * (1.0 - eps if eps > 0 else 1.0)
        if eps > 0 and headroom <= 0:
            ceiling = structure * (1.0 - eps)
        extended = entry > structure * (1.0 + ext_tol)
        room_to_structure = structure / entry - 1.0
        room_to_ceiling = ceiling / entry - 1.0
    else:
        # structure = N-day lowest close; ceiling further below
        ceiling = structure * (1.0 - headroom) * (1.0 + eps if eps > 0 else 1.0)
        extended = entry < structure * (1.0 - ext_tol)
        room_to_structure = entry / structure - 1.0 if structure else -1.0
        room_to_ceiling = entry / ceiling - 1.0 if ceiling else -1.0

    # ----- extended_only (champion default): never clamp in-range entries -----
    if mode_l in ("extended_only", "extended", "loose"):
        if not extended:
            return StructureTpResult(
                "full",
                geo,
                structure,
                room_to_structure,
                "tp_structure_in_range_full",
                ceiling_px=ceiling,
            )
        # Extended entry: geo must not sit above ceiling (structure + headroom).
        if is_long:
            over = geo > ceiling
        else:
            over = geo < ceiling
        if not over:
            return StructureTpResult(
                "full",
                geo,
                structure,
                room_to_ceiling,
                "tp_structure_extended_full",
                ceiling_px=ceiling,
            )
        if room_to_ceiling < min_room:
            return StructureTpResult(
                "block",
                None,
                structure,
                room_to_ceiling,
                "tp_structure_no_room",
                ceiling_px=ceiling,
            )
        if mode_l == "block" or False:
            pass
        # Default: block extended moon-shots (do not open :35-class). Clamp optional via mode=clamp_extended.
        return StructureTpResult(
            "block",
            None,
            structure,
            room_to_ceiling,
            "tp_structure_extended_block",
            ceiling_px=ceiling,
        )

    if mode_l == "clamp_extended":
        # Like extended_only but clamp to ceiling instead of block when room ok.
        if not extended:
            return StructureTpResult(
                "full", geo, structure, room_to_structure, "tp_structure_in_range_full", ceiling
            )
        if is_long and geo <= ceiling:
            return StructureTpResult(
                "full", geo, structure, room_to_ceiling, "tp_structure_extended_full", ceiling
            )
        if (not is_long) and geo >= ceiling:
            return StructureTpResult(
                "full", geo, structure, room_to_ceiling, "tp_structure_extended_full", ceiling
            )
        if room_to_ceiling < min_room:
            return StructureTpResult(
                "block", None, structure, room_to_ceiling, "tp_structure_no_room", ceiling
            )
        return StructureTpResult(
            "clamp",
            float(ceiling),
            structure,
            room_to_ceiling,
            "tp_clamped_to_nday_close_headroom",
            ceiling,
        )

    # ----- legacy hybrid: clamp any geo above raw structure -----
    if is_long:
        room = room_to_structure
        clamp_px = structure * (1.0 - eps) if eps > 0 else structure
    else:
        room = room_to_structure
        clamp_px = structure * (1.0 + eps) if eps > 0 else structure

    if room < min_room:
        return StructureTpResult(
            "block", None, structure, room, "tp_structure_no_room", clamp_px
        )

    if is_long:
        needs_clamp = geo > clamp_px
    else:
        needs_clamp = geo < clamp_px

    if not needs_clamp:
        return StructureTpResult("full", geo, structure, room, "tp_structure_full", clamp_px)

    if mode_l == "block":
        return StructureTpResult(
            "block", None, structure, room, "tp_structure_geo_above", clamp_px
        )

    return StructureTpResult(
        "clamp",
        float(clamp_px),
        structure,
        room,
        "tp_clamped_to_nday_close",
        clamp_px,
    )


def apply_structure_tp_to_prices(
    *,
    config: Any,
    side: str,
    entry_price: float,
    take_profit: float,
    structure_max_close: Optional[float],
) -> StructureTpResult:
    cfg = structure_tp_cfg(config)
    if not cfg.enabled:
        return StructureTpResult("skip", take_profit, None, None, "disabled")
    if structure_max_close is None or structure_max_close <= 0:
        return StructureTpResult("skip", take_profit, None, None, "no_structure")
    return apply_structure_tp_hybrid(
        side=side,
        entry_price=entry_price,
        geo_take_profit=take_profit,
        structure_max_close=float(structure_max_close),
        min_room_pct=float(cfg.min_room_pct or 0.02),
        clamp_epsilon_pct=float(cfg.clamp_epsilon_pct or 0.0),
        mode=cfg.mode,
        headroom_pct=float(cfg.headroom_pct or 0.0),
        entry_extension_tol_pct=float(cfg.entry_extension_tol_pct or 0.0),
    )


async def fetch_prior_nday_max_close(
    connector: Any,
    symbol: str,
    *,
    lookback_days: int = 30,
    asof: Any = None,
) -> Optional[float]:
    if connector is None:
        return None
    n = max(1, int(lookback_days))
    try:
        raw = await connector.fetch_ohlcv(symbol, "1d", limit=n + 5)
    except Exception as exc:
        logger.warning("[StructureTP] daily OHLCV fetch failed for %s: %s", symbol, exc)
        return None
    if not raw:
        return None
    df = pd.DataFrame(raw, columns=["timestamp", "open", "high", "low", "close", "volume"])
    try:
        from trading_bot.ohlcv_time import parse_ohlcv_timestamps

        df["timestamp"] = parse_ohlcv_timestamps(df["timestamp"])
    except Exception:
        parsed = pd.to_datetime(df["timestamp"], unit="s", utc=True, errors="coerce")
        if parsed.isna().mean() > 0.5:
            parsed = pd.to_datetime(df["timestamp"], unit="ms", utc=True, errors="coerce")
        df["timestamp"] = parsed
    return prior_nday_max_close_from_ohlcv(df, lookback_days=n, asof=asof)


def structure_meta_dict(result: StructureTpResult) -> Dict[str, Any]:
    return {
        "structure_tp_action": result.action,
        "structure_tp_reason": result.reason,
        "structure_tp_px": result.structure_px,
        "structure_tp_ceiling_px": result.ceiling_px,
        "structure_tp_room_pct": (
            None if result.room_pct is None else round(float(result.room_pct) * 100, 4)
        ),
        "structure_tp_take_profit": result.take_profit,
    }
