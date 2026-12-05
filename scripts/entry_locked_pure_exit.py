#!/usr/bin/env python3
"""Entry-locked pure-exit ablation on fixed C0 entry set.

Replays each C0 harness trade's entry (timestamp, side, price, size) under a
trail policy on 1m OHLCV, with **no re-entry**. Eliminates serial re-entry
confound from free-harness exit overlays (Phase 3b M5).

Trail semantics match trading_bot.models.Position (percentage points, not
config decimals): activate at act%, initial stop trail_distance% from price,
then ratchet with max_trail_distance% from extreme.
"""

from __future__ import annotations

import argparse
import json
import sys
from collections import Counter
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from trading_bot.models import Position  # noqa: E402

# Human percentage points (same as Position): act=0.4 means 0.4%
POLICIES: Dict[str, Optional[Dict[str, float]]] = {
    "c0_baseline": None,  # restate C0 nets only
    "e1_soft_climb": {
        "activation_pct": 0.4,
        "trail_distance_pct": 0.5,
        "max_trail_distance_pct": 1.0,
        "min_profit_pct": 0.2,  # documented; not used by Position.activate
    },
    "e2_be_lock": {
        "activation_pct": 0.2,
        "trail_distance_pct": 0.15,
        "max_trail_distance_pct": 0.4,
        "min_profit_pct": 0.2,
    },
    "e3_tight_climb": {
        "activation_pct": 0.4,
        "trail_distance_pct": 0.2,
        "max_trail_distance_pct": 0.5,
        "min_profit_pct": 0.4,
    },
}

# C0 exit_strategy (paper_stoch_minimal_v1_bc72h_progress_soak_dynamic_guards.yaml)
# decimals → applied as price multipliers. high_vol missing → code default 5%/10%.
SL_TP_BY_REGIME: Dict[str, Tuple[float, float]] = {
    "bear_chop": (0.07, 0.04),
    "bear_trend": (0.05, 0.04),
    "low_vol_ranging": (0.07, 0.04),
    "high_vol_chaos": (0.05, 0.10),  # exit_strategy default when regime absent
}
DEFAULT_SL_TP = (0.05, 0.04)  # mission champion-ish fallback
MAX_HOLD_HOURS = 336.0  # C0 max_hold_hours
BE_CLEAR_GROSS_PCT = 0.20  # 0.20% favorable gross
TECH_WIN_GROSS_PCT = 0.40  # 0.40% favorable gross


def _parse_ts(val: Any) -> pd.Timestamp:
    ts = pd.Timestamp(val)
    if ts.tzinfo is None:
        ts = ts.tz_localize("UTC")
    else:
        ts = ts.tz_convert("UTC")
    return ts


def normalize_side(raw: Any) -> str:
    """Map harness side labels to long/short for Position geometry.

    Empirical C0 exit geometry (60d/90d):
      LONG  → long (TP +4%, SL −5/−7%)
      SHORT / SELL / BUY → short (TP −4%, SL +5/+7%)
    BUY behaves as short on realized SL/TP paths in these exports.
    """
    s = str(raw or "").strip().lower()
    if s in ("long",):
        return "long"
    if s in ("short", "sell", "buy"):
        return "short"
    raise ValueError(f"Unrecognized side label: {raw!r}")


def regime_of(trade: Dict[str, Any]) -> str:
    reg = trade.get("regime")
    if isinstance(reg, dict):
        return str(reg.get("regime") or "unknown")
    return str(reg or "unknown")


def sl_tp_pcts(trade: Dict[str, Any]) -> Tuple[float, float, str]:
    """Return (sl_pct, tp_pct, source) as decimals (0.05 = 5%)."""
    # Prefer explicit levels if present
    ep = float(trade["entry_price"])
    side = normalize_side(trade.get("side"))
    for sl_key, tp_key in (
        ("stop_loss", "take_profit"),
        ("sl_price", "tp_price"),
        ("stop_loss_price", "take_profit_price"),
    ):
        sl = trade.get(sl_key)
        tp = trade.get(tp_key)
        if sl is not None and tp is not None and ep > 0:
            if side == "long":
                return (ep - float(sl)) / ep, (float(tp) - ep) / ep, "trade_levels"
            return (float(sl) - ep) / ep, (ep - float(tp)) / ep, "trade_levels"

    reg = regime_of(trade)
    if reg in SL_TP_BY_REGIME:
        sl, tp = SL_TP_BY_REGIME[reg]
        return sl, tp, f"c0_yaml:{reg}"
    return DEFAULT_SL_TP[0], DEFAULT_SL_TP[1], "default_5_4"


def set_sl_tp_prices(pos: Position, sl_pct: float, tp_pct: float) -> None:
    ep = pos.entry_price
    if pos.side == "long":
        pos.set_stop_loss(ep * (1.0 - sl_pct))
        pos.set_take_profit(ep * (1.0 + tp_pct))
    else:
        pos.set_stop_loss(ep * (1.0 + sl_pct))
        pos.set_take_profit(ep * (1.0 - tp_pct))


def favorable_gross_pct(side: str, entry: float, exit_px: float) -> float:
    """Signed favorable % in human points (0.4 = 0.4%)."""
    if entry <= 0:
        return 0.0
    if side == "long":
        return (exit_px - entry) / entry * 100.0
    return (entry - exit_px) / entry * 100.0


def load_entries(path: Path) -> Tuple[List[Dict[str, Any]], Dict[str, Any]]:
    data = json.loads(path.read_text())
    trades = list(data.get("trades") or [])
    meta = {
        "source": str(path),
        "summary": data.get("summary") or {},
        "performance": data.get("performance") or {},
        "n_source": len(trades),
        "c0_sum_net": float(sum(float(t.get("net_pnl") or 0) for t in trades)),
    }
    return trades, meta


def load_ohlcv(path: Path) -> pd.DataFrame:
    df = pd.read_parquet(path)
    if not isinstance(df.index, pd.DatetimeIndex):
        if "timestamp" in df.columns:
            df = df.set_index("timestamp")
        else:
            raise ValueError("OHLCV needs DatetimeIndex or timestamp column")
    if df.index.tz is None:
        df.index = df.index.tz_localize("UTC")
    else:
        df.index = df.index.tz_convert("UTC")
    df = df.sort_index()
    # Ensure columns
    for c in ("open", "high", "low", "close"):
        if c not in df.columns:
            raise ValueError(f"OHLCV missing column {c}")
    return df


def entry_start_ts(trade: Dict[str, Any]) -> pd.Timestamp:
    """Prefer fill bar time; else entry_timestamp / timestamp."""
    fill = trade.get("fill_meta") or {}
    raw = (
        fill.get("fill_bar_timestamp")
        or trade.get("entry_timestamp")
        or trade.get("timestamp")
    )
    if raw is None:
        raise ValueError("Trade missing entry timestamp")
    return _parse_ts(raw)


def simulate_exit(
    trade: Dict[str, Any],
    ohlcv: pd.DataFrame,
    times: np.ndarray,
    policy: Optional[Dict[str, float]],
    fee_rate_default: float,
    max_hold_hours: float = MAX_HOLD_HOURS,
) -> Dict[str, Any]:
    """Walk 1m bars strictly after entry; closed-bar honesty.

    Exit priority per bar (matches execution_helpers protective order):
      1. hard SL (intrabar adverse extreme)
      2. hard TP (intrabar favorable extreme)
      3. trailing stop (close-based, if active)
      4. else activate trail if threshold met on close
      5. max_hold / end of data
    """
    side = normalize_side(trade.get("side"))
    entry = float(trade["entry_price"])
    size = float(trade["size"])
    fee_rate = float(trade.get("fee_rate") if trade.get("fee_rate") is not None else fee_rate_default)
    c0_net = float(trade.get("net_pnl") or 0.0)
    start = entry_start_ts(trade)
    sl_pct, tp_pct, sl_tp_src = sl_tp_pcts(trade)

    # c0_baseline: restated only
    if policy is None:
        hold_h = float(trade.get("hold_hours") or 0.0)
        exit_px = float(trade.get("exit_price") or entry)
        fav = favorable_gross_pct(side, entry, exit_px)
        return {
            "entry_timestamp": str(trade.get("entry_timestamp") or trade.get("timestamp")),
            "side_raw": trade.get("side"),
            "side": side,
            "entry_price": entry,
            "exit_price": exit_px,
            "size": size,
            "c0_net_pnl": c0_net,
            "c0_exit_reason": trade.get("exit_reason"),
            "gross_pnl": float(trade.get("gross_pnl") or 0.0),
            "fees": float(trade.get("fees_paid") or 0.0),
            "net_pnl": c0_net,
            "exit_reason": "c0_baseline",
            "hold_hours": hold_h,
            "fav_gross_pct": fav,
            "be_clear": fav >= BE_CLEAR_GROSS_PCT,
            "tech_win": fav >= TECH_WIN_GROSS_PCT,
            "trail_activated": False,
            "sl_tp_source": "c0_recorded",
            "regime": regime_of(trade),
            "policy": "c0_baseline",
        }

    pos = Position(symbol=str(trade.get("symbol") or "BTCUSDT"), side=side, size=size, entry_price=entry)
    set_sl_tp_prices(pos, sl_pct, tp_pct)

    # bars strictly after entry
    i0 = int(np.searchsorted(times, np.datetime64(start.to_datetime64()), side="right"))
    if i0 >= len(ohlcv):
        # no bars after entry
        exit_px = float(ohlcv["close"].iloc[-1]) if len(ohlcv) else entry
        return _finalize(
            trade, side, entry, size, fee_rate, c0_net, exit_px, "end_of_data", 0.0,
            False, sl_tp_src, policy_name=None,
        )

    max_bars = int(max_hold_hours * 60)
    end_i = min(len(ohlcv), i0 + max_bars)
    act = float(policy["activation_pct"])
    trail_d = float(policy["trail_distance_pct"])
    max_trail = float(policy["max_trail_distance_pct"])

    highs = ohlcv["high"].to_numpy(dtype=float)
    lows = ohlcv["low"].to_numpy(dtype=float)
    closes = ohlcv["close"].to_numpy(dtype=float)
    idx = ohlcv.index

    exit_reason = None
    exit_px = None
    exit_i = None
    trail_activated = False

    for i in range(i0, end_i):
        hi, lo, cl = float(highs[i]), float(lows[i]), float(closes[i])
        # closed-bar: mark close first for trail activate/update
        pos.update_price(cl)

        if pos.trailing_stop_active:
            pos.update_trailing_stop(cl, max_trail)
            trail_activated = True

        # 1) SL on adverse extreme
        if side == "long":
            sl_probe, tp_probe = lo, hi
        else:
            sl_probe, tp_probe = hi, lo

        if pos.check_stop_hit(sl_probe):
            exit_reason = "stop_loss"
            exit_px = float(pos.stop_loss)
            exit_i = i
            break
        # 2) TP on favorable extreme
        if pos.check_tp_hit(tp_probe):
            exit_reason = "take_profit"
            exit_px = float(pos.take_profit)
            exit_i = i
            break
        # 3) trail on close
        if pos.trailing_stop_active and pos.check_trailing_stop_hit(cl):
            exit_reason = "trailing_stop"
            exit_px = float(pos.trailing_stop_price)
            exit_i = i
            trail_activated = True
            break
        # 4) activate trail if not yet
        if not pos.trailing_stop_active:
            pos.activate_trailing_stop(act, trail_d)
            if pos.trailing_stop_active:
                trail_activated = True
                # do not exit same bar on activation (match helpers: activate after trail check)
    else:
        # max hold or ran out of slice
        exit_i = end_i - 1
        exit_px = float(closes[exit_i])
        if end_i - i0 >= max_bars:
            exit_reason = "max_hold"
        else:
            exit_reason = "end_of_data"

    assert exit_px is not None and exit_i is not None and exit_reason is not None
    hold_hours = (exit_i - i0 + 1) / 60.0  # bars after entry, inclusive of exit bar
    # more precise: timestamp delta
    hold_hours = (idx[exit_i] - start).total_seconds() / 3600.0

    return _finalize(
        trade,
        side,
        entry,
        size,
        fee_rate,
        c0_net,
        exit_px,
        exit_reason,
        hold_hours,
        trail_activated,
        sl_tp_src,
        policy_name=None,
        sl_pct=sl_pct,
        tp_pct=tp_pct,
        exit_ts=str(idx[exit_i]),
    )


def _finalize(
    trade: Dict[str, Any],
    side: str,
    entry: float,
    size: float,
    fee_rate: float,
    c0_net: float,
    exit_px: float,
    exit_reason: str,
    hold_hours: float,
    trail_activated: bool,
    sl_tp_src: str,
    policy_name: Optional[str],
    sl_pct: float = 0.0,
    tp_pct: float = 0.0,
    exit_ts: Optional[str] = None,
) -> Dict[str, Any]:
    if side == "long":
        gross = (exit_px - entry) * size
    else:
        gross = (entry - exit_px) * size
    fees = fee_rate * entry * size * 2.0
    net = gross - fees
    fav = favorable_gross_pct(side, entry, exit_px)
    return {
        "entry_timestamp": str(trade.get("entry_timestamp") or trade.get("timestamp")),
        "exit_timestamp": exit_ts,
        "side_raw": trade.get("side"),
        "side": side,
        "entry_price": entry,
        "exit_price": exit_px,
        "size": size,
        "fee_rate": fee_rate,
        "c0_net_pnl": c0_net,
        "c0_exit_reason": trade.get("exit_reason"),
        "c0_hold_hours": trade.get("hold_hours"),
        "gross_pnl": round(gross, 6),
        "fees": round(fees, 6),
        "net_pnl": round(net, 6),
        "exit_reason": exit_reason,
        "hold_hours": round(hold_hours, 4),
        "fav_gross_pct": round(fav, 6),
        "be_clear": bool(fav >= BE_CLEAR_GROSS_PCT),
        "tech_win": bool(fav >= TECH_WIN_GROSS_PCT),
        "trail_activated": bool(trail_activated),
        "sl_pct": sl_pct,
        "tp_pct": tp_pct,
        "sl_tp_source": sl_tp_src,
        "regime": regime_of(trade),
    }


def summarize(results: List[Dict[str, Any]], c0_sum_net: float, policy: str) -> Dict[str, Any]:
    n = len(results)
    sum_net = float(sum(r["net_pnl"] for r in results))
    sum_c0 = float(sum(r["c0_net_pnl"] for r in results))
    fee_sum = float(sum(r.get("fees") or 0 for r in results))
    holds = [float(r["hold_hours"]) for r in results]
    tech = sum(1 for r in results if r.get("tech_win"))
    be = sum(1 for r in results if r.get("be_clear"))
    reasons = Counter(r["exit_reason"] for r in results)
    trail_exits = int(reasons.get("trailing_stop", 0))
    return {
        "policy": policy,
        "n": n,
        "sum_net": round(sum_net, 4),
        "sum_c0_net": round(sum_c0, 4),
        "c0_sum_net_source": round(c0_sum_net, 4),
        "delta_vs_c0": round(sum_net - sum_c0, 4),
        "pct_tech_win": round(100.0 * tech / n, 2) if n else 0.0,
        "pct_be_clear": round(100.0 * be / n, 2) if n else 0.0,
        "mean_hold_h": round(float(np.mean(holds)), 4) if holds else 0.0,
        "median_hold_h": round(float(np.median(holds)), 4) if holds else 0.0,
        "exit_reason_counts": dict(reasons),
        "trail_exits": trail_exits,
        "pct_trail_exits": round(100.0 * trail_exits / n, 2) if n else 0.0,
        "fee_sum": round(fee_sum, 4),
        "n_matches_c0": n == n,  # filled by caller with source n
    }


def run(
    entries_path: Path,
    ohlcv_path: Path,
    policy_name: str,
    output_path: Path,
    fee_rate: float = 0.001,
    max_hold_hours: float = MAX_HOLD_HOURS,
) -> Dict[str, Any]:
    if policy_name not in POLICIES:
        raise SystemExit(f"Unknown policy {policy_name}; choose from {list(POLICIES)}")

    trades, meta = load_entries(entries_path)
    policy = POLICIES[policy_name]
    ohlcv = load_ohlcv(ohlcv_path)
    times = ohlcv.index.to_numpy(dtype="datetime64[ns]")

    results: List[Dict[str, Any]] = []
    for t in trades:
        r = simulate_exit(t, ohlcv, times, policy, fee_rate_default=fee_rate, max_hold_hours=max_hold_hours)
        r["policy"] = policy_name
        results.append(r)

    summary = summarize(results, meta["c0_sum_net"], policy_name)
    summary["n_source_c0"] = meta["n_source"]
    summary["n_matches_c0"] = summary["n"] == meta["n_source"]
    summary["entries_path"] = str(entries_path)
    summary["ohlcv_path"] = str(ohlcv_path)
    summary["fee_model"] = "fee_rate * entry_price * size * 2"
    summary["fee_rate_default"] = fee_rate
    summary["max_hold_hours"] = max_hold_hours
    summary["trail_policy"] = policy
    summary["sl_tp_note"] = (
        "C0 yaml regime map (bear_chop 7/4, bear_trend 5/4, low_vol 7/4, "
        "high_vol code-default 5/10); mission fallback 5/4 if unknown"
    )
    summary["bar_rule"] = "1m bars strictly after fill/entry; SL/TP intrabar extremes; trail on close"
    summary["side_map"] = "LONG→long; SHORT|SELL|BUY→short (BUY empirical short in C0 export)"

    payload = {
        "export_timestamp": datetime.now(timezone.utc).isoformat(),
        "summary": summary,
        "trades": results,
    }
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(json.dumps(payload, indent=2, default=str))
    return payload


def main() -> None:
    p = argparse.ArgumentParser(description="Entry-locked pure-exit ablation")
    p.add_argument("--entries", required=True, help="C0 harness JSON with trades")
    p.add_argument("--ohlcv", required=True, help="1m OHLCV parquet")
    p.add_argument(
        "--policy",
        required=True,
        choices=list(POLICIES.keys()),
        help="Exit policy",
    )
    p.add_argument("--output", required=True, help="Output JSON path")
    p.add_argument("--fee-rate", type=float, default=0.001)
    p.add_argument("--max-hold-hours", type=float, default=MAX_HOLD_HOURS)
    args = p.parse_args()

    payload = run(
        Path(args.entries),
        Path(args.ohlcv),
        args.policy,
        Path(args.output),
        fee_rate=args.fee_rate,
        max_hold_hours=args.max_hold_hours,
    )
    s = payload["summary"]
    print(
        json.dumps(
            {
                "policy": s["policy"],
                "n": s["n"],
                "n_matches_c0": s["n_matches_c0"],
                "sum_net": s["sum_net"],
                "sum_c0_net": s["sum_c0_net"],
                "delta_vs_c0": s["delta_vs_c0"],
                "pct_tech_win": s["pct_tech_win"],
                "pct_be_clear": s["pct_be_clear"],
                "mean_hold_h": s["mean_hold_h"],
                "trail_exits": s["trail_exits"],
                "exit_reason_counts": s["exit_reason_counts"],
                "fee_sum": s["fee_sum"],
                "output": args.output,
            },
            indent=2,
        )
    )


if __name__ == "__main__":
    main()
