#!/usr/bin/env python3
"""Summarize H1 trail ablation JSON artifacts."""
from __future__ import annotations

import json
import sys
from collections import Counter
from pathlib import Path


def summarize(path: Path) -> dict:
    data = json.loads(path.read_text())
    trades = data.get("trades") or []
    perf = data.get("performance") or {}
    exits = Counter(t.get("exit_reason", "unknown") for t in trades)
    wins = sum(1 for t in trades if (t.get("pnl") or 0) > 0)
    total = len(trades)
    pnl = sum(t.get("pnl", 0) for t in trades)
    wr = (wins / total * 100) if total else 0.0
    return {
        "arm": path.stem.replace("_h1", ""),
        "trades": total,
        "pnl": round(pnl, 2),
        "wr": round(wr, 1),
        "trail": exits.get("trailing_stop", 0),
        "tp": exits.get("take_profit", 0),
        "sl": exits.get("stop_loss", 0),
        "max_hold": exits.get("max_hold", 0),
        "no_progress": exits.get("no_progress", 0),
        "other": total
        - exits.get("trailing_stop", 0)
        - exits.get("take_profit", 0)
        - exits.get("stop_loss", 0)
        - exits.get("max_hold", 0)
        - exits.get("no_progress", 0),
        "perf_return": perf.get("total_return_pct"),
    }


def main() -> None:
    logdir = Path(sys.argv[1] if len(sys.argv) > 1 else "logs/trail_ablation")
    arms = sorted(logdir.glob("*_h1.json"))
    rows = [summarize(p) for p in arms]
    champ_trades, champ_pnl = 171, 316.40
    print(
        f"{'arm':<22} {'trades':>6} {'PnL':>9} {'WR%':>6} "
        f"{'trail':>6} {'TP':>5} {'SL':>5} {'Δt':>5} {'Δ$':>8}"
    )
    print("-" * 82)
    for r in rows:
        print(
            f"{r['arm']:<22} {r['trades']:>6} {r['pnl']:>9.2f} {r['wr']:>5.1f}% "
            f"{r['trail']:>6} {r['tp']:>5} {r['sl']:>5} "
            f"{r['trades'] - champ_trades:>+5} {r['pnl'] - champ_pnl:>+8.2f}"
        )


if __name__ == "__main__":
    main()