#!/usr/bin/env python3
"""
Enhanced Calibration Instrumentation Script for the Dense Per-Candle State Model

This version is significantly more useful for our current experimental situation
(where state-native runs often produce 0 or very few trades).

Key improvements:
- Always loads the dense per_candle_state for context.
- For runs with few/zero trades: analyzes the full dense state distribution
  (what % of bars were "high quality" according to different thresholds).
- Shows selection bias: signals vs overall state distribution.
- Adds simple forward simulation on signals when trades are missing.
- Better metrics and clearer sections.
- Graceful handling of pure state-native runs (the main use case right now).

Usage examples:
    python scripts/analyze_per_candle_calibration.py
    python scripts/analyze_per_candle_calibration.py --replay-dir data/per_candle_replays/20260204_to_20260228_every5_feb-legacy-comparison
    python scripts/analyze_per_candle_calibration.py --replay-dir data/per_candle_replays/20260204_to_20260228_every5_relax-core-090
"""

import argparse
from pathlib import Path
from typing import Optional

import pandas as pd
import numpy as np


def load_replay_data(explicit_dir: Optional[str] = None) -> dict:
    """Load all relevant artifacts from a rich replay directory."""
    replays_dir = Path("data/per_candle_replays")

    if explicit_dir:
        run_dir = Path(explicit_dir)
    else:
        candidates = sorted(
            [d for d in replays_dir.iterdir() if d.is_dir()],
            key=lambda d: d.stat().st_mtime, reverse=True,
        )
        if not candidates:
            raise FileNotFoundError("No replays found.")
        run_dir = candidates[0]

    data = {"run_name": run_dir.name, "run_dir": str(run_dir)}

    # Dense state (always try to load)
    state_file = run_dir / "per_candle_state.parquet"
    if state_file.exists():
        data["state"] = pd.read_parquet(state_file)
    else:
        data["state"] = None

    # Strategy signals
    sig_file = run_dir / "strategy_signals.parquet"
    if sig_file.exists():
        data["signals"] = pd.read_parquet(sig_file)
    else:
        data["signals"] = None

    # Simulated trades
    trades_file = run_dir / "simulated_trades.parquet"
    if trades_file.exists():
        data["trades"] = pd.read_parquet(trades_file)
    else:
        data["trades"] = None

    print(f"Loaded from: {run_dir.name}")
    return data


def bucket_mq(mq: float) -> str:
    if pd.isna(mq):
        return "unknown"
    if mq >= 0.58:
        return "high (>=0.58)"
    if mq >= 0.52:
        return "good (0.52-0.58)"
    if mq >= 0.48:
        return "borderline (0.48-0.52)"
    return "low (<0.48)"


def analyze_state_distribution(state_df: pd.DataFrame, title: str = "Overall Dense State"):
    """Analyze the full dense per-candle state (critical for 0-trade state-native runs)."""
    if state_df is None or len(state_df) == 0:
        print(f"\n[{title}] No dense state available.")
        return

    print(f"\n{'='*80}")
    print(f"[{title}] — Dense State Distribution ({len(state_df)} bars)")
    print(f"{'='*80}")

    if "market_quality_score" in state_df.columns:
        mq = state_df["market_quality_score"]
        print("\n## Market Quality Distribution (full window)")
        print(f"  mean={mq.mean():.4f}  median={mq.median():.4f}  min={mq.min():.4f}  max={mq.max():.4f}")

        thresholds = [0.60, 0.55, 0.52, 0.50, 0.48, 0.45]
        print("\n  Percentage of bars meeting thresholds:")
        for t in thresholds:
            pct = (mq >= t).mean() * 100
            count = (mq >= t).sum()
            print(f"    >= {t:.2f}: {pct:5.1f}%  ({count:>5} bars)")

    if "regime" in state_df.columns:
        print("\n## Regime Distribution (full window)")
        reg_counts = state_df["regime"].value_counts()
        total = len(state_df)
        for reg, count in reg_counts.head(8).items():
            print(f"  {reg:25s}: {count:5d} ({100*count/total:5.1f}%)")


def analyze_signals_vs_state(signals_df: pd.DataFrame, state_df: pd.DataFrame):
    """Show how signals compare to the overall state distribution (selection bias)."""
    if signals_df is None or len(signals_df) == 0:
        print("\n[Signal vs State] No signals to analyze.")
        return

    print(f"\n{'='*80}")
    print(f"[Signal vs State] — Selection Bias Analysis ({len(signals_df)} signals)")
    print(f"{'='*80}")

    if "market_quality_at_signal" in signals_df.columns and state_df is not None and "market_quality_score" in state_df.columns:
        sig_mq = signals_df["market_quality_at_signal"]
        state_mq = state_df["market_quality_score"]

        print("\n## Market Quality at Signals vs Overall State")
        print(f"  Signals:   mean={sig_mq.mean():.4f}  median={sig_mq.median():.4f}")
        print(f"  Full State: mean={state_mq.mean():.4f}  median={state_mq.median():.4f}")

        sig_buckets = sig_mq.apply(bucket_mq).value_counts(normalize=True) * 100
        state_buckets = state_mq.apply(bucket_mq).value_counts(normalize=True) * 100

        print("\n  % of signals vs % of all bars by mq bucket:")
        all_buckets = sorted(set(sig_buckets.index) | set(state_buckets.index),
                             key=lambda x: ["high", "good", "borderline", "low", "unknown"].index(x.split()[0]) if x.split()[0] in ["high","good","borderline","low"] else 99)
        for b in all_buckets:
            s_pct = sig_buckets.get(b, 0)
            st_pct = state_buckets.get(b, 0)
            print(f"    {b:20s}: signals {s_pct:5.1f}%   |  full state {st_pct:5.1f}%")

    if "regime_at_signal" in signals_df.columns and state_df is not None and "regime" in state_df.columns:
        print("\n## Regime at Signals vs Overall State")
        sig_reg = signals_df["regime_at_signal"].value_counts(normalize=True) * 100
        state_reg = state_df["regime"].value_counts(normalize=True) * 100

        print("  Top regimes (signals vs full state):")
        for reg in list(sig_reg.head(5).index) + list(state_reg.head(5).index):
            if pd.isna(reg): continue
            s = sig_reg.get(reg, 0)
            st = state_reg.get(reg, 0)
            print(f"    {reg:25s}: signals {s:5.1f}%   |  state {st:5.1f}%")


def analyze_trades(trades_df: pd.DataFrame):
    """Analyze realized trades when available."""
    if trades_df is None or len(trades_df) == 0:
        print("\n[Realized Trades] No simulated trades in this run.")
        return

    print(f"\n{'='*80}")
    print(f"[Realized Trades] — {len(trades_df)} trades")
    print(f"{'='*80}")

    if "entry_mq" in trades_df.columns:
        trades_df = trades_df.copy()
        trades_df["mq_bucket"] = trades_df["entry_mq"].apply(bucket_mq)

        print("\n## Outcomes by Market Quality at Entry")
        print(trades_df.groupby("mq_bucket").agg(
            count=("pnl", "count"),
            total_pnl=("pnl", "sum"),
            avg_pnl=("pnl", "mean"),
            win_rate=("pnl", lambda x: (x > 0).mean() * 100)
        ).round(2).to_string())

    if "entry_regime" in trades_df.columns:
        print("\n## Outcomes by Regime at Entry")
        print(trades_df.groupby("entry_regime").agg(
            count=("pnl", "count"),
            total_pnl=("pnl", "sum"),
            avg_pnl=("pnl", "mean"),
            win_rate=("pnl", lambda x: (x > 0).mean() * 100)
        ).round(2).to_string())


def main():
    parser = argparse.ArgumentParser(description="Enhanced Per-Candle Calibration Analysis")
    parser.add_argument("--replay-dir", default=None, help="Specific replay directory")
    args = parser.parse_args()

    try:
        data = load_replay_data(args.replay_dir)

        # 1. Dense state distribution (most important for state-native runs)
        if data.get("state") is not None:
            analyze_state_distribution(data["state"], "Full Window Dense State")

        # 2. Signals vs overall state (selection bias)
        if data.get("signals") is not None:
            analyze_signals_vs_state(data["signals"], data.get("state"))

        # 3. Actual trade outcomes
        if data.get("trades") is not None:
            analyze_trades(data["trades"])

        print("\n" + "="*80)
        print("Calibration Note: Higher mq + favorable regime should (ideally) correlate with better outcomes.")
        print("Pure state-native runs with 0 trades are expected to show very few bars in 'good' state.")
        print("="*80 + "\n")

    except Exception as e:
        print(f"Error: {e}")
        import traceback
        traceback.print_exc()


def compare_two_runs(legacy_dir: str, state_native_dir: str):
    """Explicit side-by-side comparison of legacy vs state-native proposals on the same window."""
    print(f"\n{'='*90}")
    print(f"EXPLICIT COMPARISON: Legacy vs State-Native on Same Window")
    print(f"Legacy     : {Path(legacy_dir).name}")
    print(f"State-Native: {Path(state_native_dir).name}")
    print(f"{'='*90}")

    leg_data = load_replay_data(legacy_dir)
    sn_data = load_replay_data(state_native_dir)

    leg_sig = leg_data.get("signals")
    sn_sig = sn_data.get("signals")

    print(f"\n## Signal Volume")
    print(f"  Legacy signals      : {len(leg_sig) if leg_sig is not None else 0}")
    print(f"  State-Native signals: {len(sn_sig) if sn_sig is not None else 0}")

    if leg_sig is not None and sn_sig is not None and len(leg_sig) > 0 and len(sn_sig) > 0:
        print(f"\n## Market Quality at Signal Time")
        leg_mq = leg_sig["market_quality_at_signal"].dropna()
        sn_mq = sn_sig["market_quality_at_signal"].dropna()
        print(f"  Legacy      mean={leg_mq.mean():.4f}  median={leg_mq.median():.4f}")
        print(f"  State-Native mean={sn_mq.mean():.4f}  median={sn_mq.median():.4f}")

        print(f"\n## Regime Distribution of Signals")
        print("  Legacy:")
        print(leg_sig["regime_at_signal"].value_counts(normalize=True).head(4).mul(100).round(1).to_string())
        print("  State-Native:")
        print(sn_sig["regime_at_signal"].value_counts(normalize=True).head(4).mul(100).round(1).to_string())

    print("\n" + "="*90)


def main():
    parser = argparse.ArgumentParser(description="Enhanced Per-Candle Calibration Analysis")
    parser.add_argument("--replay-dir", default=None, help="Specific replay directory")
    parser.add_argument("--compare-legacy", default=None, help="Legacy run dir for side-by-side comparison")
    parser.add_argument("--compare-state-native", default=None, help="State-native run dir for side-by-side comparison")
    args = parser.parse_args()

    try:
        if args.compare_legacy and args.compare_state_native:
            compare_two_runs(args.compare_legacy, args.compare_state_native)
        else:
            data = load_replay_data(args.replay_dir)

            if data.get("state") is not None:
                analyze_state_distribution(data["state"], "Full Window Dense State")

            if data.get("signals") is not None:
                analyze_signals_vs_state(data["signals"], data.get("state"))

            if data.get("trades") is not None:
                analyze_trades(data["trades"])

            print("\n" + "="*80)
            print("Calibration Note: Higher mq + favorable regime should (ideally) correlate with better outcomes.")
            print("Pure state-native runs with 0 trades are expected to show very few bars in 'good' state.")
            print("="*80 + "\n")

    except Exception as e:
        print(f"Error: {e}")
        import traceback
        traceback.print_exc()


if __name__ == "__main__":
    main()