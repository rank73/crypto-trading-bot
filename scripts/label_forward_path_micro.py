#!/usr/bin/env python3
"""Label entries with forward-path MFE/MAE/time-to-BE metrics on 1m OHLCV.

Micro Entry Research — Phase 1 labeller (see docs/plans/MICRO_ENTRY_FORWARD_PATH_LABELLER.md).

Usage:
  PYTHONPATH=. python scripts/label_forward_path_micro.py \\
    --entries experiments/champion-scalp-1m/phase1_harness/baseline_60d_15m_champion.json \\
    --ohlcv data/historical/BTCUSDT_1m.parquet \\
    --output logs/micro_entry_research/labelled/baseline_60d_champion_forward_path.parquet \\
    --source-tag baseline_60d_champion
"""

from __future__ import annotations

import argparse
import ast
import json
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Tuple

import numpy as np
import pandas as pd

PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT))

BE_PCT = 0.002
TECH_PCT = 0.004
ADVERSE_SOFT = 0.005
ADVERSE_HARD = 0.010
DEFAULT_HORIZON_MIN = 1440
MFE_HORIZONS = (1, 5, 15, 60, 240, 1440)

CANONICAL_REGIMES = {
    "low_vol_ranging",
    "bear_trend",
    "bear_chop",
    "high_vol_chaos",
}


def _f(x: Any, default: float = float("nan")) -> float:
    try:
        if x is None or (isinstance(x, float) and np.isnan(x)):
            return default
        if isinstance(x, str) and x.strip() in ("", "None", "nan", "NaN"):
            return default
        return float(x)
    except (TypeError, ValueError):
        return default


def _parse_ts(v: Any) -> Optional[pd.Timestamp]:
    if v is None or (isinstance(v, float) and np.isnan(v)):
        return None
    try:
        ts = pd.Timestamp(v)
        if ts.tzinfo is None:
            ts = ts.tz_localize("UTC")
        else:
            ts = ts.tz_convert("UTC")
        return ts
    except Exception:
        return None


def _normalize_regime(r: Any) -> str:
    if r is None or (isinstance(r, float) and np.isnan(r)):
        return "regime_unknown"
    if isinstance(r, dict):
        r = r.get("regime") or r.get("label") or r.get("name")
    s = str(r).strip().lower().replace(" ", "_")
    if s in CANONICAL_REGIMES:
        return s
    # common aliases
    aliases = {
        "low_vol": "low_vol_ranging",
        "ranging": "low_vol_ranging",
        "chaos": "high_vol_chaos",
        "high_vol": "high_vol_chaos",
    }
    return aliases.get(s, s if s else "regime_unknown")


def _normalize_side(s: Any) -> str:
    x = str(s or "long").strip().lower()
    if x in ("short", "sell", "s"):
        return "SHORT"
    return "LONG"


def load_entries(path: Path) -> pd.DataFrame:
    """Load harness JSON or trades CSV into a flat entry table."""
    if path.suffix.lower() == ".json":
        data = json.loads(path.read_text())
        trades = data.get("trades") or []
        rows: List[Dict[str, Any]] = []
        for i, t in enumerate(trades):
            regime = t.get("regime")
            entry_ts = t.get("entry_timestamp") or t.get("timestamp") or t.get("entry_time")
            rows.append(
                {
                    "trade_number": t.get("trade_number", i + 1),
                    "side": _normalize_side(t.get("side")),
                    "entry_time": entry_ts,
                    "exit_time": t.get("exit_timestamp") or t.get("exit_time"),
                    "entry_price": t.get("entry_price"),
                    "exit_price": t.get("exit_price"),
                    "quantity": t.get("size") or t.get("quantity"),
                    "pnl": t.get("net_pnl", t.get("pnl")),
                    "gross_pnl": t.get("gross_pnl"),
                    "fees_paid": t.get("fees_paid", t.get("fee")),
                    "exit_reason": t.get("exit_reason"),
                    "regime": _normalize_regime(regime),
                    "strategy": t.get("strategy") or t.get("signal_type") or "unknown",
                    "signal_type": t.get("signal_type"),
                    "signal_confidence": t.get("confidence", t.get("signal_confidence")),
                    "entry_atr": t.get("entry_atr"),
                    "prior_candle_return": t.get("prior_candle_return"),
                    "adverse_momentum": t.get("adverse_momentum"),
                    "entry_context": t.get("entry_context"),
                    "harness_mfe_pct": t.get("mfe_pct"),
                    "hold_hours": t.get("hold_hours"),
                    "return_pct": t.get("return_pct"),
                    "net_pnl": t.get("net_pnl", t.get("pnl")),
                }
            )
        return pd.DataFrame(rows)

    df = pd.read_csv(path)
    # normalize columns
    if "entry_time" not in df.columns and "entry_timestamp" in df.columns:
        df = df.rename(columns={"entry_timestamp": "entry_time"})
    if "side" in df.columns:
        df["side"] = df["side"].map(_normalize_side)
    if "regime" in df.columns:
        df["regime"] = df["regime"].map(_normalize_regime)
    if "strategy" not in df.columns:
        df["strategy"] = df.get("signal_type", "unknown")
    return df


def load_ohlcv(path: Path) -> pd.DataFrame:
    df = pd.read_parquet(path) if path.suffix == ".parquet" else pd.read_csv(path)
    if not isinstance(df.index, pd.DatetimeIndex):
        # try common time columns
        for c in ("timestamp", "open_time", "time", "datetime"):
            if c in df.columns:
                df[c] = pd.to_datetime(df[c], utc=True)
                df = df.set_index(c)
                break
    if df.index.tz is None:
        df.index = df.index.tz_localize("UTC")
    else:
        df.index = df.index.tz_convert("UTC")
    df = df.sort_index()
    # ensure ohlc
    for c in ("open", "high", "low", "close"):
        if c not in df.columns:
            raise ValueError(f"OHLCV missing column {c}")
    return df


def _search_start_idx(index: pd.DatetimeIndex, entry_ts: pd.Timestamp) -> int:
    """First bar strictly after entry (closed-bar: skip decision bar)."""
    # searchsorted side='right' → first index > entry_ts if exact match, or first >= if not
    i = int(index.searchsorted(entry_ts, side="right"))
    return i


def label_path(
    ohlcv: pd.DataFrame,
    entry_ts: pd.Timestamp,
    entry_price: float,
    side: str,
    horizon_min: int = DEFAULT_HORIZON_MIN,
) -> Dict[str, Any]:
    """Compute forward-path metrics from 1m bars after entry."""
    out: Dict[str, Any] = {
        "path_ok": False,
        "path_bars_available": 0,
        "label_horizon_min": horizon_min,
        "time_to_BE_min": np.nan,
        "time_to_tech_win_min": np.nan,
        "hit_BE_before_soft_sl": np.nan,
        "hit_BE_before_hard_sl": np.nan,
    }
    for h in MFE_HORIZONS:
        tag = "1d" if h == 1440 else f"{h}m"
        out[f"MFE_{tag}"] = np.nan
        out[f"MAE_{tag}"] = np.nan

    if entry_price is None or entry_price <= 0 or entry_ts is None:
        return out

    idx = ohlcv.index
    start = _search_start_idx(idx, entry_ts)
    if start >= len(ohlcv):
        return out

    end = min(len(ohlcv), start + horizon_min)
    window = ohlcv.iloc[start:end]
    n = len(window)
    out["path_bars_available"] = n
    if n == 0:
        return out

    highs = window["high"].to_numpy(dtype=float)
    lows = window["low"].to_numpy(dtype=float)

    if side == "SHORT":
        fav = (entry_price - lows) / entry_price
        adv = (highs - entry_price) / entry_price
    else:
        fav = (highs - entry_price) / entry_price
        adv = (entry_price - lows) / entry_price

    # cumulative max
    mfe_run = np.maximum.accumulate(fav)
    mae_run = np.maximum.accumulate(adv)

    for h in MFE_HORIZONS:
        tag = "1d" if h == 1440 else f"{h}m"
        k = min(h, n) - 1
        if k >= 0:
            out[f"MFE_{tag}"] = float(mfe_run[k])
            out[f"MAE_{tag}"] = float(mae_run[k])

    # time to thresholds (first bar where fav >= thresh) — bar i is (i+1) minutes after start
    be_hits = np.where(fav >= BE_PCT)[0]
    tech_hits = np.where(fav >= TECH_PCT)[0]
    if len(be_hits):
        out["time_to_BE_min"] = float(be_hits[0] + 1)
    if len(tech_hits):
        out["time_to_tech_win_min"] = float(tech_hits[0] + 1)

    # hit BE before soft/hard adverse
    soft_hits = np.where(adv >= ADVERSE_SOFT)[0]
    hard_hits = np.where(adv >= ADVERSE_HARD)[0]
    be_i = int(be_hits[0]) if len(be_hits) else None
    soft_i = int(soft_hits[0]) if len(soft_hits) else None
    hard_i = int(hard_hits[0]) if len(hard_hits) else None

    if be_i is not None and soft_i is not None:
        out["hit_BE_before_soft_sl"] = bool(be_i < soft_i)
    elif be_i is not None:
        out["hit_BE_before_soft_sl"] = True
    elif soft_i is not None:
        out["hit_BE_before_soft_sl"] = False
    else:
        out["hit_BE_before_soft_sl"] = False

    if be_i is not None and hard_i is not None:
        out["hit_BE_before_hard_sl"] = bool(be_i < hard_i)
    elif be_i is not None:
        out["hit_BE_before_hard_sl"] = True
    elif hard_i is not None:
        out["hit_BE_before_hard_sl"] = False
    else:
        out["hit_BE_before_hard_sl"] = False

    out["path_ok"] = True
    out["MFE_full"] = float(mfe_run[-1])
    out["MAE_full"] = float(mae_run[-1])
    return out


def entry_context_features(
    ohlcv: pd.DataFrame,
    entry_ts: pd.Timestamp,
    entry_price: float,
) -> Dict[str, Any]:
    """Rolling high/low distance and prior returns at entry."""
    out = {
        "dist_from_rolling_high_60": np.nan,
        "dist_from_rolling_low_60": np.nan,
        "prior_1m_return": np.nan,
        "atr_1m_14_rel": np.nan,
    }
    if entry_ts is None or entry_price is None or entry_price <= 0:
        return out
    idx = ohlcv.index
    # last completed bar at or before entry
    i = int(idx.searchsorted(entry_ts, side="right")) - 1
    if i < 1:
        return out
    # prior 1m return
    c0 = float(ohlcv["close"].iloc[i])
    c1 = float(ohlcv["close"].iloc[i - 1])
    if c1 > 0:
        out["prior_1m_return"] = (c0 - c1) / c1

    start60 = max(0, i - 59)
    window = ohlcv.iloc[start60 : i + 1]
    rh = float(window["high"].max())
    rl = float(window["low"].min())
    out["dist_from_rolling_high_60"] = (entry_price - rh) / entry_price
    out["dist_from_rolling_low_60"] = (entry_price - rl) / entry_price

    # ATR(14) relative
    if i >= 14:
        seg = ohlcv.iloc[i - 13 : i + 1]
        prev_close = ohlcv["close"].iloc[i - 14 : i].to_numpy(dtype=float)
        high = seg["high"].to_numpy(dtype=float)
        low = seg["low"].to_numpy(dtype=float)
        close = seg["close"].to_numpy(dtype=float)
        # true range
        tr = np.maximum(high - low, np.maximum(np.abs(high - prev_close), np.abs(low - prev_close)))
        atr = float(np.mean(tr))
        out["atr_1m_14_rel"] = atr / entry_price
    return out


def label_entries(
    entries: pd.DataFrame,
    ohlcv: pd.DataFrame,
    source_tag: str,
    horizon_min: int = DEFAULT_HORIZON_MIN,
) -> pd.DataFrame:
    rows: List[Dict[str, Any]] = []
    for _, row in entries.iterrows():
        entry_ts = _parse_ts(row.get("entry_time"))
        entry_price = _f(row.get("entry_price"))
        side = _normalize_side(row.get("side"))
        base = row.to_dict()
        base["source_tag"] = source_tag
        base["side"] = side
        base["regime"] = _normalize_regime(row.get("regime"))
        base["entry_time_utc"] = entry_ts.isoformat() if entry_ts is not None else None

        path = label_path(ohlcv, entry_ts, entry_price, side, horizon_min=horizon_min)
        ctx = entry_context_features(ohlcv, entry_ts, entry_price)
        base.update(path)
        base.update(ctx)

        # derived flags for bucketing
        mfe_15 = base.get("MFE_15m")
        mfe_60 = base.get("MFE_60m")
        base["be_clear_15m"] = bool(mfe_15 == mfe_15 and mfe_15 >= BE_PCT)
        base["tech_win_15m"] = bool(mfe_15 == mfe_15 and mfe_15 >= TECH_PCT)
        base["be_clear_60m"] = bool(mfe_60 == mfe_60 and mfe_60 >= BE_PCT)
        base["tech_win_60m"] = bool(mfe_60 == mfe_60 and mfe_60 >= TECH_PCT)
        base["be_clear_1d"] = bool(
            base.get("MFE_1d") == base.get("MFE_1d") and base.get("MFE_1d", 0) >= BE_PCT
        )
        base["tech_win_1d"] = bool(
            base.get("MFE_1d") == base.get("MFE_1d") and base.get("MFE_1d", 0) >= TECH_PCT
        )
        rows.append(base)

    return pd.DataFrame(rows)


def summarize(df: pd.DataFrame) -> Dict[str, Any]:
    ok = df[df["path_ok"] == True] if "path_ok" in df.columns else df  # noqa: E712
    n = len(df)
    n_ok = len(ok)
    def rate(col: str) -> Optional[float]:
        if col not in ok.columns or n_ok == 0:
            return None
        return round(100.0 * float(ok[col].fillna(False).astype(bool).mean()), 1)

    med_be = None
    if "time_to_BE_min" in ok.columns and ok["time_to_BE_min"].notna().any():
        med_be = float(ok["time_to_BE_min"].median())

    by_reg = {}
    if "regime" in ok.columns:
        for r, g in ok.groupby("regime"):
            by_reg[str(r)] = {
                "n": int(len(g)),
                "pct_be_15m": round(100.0 * g["be_clear_15m"].mean(), 1) if len(g) else None,
                "pct_tech_15m": round(100.0 * g["tech_win_15m"].mean(), 1) if len(g) else None,
                "pct_be_60m": round(100.0 * g["be_clear_60m"].mean(), 1) if len(g) else None,
                "pct_tech_60m": round(100.0 * g["tech_win_60m"].mean(), 1) if len(g) else None,
                "median_time_to_BE": float(g["time_to_BE_min"].median())
                if g["time_to_BE_min"].notna().any()
                else None,
            }

    return {
        "n_entries": n,
        "n_path_ok": n_ok,
        "pct_be_clear_15m": rate("be_clear_15m"),
        "pct_tech_win_15m": rate("tech_win_15m"),
        "pct_be_clear_60m": rate("be_clear_60m"),
        "pct_tech_win_60m": rate("tech_win_60m"),
        "pct_be_clear_1d": rate("be_clear_1d"),
        "pct_tech_win_1d": rate("tech_win_1d"),
        "median_time_to_BE_min": med_be,
        "by_regime": by_reg,
    }


def main(argv: Optional[Sequence[str]] = None) -> int:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--entries", required=True, type=Path, help="Harness JSON or trades CSV")
    p.add_argument(
        "--ohlcv",
        type=Path,
        default=PROJECT_ROOT / "data/historical/BTCUSDT_1m.parquet",
    )
    p.add_argument("--output", required=True, type=Path)
    p.add_argument("--source-tag", default=None, help="Tag stored on each row")
    p.add_argument("--horizon-min", type=int, default=DEFAULT_HORIZON_MIN)
    p.add_argument("--also-csv", action="store_true")
    args = p.parse_args(argv)

    source_tag = args.source_tag or args.entries.stem
    print(f"Loading entries: {args.entries}")
    entries = load_entries(args.entries)
    print(f"  {len(entries)} entries")
    print(f"Loading OHLCV: {args.ohlcv}")
    ohlcv = load_ohlcv(args.ohlcv)
    print(f"  {len(ohlcv)} bars  [{ohlcv.index.min()} .. {ohlcv.index.max()}]")

    labelled = label_entries(entries, ohlcv, source_tag=source_tag, horizon_min=args.horizon_min)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    if args.output.suffix == ".csv":
        labelled.to_csv(args.output, index=False)
    else:
        labelled.to_parquet(args.output, index=False)
        if args.also_csv:
            csv_path = args.output.with_suffix(".csv")
            labelled.to_csv(csv_path, index=False)
            print(f"Also wrote {csv_path}")

    summary = summarize(labelled)
    summary_path = args.output.with_suffix(".summary.json")
    summary_path.write_text(json.dumps(summary, indent=2, default=str))
    print(f"Wrote {args.output}  ({len(labelled)} rows)")
    print(f"Summary: {json.dumps(summary, indent=2, default=str)}")
    print(f"Wrote {summary_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
