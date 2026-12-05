#!/usr/bin/env python3
"""
Frequency Filter Kill-Rate Diagnostic

Usage:
    python tests/analyze_frequency_filters.py \
        --json tests/logs/backtest_log_20260527_163037.json \
        --raw-log tests/logs/frequency_baseline_60d_....log   # optional, for exact raw counts

This script produces a breakdown of where signals die between raw generation
and final executed trades. It is the primary tool for Phase 0 diagnosis in the
2026-05 frequency increase campaign.

It is intentionally lightweight and does not modify any trading logic.
"""

import argparse
import json
from collections import Counter, defaultdict
from pathlib import Path
import re
import sys


def parse_raw_signal_counts(log_path: Path | None) -> dict:
    """Parse 'Total signals generated:' and per-strategy lines from a backtest log."""
    if not log_path or not log_path.exists():
        return {}

    text = log_path.read_text()
    result = {"total": 0, "by_strategy": {}}

    # Total
    m = re.search(r"Total signals generated:\s*(\d+)", text)
    if m:
        result["total"] = int(m.group(1))

    # Per strategy: "  - stochastic: 1162 signals"
    for m in re.finditer(r"-\s+([a-z_]+):\s+(\d+)\s+signals", text):
        result["by_strategy"][m.group(1)] = int(m.group(2))

    # Also capture SMC reduction if present
    m = re.search(r"\[SMC Phase 3\] Filtered (\d+) → (\d+) signals \((\d+) rejected\)", text)
    if m:
        result["smc_before"] = int(m.group(1))
        result["smc_after"] = int(m.group(2))
        result["smc_rejected"] = int(m.group(3))

    return result


def analyze_trades(trades: list[dict]) -> dict:
    """Analyze the final trades list from a rich backtest JSON."""
    if not trades:
        return {"total_trades": 0}

    analysis = {
        "total_trades": len(trades),
        "by_regime": Counter(),
        "by_strategy": Counter(),
        "by_exit_reason": Counter(),
        "sl_rate": 0.0,
        "pnl_total": 0.0,
        "wins": 0,
        "losses": 0,
    }

    for t in trades:
        # Regime (handle both dict and string forms)
        regime = t.get("regime", {})
        if isinstance(regime, dict):
            rk = regime.get("regime", "unknown")
        else:
            rk = str(regime) if regime else "unknown"
        analysis["by_regime"][rk] += 1

        # Strategy
        strat = t.get("strategy") or t.get("signal_type", "unknown")
        analysis["by_strategy"][strat] += 1

        # Exit
        er = t.get("exit_reason", "unknown")
        analysis["by_exit_reason"][er] += 1

        pnl = t.get("pnl", 0)
        analysis["pnl_total"] += pnl
        if pnl > 0:
            analysis["wins"] += 1
        elif pnl < 0:
            analysis["losses"] += 1

    n = analysis["total_trades"]
    analysis["sl_rate"] = (analysis["by_exit_reason"].get("stop_loss", 0) / n * 100) if n else 0.0
    analysis["win_rate"] = (analysis["wins"] / n * 100) if n else 0.0

    return analysis


def build_kill_rate_report(raw: dict, trades_analysis: dict, trades: list[dict]) -> str:
    """Produce a human-readable kill-rate report."""
    lines = []
    lines.append("=" * 70)
    lines.append("FREQUENCY FILTER KILL-RATE REPORT")
    lines.append("=" * 70)

    raw_total = raw.get("total", 0)
    smc_after = raw.get("smc_after", 0)
    final_trades = trades_analysis["total_trades"]

    lines.append(f"\nRaw signals (from strategies):     {raw_total:>6}")
    if raw.get("by_strategy"):
        for name, count in sorted(raw["by_strategy"].items(), key=lambda x: -x[1]):
            lines.append(f"    - {name:<18} {count:>5}")

    if raw.get("smc_rejected") is not None:
        lines.append(f"\nAfter SMC Phase 3 filters:         {smc_after:>6}   (rejected {raw['smc_rejected']})")

    lines.append(f"\nFinal executed trades:             {final_trades:>6}")

    if raw_total > 0:
        overall_survival = final_trades / raw_total * 100
        lines.append(f"Overall raw → trade survival:      {overall_survival:>5.2f}%")

    if smc_after > 0:
        post_smc_survival = final_trades / smc_after * 100
        lines.append(f"Post-SMC → trade survival:         {post_smc_survival:>5.2f}%")

    # Regime breakdown on final trades
    lines.append("\n--- Final trades by regime ---")
    for regime, count in sorted(trades_analysis["by_regime"].items(), key=lambda x: -x[1]):
        pct = count / final_trades * 100 if final_trades else 0
        lines.append(f"  {regime:<20} {count:>3} ({pct:>5.1f}%)")

    # Strategy on final trades
    lines.append("\n--- Final trades by strategy ---")
    for strat, count in sorted(trades_analysis["by_strategy"].items(), key=lambda x: -x[1]):
        pct = count / final_trades * 100 if final_trades else 0
        lines.append(f"  {strat:<20} {count:>3} ({pct:>5.1f}%)")

    # Exit reasons
    lines.append("\n--- Exit reasons ---")
    for reason, count in trades_analysis["by_exit_reason"].most_common():
        pct = count / final_trades * 100 if final_trades else 0
        lines.append(f"  {reason:<20} {count:>3} ({pct:>5.1f}%)")

    lines.append(f"\nSL hit rate: {trades_analysis['sl_rate']:.1f}%")
    lines.append(f"Win rate:    {trades_analysis['win_rate']:.1f}%")
    lines.append(f"Total PnL:   ${trades_analysis['pnl_total']:.2f}")

    lines.append("\n" + "=" * 70)
    lines.append("INTERPRETATION NOTES (for frequency campaign)")
    lines.append("=" * 70)
    lines.append("- Blacklist effect is visible when stochastic count is very low in bear_chop/low_vol_ranging.")
    lines.append("- High SMC rejection (~50%+) is a known volume killer from the entry-quality campaign.")
    lines.append("- Confidence + cooldown filters act after SMC; their kill rate is (smc_after - final) / smc_after.")
    lines.append("- If final trades are << concurrent slots used, the bottleneck is upstream filters, not position limits.")
    lines.append("=" * 70)

    return "\n".join(lines)


def main():
    parser = argparse.ArgumentParser(description="Analyze signal filter kill rates for frequency campaign")
    parser.add_argument("--json", required=True, help="Path to rich backtest JSON (with trades + detailed fields)")
    parser.add_argument("--raw-log", help="Optional path to the backtest stdout log containing 'Total signals generated' lines")
    parser.add_argument("--raw-total", type=int, help="Manual override for total raw signals (use when --raw-log not available)")
    parser.add_argument("--smc-after", type=int, help="Manual override for signals after SMC filter")
    parser.add_argument("--output", help="Optional path to write the report (default: stdout + sidecar .report.txt)")
    args = parser.parse_args()

    json_path = Path(args.json)
    if not json_path.exists():
        print(f"ERROR: JSON not found: {json_path}", file=sys.stderr)
        sys.exit(1)

    with open(json_path) as f:
        data = json.load(f)

    trades = data.get("trades", [])
    if not trades:
        print("WARNING: No trades found in JSON. Report will be limited.", file=sys.stderr)

    raw = parse_raw_signal_counts(Path(args.raw_log) if args.raw_log else None)

    # Manual overrides take precedence (useful when full logs are not captured)
    if args.raw_total is not None:
        raw["total"] = args.raw_total
    if args.smc_after is not None:
        raw["smc_after"] = args.smc_after

    trades_analysis = analyze_trades(trades)

    report = build_kill_rate_report(raw, trades_analysis, trades)

    if args.output:
        out_path = Path(args.output)
        out_path.write_text(report)
        print(f"Report written to {out_path}")

        # Also write a companion summary JSON for easy parsing by other tools
        summary = {
            "source_json": str(json_path),
            "raw_total": raw.get("total", 0),
            "smc_after": raw.get("smc_after", 0),
            "final_trades": trades_analysis["total_trades"],
            "sl_rate": trades_analysis["sl_rate"],
            "pnl": trades_analysis["pnl_total"],
            "regime_breakdown": dict(trades_analysis["by_regime"]),
            "strategy_breakdown": dict(trades_analysis["by_strategy"]),
        }
        (out_path.with_suffix(".summary.json")).write_text(json.dumps(summary, indent=2))
    else:
        print(report)


if __name__ == "__main__":
    main()