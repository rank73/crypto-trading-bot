#!/usr/bin/env python3
"""Phase A daily paper soak rollup — champion vs sacred."""

from __future__ import annotations

import argparse
import json
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, Optional

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_DIR = ROOT / "logs" / "paper_status"
CHAMPION = DEFAULT_DIR / "champion_status.json"
SACRED = DEFAULT_DIR / "sacred_status.json"
D2_FILE = DEFAULT_DIR / "d2_segments.json"
H1_TRADES_PER_DAY = 0.886
TRADE_RATE_BAND = (0.3, 3.0)


def _load(path: Path) -> Optional[dict]:
    if not path.exists():
        return None
    return json.loads(path.read_text())


def _summarize_arm(data: Optional[dict], name: str) -> Dict[str, Any]:
    if data is None:
        return {"arm": name, "status": "missing"}
    metrics = data.get("metrics") or {}
    return {
        "arm": name,
        "status": "ok",
        "written_at": data.get("written_at"),
        "soak_started_at": data.get("soak_started_at"),
        "closed_trades": data.get("closed_trades"),
        "open_positions": data.get("open_positions"),
        "realized_pnl": data.get("realized_pnl"),
        "unrealized_pnl": data.get("unrealized_pnl"),
        "total_balance": data.get("total_balance"),
        "initial_balance": data.get("initial_balance"),
        "funding_paid_cumulative": data.get("funding_paid_cumulative"),
        "drawdown_pct": data.get("drawdown_pct"),
        "kill_switch_active": data.get("kill_switch_active"),
        "max_open_position_age_hours": data.get("max_open_position_age_hours"),
        "regime_pnl": data.get("regime_pnl"),
        "open_by_regime": data.get("open_by_regime"),
        "signals_in": metrics.get("signals_in"),
        "signals_batches": metrics.get("signals_batches"),
        "rejections_total": metrics.get("rejections_total"),
        "rejection_rate_pct": metrics.get("rejection_rate_pct"),
        "exits_triggered": metrics.get("exits_triggered"),
        "connector_errors": metrics.get("connector_errors"),
        "loop_errors": metrics.get("loop_errors"),
    }


def _d2_trade_rate_context(champion: Optional[dict]) -> Dict[str, Any]:
    d2 = _load(D2_FILE)
    if not d2:
        return {"status": "missing", "note": "Run scripts/paper_soak_segments.py"}
    trade = d2.get("trade_rate") or {}
    return {
        "status": "ok",
        "d2_cumulative_h": d2.get("cumulative_runtime_h"),
        "d2_target_h": d2.get("target_cumulative_h"),
        "observed_trades_per_day": trade.get("observed_trades_per_day"),
        "band_trades_per_day": trade.get("band_trades_per_day"),
        "in_band": trade.get("in_band"),
        "champion_closed_trades": champion.get("closed_trades") if champion else None,
    }


def build_report(
    champion: Optional[dict],
    sacred: Optional[dict],
    *,
    date_label: str,
) -> dict:
    champ_sum = _summarize_arm(champion, "champion")
    sacred_sum = _summarize_arm(sacred, "sacred")
    diff = {}
    if champ_sum.get("status") == "ok" and sacred_sum.get("status") == "ok":
        diff = {
            "closed_trades_delta": (champ_sum.get("closed_trades") or 0)
            - (sacred_sum.get("closed_trades") or 0),
            "realized_pnl_delta": round(
                float(champ_sum.get("realized_pnl") or 0)
                - float(sacred_sum.get("realized_pnl") or 0),
                4,
            ),
        }
    return {
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "date": date_label,
        "champion": champ_sum,
        "sacred": sacred_sum,
        "diff": diff,
        "d2_trade_rate": _d2_trade_rate_context(champion),
        "h1_implied_trades_per_day": H1_TRADES_PER_DAY,
        "trade_rate_band": list(TRADE_RATE_BAND),
    }


def _format_md(report: dict) -> str:
    lines = [
        f"# Paper Soak Daily — {report['date']}",
        "",
        f"Generated: {report['generated_at']}",
        "",
        "## Champion",
    ]
    c = report["champion"]
    if c.get("status") == "missing":
        lines.append("- **missing**")
    else:
        lines.extend([
            f"- Closed: {c.get('closed_trades')} | Open: {c.get('open_positions')}",
            f"- Realized PnL: ${c.get('realized_pnl')} | Balance: ${c.get('total_balance')}",
            f"- Funding cumulative: ${c.get('funding_paid_cumulative')}",
            f"- Drawdown: {c.get('drawdown_pct')}% | Kill-switch: {c.get('kill_switch_active')}",
            f"- Signals in: {c.get('signals_in')} | Rejection rate: {c.get('rejection_rate_pct')}%",
            f"- Max open age (h): {c.get('max_open_position_age_hours')}",
            f"- Regime PnL: `{json.dumps(c.get('regime_pnl') or {})}`",
        ])
    lines.append("")
    lines.append("## Sacred")
    s = report["sacred"]
    if s.get("status") == "missing":
        lines.append("- **missing**")
    else:
        lines.extend([
            f"- Closed: {s.get('closed_trades')} | Open: {s.get('open_positions')}",
            f"- Realized PnL: ${s.get('realized_pnl')} | Kill-switch: {s.get('kill_switch_active')}",
            f"- Rejection rate: {s.get('rejection_rate_pct')}%",
        ])
    if report.get("diff"):
        lines.extend([
            "",
            "## Champion vs Sacred",
            f"- Δ closed trades: {report['diff'].get('closed_trades_delta')}",
            f"- Δ realized PnL: ${report['diff'].get('realized_pnl_delta')}",
        ])
    d2 = report.get("d2_trade_rate") or {}
    if d2.get("status") == "ok":
        band = d2.get("band_trades_per_day") or ["?", "?"]
        lines.extend([
            "",
            "## D2 trade-rate plausibility",
            f"- D2 cumulative: {d2.get('d2_cumulative_h')}h / {d2.get('d2_target_h')}h",
            f"- Observed: {d2.get('observed_trades_per_day')} trades/day "
            f"(H1 band {band[0]}–{band[1]})",
            f"- In band: {d2.get('in_band')}",
        ])
    return "\n".join(lines) + "\n"


def main() -> int:
    parser = argparse.ArgumentParser(description="Daily paper soak report")
    parser.add_argument("--champion-status", default=str(CHAMPION))
    parser.add_argument("--sacred-status", default=str(SACRED))
    parser.add_argument("--date", default=datetime.now(timezone.utc).strftime("%Y-%m-%d"))
    parser.add_argument(
        "--out-dir",
        default=str(DEFAULT_DIR / "daily"),
        help="Write JSON + markdown rollup here",
    )
    args = parser.parse_args()

    # Refresh segment tallies before rollup (non-fatal if script missing).
    segments = ROOT / "scripts" / "paper_soak_segments.py"
    if segments.exists():
        import subprocess
        subprocess.run(
            [sys.executable, str(segments)],
            cwd=ROOT,
            capture_output=True,
            text=True,
            check=False,
        )

    champion = _load(Path(args.champion_status))
    sacred = _load(Path(args.sacred_status))
    report = build_report(champion, sacred, date_label=args.date)

    out_dir = Path(args.out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    json_path = out_dir / f"soak_{args.date}.json"
    md_path = out_dir / f"soak_{args.date}.md"
    json_path.write_text(json.dumps(report, indent=2))
    md_path.write_text(_format_md(report))

    print(_format_md(report))
    print(f"Wrote {json_path}")
    print(f"Wrote {md_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())