#!/usr/bin/env python3
"""Phase B: funding accrual ablation across H1 + walk-forward windows."""

from __future__ import annotations

import json
import os
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
LOG = ROOT / "logs" / "simplification"
CONFIG = ROOT / "experiments/configs/paper_stoch_minimal_v0.yaml"
CANONICAL_PNL = 302.39
CANONICAL_TRADES = 139
PNL_TOLERANCE = 1.5

WINDOWS = [
    ("h1_canonical", "2026-01-01", "2026-06-06", "data/historical/BTCUSDT_1m_2026.csv"),
    ("wf1_2025h2", "2025-07-01", "2025-12-31", "data/historical/BTCUSDT_1m_2025.csv"),
    ("wf3_heldout", "2026-04-01", "2026-06-06", "data/historical/BTCUSDT_1m_2026.csv"),
]


def parse_backtest_artifact(path: Path) -> dict:
    """Extract summary + optional funding stats from test_180day_backtest JSON."""
    if not path.exists():
        return {"trades_closed": None, "total_realized_pnl": 0.0}
    data = json.loads(path.read_text())
    perf = data.get("performance") or {}
    summary = data.get("summary") or {}
    trades_count = perf.get("num_trades") or summary.get("total_trades")
    pnl = perf.get("total_return")
    if pnl is None:
        pnl = summary.get("total_pnl")
    result = {
        "trades_closed": trades_count,
        "total_realized_pnl": round(float(pnl or 0), 4),
    }
    trades = data.get("trades") or []
    if not trades:
        return result
    funding = [
        float(t.get("funding_paid", t.get("funding_paid_cumulative", 0)) or 0)
        for t in trades
    ]
    hours = [float(t.get("hold_hours", 0) or 0) for t in trades]
    gross = sum(float(t.get("gross_pnl", t.get("pnl", 0)) or 0) for t in trades)
    if any(funding) or any(t.get("gross_pnl") is not None for t in trades):
        result.update(
            {
                "mean_hold_hours": round(sum(hours) / len(hours), 2) if hours else 0,
                "max_hold_hours": round(max(hours), 2) if hours else 0,
                "total_funding_paid": round(sum(funding), 4),
                "gross_pnl_sum": round(gross, 4),
                "funding_drag_pct": round(100 * sum(funding) / gross, 2) if gross else None,
            }
        )
    return result


def run_window(
    label: str,
    start: str,
    end: str,
    data_file: str,
    funding_on: bool,
) -> dict:
    arm = "funding_on" if funding_on else "funding_off"
    out = LOG / f"abl_funding_{label}_{arm}.json"
    env = os.environ.copy()
    env["ENABLE_FUNDING_ACCRUAL_OVERRIDE"] = "true" if funding_on else "false"
    cmd = [
        sys.executable,
        str(ROOT / "tests/test_180day_backtest.py"),
        "--start-date", start,
        "--end-date", end,
        "--data-file", str(ROOT / data_file),
        "--config", str(CONFIG),
        "--log-file", str(out),
    ]
    print(f"\n>>> {label} {arm}")
    subprocess.run(cmd, cwd=ROOT, check=True, env=env)

    parsed = parse_backtest_artifact(out)
    return {
        "window": label,
        "arm": arm,
        "funding_on": funding_on,
        "artifact": str(out),
        **parsed,
    }


def summarize_hold_hours_from_harness(label: str, funding_on: bool) -> dict:
    """Pull hold/funding stats from harness replay ledger if present."""
    arm = "funding_on" if funding_on else "funding_off"
    path = LOG / f"abl_funding_{label}_{arm}_trades.json"
    if not path.exists():
        return {}
    data = json.loads(path.read_text())
    trades = data.get("closed_trades") or []
    if not trades:
        return {}
    funding = [float(t.get("funding_paid", 0) or 0) for t in trades]
    hours = [float(t.get("hold_hours", 0) or 0) for t in trades]
    gross = sum(float(t.get("gross_pnl", t.get("pnl", 0)) or 0) for t in trades)
    return {
        "mean_hold_hours": round(sum(hours) / len(hours), 2) if hours else 0,
        "max_hold_hours": round(max(hours), 2) if hours else 0,
        "total_funding_paid": round(sum(funding), 4),
        "gross_pnl_sum": round(gross, 4),
        "funding_drag_pct": round(100 * sum(funding) / gross, 2) if gross else None,
    }


def _window_table(rows: list, label: str) -> list[str]:
    off = next(r for r in rows if r["window"] == label and not r["funding_on"])
    on = next(r for r in rows if r["window"] == label and r["funding_on"])
    delta = round(float(on["total_realized_pnl"]) - float(off["total_realized_pnl"]), 2)
    drag = on.get("funding_drag_pct")
    drag_cell = f"{drag}%" if drag is not None else "—"
    return [
        f"| {label} | {off['trades_closed']} | ${off['total_realized_pnl']} | "
        f"${on['total_realized_pnl']} | ${delta} | {drag_cell} |",
    ]


def write_decision(rows: list, h1_off: dict, h1_on: dict) -> None:
    gross = h1_on.get("gross_pnl_sum") or h1_on.get("total_realized_pnl")
    funding = h1_on.get("total_funding_paid", 0)
    drag = h1_on.get("funding_drag_pct")
    if drag is None and gross:
        drag = round(100 * funding / gross, 2)

    h1_parity = abs(float(h1_off.get("total_realized_pnl", 0)) - CANONICAL_PNL) <= PNL_TOLERANCE
    wf1_on = next(r for r in rows if r["window"] == "wf1_2025h2" and r["funding_on"])
    wf1_flipped = float(wf1_on.get("total_realized_pnl", 0)) <= 0

    if drag is None:
        decision = "INCONCLUSIVE — re-run with trade-level export"
    elif drag < 10:
        decision = "GO — funding drag <10%; proceed to Phase C/D without policy change"
        if wf1_flipped:
            decision += " (WF1 thin-edge flip: monitor funding in soak; no hard gate yet)"
    elif drag < 30:
        decision = "SOFT ADVISORY — funding drag 10–30%; add exposure score / monitor in soak"
    else:
        decision = "POLICY REQUIRED — funding drag >30% or net ≤0; ablate max_hold / funding gate before long soak"

    lines = [
        "# Funding Drag Decision — paper_stoch_minimal_v0",
        "",
        f"Generated: {datetime.now(timezone.utc).isoformat()}",
        "",
        "## Summary table",
        "",
        "| Window | Trades | Net OFF | Net ON | Δ (ON−OFF) | Drag % |",
        "|--------|-------:|--------:|-------:|-----------:|-------:|",
    ]
    for label in ("h1_canonical", "wf1_2025h2", "wf3_heldout"):
        lines.extend(_window_table(rows, label))
    lines.extend(
        [
            "",
            "## H1 canonical detail",
            "",
            f"- Parity check (OFF vs canonical +${CANONICAL_PNL} / {CANONICAL_TRADES}t): "
            f"{'PASS' if h1_parity else 'FAIL'}",
            f"- Total funding paid (H1 ON): ${funding}",
            f"- Gross PnL sum (H1 ON): ${h1_on.get('gross_pnl_sum', '—')}",
            f"- Funding drag % of gross (H1 ON): {drag}%",
            f"- Mean hold (H1 ON): {h1_on.get('mean_hold_hours', '—')}h",
            f"- Max hold (H1 ON): {h1_on.get('max_hold_hours', '—')}h",
            "",
            "## WF1 note",
            "",
            f"- WF1 funding ON net: ${wf1_on.get('total_realized_pnl')} "
            f"({'flipped negative' if wf1_flipped else 'still positive'})",
            "",
            "## Raw results",
            "",
            "```json",
            json.dumps(rows, indent=2),
            "```",
            "",
            f"## Decision: **{decision}**",
            "",
        ]
    )
    out = LOG / "funding_drag_decision.md"
    out.write_text("\n".join(lines))
    print(f"\nWrote {out}")


def main() -> int:
    import argparse

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--parse-only",
        action="store_true",
        help="Re-parse existing ablation JSON artifacts without re-running backtests",
    )
    parser.add_argument(
        "--skip-harness",
        action="store_true",
        help="Skip harness replay (use existing trade export if present)",
    )
    args = parser.parse_args()

    LOG.mkdir(parents=True, exist_ok=True)
    rows = []
    for label, start, end, data in WINDOWS:
        for funding_on in (False, True):
            arm = "funding_on" if funding_on else "funding_off"
            out = LOG / f"abl_funding_{label}_{arm}.json"
            if args.parse_only:
                parsed = parse_backtest_artifact(out)
                rows.append(
                    {
                        "window": label,
                        "arm": arm,
                        "funding_on": funding_on,
                        "artifact": str(out),
                        **parsed,
                    }
                )
            else:
                rows.append(run_window(label, start, end, data, funding_on))

    if not args.skip_harness and not args.parse_only:
        env = os.environ.copy()
        env["ENABLE_FUNDING_ACCRUAL_OVERRIDE"] = "true"
        subprocess.run(
            [
                sys.executable,
                str(ROOT / "scripts/run_harness_signal_replay.py"),
                "--start",
                "2026-01-01",
                "--end",
                "2026-06-06",
                "--interval",
                "15m",
                "--out",
                str(LOG / "abl_funding_h1_canonical_funding_on_trades.json"),
            ],
            cwd=ROOT,
            check=True,
            env=env,
        )

    summary_path = LOG / "abl_funding_accrual_h1.json"
    h1_off = next(r for r in rows if r["window"] == "h1_canonical" and not r["funding_on"])
    h1_on = next(r for r in rows if r["window"] == "h1_canonical" and r["funding_on"])
    h1_on_stats = summarize_hold_hours_from_harness("h1_canonical", True)
    h1_on.update(h1_on_stats)

    payload = {
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "canonical_baseline": {"trades": CANONICAL_TRADES, "pnl": CANONICAL_PNL},
        "results": rows,
        "h1_funding_on_stats": h1_on_stats,
    }
    summary_path.write_text(json.dumps(payload, indent=2))
    write_decision(rows, h1_off, h1_on)

    parity_ok = abs(float(h1_off["total_realized_pnl"]) - CANONICAL_PNL) <= PNL_TOLERANCE
    print(json.dumps(payload, indent=2))
    return 0 if parity_ok else 1


if __name__ == "__main__":
    sys.exit(main())