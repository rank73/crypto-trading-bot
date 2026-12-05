#!/usr/bin/env python3
"""Compare trailing-stop ablation harness artifacts as a markdown table."""

from __future__ import annotations

import argparse
import glob
import json
import re
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_GLOB = str(ROOT / "logs" / "trail_ablation" / "*.json")

TABLE_COLUMNS = [
    "variant",
    "window",
    "n_trades",
    "pnl",
    "trail_exit_pct",
    "bear_trend_trail_pnl",
]


def _trade_regime(trade: dict) -> str:
    regime = trade.get("regime")
    if isinstance(regime, dict):
        return str(regime.get("regime") or "unknown")
    return str(regime or "unknown")


def _trade_pnl(trade: dict) -> float:
    return float(trade.get("net_pnl", trade.get("pnl", 0)) or 0)


def _metrics_from_trades(trades: List[dict]) -> Dict[str, Any]:
    n = len(trades)
    total_pnl = sum(_trade_pnl(t) for t in trades)
    trail_count = sum(1 for t in trades if t.get("exit_reason") == "trailing_stop")
    bear_trend_trail_pnl = sum(
        _trade_pnl(t)
        for t in trades
        if t.get("exit_reason") == "trailing_stop" and _trade_regime(t) == "bear_trend"
    )
    return {
        "n_trades": n,
        "pnl": round(total_pnl, 2),
        "trail_exit_pct": round(100.0 * trail_count / n, 1) if n else 0.0,
        "bear_trend_trail_pnl": round(bear_trend_trail_pnl, 2),
    }


def _metrics_from_performance(data: dict, trades: List[dict]) -> Dict[str, Any]:
    perf = data.get("performance") or {}
    summary = data.get("summary") or {}
    n = perf.get("num_trades") or summary.get("total_trades") or len(trades) or 0
    pnl = perf.get("total_return")
    if pnl is None:
        pnl = summary.get("total_pnl", 0)

    trail_count = (perf.get("exit_reasons") or {}).get("trailing_stop")
    if trail_count is None and trades:
        trail_count = sum(1 for t in trades if t.get("exit_reason") == "trailing_stop")
    trail_count = int(trail_count or 0)

    bear_trend_trail_pnl = 0.0
    if trades:
        bear_trend_trail_pnl = sum(
            _trade_pnl(t)
            for t in trades
            if t.get("exit_reason") == "trailing_stop" and _trade_regime(t) == "bear_trend"
        )

    return {
        "n_trades": int(n),
        "pnl": round(float(pnl or 0), 2),
        "trail_exit_pct": round(100.0 * trail_count / n, 1) if n else 0.0,
        "bear_trend_trail_pnl": round(bear_trend_trail_pnl, 2),
    }


def _parse_filename(path: Path) -> Tuple[Optional[str], Optional[str]]:
    """Infer variant/window from trail_ablation_<variant>_<window>.json naming."""
    stem = path.stem
    match = re.match(r"trail_ablation_(t\d+_[a-z_]+)_(.+)$", stem)
    if match:
        return match.group(1), match.group(2)
    match = re.match(r"trail_ablation_(t\d+_[a-z_]+)$", stem)
    if match:
        return match.group(1), None
    return None, None


def load_row(path: Path) -> Dict[str, Any]:
    data = json.loads(path.read_text())

    variant = data.get("variant")
    window = data.get("window")
    if not variant or not window:
        file_variant, file_window = _parse_filename(path)
        variant = variant or file_variant or path.stem
        window = window or file_window or "unknown"

    if all(k in data for k in TABLE_COLUMNS[2:]):
        metrics = {k: data[k] for k in TABLE_COLUMNS[2:]}
    else:
        trades = data.get("trades") or data.get("closed_trades") or []
        if trades:
            metrics = _metrics_from_trades(trades)
        else:
            metrics = _metrics_from_performance(data, trades)

    return {
        "variant": str(variant),
        "window": str(window),
        **metrics,
    }


def format_table(rows: List[Dict[str, Any]]) -> str:
    lines = [
        "| " + " | ".join(TABLE_COLUMNS) + " |",
        "|" + "|".join(["---"] * len(TABLE_COLUMNS)) + "|",
    ]
    for row in sorted(rows, key=lambda item: (item["variant"], item["window"])):
        cells = []
        for col in TABLE_COLUMNS:
            value = row[col]
            if col in {"pnl", "bear_trend_trail_pnl"}:
                cells.append(f"{float(value):.2f}")
            elif col == "trail_exit_pct":
                cells.append(f"{float(value):.1f}")
            else:
                cells.append(str(value))
        lines.append("| " + " | ".join(cells) + " |")
    return "\n".join(lines)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "glob_pattern",
        nargs="?",
        default=DEFAULT_GLOB,
        help="Glob for trail ablation JSON logs (default: logs/trail_ablation/*.json)",
    )
    args = parser.parse_args()

    paths = sorted(Path(p) for p in glob.glob(args.glob_pattern))
    print(format_table([load_row(path) for path in paths]))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())