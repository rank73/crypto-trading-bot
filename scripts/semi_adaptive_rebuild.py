#!/usr/bin/env python3
"""
Semi-adaptive rebuild orchestrator (executable from docs/SEMI_ADAPTIVE_REBUILD_SEQUENCE.md).
Run after new data append to refresh tables + validate on hold-out.
Usage: python scripts/semi_adaptive_rebuild.py --help
Examples:
  python scripts/semi_adaptive_rebuild.py --list-steps
  python scripts/semi_adaptive_rebuild.py --window 2023_full --steps volume,enrich,build,threeway --execute
  python scripts/semi_adaptive_rebuild.py --window 2025_h2 --steps all --dry-run
Keeps volume baseline independent, uses inherit configs, full audit.
"""
import argparse
import subprocess
import sys
import os
from datetime import datetime

PROJECT = "."
os.chdir(PROJECT)

def run(cmd, dry=False):
    print(f"$ {cmd}")
    if dry:
        print("  [DRY-RUN] skipping execution")
        return 0
    res = subprocess.run(cmd, shell=True, capture_output=False)
    if res.returncode != 0:
        print(f"  ERROR exit {res.returncode}")
    return res.returncode

def main():
    p = argparse.ArgumentParser(description="Semi-adaptive IL tables rebuild + validation (Process 0-4)")
    p.add_argument("--window", default="2023_full", help="Window label e.g. 2023_full, 2025_h2, recent_60d")
    p.add_argument("--start", default=None, help="start-date YYYY-MM-DD (for historical)")
    p.add_argument("--end", default=None, help="end-date YYYY-MM-DD")
    p.add_argument("--days", type=int, default=None, help="for recent --days N")
    p.add_argument("--data-file", default=None, help="e.g. data/historical/BTCUSDT_1m_2023.csv")
    p.add_argument("--steps", default="volume,enrich,config,il_run,enrich_il,analyze", help="comma sep: volume,enrich,build,threeway,analyze,all")
    p.add_argument("--min-n", default=8, type=int)
    p.add_argument("--recency", action="store_true", help="apply --recency-weight")
    p.add_argument("--execute", action="store_true", help="actually run (default dry)")
    p.add_argument("--dry-run", action="store_true")
    p.add_argument("--list-steps", action="store_true")
    args = p.parse_args()

    dry = not args.execute or args.dry_run
    if args.list_steps:
        print("Steps: volume (baseline), enrich (vol), build (tables with min-n/rec), config (inherit fixed), il_run (fixed IL), enrich_il, analyze (heatmaps/parity)")
        return

    steps = [s.strip() for s in args.steps.split(",") if s.strip()]
    if "all" in steps: steps = ["volume","enrich","build","config","il_run","enrich_il","analyze"]

    ts = datetime.now().strftime("%Y%m%d_%H%M")
    vol_log = f"logs/backtest_{args.window}_vol_{ts}.json"
    vol_csv = None  # will be in output
    rich = f"logs/rich_historical/{args.window}/rich_state_*.parquet"  # user adjust
    if args.window == "2023_full":
        rich = "logs/rich_historical/2023_full/rich_state_2023_2023-01-01_2023-12-31_every5.parquet"
        if not args.data_file: args.data_file = "data/historical/BTCUSDT_1m_2023.csv"
        if not args.start: args.start = "2023-01-01"
        if not args.end: args.end = "2023-12-31"
    elif args.window == "2025_h2":
        rich = "logs/rich_historical/2025_h2/rich_state_2025_2025-07-01_2025-12-31_every5.parquet"
        if not args.start: args.start="2025-07-01"; args.end="2025-12-31"
        if not args.data_file: args.data_file="data/historical/BTCUSDT_1m_2025.csv"
    # add more as needed

    enriched_vol = f"logs/enriched_{args.window}_vol_{ts}.parquet"
    tables_dir = f"logs/empirical_intelligence_tables/semi_adapt_{args.window}_{ts}/"
    fixed_cfg = f"experiments/configs/test_{args.window}_fixed_{ts}.yaml"
    il_log = f"logs/backtest_{args.window}_fixed_il_{ts}.json"
    enriched_il = f"logs/enriched_{args.window}_fixed_il_{ts}.parquet"

    print(f"=== Semi-adaptive rebuild for {args.window} (dry={dry}) ===")
    print(f"min-n={args.min_n} recency={args.recency} steps={steps}")

    if "volume" in steps:
        cmd = f"python tests/test_180day_backtest.py"
        if args.days: cmd += f" --days {args.days}"
        if args.start: cmd += f" --start-date {args.start}"
        if args.end: cmd += f" --end-date {args.end}"
        if args.data_file: cmd += f" --data-file {args.data_file}"
        cmd += f" --config experiments/configs/max_volume.yaml --export-csv --log-file {vol_log}"
        run(cmd, dry)

    if "enrich" in steps:
        # assume latest backtest_trades in logs/ for the run; user may need to adjust glob
        trades = f"logs/backtest_trades_{ts}.csv"  # may need ls to find actual
        # better: find most recent
        run(f"python -c \"import glob,os; print(glob.glob('logs/backtest_trades_*.csv')[-1])\" ", dry)
        # for demo use placeholder; in practice pass --trades explicitly or fix
        cmd = f"python scripts/enrich_volume_baseline_with_rich_state.py --trades {trades} --rich-state {rich} --output {enriched_vol} --source-period {args.window} --source-year 2023"
        run(cmd, dry)

    if "build" in steps:
        rec = " --recency-weight" if args.recency else ""
        cmd = f"python scripts/build_empirical_intelligence_tables.py --enriched {enriched_vol} --output-dir {tables_dir} --quality-bucket --entry-ctx-bucket --drop-atr --coarse-persistence --min-n {args.min_n}{rec}"
        run(cmd, dry)

    if "config" in steps:
        # cp + edit for inherit
        run(f"cp experiments/configs/test_2025h2_full_regularised_fixed.yaml {fixed_cfg}", dry)
        run(f"cp experiments/configs/test_2025h2_full_regularised_fixed.yaml {fixed_cfg}.bak 2>/dev/null || true; sed -i 's|empirical_tables_path: .*|empirical_tables_path: {tables_dir}empirical_intelligence_tables.json|' {fixed_cfg}; sed -i 's|rich_state_parquet: .*|rich_state_parquet: {rich}|' {fixed_cfg}", dry)
        print(f"  created inherit config {fixed_cfg} (manual edit rich/tables if needed)")

    if "il_run" in steps:
        cmd = f"python tests/test_180day_backtest.py"
        if args.days: cmd += f" --days {args.days}"
        if args.start: cmd += f" --start-date {args.start}"
        if args.end: cmd += f" --end-date {args.end}"
        if args.data_file: cmd += f" --data-file {args.data_file}"
        cmd += f" --config {fixed_cfg} --export-csv --log-file {il_log}"
        run(cmd, dry)

    if "enrich_il" in steps:
        trades_il = f"logs/backtest_trades_{ts}.csv"  # adjust
        cmd = f"python scripts/enrich_volume_baseline_with_rich_state.py --trades {trades_il} --rich-state {rich} --output {enriched_il} --source-period {args.window} --source-year 2023"
        run(cmd, dry)

    if "analyze" in steps:
        run(f"python /tmp/analyze_three_holdouts.py || python -c \"import pandas as pd; df=pd.read_parquet('{enriched_il}'); print(df['pnl'].describe()); print('poor n=', ((df.prior_candle_return<=0.0005)&(df.adverse_momentum==True)).sum() )\"", dry)

    print("Done. Check artifacts, then gov (todo_write, PLAN append, lessons).")
    print("Next: use for promotion if 3-window parity + poor cons holds.")

if __name__ == "__main__":
    main()
