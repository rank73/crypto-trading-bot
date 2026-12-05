#!/usr/bin/env python3
"""Lane 3: funding realism policy ablations (max_hold + funding gate)."""

from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
LOG = ROOT / "logs" / "simplification"
CONFIG = ROOT / "experiments/configs/paper_stoch_minimal_v0.yaml"

WINDOWS = [
    ("h1_canonical", "2026-01-01", "2026-06-06", "data/historical/BTCUSDT_1m_2026.csv"),
    ("wf1_2025h2", "2025-07-01", "2025-12-31", "data/historical/BTCUSDT_1m_2025.csv"),
    ("wf3_heldout", "2026-04-01", "2026-06-06", "data/historical/BTCUSDT_1m_2026.csv"),
]

ABL001_ARMS = [
    ("hold_off", {"MAX_HOLD_HOURS_OVERRIDE": "0"}),
    ("hold_72h", {"MAX_HOLD_HOURS_OVERRIDE": "72"}),
    ("hold_168h", {"MAX_HOLD_HOURS_OVERRIDE": "168"}),
    ("hold_336h", {"MAX_HOLD_HOURS_OVERRIDE": "336"}),
]

ABL002_ARMS = [
    ("gate_off", {"FUNDING_REGIME_GATE_MAX_RATE_OVERRIDE": "0"}),
    ("gate_0.01pct", {"FUNDING_REGIME_GATE_MAX_RATE_OVERRIDE": "0.0001"}),
    ("gate_0.03pct", {"FUNDING_REGIME_GATE_MAX_RATE_OVERRIDE": "0.0003"}),
    ("gate_0.05pct", {"FUNDING_REGIME_GATE_MAX_RATE_OVERRIDE": "0.0005"}),
]


def parse_backtest_artifact(path: Path) -> dict:
    if not path.exists():
        return {"trades_closed": None, "total_realized_pnl": 0.0, "win_rate_pct": None}
    data = json.loads(path.read_text())
    perf = data.get("performance") or {}
    summary = data.get("summary") or {}
    trades_count = perf.get("num_trades") or summary.get("total_trades")
    pnl = perf.get("total_return")
    if pnl is None:
        pnl = summary.get("total_pnl")
    win_rate = perf.get("win_rate")
    trades = data.get("trades") or []
    max_hold_exits = sum(1 for t in trades if t.get("exit_reason") == "max_hold")
    funding = sum(
        float(t.get("funding_paid", t.get("funding_paid_cumulative", 0)) or 0)
        for t in trades
    )
    hours = [float(t.get("hold_hours", 0) or 0) for t in trades if t.get("hold_hours")]
    return {
        "trades_closed": trades_count,
        "total_realized_pnl": round(float(pnl or 0), 4),
        "win_rate_pct": round(float(win_rate), 2) if win_rate is not None else None,
        "max_hold_exits": max_hold_exits,
        "total_funding_paid": round(funding, 4),
        "mean_hold_hours": round(sum(hours) / len(hours), 2) if hours else None,
        "max_hold_hours": round(max(hours), 2) if hours else None,
    }


def run_arm(
    study: str,
    arm: str,
    label: str,
    start: str,
    end: str,
    data_file: str,
    env_overrides: dict,
) -> dict:
    out = LOG / f"abl_lane3_{study}_{label}_{arm}.json"
    env = os.environ.copy()
    env["ENABLE_FUNDING_ACCRUAL_OVERRIDE"] = "true"
    env.update(env_overrides)
    cmd = [
        sys.executable,
        str(ROOT / "tests/test_180day_backtest.py"),
        "--start-date",
        start,
        "--end-date",
        end,
        "--data-file",
        str(ROOT / data_file),
        "--config",
        str(CONFIG),
        "--log-file",
        str(out),
    ]
    print(f"\n>>> {study} {label} {arm}")
    subprocess.run(cmd, cwd=ROOT, check=True, env=env)
    parsed = parse_backtest_artifact(out)
    return {
        "study": study,
        "window": label,
        "arm": arm,
        "artifact": str(out),
        **env_overrides,
        **parsed,
    }


def write_summary(study: str, rows: list, arms_meta: list) -> None:
    lines = [
        f"# Lane 3 Ablation — {study}",
        "",
        f"Generated: {datetime.now(timezone.utc).isoformat()}",
        "",
        "Funding accrual: **ON** for all arms. Champion: `paper_stoch_minimal_v0.yaml`.",
        "",
        "| Window | Arm | Trades | WR % | Net PnL | Funding | Max-hold exits | Mean hold h |",
        "|--------|-----|-------:|-----:|--------:|--------:|---------------:|------------:|",
    ]
    for label in ("h1_canonical", "wf1_2025h2", "wf3_heldout"):
        for r in rows:
            if r["window"] != label:
                continue
            wr = r.get("win_rate_pct")
            lines.append(
                f"| {label} | {r['arm']} | {r['trades_closed']} | "
                f"{wr if wr is not None else '—'} | ${r['total_realized_pnl']} | "
                f"${r.get('total_funding_paid', '—')} | {r.get('max_hold_exits', '—')} | "
                f"{r.get('mean_hold_hours', '—')} |"
            )
    lines.extend(["", "## Raw", "", "```json", json.dumps(rows, indent=2), "```", ""])
    out = LOG / f"lane3_{study}_summary.md"
    out.write_text("\n".join(lines))
    print(f"Wrote {out}")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--study",
        choices=["abl001", "abl002", "all"],
        default="abl001",
        help="abl001=max_hold sweep; abl002=funding gate sweep",
    )
    parser.add_argument("--parse-only", action="store_true")
    args = parser.parse_args()

    LOG.mkdir(parents=True, exist_ok=True)
    studies = []
    if args.study in ("abl001", "all"):
        studies.append(("abl001", ABL001_ARMS))
    if args.study in ("abl002", "all"):
        studies.append(("abl002", ABL002_ARMS))

    all_rows = []
    for study, arms in studies:
        rows = []
        for label, start, end, data in WINDOWS:
            for arm, overrides in arms:
                if args.parse_only:
                    out = LOG / f"abl_lane3_{study}_{label}_{arm}.json"
                    parsed = parse_backtest_artifact(out)
                    rows.append(
                        {
                            "study": study,
                            "window": label,
                            "arm": arm,
                            "artifact": str(out),
                            **overrides,
                            **parsed,
                        }
                    )
                else:
                    rows.append(run_arm(study, arm, label, start, end, data, overrides))
        write_summary(study, rows, arms)
        all_rows.extend(rows)
        (LOG / f"abl_lane3_{study}.json").write_text(
            json.dumps(
                {
                    "generated_at": datetime.now(timezone.utc).isoformat(),
                    "study": study,
                    "results": rows,
                },
                indent=2,
            )
        )

    print(json.dumps(all_rows, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())