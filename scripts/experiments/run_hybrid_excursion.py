#!/usr/bin/env python3
"""
Hybrid Intelligence Layer Excursion Runner

Clean runner for testing the Hybrid approach using the new --config flag
on test_180day_backtest.py.

Variants map to configs in experiments/configs/:
  A → baseline.yaml          (current production)
  B → no_hard_blacklists.yaml
  C → hybrid.yaml            (legacy core + intelligence layer)
  D → raw_legacy.yaml        (maximum volume, all hard filters off)

Usage:
    python scripts/experiments/run_hybrid_excursion.py --days 90 --interval 15m
    python scripts/experiments/run_hybrid_excursion.py --days 90 --only B,D,MV,MVP
"""

import argparse
import subprocess
import sys
import re
from pathlib import Path
from datetime import datetime

VARIANT_CONFIGS = {
    "A": ("baseline.yaml",      "Current Production Baseline (hard filters ON)"),
    "B": ("no_hard_blacklists.yaml", "Legacy Core - Hard Blacklists OFF"),
    "C": ("hybrid.yaml",        "Legacy Core + Hybrid Intelligence Layer"),
    "D": ("raw_legacy.yaml",    "Raw Legacy - All Hard Filters OFF"),
    "MV": ("max_volume.yaml",   "Max Volume Permissive (all brakes off, high concurrency)"),
    "MVP": ("max_volume_pruned.yaml", "Max Volume + Targeted Prune (stochastic removed from low_vol_ranging)"),
}

CONFIG_DIR = Path("experiments/configs")

def parse_backtest_output(output: str) -> dict:
    result = {"total_trades": None, "regime_breakdown": {}, "win_rate": None, "pnl": None}

    m = re.search(r"Total Trades:\s*(\d+)", output)
    if m: result["total_trades"] = int(m.group(1))

    m = re.search(r"Win rate:\s*([\d.]+)%", output)
    if m: result["win_rate"] = float(m.group(1))

    m = re.search(r"Total PnL:\s*\$?([-.\d,]+)", output)
    if m: result["pnl"] = float(m.group(1).replace(",", ""))

    regime_pattern = re.compile(
        r"^\s*(bear_chop|bear_trend|low_vol_ranging|high_vol_chaos)\s+(\d+)\s+([\d.]+)%",
        re.MULTILINE
    )
    for m in regime_pattern.finditer(output):
        result["regime_breakdown"][m.group(1)] = {
            "trades": int(m.group(2)),
            "win_rate": float(m.group(3))
        }
    return result


def run_variant(variant, config_name, description, base_args, log_dir):
    print(f"\n{'='*65}")
    print(f"VARIANT {variant}: {description}")
    print(f"{'='*65}")

    config_path = CONFIG_DIR / config_name
    if not config_path.exists():
        print(f"[ERROR] Config not found: {config_path}")
        return None

    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    log_file = log_dir / f"hybrid_{variant}_{timestamp}.json"

    cmd = [
        sys.executable, "tests/test_180day_backtest.py",
        *base_args,
        "--config", str(config_path),
        "--log-file", str(log_file),
        "--export-csv",
    ]

    print("Command:", " ".join(cmd))
    proc = subprocess.run(cmd, capture_output=True, text=True)
    full_output = proc.stdout + "\n" + proc.stderr

    success = proc.returncode == 0
    if not success:
        print(f"[ERROR] Variant {variant} failed (exit {proc.returncode})")
        print(full_output[-1500:])

    metrics = parse_backtest_output(full_output)
    return {
        "variant": variant,
        "success": success,
        "log_file": log_file,
        "metrics": metrics,
        "config": str(config_path),
    }


def print_summary(results):
    print("\n" + "="*85)
    print("HYBRID EXCURSION — AUTOMATIC SUMMARY")
    print("="*85)

    print(f"{'Var':<4} {'Description':<42} {'Trades':>7} {'Win%':>6} {'PnL':>10}")
    print("-" * 85)
    for r in results:
        m = r["metrics"]
        trades = m.get("total_trades", "N/A")
        win = f"{m['win_rate']:.1f}%" if m.get("win_rate") is not None else "N/A"
        pnl = f"${m['pnl']:,.2f}" if m.get("pnl") is not None else "N/A"
        print(f"{r['variant']:<4} {r.get('desc',''):<42} {trades:>7} {win:>6} {pnl:>10}")
    print("-" * 85)

    print("\nRegime Trade Counts (focus: bear_chop + low_vol_ranging):")
    print(f"{'Var':<4} {'bear_chop':>10} {'low_vol_ranging':>16} {'Total':>7}")
    print("-" * 42)
    for r in results:
        m = r["metrics"]
        regs = m.get("regime_breakdown", {})
        bc = regs.get("bear_chop", {}).get("trades", 0)
        lvr = regs.get("low_vol_ranging", {}).get("trades", 0)
        total = m.get("total_trades", 0)
        print(f"{r['variant']:<4} {bc:>10} {lvr:>16} {total:>7}")
    print("="*85)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--days", type=int, default=90)
    parser.add_argument("--interval", default="15m")
    parser.add_argument("--only", default=None, help="Comma-separated variants (A,B,C,D)")
    args = parser.parse_args()

    log_dir = Path("logs")
    log_dir.mkdir(exist_ok=True)

    base_args = ["--days", str(args.days), "--interval", args.interval]

    selected = list("ABCD")
    if args.only:
        selected = [x.strip().upper() for x in args.only.split(",") if x.strip().upper() in "ABCDMVP"]

    print(f"Hybrid Excursion Runner — {args.days} days @ {args.interval}")
    print(f"Running variants: {', '.join(selected)}")

    results = []
    for v in selected:
        if v not in VARIANT_CONFIGS:
            continue
        cfg, desc = VARIANT_CONFIGS[v]
        res = run_variant(v, cfg, desc, base_args, log_dir)
        if res:
            res["desc"] = desc
            results.append(res)

    if results:
        print_summary(results)
    else:
        print("No variants completed successfully.")


if __name__ == "__main__":
    main()
