#!/usr/bin/env python3
"""
analyze_ab_collection.py

Reusable analyzer for A+B experiment artifacts (exit_diagnostics_a + conviction_filter_b)
produced by run_paper_diagnostic_collection.py with ShadowRunner + conviction filter enabled.

Usage:
    python scripts/analyze_ab_collection.py logs/experiments/experiment_ab_*.jsonl
    python scripts/analyze_ab_collection.py --latest
"""

import json
import sys
import glob
from collections import Counter, defaultdict
from datetime import datetime
from pathlib import Path

def analyze(jsonl_path: str):
    events = []
    with open(jsonl_path) as f:
        for line in f:
            line = line.strip()
            if line:
                events.append(json.loads(line))

    print(f"\n=== A+B Collection Analysis ===")
    print(f"File: {jsonl_path}")
    print(f"Total events: {len(events)}")
    if not events:
        return

    by_type = Counter(e.get("event_type") for e in events)
    print("\nEvent breakdown:")
    for t, c in by_type.most_common():
        print(f"  {t}: {c}")

    # === Conviction Filter B ===
    conv = [e for e in events if e.get("event_type") == "conviction_filter_b"]
    print(f"\n--- Conviction Filter B (Experiment B) ---")
    print(f"Events: {len(conv)}")

    if conv:
        kept = sum(e.get("kept_count", 0) for e in conv)
        dropped = sum(e.get("dropped_count", 0) for e in conv)
        print(f"  Total kept: {kept}")
        print(f"  Total dropped: {dropped}")
        total = kept + dropped
        if total:
            print(f"  Drop rate: {dropped/total*100:.1f}% (threshold ~{conv[0].get('threshold', 0.45)})")

        # Dropped conviction distribution
        dropped_convs = []
        for e in conv:
            for d in e.get("dropped_signals", []):
                if isinstance(d, dict) and "conviction" in d:
                    dropped_convs.append(d["conviction"])
        if dropped_convs:
            print(f"  Dropped convictions: min={min(dropped_convs):.2f} max={max(dropped_convs):.2f} avg={sum(dropped_convs)/len(dropped_convs):.2f}")

        # Keep rate trend (last 5 events)
        print("  Recent keep/dropped samples:")
        for e in conv[-5:]:
            print(f"    kept={e.get('kept_count')} dropped={e.get('dropped_count')}")

    # === Exit Diagnostics A (ShadowRunner) ===
    exits = [e for e in events if e.get("event_type") == "exit_diagnostics_a"]
    print(f"\n--- Shadow Exit Diagnostics (Experiment A) ---")
    print(f"Events: {len(exits)}")

    if exits:
        wider = sum(1 for e in exits if e.get("shadow_wider_stop"))
        print(f"  Shadow wider stop than real: {wider} / {len(exits)}")

        stop_diffs = [e.get("stop_diff") for e in exits if e.get("stop_diff") is not None]
        tp_diffs = [e.get("tp_diff") for e in exits if e.get("tp_diff") is not None]
        if stop_diffs:
            print(f"  Stop diff (shadow - real) samples: {stop_diffs[:5]}")
        if tp_diffs:
            print(f"  TP diff samples: {tp_diffs[:5]}")

        # Regime distribution
        regimes = Counter(e.get("regime") for e in exits if e.get("regime"))
        if regimes:
            print("  Regime distribution of shadow exits:")
            for r, c in regimes.most_common():
                print(f"    {r}: {c}")

    print("\n=== End of analysis ===\n")


def main():
    if len(sys.argv) > 1 and sys.argv[1] in ("--latest", "-l"):
        files = sorted(glob.glob("logs/experiments/experiment_ab_*.jsonl"), reverse=True)
        if not files:
            print("No experiment_ab_*.jsonl files found.")
            sys.exit(1)
        target = files[0]
    elif len(sys.argv) > 1:
        target = sys.argv[1]
    else:
        print("Usage: python scripts/analyze_ab_collection.py <file.jsonl> | --latest")
        sys.exit(1)

    analyze(target)


if __name__ == "__main__":
    main()
