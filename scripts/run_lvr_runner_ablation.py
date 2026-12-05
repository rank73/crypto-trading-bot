#!/usr/bin/env python3
"""LVR runner ablation: baseline vs trail stack variants on rolling or fixed windows."""

from __future__ import annotations

import argparse
import asyncio
import json
import logging
import os
import sys
from collections import Counter
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

os.environ.setdefault("PAPER_SOAK_REPLAY", "1")
os.environ.setdefault("TRADE_NOTIFY_EVENTS", "0")
os.environ.setdefault("TRADE_NOTIFY_CAP_BLOCK", "0")
os.environ.setdefault("SOAK_RECORD_1M_BARS", "0")
os.environ.setdefault("BACKTEST_AUTO_SYNC_DATA", "0")

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from scripts.run_historical_paper_replay import run_replay  # noqa: E402

VARIANTS = [
    ("baseline", "experiments/configs/ablation_lvr_runner_baseline.yaml"),
    ("lvr_runner", "experiments/configs/ablation_lvr_runner_variant.yaml"),
    ("lvr_no_slot", "experiments/configs/ablation_lvr_runner_no_slot.yaml"),
]

DEFAULT_DATA = "data/historical/BTCUSDT_1m.csv"
JUN_SOAK_WINDOW = ("2026-06-22", "2026-07-05")


def _window_dates(days: int) -> tuple[str, str]:
    end = datetime.now(timezone.utc).replace(minute=0, second=0, microsecond=0)
    start = end - timedelta(days=days)
    return start.strftime("%Y-%m-%d"), end.strftime("%Y-%m-%d")


def _resolve_window(
    *,
    days: int,
    start: Optional[str],
    end: Optional[str],
    jun_soak: bool,
) -> Tuple[str, str, Optional[int], str]:
    if jun_soak:
        s, e = JUN_SOAK_WINDOW
        return s, e, None, "jun_soak"
    if start and end:
        return start, end, None, f"{start}_{end}"
    s, e = _window_dates(days)
    return s, e, days, f"{days}d"


def _regime_key(trade: dict) -> str:
    raw = trade.get("regime")
    if isinstance(raw, dict):
        return str(raw.get("regime") or "unknown").lower().replace(" ", "_")
    return str(raw or "unknown").lower().replace(" ", "_")


def _slice_lvr(closed: List[dict]) -> dict:
    lvr = [t for t in closed if _regime_key(t) == "low_vol_ranging"]
    exits = Counter(str(t.get("exit_reason") or "unknown") for t in lvr)
    pnl = sum(float(t.get("pnl", 0) or 0) for t in lvr)
    wins = sum(1 for t in lvr if float(t.get("pnl", 0) or 0) > 0)
    returns = []
    for t in lvr:
        entry = float(t.get("entry_price", 0) or 0)
        exit_px = float(t.get("exit_price", 0) or 0)
        if entry > 0 and exit_px > 0:
            if str(t.get("side", "long")).lower() == "short":
                returns.append((entry - exit_px) / entry * 100)
            else:
                returns.append((exit_px - entry) / entry * 100)
    return {
        "trades": len(lvr),
        "wins": wins,
        "win_rate_pct": round(100.0 * wins / len(lvr), 1) if lvr else 0.0,
        "pnl": round(pnl, 4),
        "exit_reasons": dict(exits),
        "avg_return_pct": round(sum(returns) / len(returns), 3) if returns else 0.0,
        "max_return_pct": round(max(returns), 3) if returns else 0.0,
        "pct_above_4": round(100.0 * sum(1 for r in returns if r > 4.0) / len(returns), 1)
        if returns
        else 0.0,
    }


def _summarize(result: dict) -> dict:
    closed = result.get("closed_trades") or []
    pnl = result.get("pnl") or {}
    summary = result.get("trade_summary") or {}
    exit_reasons = summary.get("exit_reasons") or {}
    weeks = max(1.0, result.get("bars_processed", 0) / (96.0 * 7.0))
    entries = int(result.get("trades_opened", 0))
    total_pnl = float(summary.get("total_realized_pnl") or pnl.get("total_pnl") or 0)
    return {
        "bars_processed": result.get("bars_processed"),
        "trades_opened": entries,
        "trades_closed": summary.get("closed"),
        "entries_per_week": round(entries / weeks, 2),
        "win_rate_pct": summary.get("win_rate_pct"),
        "total_realized_pnl": round(total_pnl, 4),
        "slot_releases": exit_reasons.get("slot_release", 0),
        "trailing_stops": exit_reasons.get("trailing_stop", 0),
        "take_profits": exit_reasons.get("take_profit", 0),
        "exit_reasons": exit_reasons,
        "duration_s": result.get("duration_s"),
        "low_vol_ranging": _slice_lvr(closed),
    }


async def run_matrix(
    *,
    days: int,
    start: Optional[str],
    end: Optional[str],
    jun_soak: bool,
    data_path: str,
    window_bars: int,
    sample_every: int,
    max_bars: int,
) -> Dict[str, Any]:
    win_start, win_end, win_days, label = _resolve_window(
        days=days, start=start, end=end, jun_soak=jun_soak
    )
    results: Dict[str, Any] = {}
    for variant, cfg in VARIANTS:
        print(f"\n>>> Running {variant} ({label}: {win_start} → {win_end})")
        raw = await run_replay(
            str(ROOT / cfg),
            str(ROOT / data_path),
            start=win_start,
            end=win_end,
            window_bars=window_bars,
            sample_every=sample_every,
            max_bars=max_bars,
        )
        results[variant] = {
            "config": cfg,
            "window": {"start": win_start, "end": win_end, "days": win_days, "label": label},
            "summary": _summarize(raw),
        }
    return {
        "experiment": "lvr_runner_ablation",
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "hypothesis": "LVR trail-from-4% + slot_release policy improves runner capture vs bc4 fixed TP",
        "sample_every": sample_every,
        "window_bars": window_bars,
        "variants": results,
        "delta": _delta({"variants": results}),
    }


def _variant_delta(base: dict, var: dict) -> dict:
    bpnl = float(base.get("total_realized_pnl") or 0)
    vpnl = float(var.get("total_realized_pnl") or 0)
    blvr = base.get("low_vol_ranging") or {}
    vlvr = var.get("low_vol_ranging") or {}
    return {
        "total_pnl_delta": round(vpnl - bpnl, 4),
        "lvr_pnl_delta": round(float(vlvr.get("pnl", 0)) - float(blvr.get("pnl", 0)), 4),
        "lvr_trades_delta": int(vlvr.get("trades", 0)) - int(blvr.get("trades", 0)),
        "lvr_max_return_pct_delta": round(
            float(vlvr.get("max_return_pct", 0)) - float(blvr.get("max_return_pct", 0)), 3
        ),
        "lvr_pct_above_4_delta": round(
            float(vlvr.get("pct_above_4", 0)) - float(blvr.get("pct_above_4", 0)), 1
        ),
        "slot_release_delta": int(var.get("slot_releases", 0)) - int(base.get("slot_releases", 0)),
        "trailing_stop_delta": int(var.get("trailing_stops", 0)) - int(base.get("trailing_stops", 0)),
    }


def _delta(matrix: dict) -> dict:
    base = matrix["variants"]["baseline"]["summary"]
    return {
        "lvr_runner_vs_baseline": _variant_delta(
            base, matrix["variants"]["lvr_runner"]["summary"]
        ),
        "lvr_no_slot_vs_baseline": _variant_delta(
            base, matrix["variants"]["lvr_no_slot"]["summary"]
        ),
        "lvr_no_slot_vs_lvr_runner": _variant_delta(
            matrix["variants"]["lvr_runner"]["summary"],
            matrix["variants"]["lvr_no_slot"]["summary"],
        ),
    }


def _print_table(matrix: dict) -> None:
    win = matrix["variants"]["baseline"]["window"]
    title = win.get("label") or f"{win.get('days')}d"
    print("\n" + "=" * 104)
    print(f"LVR RUNNER ABLATION — {title} ({win['start']} → {win['end']})")
    print("=" * 104)
    hdr = (
        f"{'Variant':<14} {'Entries':>8} {'Closed':>8} {'PnL':>12} "
        f"{'SlotRel':>8} {'Trail':>6} {'TP':>5}"
    )
    print(hdr)
    print("-" * len(hdr))
    for label in ("baseline", "lvr_runner", "lvr_no_slot"):
        s = matrix["variants"][label]["summary"]
        print(
            f"{label:<14} {s.get('trades_opened', 0):>8} "
            f"{s.get('trades_closed', 0):>8} "
            f"${float(s.get('total_realized_pnl', 0)):>10,.2f} "
            f"{s.get('slot_releases', 0):>8} "
            f"{s.get('trailing_stops', 0):>6} "
            f"{s.get('take_profits', 0):>5}"
        )
    print("\n--- low_vol_ranging slice ---")
    hdr2 = f"{'Variant':<14} {'LVR#':>6} {'LVR PnL':>10} {'MaxRet%':>8} {'>4%':>6} {'Exits':>30}"
    print(hdr2)
    print("-" * len(hdr2))
    for label in ("baseline", "lvr_runner", "lvr_no_slot"):
        lvr = matrix["variants"][label]["summary"].get("low_vol_ranging") or {}
        exits = ", ".join(f"{k}:{v}" for k, v in sorted((lvr.get("exit_reasons") or {}).items()))
        print(
            f"{label:<14} {lvr.get('trades', 0):>6} "
            f"${float(lvr.get('pnl', 0)):>8,.2f} "
            f"{lvr.get('max_return_pct', 0):>7.2f}% "
            f"{lvr.get('pct_above_4', 0):>5.1f}% "
            f"{exits[:30]:>30}"
        )
    d = matrix.get("delta") or {}
    for pair in (
        "lvr_runner_vs_baseline",
        "lvr_no_slot_vs_baseline",
        "lvr_no_slot_vs_lvr_runner",
    ):
        row = d.get(pair) or {}
        print(f"\nDelta ({pair.replace('_', ' ')}):")
        print(f"  Total PnL: ${row.get('total_pnl_delta', 0):+,.2f}")
        print(f"  LVR PnL:   ${row.get('lvr_pnl_delta', 0):+,.2f}")
        print(f"  LVR max return: {row.get('lvr_max_return_pct_delta', 0):+.2f}%")
        print(f"  LVR trades >4%: {row.get('lvr_pct_above_4_delta', 0):+.1f}pp")
        print(f"  Slot releases: {row.get('slot_release_delta', 0):+d}")
        print(f"  Trailing exits: {row.get('trailing_stop_delta', 0):+d}")


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--days", type=int, default=60)
    parser.add_argument("--start", default=None, help="Fixed window start YYYY-MM-DD")
    parser.add_argument("--end", default=None, help="Fixed window end YYYY-MM-DD")
    parser.add_argument(
        "--jun-soak",
        action="store_true",
        help=f"Jun LVR soak window ({JUN_SOAK_WINDOW[0]} → {JUN_SOAK_WINDOW[1]})",
    )
    parser.add_argument("--data", default=DEFAULT_DATA)
    parser.add_argument("--window-bars", type=int, default=120)
    parser.add_argument("--sample-every", type=int, default=15)
    parser.add_argument("--max-bars", type=int, default=0)
    parser.add_argument("--out", default=None)
    args = parser.parse_args()
    logging.basicConfig(level=logging.WARNING)

    matrix = asyncio.run(
        run_matrix(
            days=args.days,
            start=args.start,
            end=args.end,
            jun_soak=args.jun_soak,
            data_path=args.data,
            window_bars=args.window_bars,
            sample_every=args.sample_every,
            max_bars=args.max_bars,
        )
    )
    _print_table(matrix)
    if args.out:
        out = Path(args.out)
    else:
        _, _, _, label = _resolve_window(
            days=args.days,
            start=args.start,
            end=args.end,
            jun_soak=args.jun_soak,
        )
        out = ROOT / f"logs/paper_status/audit/lvr_runner_ablation_{label}.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(matrix, indent=2, default=str))
    print(f"\nWrote {out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())