#!/usr/bin/env python3
"""Day 2: compare live soak signals vs H1 harness closed-trade regime shape."""

from __future__ import annotations

import argparse
import json
from collections import Counter, defaultdict
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_H1 = ROOT / "logs" / "simplification" / "d2_harness_spotcheck_harness.json"
DEFAULT_JSONL_DIR = ROOT / "logs" / "paper_rich"
CHAMPION_STATUS = ROOT / "logs" / "paper_status" / "champion_status.json"
DEFAULT_OUT = ROOT / "logs" / "simplification" / "soak_vs_h1_regime_compare.md"


def _parse_ts(iso: str) -> datetime:
    return datetime.fromisoformat(iso.replace("Z", "+00:00"))


def _load_since() -> Optional[str]:
    if not CHAMPION_STATUS.exists():
        return None
    try:
        return json.loads(CHAMPION_STATUS.read_text()).get("soak_started_at")
    except json.JSONDecodeError:
        return None


def _h1_slices(h1_path: Path) -> Dict[str, Any]:
    data = json.loads(h1_path.read_text())
    trades: List[dict] = data.get("closed_trades") or []
    by_regime: Counter = Counter()
    by_exit: Counter = Counter()
    pnl_by: Dict[str, float] = defaultdict(float)
    regime_exit: Dict[str, Counter] = defaultdict(Counter)

    for t in trades:
        regime = str(t.get("regime") or "unknown")
        exit_r = str(t.get("exit_reason") or "unknown")
        pnl = float(t.get("net_pnl", t.get("pnl", 0)) or 0)
        by_regime[regime] += 1
        by_exit[exit_r] += 1
        pnl_by[regime] += pnl
        regime_exit[regime][exit_r] += 1

    total_pnl = sum(pnl_by.values()) or 1.0
    pnl_share = {
        k: round(100 * v / total_pnl, 1) for k, v in sorted(pnl_by.items(), key=lambda x: -x[1])
    }

    return {
        "window": data.get("window"),
        "trades_closed": len(trades),
        "total_pnl": round(total_pnl, 2),
        "by_regime": dict(by_regime.most_common()),
        "by_exit": dict(by_exit),
        "pnl_by_regime": {k: round(v, 2) for k, v in pnl_by.items()},
        "pnl_share_pct": pnl_share,
        "regime_exit": {r: dict(c) for r, c in regime_exit.items()},
        "low_vol_pnl_share_pct": pnl_share.get("low_vol_ranging", 0.0),
    }


def _soak_jsonl_slices(
    jsonl_path: Path,
    *,
    since: Optional[str],
) -> Dict[str, Any]:
    since_dt = _parse_ts(since) if since else None
    regimes: Counter = Counter()
    symbols: Counter = Counter()
    sides: Counter = Counter()
    kept = 0
    first_ts: Optional[str] = None
    last_ts: Optional[str] = None

    with jsonl_path.open() as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            try:
                rec = json.loads(line)
            except json.JSONDecodeError:
                continue
            ts = rec.get("event_time")
            if not ts:
                continue
            if since_dt and _parse_ts(ts) < since_dt:
                continue
            kept += 1
            first_ts = first_ts or ts
            last_ts = ts
            regime_raw = rec.get("regime")
            if isinstance(regime_raw, dict):
                regimes[regime_raw.get("regime", "unknown")] += 1
            else:
                regimes[str(regime_raw or "unknown")] += 1
            symbols[rec.get("symbol", "?")] += 1
            sides[rec.get("side", "?")] += 1

    hours = 0.0
    if first_ts and last_ts and kept > 1:
        hours = max(
            (_parse_ts(last_ts) - _parse_ts(first_ts)).total_seconds() / 3600.0,
            1 / 60,
        )

    return {
        "path": str(jsonl_path),
        "since": since,
        "records": kept,
        "window_hours": round(hours, 2),
        "by_regime": dict(regimes.most_common()),
        "by_symbol": dict(symbols.most_common()),
        "by_side": dict(sides),
        "first_event": first_ts,
        "last_event": last_ts,
    }


def _live_trade_slices() -> Dict[str, Any]:
    if not CHAMPION_STATUS.exists():
        return {"status": "missing"}
    try:
        data = json.loads(CHAMPION_STATUS.read_text())
    except json.JSONDecodeError:
        return {"status": "invalid"}
    return {
        "status": "ok",
        "soak_started_at": data.get("soak_started_at"),
        "closed_trades": data.get("closed_trades"),
        "open_positions": data.get("open_positions"),
        "realized_pnl": data.get("realized_pnl"),
        "regime_pnl": data.get("regime_pnl") or {},
        "open_by_regime": data.get("open_by_regime") or {},
    }


def build_report(
    *,
    h1_path: Path,
    jsonl_path: Path,
    since: Optional[str],
) -> Dict[str, Any]:
    h1 = _h1_slices(h1_path)
    soak = _soak_jsonl_slices(jsonl_path, since=since)
    live = _live_trade_slices()

    h1_regimes = set(h1["by_regime"].keys())
    soak_regimes = set(soak["by_regime"].keys())
    live_regimes = set((live.get("regime_pnl") or {}).keys()) | set(
        (live.get("open_by_regime") or {}).keys()
    )

    findings: List[str] = []
    if "low_vol_ranging" not in soak["by_regime"]:
        findings.append(
            "Live jsonl has not yet logged signals in `low_vol_ranging` — "
            f"where H1 earned {h1['low_vol_pnl_share_pct']}% of PnL."
        )
    if soak_regimes - h1_regimes:
        findings.append(
            "Regime label taxonomy differs: live HMM uses "
            f"{sorted(soak_regimes - h1_regimes)}; H1 harness uses "
            f"{sorted(h1_regimes)}. Compare trade ledger regimes, not raw jsonl labels."
        )
    sym = soak.get("by_symbol") or {}
    if len(sym) > 1:
        findings.append(
            f"Jsonl logs {len(sym)} symbols {sym} — champion yaml watchlist is BTC-only; "
            "verify runtime WATCHLIST (possible config/runtime drift)."
        )
    if live.get("status") == "ok" and live.get("closed_trades", 0) > 0:
        findings.append(
            f"Live closed trades ({live['closed_trades']}) use harness-style regime keys "
            f"in champion_status: {sorted(live_regimes)}."
        )

    return {
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "h1": h1,
        "soak_jsonl": soak,
        "live_trades": live,
        "findings": findings,
    }


def _format_md(report: Dict[str, Any]) -> str:
    h1 = report["h1"]
    soak = report["soak_jsonl"]
    live = report["live_trades"]
    lines = [
        "# Soak vs H1 Regime Comparison",
        "",
        f"Generated: {report['generated_at']}",
        "",
        "## H1 harness (closed trades)",
        f"- Window: {h1.get('window')}",
        f"- Trades: {h1.get('trades_closed')} | PnL: ${h1.get('total_pnl')}",
        f"- **`low_vol_ranging` PnL share: {h1.get('low_vol_pnl_share_pct')}%**",
        "",
        "### Regime × trade count",
    ]
    for regime, count in (h1.get("by_regime") or {}).items():
        pnl = (h1.get("pnl_by_regime") or {}).get(regime, 0)
        share = (h1.get("pnl_share_pct") or {}).get(regime, 0)
        lines.append(f"- {regime}: {count} trades, ${pnl} ({share}% PnL)")

    lines.extend(["", "### Regime × exit_reason"])
    for regime, exits in sorted((h1.get("regime_exit") or {}).items()):
        lines.append(f"- **{regime}**: {exits}")

    lines.extend([
        "",
        "## Live soak — rich jsonl (signals)",
        f"- Since: `{soak.get('since')}`",
        f"- Records: {soak.get('records')} over {soak.get('window_hours')}h",
        "",
        "### Signal regime distribution (live HMM labels)",
    ])
    for regime, count in (soak.get("by_regime") or {}).items():
        pct = round(100 * count / max(soak.get("records", 1), 1), 1)
        lines.append(f"- {regime}: {count} ({pct}%)")

    lines.extend(["", "### Symbols logged"])
    for sym, count in (soak.get("by_symbol") or {}).items():
        lines.append(f"- {sym}: {count}")

    lines.extend(["", "## Live soak — champion trades (status snapshot)"])
    if live.get("status") != "ok":
        lines.append(f"- Status: {live.get('status')}")
    else:
        lines.append(f"- Closed: {live.get('closed_trades')} | Open: {live.get('open_positions')}")
        lines.append(f"- Realized: ${live.get('realized_pnl')}")
        lines.append(f"- Regime PnL: `{json.dumps(live.get('regime_pnl'))}`")
        lines.append(f"- Open by regime: `{json.dumps(live.get('open_by_regime'))}`")

    lines.extend(["", "## Findings"])
    for item in report.get("findings") or []:
        lines.append(f"- {item}")
    if not report.get("findings"):
        lines.append("- No anomalies flagged.")

    lines.extend([
        "",
        "## Interpretation",
        "",
        "H1 edge is concentrated in **`low_vol_ranging`** (~90% of PnL). Live jsonl uses",
        "live HMM regime names (`high_ranging`, etc.) which differ from harness trade labels",
        "(`low_vol_ranging`, `bear_trend`, …). For soak vs backtest alignment, prefer",
        "`champion_status.json` closed-trade regimes over jsonl signal regimes until a",
        "label mapping table is documented.",
        "",
        "Refresh:",
        "```bash",
        "python3 scripts/compare_soak_vs_h1.py",
        "```",
    ])
    return "\n".join(lines) + "\n"


def main() -> int:
    parser = argparse.ArgumentParser(description="Compare soak jsonl vs H1 harness regimes")
    parser.add_argument("--h1", default=str(DEFAULT_H1))
    parser.add_argument("--jsonl", default=None)
    parser.add_argument("--since", default=None)
    parser.add_argument("--out", default=str(DEFAULT_OUT))
    parser.add_argument("--json-only", action="store_true")
    args = parser.parse_args()

    if args.jsonl:
        jsonl_path = Path(args.jsonl)
    else:
        date_str = datetime.now(timezone.utc).strftime("%Y%m%d")
        jsonl_path = DEFAULT_JSONL_DIR / f"paper_signals_{date_str}.jsonl"

    if not Path(args.h1).exists():
        print(f"ERROR: H1 artifact missing: {args.h1}")
        return 1
    if not jsonl_path.exists():
        print(f"ERROR: jsonl missing: {jsonl_path}")
        return 1

    since = args.since or _load_since()
    report = build_report(h1_path=Path(args.h1), jsonl_path=jsonl_path, since=since)
    md = _format_md(report)

    if args.json_only:
        print(json.dumps(report, indent=2))
    else:
        print(md)

    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(md)
    print(f"Wrote {out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())