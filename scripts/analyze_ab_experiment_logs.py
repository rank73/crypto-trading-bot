#!/usr/bin/env python3
"""
Lightweight Analysis Tool for A+B Paper Experiment Logs

Run this after collection runs to get quick insights from the experiment_ab_*.jsonl files.

This is the start of the analysis phase for Option 1.
"""

import json
from pathlib import Path
from collections import defaultdict
from datetime import datetime

def load_recent_events(days: int = 1):
    """Load events from the most recent experiment log files."""
    logs_dir = Path("logs/experiments")
    events = []
    for f in sorted(logs_dir.glob("experiment_ab_*.jsonl"), reverse=True)[:days]:
        for line in f.read_text().splitlines():
            if line.strip():
                events.append(json.loads(line))
    return events

def analyze(events):
    if not events:
        print("No events found.")
        return

    by_type = defaultdict(list)
    for e in events:
        by_type[e.get("event_type", "unknown")].append(e)

    print("=" * 70)
    print("A + B EXPERIMENT LOG ANALYSIS")
    print(f"Total events analyzed: {len(events)}")
    print(f"Date range: {events[0]['event_time']} → {events[-1]['event_time']}")
    print("=" * 70)

    # === Experiment A: Exit Diagnostics ===
    if "exit_diagnostics_a" in by_type:
        a_events = by_type["exit_diagnostics_a"]
        print(f"\n[Experiment A] Exit Diagnostics — {len(a_events)} events")

        stop_diffs = []
        tp_diffs = []
        wider_count = 0

        for e in a_events:
            if "stop_diff" in e and e["stop_diff"] is not None:
                stop_diffs.append(e["stop_diff"])
            if "tp_diff" in e and e["tp_diff"] is not None:
                tp_diffs.append(e["tp_diff"])
            if e.get("shadow_wider_stop"):
                wider_count += 1

        if stop_diffs:
            print(f"  Stop difference (shadow - real): avg={sum(stop_diffs)/len(stop_diffs):.1f}, min={min(stop_diffs):.1f}, max={max(stop_diffs):.1f}")
        if tp_diffs:
            print(f"  TP difference (shadow - real):   avg={sum(tp_diffs)/len(tp_diffs):.1f}")
        print(f"  Shadow wider stop count: {wider_count} / {len(a_events)}")

    # === Experiment B: Conviction Filter ===
    if "conviction_filter_b" in by_type:
        b_events = by_type["conviction_filter_b"]
        print(f"\n[Experiment B] Conviction Filter — {len(b_events)} events")

        total_kept = 0
        total_dropped = 0
        kept_convs = []
        dropped_convs = []

        for e in b_events:
            total_kept += e.get("kept_count", 0)
            total_dropped += e.get("dropped_count", 0)

            for s in e.get("kept_sample", []):
                if "conviction" in s:
                    kept_convs.append(s["conviction"])
            for s in e.get("dropped_signals", []):
                if "conviction" in s:
                    dropped_convs.append(s["conviction"])

        total = total_kept + total_dropped
        if total > 0:
            print(f"  Overall keep rate: {total_kept/total:.2%}  | drop rate: {total_dropped/total:.2%}")
        if kept_convs:
            print(f"  Avg conviction (kept):   {sum(kept_convs)/len(kept_convs):.3f}")
        if dropped_convs:
            print(f"  Avg conviction (dropped): {sum(dropped_convs)/len(dropped_convs):.3f}")

    # === Simple per-regime view for Experiment A ===
    if "exit_diagnostics_a" in by_type:
        regime_diffs = defaultdict(list)
        for e in by_type["exit_diagnostics_a"]:
            reg = e.get("regime", "unknown")
            if "stop_diff" in e and e["stop_diff"] is not None:
                regime_diffs[reg].append(e["stop_diff"])
        if regime_diffs:
            print("\n[Experiment A] Stop differences by regime:")
            for reg, diffs in sorted(regime_diffs.items()):
                avg = sum(diffs) / len(diffs)
                print(f"  {reg:20s}: avg={avg:7.1f}  (n={len(diffs)})")

    # === Basic time series summary ===
    if events:
        print("\n[Overall] Event timeline (most recent 5):")
        for e in events[-5:]:
            etype = e.get("event_type")
            ts = e.get("event_time", "")[:19]
            if etype == "exit_diagnostics_a":
                print(f"  {ts}  A  {e.get('symbol')}  stop_diff={e.get('stop_diff')}")
            elif etype == "conviction_filter_b":
                print(f"  {ts}  B  kept={e.get('kept_count',0)} dropped={e.get('dropped_count',0)}")

    print("\n" + "=" * 70)
    print("Analysis complete.")
    print("Next steps: Combine with Instance 2 historical reference data for true shadow-vs-real comparisons.")
    print("=" * 70)

if __name__ == "__main__":
    events = load_recent_events(days=2)
    analyze(events)
