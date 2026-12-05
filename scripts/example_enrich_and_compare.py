#!/usr/bin/env python3
"""
Example: End-to-end enrichment of paper events with historical Batch 2 reference
and basic comparison against baselines.

This demonstrates the recommended lightweight pipeline for rapid analysis
once new paper collection data arrives.

Usage:
    python scripts/example_enrich_and_compare.py
"""

from pathlib import Path
import json
import pandas as pd
import sys

# Make sure we can import from the scripts directory when run directly
sys.path.insert(0, str(Path(__file__).parent))

from reference_utils import (
    load_reference,
    enrich_events_with_reference,
    get_baseline_stats,
    compare_paper_to_baseline,
)


def main():
    print("=== Example: Enrich Paper Events + Compare to Historical Baseline ===\n")

    # 1. Load the reference dataset (the heavy historical "shadow ground truth")
    print("Loading historical Batch 2 reference data...")
    ref_df = load_reference()
    print(f"Loaded {len(ref_df)} reference records\n")

    # 2. Load a paper experiment log (this will be produced by the Maximum Visibility collection window)
    paper_log = Path("logs/experiments/experiment_ab_2026-05-30.jsonl")

    if not paper_log.exists():
        print(f"No paper log found at {paper_log}.")
        print("Using synthetic demo events for illustration.\n")
        events = [
            {"event_time": "2026-05-10T14:30:00", "event_type": "conviction_filter_b", "symbol": "BTC/USDT", "regime": "low_vol_ranging"},
            {"event_time": "2026-05-12T09:15:00", "event_type": "exit_diagnostics_a", "symbol": "ETH/USDT", "regime": "high_vol_chaos"},
        ]
    else:
        events = []
        for line in paper_log.read_text().splitlines():
            if line.strip():
                events.append(json.loads(line))
        print(f"Loaded {len(events)} real events from {paper_log.name}\n")

    # 3. Enrich the paper events with the nearest historical shadow context
    print("Enriching events with historical reference (with regime preference + match quality)...")
    enriched = enrich_events_with_reference(events, ref_df=ref_df, tolerance=pd.Timedelta(minutes=30))
    print(f"Enriched {len(enriched)} events.\n")

    # Show a sample
    for ev in enriched[:2]:
        ref = ev.get("historical_reference")
        print(f"Event: {ev.get('event_type')} @ {ev.get('event_time')}")
        if ref and ref.get("matched_timestamp"):
            print(f"  Matched historical: {ref['matched_timestamp']} (regime={ref.get('regime')})")
            print(f"  Match quality: {ref.get('_match_quality')}")
            print(f"  Historical conviction: {ref.get('composite_conviction')}")
        else:
            print("  No close historical match found.")
        print()

    # 4. Get quick baseline stats from the reference
    print("Historical baseline stats (for context):")
    baselines = get_baseline_stats(ref_df)
    print(f"  Total reference records: {baselines['total_records']}")
    print(f"  Regime distribution: {baselines['regime_distribution']}")
    print(f"  Conviction (median): {baselines['composite_conviction']['median']}")
    print()

    # 5. Run a lightweight comparison of the paper events against the baseline
    print("Comparing paper events against historical baseline...")
    comparison = compare_paper_to_baseline(enriched, ref_df=ref_df)
    print(f"  Paper events with historical match: {comparison['paper_with_historical_match']}")
    if comparison["paper_composite_conviction"]["mean"] is not None:
        print(f"  Paper historical conviction (mean): {comparison['paper_composite_conviction']['mean']:.3f}")
    print()

    print("=== Pipeline complete ===")
    print("This pattern (load → enrich → compare) is the recommended fast path for analysis once rich paper data arrives.")


if __name__ == "__main__":
    main()