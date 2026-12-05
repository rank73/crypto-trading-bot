#!/usr/bin/env python3
"""
Template: Enrich a Paper Collection with Historical Batch 2 Reference Context

Copy this script and adapt it for your analysis.

Usage:
    python template_enrich_paper_collection.py path/to/your/experiment_ab_*.jsonl

This is a lightweight template from the Instance 2 (reference data) side.
"""

from pathlib import Path
import sys
import json
import pandas as pd
from datetime import timedelta

# Adjust this import path if needed
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from scripts.reference_utils import load_reference, enrich_events_with_reference


def main():
    if len(sys.argv) < 2:
        print("Usage: python template_enrich_paper_collection.py <path_to_experiment_log.jsonl>")
        print("Example: python template_enrich_paper_collection.py logs/experiments/experiment_ab_2026-05-30.jsonl")
        return

    paper_log_path = Path(sys.argv[1])
    if not paper_log_path.exists():
        print(f"File not found: {paper_log_path}")
        return

    # Load paper events
    events = []
    for line in paper_log_path.read_text().splitlines():
        if line.strip():
            events.append(json.loads(line))

    print(f"Loaded {len(events)} events from {paper_log_path.name}")

    # Load reference data (Instance 2 output)
    ref_df = load_reference()  # uses default path
    print(f"Loaded reference dataset with {len(ref_df)} records")

    # Enrich
    enriched_events = enrich_events_with_reference(
        events, 
        ref_df, 
        tolerance=timedelta(minutes=45)
    )

    # Save enriched version
    output_path = paper_log_path.with_name(paper_log_path.stem + "_with_reference.jsonl")
    with open(output_path, "w") as f:
        for e in enriched_events:
            f.write(json.dumps(e, default=str) + "\n")

    print(f"\nSaved enriched events to: {output_path}")
    print("You can now analyze 'historical_reference' fields alongside the original paper event data.")


if __name__ == "__main__":
    main()
