"""
Fast 15m market-structure snapshot for live GRC filters.

Computes tail-only state (last bar) — suitable for 120-bar OHLCV windows in soak.
"""

from __future__ import annotations

from typing import Any, Dict, List

import numpy as np
import pandas as pd


def compute_rsi(close: pd.Series, period: int = 14) -> float:
    if len(close) < period + 1:
        return 50.0
    delta = close.diff()
    gain = delta.clip(lower=0).rolling(period).mean()
    loss = (-delta.clip(upper=0)).rolling(period).mean()
    rs = gain.iloc[-1] / loss.iloc[-1] if loss.iloc[-1] else np.nan
    if pd.isna(rs):
        return 50.0
    return float(100 - (100 / (1 + rs)))


def compute_atr(df: pd.DataFrame, period: int = 14) -> float:
    if len(df) < period + 1:
        return float(df["close"].iloc[-1]) * 0.02
    high, low, close = df["high"], df["low"], df["close"]
    prev_close = close.shift(1)
    tr = pd.concat(
        [(high - low), (high - prev_close).abs(), (low - prev_close).abs()],
        axis=1,
    ).max(axis=1)
    val = tr.rolling(period).mean().iloc[-1]
    return float(val) if not pd.isna(val) else float(close.iloc[-1]) * 0.02


def _extract_swings(df: pd.DataFrame, lookback: int = 2) -> List[Dict[str, Any]]:
    swings: List[Dict[str, Any]] = []
    n = len(df)
    for i in range(lookback, n - lookback):
        wh = df["high"].iloc[i - lookback : i + lookback + 1]
        wl = df["low"].iloc[i - lookback : i + lookback + 1]
        if df["high"].iloc[i] >= wh.max():
            swings.append({"index": i, "price": float(df["high"].iloc[i]), "kind": "high"})
        if df["low"].iloc[i] <= wl.min():
            swings.append({"index": i, "price": float(df["low"].iloc[i]), "kind": "low"})
    return swings


def _classify_trend(swings: List[Dict[str, Any]]) -> str:
    highs = [s for s in swings if s["kind"] == "high"]
    lows = [s for s in swings if s["kind"] == "low"]
    if len(highs) < 2 or len(lows) < 2:
        return "unknown"
    lh = highs[-1]["price"] < highs[-2]["price"]
    ll = lows[-1]["price"] < lows[-2]["price"]
    hh = highs[-1]["price"] > highs[-2]["price"]
    hl = lows[-1]["price"] > lows[-2]["price"]
    if lh and ll:
        return "bear_trend"
    if hh and hl:
        return "bull_trend"
    return "ranging"


def _cluster_zones(
    swings: List[Dict[str, Any]],
    *,
    kind: str,
    band_pct: float = 0.008,
    min_touches: int = 3,
    current_idx: int,
    max_age_bars: int = 200,
) -> List[Dict[str, Any]]:
    key = "low" if kind == "support" else "high"
    points = [s for s in swings if s["kind"] == key and s["index"] >= current_idx - max_age_bars]
    zones: List[Dict[str, Any]] = []
    used = set()
    for i, p in enumerate(points):
        if i in used:
            continue
        cluster = [p]
        used.add(i)
        for j, q in enumerate(points):
            if j in used:
                continue
            if abs(q["price"] - p["price"]) / p["price"] <= band_pct:
                cluster.append(q)
                used.add(j)
        if len(cluster) >= min_touches:
            zones.append({"level": float(np.mean([c["price"] for c in cluster])), "kind": kind})
    return zones


def live_structure_snapshot(
    df: pd.DataFrame,
    *,
    swing_lookback: int = 2,
    zone_band_pct: float = 0.008,
) -> Dict[str, Any]:
    """Structure state at the last bar of df."""
    if df is None or len(df) < 30:
        return {"ready": False, "reason": "insufficient_bars"}

    work = df.copy()
    if "timestamp" in work.columns:
        work = work.sort_values("timestamp")

    idx = len(work) - 1
    price = float(work["close"].iloc[-1])
    rsi = compute_rsi(work["close"])
    atr = compute_atr(work)

    swings = _extract_swings(work, lookback=swing_lookback)
    sub = [s for s in swings if s["index"] <= idx]
    trend = _classify_trend(sub)
    supports = _cluster_zones(sub, kind="support", band_pct=zone_band_pct, current_idx=idx)
    resistances = _cluster_zones(sub, kind="resistance", band_pct=zone_band_pct, current_idx=idx)

    def _near(level: float) -> bool:
        return level > 0 and abs(price - level) / level <= 0.002

    in_support = any(_near(z["level"]) for z in supports)
    in_resistance = any(_near(z["level"]) for z in resistances)
    nearest_sup = min((abs(price - z["level"]), z["level"]) for z in supports)[1] if supports else None
    nearest_res = min((abs(price - z["level"]), z["level"]) for z in resistances)[1] if resistances else None

    return {
        "ready": True,
        "close": price,
        "rsi_14": round(rsi, 2),
        "atr_14": round(atr, 4),
        "structure_trend": trend,
        "in_support_zone": in_support,
        "in_resistance_zone": in_resistance,
        "nearest_support": nearest_sup,
        "nearest_resistance": nearest_res,
        "swing_count": len(sub),
    }