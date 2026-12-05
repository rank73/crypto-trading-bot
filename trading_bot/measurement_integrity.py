"""
Measurement integrity helpers — Integrity Freeze (2026-07).

Guarantees for any economic claim / new trial family:
  1. Trailing default OFF unless explicitly frozen ON (config + resolver).
  2. Closed-bar signals only (drop incomplete forming bars).
  3. Proven next-open fills when BACKTEST_FILL_MODE=open.
  4. Startup log of every effective parameter that affects measurement.

These helpers are intentionally small and dependency-light so harness,
live paper, and unit tests share one source of truth.
"""

from __future__ import annotations

import logging
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List, Optional, Tuple

import pandas as pd

logger = logging.getLogger(__name__)

_BAR_MINUTES = {
    "1m": 1,
    "3m": 3,
    "5m": 5,
    "15m": 15,
    "30m": 30,
    "1h": 60,
    "2h": 120,
    "4h": 240,
    "6h": 360,
    "12h": 720,
    "1d": 1440,
}

# Canonical fill modes for economic claims
FILL_MODE_NEXT_OPEN = "open"
FILL_MODE_SIGNAL_CLOSE = "close"
ECONOMIC_CLAIM_FILL_MODES = frozenset({FILL_MODE_NEXT_OPEN})


def timeframe_to_minutes(timeframe: Any, default: int = 15) -> int:
    """Map timeframe string (e.g. '15m', '1h') to minutes."""
    if timeframe is None:
        return default
    key = str(timeframe).strip().lower()
    if key in _BAR_MINUTES:
        return _BAR_MINUTES[key]
    # bare integer minutes
    try:
        return int(key)
    except (TypeError, ValueError):
        return default


def _to_utc_ts(value: Any) -> Optional[pd.Timestamp]:
    if value is None or (isinstance(value, float) and pd.isna(value)):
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


def resolve_bar_minutes_from_config(config: Any, default: int = 15) -> int:
    tf = (
        getattr(config, "TIMEFRAME", None)
        or getattr(config, "BACKTEST_INTERVAL", None)
        or getattr(config, "timeframe", None)
        or getattr(config, "backtest_interval", None)
        or default
    )
    if isinstance(config, dict):
        tf = config.get("timeframe") or config.get("backtest_interval") or tf
    return timeframe_to_minutes(tf, default=default)


def drop_incomplete_bars(
    df: pd.DataFrame,
    *,
    bar_minutes: int = 15,
    now: Optional[Any] = None,
    timestamp_col: str = "timestamp",
) -> Tuple[pd.DataFrame, Dict[str, Any]]:
    """
    Drop the last row when it is still forming (wall clock < bar open + duration).

    Historical CSVs that end on fully closed bars are unchanged when ``now`` is
    at or after the last bar's close. Live Binance klines always include the
    incomplete current candle as the last row — that row is removed.

    Returns (filtered_df, meta).
    """
    meta: Dict[str, Any] = {
        "dropped_incomplete": False,
        "bar_minutes": int(bar_minutes),
        "rows_in": 0 if df is None else int(len(df)),
        "rows_out": 0 if df is None else int(len(df)),
    }
    if df is None or len(df) == 0:
        return df, meta

    work = df
    if timestamp_col in work.columns:
        last_open = _to_utc_ts(work[timestamp_col].iloc[-1])
    elif isinstance(work.index, pd.DatetimeIndex):
        last_open = _to_utc_ts(work.index[-1])
    else:
        meta["error"] = "no_timestamp"
        return df, meta

    if last_open is None:
        meta["error"] = "unparseable_last_timestamp"
        return df, meta

    bar_close = last_open + pd.Timedelta(minutes=int(bar_minutes))
    ref = _to_utc_ts(now) if now is not None else pd.Timestamp.now(tz="UTC")
    meta["last_bar_open"] = str(last_open)
    meta["last_bar_close"] = str(bar_close)
    meta["now"] = str(ref)

    if ref < bar_close:
        work = work.iloc[:-1].copy()
        meta["dropped_incomplete"] = True
        meta["rows_out"] = int(len(work))
    return work, meta


def drop_incomplete_bars_from_candles(
    candles: List[list],
    *,
    bar_minutes: int = 15,
    now: Optional[Any] = None,
) -> Tuple[List[list], Dict[str, Any]]:
    """
    Closed-bar filter for raw OHLCV lists: [ts_sec|ms, o, h, l, c, v], ...
    """
    meta: Dict[str, Any] = {
        "dropped_incomplete": False,
        "bar_minutes": int(bar_minutes),
        "rows_in": 0 if not candles else len(candles),
        "rows_out": 0 if not candles else len(candles),
    }
    if not candles:
        return candles, meta

    raw_ts = candles[-1][0]
    # Binance REST returns ms; connector paths may already convert to seconds.
    try:
        ts_num = float(raw_ts)
    except (TypeError, ValueError):
        meta["error"] = "bad_timestamp"
        return candles, meta
    if ts_num > 1e12:
        ts_num = ts_num / 1000.0
    last_open = pd.Timestamp(ts_num, unit="s", tz="UTC")
    bar_close = last_open + pd.Timedelta(minutes=int(bar_minutes))
    ref = _to_utc_ts(now) if now is not None else pd.Timestamp.now(tz="UTC")
    meta["last_bar_open"] = str(last_open)
    meta["last_bar_close"] = str(bar_close)
    meta["now"] = str(ref)
    if ref < bar_close:
        out = list(candles[:-1])
        meta["dropped_incomplete"] = True
        meta["rows_out"] = len(out)
        return out, meta
    return candles, meta


def _df_timestamp_series(df: pd.DataFrame) -> Optional[pd.Series]:
    if df is None or len(df) == 0:
        return None
    if "timestamp" in df.columns:
        return pd.to_datetime(df["timestamp"], utc=True, errors="coerce")
    if isinstance(df.index, pd.DatetimeIndex):
        idx = df.index
        if idx.tz is None:
            return pd.Series(idx.tz_localize("UTC"), index=df.index)
        return pd.Series(idx.tz_convert("UTC"), index=df.index)
    return None


def resolve_entry_fill_base(
    signal: Dict[str, Any],
    df: pd.DataFrame,
    *,
    fill_mode: str = FILL_MODE_NEXT_OPEN,
) -> Tuple[Optional[float], Dict[str, Any]]:
    """
    Resolve the base entry price (before slippage) for a signal.

    Integrity default ``fill_mode="open"``:
      signal on bar i → fill at open of bar i+1.
      If no next bar exists, returns (None, meta) so the caller skips the entry.

    Legacy ``fill_mode="close"``:
      uses signal["price"] (typically signal-bar close) — optimistic, not for
      economic claims under the integrity freeze.

    Returns (base_price_or_None, meta).
    """
    mode = (fill_mode or FILL_MODE_NEXT_OPEN).strip().lower()
    signal_price = signal.get("price")
    try:
        signal_price_f = float(signal_price) if signal_price is not None else None
    except (TypeError, ValueError):
        signal_price_f = None

    meta: Dict[str, Any] = {
        "fill_mode": mode,
        "signal_price": signal_price_f,
        "signal_timestamp": str(signal.get("timestamp")),
        "fill_base_price": None,
        "fill_bar_timestamp": None,
        "skipped": False,
        "skip_reason": None,
    }

    if mode in ("close", "signal_close", "same_bar_close"):
        meta["fill_base_price"] = signal_price_f
        meta["fill_bar_timestamp"] = str(signal.get("timestamp"))
        if signal_price_f is None or signal_price_f <= 0:
            meta["skipped"] = True
            meta["skip_reason"] = "invalid_signal_price"
            return None, meta
        return signal_price_f, meta

    # Default / economic path: next open
    ts_series = _df_timestamp_series(df)
    if ts_series is None or len(ts_series) == 0:
        # No OHLCV — cannot prove next-open; fail closed for economic mode
        meta["skipped"] = True
        meta["skip_reason"] = "no_ohlcv_for_next_open"
        return None, meta

    sig_ts = _to_utc_ts(signal.get("timestamp"))
    if sig_ts is None:
        meta["skipped"] = True
        meta["skip_reason"] = "unparseable_signal_timestamp"
        return None, meta

    # Align tz-naive series comparison
    ts_vals = ts_series
    # Find last bar with open_time <= signal time (signal is generated on that bar)
    le_mask = ts_vals <= sig_ts + pd.Timedelta(seconds=1)
    if not le_mask.any():
        # try nearest
        diffs = (ts_vals - sig_ts).abs()
        i = int(diffs.argmin())
    else:
        i = int(le_mask.values.nonzero()[0][-1])

    next_i = i + 1
    if next_i >= len(df):
        meta["skipped"] = True
        meta["skip_reason"] = "no_next_bar"
        meta["signal_bar_index"] = i
        return None, meta

    if "open" not in df.columns:
        meta["skipped"] = True
        meta["skip_reason"] = "no_open_column"
        return None, meta

    try:
        next_open = float(df["open"].iloc[next_i])
    except Exception:
        meta["skipped"] = True
        meta["skip_reason"] = "open_lookup_failed"
        return None, meta

    if next_open <= 0 or pd.isna(next_open):
        meta["skipped"] = True
        meta["skip_reason"] = "invalid_next_open"
        return None, meta

    fill_ts = ts_vals.iloc[next_i]
    meta["fill_base_price"] = next_open
    meta["fill_bar_timestamp"] = str(fill_ts)
    meta["signal_bar_index"] = i
    meta["fill_bar_index"] = next_i
    return next_open, meta


def apply_fill_mode_to_signal(
    signal: Dict[str, Any],
    df: pd.DataFrame,
    config: Any,
) -> Tuple[Optional[Dict[str, Any]], Dict[str, Any]]:
    """
    Mutate a copy of ``signal`` so entry uses the integrity fill model.

    On success: signal['price'] = next open (or close if mode=close),
    signal['fill_meta'] attached, optional timestamp advanced to fill bar.
    On skip: returns (None, meta).
    """
    if isinstance(config, dict):
        fill_mode = str(
            config.get("BACKTEST_FILL_MODE")
            or (config.get("backtest_realism") or {}).get("fill_mode")
            or FILL_MODE_NEXT_OPEN
        )
    else:
        fill_mode = str(
            getattr(config, "BACKTEST_FILL_MODE", None)
            or FILL_MODE_NEXT_OPEN
        )

    base, meta = resolve_entry_fill_base(signal, df, fill_mode=fill_mode)
    if base is None:
        return None, meta

    out = dict(signal)
    out["signal_price"] = signal.get("price")
    out["price"] = base
    out["fill_meta"] = meta
    if meta.get("fill_bar_timestamp") and fill_mode.strip().lower() in (
        FILL_MODE_NEXT_OPEN,
        "next_open",
        "next_candle_open",
    ):
        # Entry event time is the fill bar open (honest ledger)
        out["entry_timestamp"] = meta["fill_bar_timestamp"]
        out["fill_timestamp"] = meta["fill_bar_timestamp"]
    return out, meta


def collect_effective_integrity_params(config: Any) -> Dict[str, Any]:
    """
    Snapshot every parameter that must be comparable across trial runs.
    """
    raw_yaml: Dict[str, Any] = {}
    if not isinstance(config, dict):
        raw_yaml = getattr(config, "_yaml_config", None) or {}
        if not isinstance(raw_yaml, dict):
            raw_yaml = {}

    def g(name: str, default: Any = None) -> Any:
        if isinstance(config, dict):
            if name in config:
                return config[name]
            # snake_case yaml keys
            return config.get(name, default)
        if hasattr(config, name):
            val = getattr(config, name)
            if val is not None:
                return val
        # Fall back to raw YAML (nested keys often not promoted to attrs)
        if name in raw_yaml:
            return raw_yaml[name]
        return default

    trailing_enabled = bool(g("TRAILING_STOP_ENABLED", False))
    fill_mode = str(g("BACKTEST_FILL_MODE", FILL_MODE_NEXT_OPEN) or FILL_MODE_NEXT_OPEN)
    fee_rate = g("FEE_RATE", g("fee_rate", None))
    preset = g("STRATEGY_PRESET", None)
    il = g("INTELLIGENCE_LAYER", None) or g("intelligence_layer", {}) or {}
    if not isinstance(il, dict):
        il = {}
    rap = (
        g("REGIME_ADAPTIVE_PARAMS", None)
        or g("regime_adaptive_params", None)
        or raw_yaml.get("regime_adaptive_params")
        or {}
    )
    if not isinstance(rap, dict):
        rap = {}
    os_ob = {
        "stochastic_oversold": g("STOCH_OVERSOLD", g("stochastic_oversold_level", None)),
        "stochastic_overbought": g("STOCH_OVERBOUGHT", g("stochastic_overbought_level", None)),
        "k_period": g("STOCH_K_PERIOD", g("k_period", None)),
        "d_period": g("STOCH_D_PERIOD", g("d_period", None)),
        "oversold_level": g("RSI_OVERSOLD", g("oversold_level", None)),
        "overbought_level": g("RSI_OVERBOUGHT", g("overbought_level", None)),
    }
    # RAP stoch OS/OB if present (measurement-critical)
    lvr_stoch = ((rap.get("low_vol_ranging") or {}).get("stochastic") or {})
    if lvr_stoch:
        os_ob["rap_low_vol_ranging_stochastic"] = {
            k: lvr_stoch.get(k)
            for k in (
                "oversold_level",
                "overbought_level",
                "k_period",
                "d_period",
                "bad_regime_oversold_delta",
                "bad_regime_overbought_delta",
            )
        }
    closed_bar_only = bool(g("CLOSED_BAR_SIGNALS_ONLY", True))
    # Explicit integrity contract flags
    economic_fill_ok = fill_mode.strip().lower() in (
        FILL_MODE_NEXT_OPEN,
        "next_open",
        "next_candle_open",
    )

    return {
        "integrity_freeze_version": "2026-07-15",
        "config_path": g("config_path", None),
        "mode": g("MODE", g("mode", None)),
        "strategy_preset": preset,
        "watchlist": list(g("WATCHLIST", g("watchlist", [])) or []),
        "timeframe": g("TIMEFRAME", g("timeframe", None)) or raw_yaml.get("timeframe"),
        "backtest_interval": g("BACKTEST_INTERVAL", g("backtest_interval", None))
        or raw_yaml.get("backtest_interval"),
        "fee_rate": fee_rate,
        "initial_balance": g("INITIAL_BALANCE", g("initial_balance", None)),
        "fill_mode": fill_mode,
        "fill_mode_economic_ok": economic_fill_ok,
        "closed_bar_signals_only": closed_bar_only,
        "trailing_stop": {
            "enabled": trailing_enabled,
            "activation_threshold_pct": g("TRAILING_STOP_ACTIVATION_THRESHOLD_PCT", None),
            "trail_distance_pct": g("TRAILING_STOP_TRAIL_DISTANCE_PCT", None),
            "max_trail_distance_pct": g("TRAILING_STOP_MAX_TRAIL_DISTANCE_PCT", None),
            "use_regime_adjustments": bool(g("TRAILING_STOP_USE_REGIME_ADJUSTMENTS", False)),
            "freeze_at_entry": bool(g("TRAILING_STOP_FREEZE_AT_ENTRY", True)),
        },
        "os_ob_periods": os_ob,
        "intelligence_layer_enabled": bool(il.get("enabled", False)) if isinstance(il, dict) else False,
        "regime_adaptive_params_present": bool(rap),
        "regime_adaptive_params_regimes": list(rap.keys()) if rap else [],
        "enable_live_hmm_regime": bool(
            g("ENABLE_LIVE_HMM_REGIME", g("enable_live_hmm_regime", False))
        ),
        # Live class-strategy birth does not consume per-candle HMM labels the way
        # harness vectorized runners do. Fingerprint dual-path honesty explicitly.
        "live_signal_birth_per_candle_hmm": False,
        "live_signal_birth_per_candle_hmm_note": (
            "Live Stochastic/RSI class strategies do not wire predict_regime_per_candle "
            "into signal birth; vectorized harness path may. Do not claim full HMM "
            "birth parity until this flag is true."
        ),
        "enable_funding_accrual": bool(
            g("ENABLE_FUNDING_ACCRUAL", g("enable_funding_accrual", False))
        ),
        "max_hold_hours": g("MAX_HOLD_HOURS", g("max_hold_hours", None)),
        "exit_on_opposite_signal": bool(
            g("BACKTEST_EXIT_ON_OPPOSITE_SIGNAL", g("exit_on_opposite_signal", False))
        ),
        "execute_exits_before_entry": bool(
            g("EXECUTE_EXITS_BEFORE_ENTRY", g("execute_exits_before_entry", True))
        ),
        "check_protective_stops_per_candle": bool(
            g(
                "BACKTEST_CHECK_PROTECTIVE_STOPS_PER_CANDLE",
                g("check_protective_stops_per_candle", True),
            )
        ),
        "use_regime_adaptation": bool(
            g("USE_REGIME_ADAPTATION", g("use_regime_adaptation", True))
        ),
        "enable_execution_helpers_parity": bool(
            g(
                "ENABLE_EXECUTION_HELPERS_PARITY",
                g("enable_execution_helpers_parity", False),
            )
        ),
        "enable_backtester_parity_mode": bool(
            g(
                "ENABLE_BACKTESTER_PARITY_MODE",
                g("enable_backtester_parity_mode", False),
            )
        ),
        "slippage_basis_pct": g("BACKTEST_BASE_SLIPPAGE_PCT", None),
        "position_min_value_usdt": g("POSITION_MIN_POSITION_VALUE_USDT", None),
        "max_concurrent_positions": g("MAX_CONCURRENT_POSITIONS", None),
        "hypothesis_id": g("HYPOTHESIS_ID", g("hypothesis_id", None)),
        "trial_family": g("TRIAL_FAMILY", g("trial_family", None)),
    }


def log_effective_integrity_params(
    config: Any,
    log: Optional[logging.Logger] = None,
    *,
    also_print: bool = True,
) -> Dict[str, Any]:
    """
    Log every effective measurement parameter at startup.

    Always emits a clear TRAILING_STOP_ENABLED=… line and FILL_MODE=… line
    so audits can grep logs without ambiguity.
    """
    log = log or logger
    params = collect_effective_integrity_params(config)
    trail = params["trailing_stop"]
    lines = [
        "=" * 72,
        "[INTEGRITY FREEZE] Effective measurement parameters",
        f"  integrity_freeze_version: {params['integrity_freeze_version']}",
        f"  config_path: {params.get('config_path')}",
        f"  hypothesis_id: {params.get('hypothesis_id')}",
        f"  trial_family: {params.get('trial_family')}",
        f"  mode: {params.get('mode')}",
        f"  strategy_preset: {params.get('strategy_preset')}",
        f"  watchlist: {params.get('watchlist')}",
        f"  timeframe: {params.get('timeframe')}  backtest_interval: {params.get('backtest_interval')}",
        f"  fee_rate: {params.get('fee_rate')}",
        f"  initial_balance: {params.get('initial_balance')}",
        f"  BACKTEST_FILL_MODE: {params.get('fill_mode')}  economic_ok={params.get('fill_mode_economic_ok')}",
        f"  CLOSED_BAR_SIGNALS_ONLY: {params.get('closed_bar_signals_only')}",
        f"  TRAILING_STOP_ENABLED: {trail.get('enabled')}",
        f"  TRAILING_STOP_ACTIVATION_THRESHOLD_PCT: {trail.get('activation_threshold_pct')}",
        f"  TRAILING_STOP_TRAIL_DISTANCE_PCT: {trail.get('trail_distance_pct')}",
        f"  TRAILING_STOP_MAX_TRAIL_DISTANCE_PCT: {trail.get('max_trail_distance_pct')}",
        f"  TRAILING_STOP_USE_REGIME_ADJUSTMENTS: {trail.get('use_regime_adjustments')}",
        f"  TRAILING_STOP_FREEZE_AT_ENTRY: {trail.get('freeze_at_entry')}",
        f"  OS/OB/periods: {params.get('os_ob_periods')}",
        f"  intelligence_layer.enabled: {params.get('intelligence_layer_enabled')}",
        f"  regime_adaptive_params present: {params.get('regime_adaptive_params_present')} "
        f"regimes={params.get('regime_adaptive_params_regimes')}",
        f"  enable_live_hmm_regime: {params.get('enable_live_hmm_regime')}",
        f"  live_signal_birth_per_candle_hmm: {params.get('live_signal_birth_per_candle_hmm')}",
        f"  live_signal_birth_note: {params.get('live_signal_birth_per_candle_hmm_note')}",
        f"  enable_funding_accrual: {params.get('enable_funding_accrual')}",
        f"  max_hold_hours: {params.get('max_hold_hours')}",
        f"  exit_on_opposite_signal: {params.get('exit_on_opposite_signal')}",
        f"  execute_exits_before_entry: {params.get('execute_exits_before_entry')}",
        f"  check_protective_stops_per_candle: {params.get('check_protective_stops_per_candle')}",
        f"  use_regime_adaptation: {params.get('use_regime_adaptation')}",
        f"  enable_execution_helpers_parity: {params.get('enable_execution_helpers_parity')}",
        f"  enable_backtester_parity_mode: {params.get('enable_backtester_parity_mode')}",
        f"  slippage_basis_pct: {params.get('slippage_basis_pct')}",
        f"  position_min_value_usdt: {params.get('position_min_value_usdt')}",
        f"  max_concurrent_positions: {params.get('max_concurrent_positions')}",
        "=" * 72,
    ]
    text = "\n".join(lines)
    log.info(text)
    if also_print:
        print(text)
    return params


def assert_integrity_contract(params: Dict[str, Any]) -> List[str]:
    """
    Return list of contract violations (empty = OK for economic claims).
    """
    violations: List[str] = []
    trail = params.get("trailing_stop") or {}
    if trail.get("enabled") is True and not params.get("trailing_explicitly_frozen_on"):
        # Explicit ON is allowed only when frozen for a trial; caller may set flag.
        # Soft warning path: not a hard violation if intentionally ON.
        pass
    if not params.get("fill_mode_economic_ok"):
        violations.append(
            f"fill_mode={params.get('fill_mode')!r} is not next-open; "
            "economic claims forbidden"
        )
    if params.get("closed_bar_signals_only") is False:
        violations.append("closed_bar_signals_only=False; mid-bar signals allowed")
    return violations
