#!/usr/bin/env python3
"""Report MICRO_ABOVE_BE KPIs from harness JSON export(s).

Soft floors: 0.20% BE, 0.40% technical-win band (not a hard TP).
Hard gate context: fee-adjusted net on the window.

Usage:
  PYTHONPATH=. python scripts/report_micro_be_kpis.py path/to/run.json [more.json ...]
"""

from __future__ import annotations

import json
import statistics
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional


BE_PCT = 0.002  # 0.20%
TECH_PCT = 0.004  # 0.40% soft band


def _f(x: Any, default: float = 0.0) -> float:
    try:
        if x is None:
            return default
        return float(x)
    except (TypeError, ValueError):
        return default


def gross_return_pct(t: Dict[str, Any]) -> Optional[float]:
    """Best-effort gross return as fraction of entry notional."""
    if t.get("return_pct") is not None:
        # harness may store percent (2.0) or fraction (0.02); detect
        r = _f(t.get("return_pct"))
        if abs(r) > 0.5:  # almost certainly percent points
            return r / 100.0
        return r
    entry = _f(t.get("entry_price"))
    exit_p = _f(t.get("exit_price"))
    size = abs(_f(t.get("size")))
    if entry <= 0 or size <= 0:
        return None
    notional = entry * size
    gross = t.get("gross_pnl")
    if gross is None:
        side = str(t.get("side") or "long").lower()
        if side in ("short", "sell"):
            gross = (entry - exit_p) * size
        else:
            gross = (exit_p - entry) * size
    return _f(gross) / notional


def realized_return_pct(t: Dict[str, Any]) -> Optional[float]:
    net = t.get("net_pnl")
    entry = _f(t.get("entry_price"))
    size = abs(_f(t.get("size")))
    if net is None or entry <= 0 or size <= 0:
        return gross_return_pct(t)
    return _f(net) / (entry * size)


def analyze(path: Path) -> Dict[str, Any]:
    data = json.loads(path.read_text())
    trades: List[Dict[str, Any]] = data.get("trades") or []
    n = len(trades)
    if n == 0:
        return {"file": str(path), "n": 0}

    nets = [_f(t.get("net_pnl") if t.get("net_pnl") is not None else t.get("pnl")) for t in trades]
    grosses = [_f(t.get("gross_pnl") if t.get("gross_pnl") is not None else t.get("pnl")) for t in trades]
    fees = [_f(t.get("fees_paid")) for t in trades]
    holds = [_f(t.get("hold_hours")) for t in trades]

    grets = []
    for t in trades:
        g = gross_return_pct(t)
        if g is not None:
            grets.append((t, g))

    be_n = sum(1 for _, g in grets if g >= BE_PCT)
    tech_n = sum(1 for _, g in grets if g >= TECH_PCT)
    g_n = len(grets) or 1

    extensions = [g for _, g in grets if g >= TECH_PCT]
    givebacks = []
    captures = []
    for t, g in grets:
        mfe = t.get("mfe_pct")
        if mfe is None:
            continue
        mfe_f = _f(mfe)
        if abs(mfe_f) > 0.5:
            mfe_f = mfe_f / 100.0
        if mfe_f <= 0:
            continue
        rr = realized_return_pct(t)
        if rr is None:
            continue
        givebacks.append(max(0.0, mfe_f - rr))
        captures.append(min(1.0, max(0.0, rr / mfe_f)))

    from collections import Counter

    exits = Counter(str(t.get("exit_reason")) for t in trades)
    protect_n = sum(1 for t in trades if t.get("protect_activated") or t.get("protect_climb_used"))
    overlay_1m = sum(1 for t in trades if str(t.get("exit_overlay") or "") == "1m")
    sum_gross = sum(grosses)
    sum_fees = sum(fees)
    sum_net = sum(nets)

    return {
        "file": path.name,
        "n": n,
        "net_pnl": round(sum_net, 2),
        "gross_pnl": round(sum_gross, 2),
        "fees_paid": round(sum_fees, 2),
        "mean_net": round(sum_net / n, 4),
        "fee_drag_ratio": round(sum_fees / sum_gross, 4) if sum_gross > 0 else None,
        "pct_be_clear": round(100.0 * be_n / g_n, 1),
        "pct_tech_win": round(100.0 * tech_n / g_n, 1),
        "winner_extension_p50": round(statistics.median(extensions) * 100, 3) if extensions else None,
        "winner_extension_p90": round(sorted(extensions)[int(0.9 * (len(extensions) - 1))] * 100, 3)
        if len(extensions) >= 2
        else (round(extensions[0] * 100, 3) if extensions else None),
        "giveback_pct_mean": round(statistics.mean(givebacks) * 100, 3) if givebacks else None,
        "mfe_capture_ratio_mean": round(statistics.mean(captures), 3) if captures else None,
        "mean_hold_h": round(sum(holds) / n, 2),
        "median_hold_h": round(statistics.median(holds), 2),
        "exit_reasons": exits.most_common(6),
        "pct_protect_activated": round(100.0 * protect_n / n, 1),
        "pct_exit_overlay_1m": round(100.0 * overlay_1m / n, 1),
        "exits_protect_1m": exits.get("protect_1m", 0),
        "exits_trailing_stop": exits.get("trailing_stop", 0),
    }


def main(argv: List[str]) -> int:
    if len(argv) < 2:
        print(__doc__)
        return 2
    rows = []
    for a in argv[1:]:
        p = Path(a)
        if not p.exists():
            print(f"MISSING {p}", file=sys.stderr)
            continue
        rows.append(analyze(p))

    # compact table
    headers = [
        "file",
        "n",
        "net_pnl",
        "fees_paid",
        "pct_be_clear",
        "pct_tech_win",
        "winner_extension_p50",
        "giveback_pct_mean",
        "mfe_capture_ratio_mean",
        "mean_hold_h",
        "fee_drag_ratio",
    ]
    print(" | ".join(headers))
    print(" | ".join("---" for _ in headers))
    for r in rows:
        print(
            " | ".join(
                str(r.get(h, "")) for h in headers
            )
        )
    print()
    for r in rows:
        print(f"## {r.get('file')}")
        for k, v in r.items():
            if k != "file":
                print(f"  {k}: {v}")
        print()
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
