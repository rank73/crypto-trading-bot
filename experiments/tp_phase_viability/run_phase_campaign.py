#!/usr/bin/env python3
"""60d viability campaign: Phase A–D exit/TP stack on champion soak config."""
from __future__ import annotations

import json
import subprocess
import sys
from collections import Counter, defaultdict
from copy import deepcopy
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[2]
OUT = Path(__file__).resolve().parent
CHAMPION = ROOT / "experiments/configs/paper_stoch_minimal_v1_bc72h_progress_soak_dynamic_guards.yaml"
ROOT_CONFIG = ROOT / "config.yaml"
DAYS = 60


def load_yaml(path: Path) -> dict:
    with open(path) as f:
        return yaml.safe_load(f) or {}


def save_yaml(path: Path, data: dict) -> None:
    with open(path, "w") as f:
        yaml.safe_dump(data, f, sort_keys=False, default_flow_style=False)


def build_phase_configs() -> dict[str, Path]:
    champion = load_yaml(CHAMPION)
    root = load_yaml(ROOT_CONFIG)

    phases: dict[str, dict] = {
        "baseline": deepcopy(champion),
        "phase_a_wiring": deepcopy(champion),
        "phase_b_tp_tuned": deepcopy(champion),
        "phase_c_layered": deepcopy(champion),
        "phase_d_mfe_rich": deepcopy(champion),
    }

    # Phase A: wire exit_strategy + trailing from root config.yaml
    phases["phase_a_wiring"]["exit_strategy"] = deepcopy(root["exit_strategy"])
    phases["phase_a_wiring"]["trailing_stop"] = deepcopy(root.get("trailing_stop", {}))

    # Phase B: TP-maximizing regime table (capture thesis from historical slices)
    tuned = deepcopy(root["exit_strategy"])
    tuned["long"]["bear_chop"] = {"stop_loss_pct": 0.0700, "take_profit_pct": 0.0500}
    tuned["long"]["bear_trend"] = {"stop_loss_pct": 0.0500, "take_profit_pct": 0.0500}
    tuned["long"]["high_vol_chaos"] = {"stop_loss_pct": 0.0500, "take_profit_pct": 0.0600}
    tuned["long"]["low_vol_ranging"] = {"stop_loss_pct": 0.0800, "take_profit_pct": 0.1000}
    tuned["short"]["bear_chop"] = {"stop_loss_pct": 0.0700, "take_profit_pct": 0.0500}
    tuned["short"]["bear_trend"] = {"stop_loss_pct": 0.0500, "take_profit_pct": 0.0500}
    tuned["short"]["high_vol_chaos"] = {"stop_loss_pct": 0.0500, "take_profit_pct": 0.0600}
    tuned["short"]["low_vol_ranging"] = {"stop_loss_pct": 0.0800, "take_profit_pct": 0.1000}
    phases["phase_b_tp_tuned"]["exit_strategy"] = tuned

    # Phase C: tuned table + trailing + ATR exits off (explicit) + existing no_progress sleeve
    phases["phase_c_layered"]["exit_strategy"] = deepcopy(tuned)
    phases["phase_c_layered"]["trailing_stop"] = deepcopy(root.get("trailing_stop", {}))
    phases["phase_c_layered"]["atr_exits"] = {"enabled": False}

    # Phase D: same as C but rich export for MFE diagnosis
    phases["phase_d_mfe_rich"] = deepcopy(phases["phase_c_layered"])
    phases["phase_d_mfe_rich"]["backtest_detailed_export"] = True

    paths: dict[str, Path] = {}
    for name, cfg in phases.items():
        p = OUT / f"{name}.yaml"
        save_yaml(p, cfg)
        paths[name] = p
    return paths


def run_backtest(phase: str, config_path: Path) -> Path:
    log_name = f"phase_viability_{phase}_{DAYS}d.json"
    log_path = ROOT / "tests/logs" / log_name
    cmd = [
        sys.executable,
        str(ROOT / "tests/test_180day_backtest.py"),
        "--days",
        str(DAYS),
        "--interval",
        "15m",
        "--config",
        str(config_path),
        "--log-file",
        log_name,
    ]
    print(f"\n>>> RUN {phase}")
    subprocess.run(cmd, cwd=ROOT, check=True)
    dest = OUT / log_name
    if log_path.exists():
        log_path.replace(dest)
    return dest


def analyze(path: Path) -> dict:
    data = json.loads(path.read_text())
    perf = data.get("performance", {})
    trades = data.get("trades") or []

    by_regime_exit: dict[str, Counter] = defaultdict(Counter)
    mfe_by_regime: dict[str, list[float]] = defaultdict(list)
    ret_by_regime: dict[str, list[float]] = defaultdict(list)

    for t in trades:
        reg = (t.get("regime") or {}).get("regime", "unknown")
        by_regime_exit[reg][t.get("exit_reason", "?")] += 1
        if t.get("mfe_pct") is not None:
            mfe_by_regime[reg].append(float(t["mfe_pct"]) * 100)
        rp = t.get("return_pct")
        if rp is not None:
            ret_by_regime[reg].append(float(rp) * 100 if abs(float(rp)) < 2 else float(rp))

    tp_hit = perf.get("exit_reasons", {}).get("take_profit", 0)
    sl_hit = perf.get("exit_reasons", {}).get("stop_loss", 0)
    mh = perf.get("exit_reasons", {}).get("max_hold", 0)
    trail = perf.get("exit_reasons", {}).get("trailing_stop", 0)
    n = perf.get("num_trades", len(trades)) or 1

    mfe_summary = {}
    for reg, vals in sorted(mfe_by_regime.items()):
        vals = sorted(vals)
        if not vals:
            continue
        mfe_summary[reg] = {
            "n": len(vals),
            "p50": vals[len(vals) // 2],
            "p75": vals[int(len(vals) * 0.75)],
            "p90": vals[int(len(vals) * 0.90)],
            "max": max(vals),
        }

    return {
        "file": str(path.name),
        "pnl": perf.get("total_return"),
        "pnl_pct": perf.get("total_return_pct"),
        "trades": n,
        "win_rate": perf.get("win_rate"),
        "max_dd_pct": perf.get("max_drawdown"),
        "tp_hit": tp_hit,
        "tp_rate_pct": round(tp_hit / n * 100, 1),
        "sl_hit": sl_hit,
        "max_hold": mh,
        "trailing": trail,
        "by_regime_exit": {k: dict(v) for k, v in by_regime_exit.items()},
        "mfe_summary": mfe_summary,
    }


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    configs = build_phase_configs()
    results = {}
    for phase, cfg_path in configs.items():
        log = run_backtest(phase, cfg_path)
        results[phase] = analyze(log)

    summary_path = OUT / "PHASE_VIABILITY_SUMMARY.json"
    summary_path.write_text(json.dumps(results, indent=2))
    print(f"\nWrote {summary_path}")


if __name__ == "__main__":
    main()