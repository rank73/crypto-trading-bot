#!/usr/bin/env python3
"""Phase F — 60d/180d cap-hygiene ablation via historical paper replay."""

from __future__ import annotations

import argparse
import asyncio
import json
import logging
import os
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Dict

os.environ.setdefault("PAPER_SOAK_REPLAY", "1")
os.environ.setdefault("TRADE_NOTIFY_EVENTS", "0")
os.environ.setdefault("TRADE_NOTIFY_CAP_BLOCK", "0")
os.environ.setdefault("SOAK_RECORD_1M_BARS", "0")
os.environ.setdefault("BACKTEST_AUTO_SYNC_DATA", "0")

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from scripts.run_historical_paper_replay import run_replay  # noqa: E402

VARIANTS = [
    ("baseline", "experiments/configs/ablation_phase_f_baseline.yaml"),
    ("ac", "experiments/configs/ablation_phase_f_ac.yaml"),
    ("bear_trend_cap", "experiments/configs/ablation_phase_f_bear_trend_cap.yaml"),
    ("global_cap3", "experiments/configs/ablation_phase_f_global_cap3.yaml"),
    ("champion_v2", "experiments/configs/ablation_phase_f_champion_v2.yaml"),
]

DEFAULT_DATA = "data/historical/BTCUSDT_1m.csv"


def _window_dates(days: int) -> tuple[str, str]:
    end = datetime.now(timezone.utc).replace(minute=0, second=0, microsecond=0)
    start = end - timedelta(days=days)
    return start.strftime("%Y-%m-%d"), end.strftime("%Y-%m-%d")


def _summarize(result: dict) -> dict:
    closed = result.get("closed_trades") or []
    pnl = result.get("pnl") or {}
    summary = result.get("trade_summary") or {}
    exit_reasons = summary.get("exit_reasons") or {}
    slot_releases = exit_reasons.get("slot_release", 0)
    weeks = max(1.0, result.get("bars_processed", 0) / (96.0 * 7.0))
    entries = int(result.get("trades_opened", 0))
    return {
        "bars_processed": result.get("bars_processed"),
        "trades_opened": entries,
        "trades_closed": summary.get("closed"),
        "entries_per_week": round(entries / weeks, 2),
        "win_rate_pct": summary.get("win_rate_pct"),
        "total_realized_pnl": summary.get("total_realized_pnl"),
        "total_pnl": pnl.get("total_pnl"),
        "slot_releases": slot_releases,
        "exit_reasons": exit_reasons,
        "duration_s": result.get("duration_s"),
    }


async def run_matrix(
    *,
    days: int,
    data_path: str,
    window_bars: int,
    sample_every: int,
    max_bars: int,
) -> Dict[str, Any]:
    start, end = _window_dates(days)
    results: Dict[str, Any] = {}
    for label, cfg in VARIANTS:
        print(f"\n>>> Running {label} ({days}d: {start} → {end})")
        raw = await run_replay(
            str(ROOT / cfg),
            str(ROOT / data_path),
            start=start,
            end=end,
            window_bars=window_bars,
            sample_every=sample_every,
            max_bars=max_bars,
        )
        results[label] = {
            "config": cfg,
            "window": {"start": start, "end": end, "days": days},
            "raw": {k: v for k, v in raw.items() if k != "closed_trades"},
            "summary": _summarize(raw),
        }
    return {
        "phase": "F",
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "sample_every": sample_every,
        "window_bars": window_bars,
        "variants": results,
    }


def _print_table(matrix: dict) -> None:
    print("\n" + "=" * 88)
    print(f"PHASE F ABLATION — {matrix['variants'][next(iter(matrix['variants']))]['window']['days']}d")
    print("=" * 88)
    hdr = f"{'Variant':<18} {'Entries':>8} {'Ent/wk':>8} {'Closed':>8} {'WR%':>6} {'PnL':>12} {'Release':>8}"
    print(hdr)
    print("-" * len(hdr))
    for label, path in matrix["variants"].items():
        s = path["summary"]
        pnl = s.get("total_realized_pnl") or s.get("total_pnl") or 0
        print(
            f"{label:<18} {s.get('trades_opened', 0):>8} "
            f"{s.get('entries_per_week', 0):>8.1f} "
            f"{s.get('trades_closed', 0):>8} "
            f"{s.get('win_rate_pct', 0):>6.1f} "
            f"${float(pnl):>10,.2f} "
            f"{s.get('slot_releases', 0):>8}"
        )


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--days", type=int, default=60)
    parser.add_argument("--data", default=DEFAULT_DATA)
    parser.add_argument("--window-bars", type=int, default=120)
    parser.add_argument(
        "--sample-every",
        type=int,
        default=15,
        help="Process every Nth 1m bar (15 ≈ 15m champion cadence)",
    )
    parser.add_argument("--max-bars", type=int, default=0)
    parser.add_argument(
        "--out",
        default=None,
        help="Output JSON path",
    )
    args = parser.parse_args()
    logging.basicConfig(level=logging.WARNING)

    matrix = asyncio.run(
        run_matrix(
            days=args.days,
            data_path=args.data,
            window_bars=args.window_bars,
            sample_every=args.sample_every,
            max_bars=args.max_bars,
        )
    )
    _print_table(matrix)
    out = Path(args.out) if args.out else (
        ROOT / f"logs/paper_status/audit/phase_f_{args.days}d_matrix.json"
    )
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(matrix, indent=2, default=str))
    print(f"\nWrote {out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())