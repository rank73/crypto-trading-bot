#!/usr/bin/env python3
"""
Quick test harness for the empirical Intelligence Layer tables.

Usage examples:
    # Load tables and score a few example signals
    python scripts/test_empirical_scorer.py \
        --tables logs/empirical_intelligence_tables/60d_baseline/empirical_intelligence_tables.json \
        --examples
"""

import argparse
import json
from pathlib import Path
from typing import Dict, Any, Optional

# Import the layer
import sys
PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT))

from trading_bot.strategies.helpers.intelligence_layer import (
    load_empirical_tables,
    apply_intelligence_layer,
)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--tables", required=True, help="Path to empirical_intelligence_tables.json")
    parser.add_argument("--examples", action="store_true", help="Run a few hardcoded example signals")
    args = parser.parse_args()

    print(f"Loading empirical tables from {args.tables}")
    tables = load_empirical_tables(args.tables)
    print(f"Loaded {len(tables)} table entries")

    if args.examples:
        print("\n=== Example scoring ===")
        examples = [
            {"strategy": "stochastic", "regime": "low_vol_ranging", "confidence": 0.65, "rich_hmm_label": 3},
            {"strategy": "stochastic", "regime": "bear_chop", "confidence": 0.65, "rich_hmm_label": 0},
            {"strategy": "rsi", "regime": "low_vol_ranging", "confidence": 0.55, "rich_hmm_label": 3},
            {"strategy": "macd", "regime": "bear_trend", "confidence": 0.70, "rich_hmm_label": 1},
        ]

        for ex in examples:
            # Simulate rich_state with hmm_label for the empirical path
            rich = {"hmm_label": ex["rich_hmm_label"]}
            scored = apply_intelligence_layer(ex, rich_state=rich)
            print(f"\nInput:  {ex}")
            print(f"Output: { {k: scored.get(k) for k in ['intelligence_adjusted_confidence', 'intelligence_size_multiplier', 'intelligence_reason']} }")


if __name__ == "__main__":
    main()