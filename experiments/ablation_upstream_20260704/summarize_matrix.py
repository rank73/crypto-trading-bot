#!/usr/bin/env python3
"""Summarize upstream ablation JSON artifacts into comparison matrix."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Dict, List

HERE = Path(__file__).resolve().parent


def load_run(path: Path) -> Dict[str, Any]:
    data = json.loads(path.read_text())
    summary = data.get("summary") or {}
    trades = data.get("trades") or []
    regimes: Dict[str, Dict[str, float]] = {}
    for t in trades:
        raw = t.get("regime") or t.get("entry_regime") or "unknown"
        if isinstance(raw, dict):
            rk = str(raw.get("regime") or raw.get("label") or "unknown")
        else:
            rk = str(raw)
        regimes.setdefault(rk, {"trades": 0, "pnl": 0.0, "wins": 0})
        regimes[rk]["trades"] += 1
        pnl = float(t.get("pnl") or 0)
        regimes[rk]["pnl"] += pnl
        if pnl > 0:
            regimes[rk]["wins"] += 1
    sl = sum(1 for t in trades if "stop" in str(t.get("exit_reason", "")).lower())
    return {
        "file": path.name,
        "total_trades": summary.get("total_trades", len(trades)),
        "win_rate_pct": summary.get("win_rate"),
        "total_pnl": summary.get("total_pnl"),
        "sl_count": sl,
        "sl_pct": round(100 * sl / len(trades), 1) if trades else 0,
        "regimes": regimes,
        "lvr_trades": regimes.get("low_vol_ranging", {}).get("trades", 0),
        "lvr_pnl": regimes.get("low_vol_ranging", {}).get("pnl", 0),
        "medium_ranging_trades": regimes.get("medium_ranging", {}).get("trades", 0),
        "medium_ranging_pnl": regimes.get("medium_ranging", {}).get("pnl", 0),
    }


def main() -> None:
    rows: List[Dict[str, Any]] = []
    for path in sorted(HERE.glob("abl_upstream_*.json")):
        parts = path.stem.replace("abl_upstream_", "").rsplit("_", 1)
        if len(parts) != 2:
            continue
        label, days_part = parts
        days = days_part.replace("d", "")
        row = load_run(path)
        row["variant"] = label
        row["days"] = int(days)
        rows.append(row)

    lines = [
        "# Upstream Ablation Matrix — Champion Signal Gates",
        "",
        "**Experiment:** ABL-UPSTREAM-20260704",
        "**Baseline:** `paper_stoch_minimal_v1_testnet.yaml`",
        "**Variants:** conf048 (LVR conf 0.48) | stoch3070 (bands 30/70) | combined",
        "",
        "## Cross-Window Summary",
        "",
        "| Variant | Days | Trades | WR% | Total PnL | SL% | LVR trades | LVR PnL | MR trades | MR PnL |",
        "|---------|------|--------|-----|-----------|-----|------------|---------|-----------|--------|",
    ]
    for r in sorted(rows, key=lambda x: (x["variant"], x["days"])):
        lines.append(
            f"| {r['variant']} | {r['days']} | {r['total_trades']} | {r.get('win_rate_pct', 'n/a')} | "
            f"{r.get('total_pnl', 'n/a')} | {r.get('sl_pct', 'n/a')} | {r.get('lvr_trades', 0)} | "
            f"{round(r.get('lvr_pnl', 0) or 0, 2)} | {r.get('medium_ranging_trades', 0)} | "
            f"{round(r.get('medium_ranging_pnl', 0) or 0, 2)} |"
        )

    # Deltas vs baseline
    lines.extend(["", "## Delta vs Baseline (same window)", ""])
    base = {(r["days"]): r for r in rows if r["variant"] == "baseline"}
    for variant in ("conf048", "stoch3070", "combined"):
        lines.append(f"### {variant}")
        for days in (60, 90):
            b = base.get(days)
            v = next((r for r in rows if r["variant"] == variant and r["days"] == days), None)
            if not b or not v:
                continue
            dt = (v.get("total_trades") or 0) - (b.get("total_trades") or 0)
            dp = (v.get("total_pnl") or 0) - (b.get("total_pnl") or 0)
            lines.append(f"- **{days}d:** Δtrades={dt:+d}, ΔPnL=${dp:+.2f}")
        lines.append("")

    lines.extend(["## Decision Gate", ""])
    (HERE / "matrix_data.json").write_text(json.dumps(rows, indent=2) + "\n")
    (HERE / "MATRIX.md").write_text("\n".join(lines) + "\n")
    print((HERE / "MATRIX.md").read_text())


if __name__ == "__main__":
    main()