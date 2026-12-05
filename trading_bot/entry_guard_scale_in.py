"""Dynamic bear_chop scale-in caps (stoch + spacing + optional vol gate)."""

from __future__ import annotations

from typing import Any, Dict, List, Optional, Tuple

import pandas as pd

from trading_bot.live_signal_filters import (
    _entry_timestamp_from_open_entry,
    _normalize_side_key,
    _regime_from_open_entry,
    _side_from_open_entry,
    _signal_bar_timestamp,
)


def _stoch_params(config: Any) -> Tuple[int, int]:
    k = int(getattr(config, "K_PERIOD", None) or getattr(config, "k_period", None) or 10)
    d = int(getattr(config, "D_PERIOD", None) or getattr(config, "d_period", None) or 3)
    return k, d


def compute_stoch_k_from_ohlcv(
    df: pd.DataFrame,
    *,
    k_period: int = 10,
) -> Optional[float]:
    if df is None or len(df) < k_period:
        return None
    lows = df["low"].rolling(k_period).min()
    highs = df["high"].rolling(k_period).max()
    span = highs - lows
    k = 100.0 * (df["close"] - lows) / span.replace(0, pd.NA)
    val = k.iloc[-1]
    if pd.isna(val):
        return None
    return float(val)


def compute_atr_pct_from_ohlcv(
    df: pd.DataFrame,
    *,
    period: int = 14,
) -> Optional[float]:
    if df is None or len(df) < period + 1:
        return None
    high = df["high"]
    low = df["low"]
    close = df["close"]
    prev_close = close.shift(1)
    tr = pd.concat(
        [
            (high - low).abs(),
            (high - prev_close).abs(),
            (low - prev_close).abs(),
        ],
        axis=1,
    ).max(axis=1)
    atr = tr.rolling(period).mean().iloc[-1]
    price = float(close.iloc[-1])
    if pd.isna(atr) or price <= 0:
        return None
    return float(atr / price)


def _minutes_since_last_same_side(
    opens: List[dict],
    *,
    symbol: str,
    side_key: str,
    signal_ts: pd.Timestamp,
) -> Optional[float]:
    last_entry: Optional[pd.Timestamp] = None
    for entry in opens:
        if getattr(entry.get("position"), "symbol", None) != symbol:
            continue
        if _side_from_open_entry(entry) != side_key:
            continue
        entry_ts = _entry_timestamp_from_open_entry(entry)
        if entry_ts is not None and (last_entry is None or entry_ts > last_entry):
            last_entry = entry_ts
    if last_entry is None:
        return None
    return float((signal_ts - last_entry).total_seconds() / 60.0)


def _count_same_side_symbol(opens: List[dict], symbol: str, side_key: str) -> int:
    return sum(
        1
        for e in opens
        if _side_from_open_entry(e) == side_key
        and getattr(e.get("position"), "symbol", None) == symbol
    )


def _count_same_side_position_regime(
    opens: List[dict],
    regime_key: str,
    side_key: str,
) -> int:
    return sum(
        1
        for e in opens
        if _regime_from_open_entry(e) == regime_key and _side_from_open_entry(e) == side_key
    )


def evaluate_exceptional_entry(
    *,
    confidence: Optional[float],
    market_window: Optional[pd.DataFrame],
    opens: List[dict],
    symbol: str,
    side_key: str,
    signal_ts: pd.Timestamp,
    config: Any,
    gates: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    """
    Shared "really really good" gates for exceptional expand and slot-release.

    Default gates (overridable via ``gates`` / dynamic_scale_in / slot_release yaml):
      min_confidence (default 0.80), max_stoch_k (12), min_spacing_minutes (30),
      optional min_atr_pct.
    """
    g = gates if isinstance(gates, dict) else {}
    # min_confidence optional for backward compat (legacy scale-in without conf gate).
    min_conf = g.get("min_confidence")
    min_conf_f = float(min_conf) if min_conf is not None else None

    k_period, _ = _stoch_params(config)
    stoch_k = compute_stoch_k_from_ohlcv(market_window, k_period=k_period)
    max_stoch = float(g.get("max_stoch_k", 15))
    min_spacing = float(g.get("min_spacing_minutes", 15))
    minutes_since = _minutes_since_last_same_side(
        opens, symbol=symbol, side_key=side_key, signal_ts=signal_ts
    )

    atr_pct = None
    min_atr = g.get("min_atr_pct")
    if min_atr is not None:
        atr_pct = compute_atr_pct_from_ohlcv(market_window)

    conf_val: Optional[float]
    try:
        conf_val = float(confidence) if confidence is not None else None
    except (TypeError, ValueError):
        conf_val = None

    if min_conf_f is None:
        conf_ok = True
    else:
        conf_ok = conf_val is not None and conf_val >= min_conf_f

    if stoch_k is None:
        # Missing K: fail closed only when required; else skip stoch gate.
        stoch_ok = not bool(g.get("require_stoch_k", False))
    else:
        stoch_ok = stoch_k <= max_stoch
    spacing_ok = minutes_since is None or minutes_since >= min_spacing
    atr_ok = True
    if min_atr is not None:
        atr_ok = atr_pct is not None and atr_pct >= float(min_atr)

    qualified = bool(conf_ok and stoch_ok and spacing_ok and atr_ok)
    return {
        "qualified": qualified,
        "confidence": conf_val,
        "min_confidence": min_conf_f,
        "stoch_k": stoch_k,
        "atr_pct": atr_pct,
        "minutes_since_last": minutes_since,
        "conf_ok": conf_ok,
        "stoch_ok": stoch_ok,
        "spacing_ok": spacing_ok,
        "atr_ok": atr_ok,
    }


def resolve_dynamic_scale_in(
    rules: Dict[str, Any],
    *,
    opens: List[dict],
    symbol: str,
    side_key: str,
    signal_ts: pd.Timestamp,
    market_window: Optional[pd.DataFrame],
    config: Any,
    signal_confidence: Optional[float] = None,
) -> Dict[str, Any]:
    """
    Decide whether dynamic scale-in / exceptional expand relaxes caps for this signal.

    Returns dict with keys: qualified, stoch_k, atr_pct, minutes_since_last,
    effective_same_side_cap, effective_open_cap, effective_global_symbol_cap.
    """
    dyn = rules.get("dynamic_scale_in") or {}
    base_same_side = int(rules.get("max_same_side_in_regime", 2))
    base_open = rules.get("max_open_in_regime")
    base_open_i = int(base_open) if base_open is not None else None

    out: Dict[str, Any] = {
        "qualified": False,
        "stoch_k": None,
        "atr_pct": None,
        "minutes_since_last": None,
        "confidence": None,
        "effective_same_side_cap": base_same_side,
        "effective_open_cap": base_open_i,
        "effective_global_symbol_cap": None,
    }

    if not isinstance(dyn, dict) or not dyn.get("enabled"):
        return out

    exceptional = evaluate_exceptional_entry(
        confidence=signal_confidence,
        market_window=market_window,
        opens=opens,
        symbol=symbol,
        side_key=side_key,
        signal_ts=signal_ts,
        config=config,
        gates=dyn,
    )
    out.update(
        {
            "qualified": exceptional["qualified"],
            "stoch_k": exceptional["stoch_k"],
            "atr_pct": exceptional["atr_pct"],
            "minutes_since_last": exceptional["minutes_since_last"],
            "confidence": exceptional["confidence"],
        }
    )

    if exceptional["qualified"]:
        out["effective_same_side_cap"] = int(
            dyn.get("extended_same_side_cap", base_same_side + 2)
        )
        if base_open_i is not None:
            out["effective_open_cap"] = int(
                dyn.get("extended_open_cap", base_open_i + 1)
            )
        ext_global = dyn.get("extended_global_same_side_symbol")
        if ext_global is not None:
            out["effective_global_symbol_cap"] = int(ext_global)

    return out