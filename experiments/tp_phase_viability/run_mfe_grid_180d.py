#!/usr/bin/env python3
"""180d MFE grid over bear_chop / bear_trend TP×SL cells (hybrid A′ base)."""
from __future__ import annotations

import json
import subprocess
import sys
from collections import defaultdict
from copy import deepcopy
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[2]
OUT = Path(__file__).resolve().parent
CHAMPION = ROOT / "experiments/configs/paper_stoch_minimal_v1_bc72h_progress_soak_dynamic_guards.yaml"
DAYS = 180

TP_GRID = [0.03, 0.04, 0.05, 0.06, 0.07]
BC_SL = 0.07
BT_SL = 0.05


def mfe_summary(trades: list, regime: str) -> dict:
    vals = [
        float(t["mfe_pct"]) * 100
        for t in trades
        if (t.get("regime") or {}).get("regime") == regime and t.get("mfe_pct") is not None
    ]
    if not vals:
        return {"n": 0}
    vals.sort()
    n = len(vals)
    return {
        "n": n,
        "p50": vals[n // 2],
        "p75": vals[int(n * 0.75)],
        "p90": vals[int(n * 0.90)],
        "max": max(vals),
    }


def run_variant(label: str, bc_tp: float, bt_tp: float) -> dict:
    cfg = yaml.safe_load(CHAMPION.read_text())
    cfg["exit_strategy"]["long"]["bear_chop"]["take_profit_pct"] = bc_tp
    cfg["exit_strategy"]["long"]["bear_chop"]["stop_loss_pct"] = BC_SL
    cfg["exit_strategy"]["long"]["bear_trend"]["take_profit_pct"] = bt_tp
    cfg["exit_strategy"]["long"]["bear_trend"]["stop_loss_pct"] = BT_SL
    cfg["exit_strategy"]["short"]["bear_chop"]["take_profit_pct"] = bc_tp
    cfg["exit_strategy"]["short"]["bear_chop"]["stop_loss_pct"] = BC_SL
    cfg["exit_strategy"]["short"]["bear_trend"]["take_profit_pct"] = bt_tp
    cfg["exit_strategy"]["short"]["bear_trend"]["stop_loss_pct"] = BT_SL

    cfg_path = OUT / f"grid_{label}.yaml"
    yaml.safe_dump(cfg, cfg_path.open("w"), sort_keys=False)

    log_name = f"mfe_grid_{label}_{DAYS}d.json"
    subprocess.run(
        [
            sys.executable,
            str(ROOT / "tests/test_180day_backtest.py"),
            "--days",
            str(DAYS),
            "--interval",
            "15m",
            "--config",
            str(cfg_path),
            "--log-file",
            log_name,
        ],
        cwd=ROOT,
        check=True,
        capture_output=True,
    )

    log_path = ROOT / "tests/logs" / log_name
    dest = OUT / log_name
    if log_path.exists():
        log_path.replace(dest)

    data = json.loads(dest.read_text())
    perf = data.get("performance", {})
    trades = data.get("trades") or []

    bear_exits = defaultdict(int)
    for t in trades:
        reg = (t.get("regime") or {}).get("regime", "")
        if reg in ("bear_chop", "bear_trend"):
            bear_exits[f"{reg}:{t.get('exit_reason')}"] += 1

    return {
        "label": label,
        "bc_tp": bc_tp,
        "bt_tp": bt_tp,
        "bc_sl": BC_SL,
        "bt_sl": BT_SL,
        "pnl": perf.get("total_return"),
        "pnl_pct": perf.get("total_return_pct"),
        "trades": perf.get("num_trades"),
        "win_rate": perf.get("win_rate"),
        "max_dd": perf.get("max_drawdown"),
        "exit_reasons": perf.get("exit_reasons", {}),
        "bear_exits": dict(bear_exits),
        "mfe_bear_chop": mfe_summary(trades, "bear_chop"),
        "mfe_bear_trend": mfe_summary(trades, "bear_trend"),
        "log": dest.name,
    }


def pick_winner(rows: list[dict]) -> dict:
    """Prefer positive PnL, then bear TP hit rate, then lower max_dd."""
    def score(r: dict) -> tuple:
        tp_hits = sum(v for k, v in r.get("bear_exits", {}).items() if k.endswith(":take_profit"))
        bear_n = sum(
            1
            for k in r.get("bear_exits", {})
            for _ in [None]
            if k.startswith("bear_")
        )
        tp_rate = tp_hits / max(bear_n, 1)
        return (float(r.get("pnl") or -1e9), tp_rate, -float(r.get("max_dd") or 0))

    return max(rows, key=score)


def main() -> None:
    rows = []
    for tp in TP_GRID:
        label = f"bc{int(tp*100)}_bt{int(tp*100)}"
        print(f"grid {label} ...", flush=True)
        rows.append(run_variant(label, tp, tp))

    # asymmetric: best bc vs bt from univariate peaks
    by_bc = max(rows, key=lambda r: (r["pnl"], r["bear_exits"].get("bear_chop:take_profit", 0)))
    by_bt = max(rows, key=lambda r: (r["pnl"], r["bear_exits"].get("bear_trend:take_profit", 0)))
    asym_label = f"bc{int(by_bc['bc_tp']*100)}_bt{int(by_bt['bt_tp']*100)}_asym"
    if not any(r["label"] == asym_label for r in rows):
        print(f"grid {asym_label} ...", flush=True)
        rows.append(run_variant(asym_label, by_bc["bc_tp"], by_bt["bt_tp"]))

    winner = pick_winner(rows)
    out = {"days": DAYS, "grid": rows, "winner": winner}
    path = OUT / "MFE_GRID_180D.json"
    path.write_text(json.dumps(out, indent=2))
    print(f"\nWinner: {winner['label']} bc_tp={winner['bc_tp']} bt_tp={winner['bt_tp']} pnl=${winner['pnl']:.2f}")
    print(f"Wrote {path}")


if __name__ == "__main__":
    main()