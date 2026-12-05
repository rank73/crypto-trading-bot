#!/usr/bin/env python3
"""
Analysis Tooling: Compare Historical Reference Batch 2 Data vs Live Paper Events

This is the start of Instance 4's highest-value work:
reusable infrastructure for joining dense historical "shadow ground truth"
with live `experiment_ab_*.jsonl` events from paper runs.

Usage examples will be expanded as more paper data arrives.
"""

import json
from pathlib import Path
from typing import List, Dict, Any, Optional
from datetime import datetime, timedelta
import pandas as pd

# Instance 4: Import the new A+B focused helpers
try:
    from ab_analysis_helpers import (
        analyze_conviction_filter,
        analyze_shadow_exit_divergence,
        enrich_and_analyze_paper_events,
    )
except ImportError:
    analyze_conviction_filter = None
    analyze_shadow_exit_divergence = None
    enrich_and_analyze_paper_events = None


def load_reference_dataset(path: Path) -> pd.DataFrame:
    """Load the historical Batch 2 reference Parquet or JSONL."""
    if path.suffix == ".parquet":
        return pd.read_parquet(path)
    elif path.suffix == ".jsonl":
        return pd.read_json(path, lines=True)
    else:
        raise ValueError(f"Unsupported reference format: {path}")


def load_paper_events(log_path: Path) -> List[Dict[str, Any]]:
    """Load events from one experiment_ab_*.jsonl file."""
    events = []
    for line in log_path.read_text().splitlines():
        if line.strip():
            events.append(json.loads(line))
    return events


def find_nearest_reference(
    ref_df: pd.DataFrame,
    event_time: datetime,
    tolerance: timedelta = timedelta(minutes=30),
    preferred_regime: Optional[str] = None,
    tolerances: Optional[list[timedelta]] = None,
) -> Optional[Dict[str, Any]]:
    """
    Find the closest historical reference record.

    Improvements for Instance 4 (stronger core joiner):
    - Supports multiple tolerances (tries tightest first).
    - Regime-aware preference: if preferred_regime is given, prefers matches
      in the same regime even if slightly farther in time.
    - Returns rich match_quality metadata instead of just the row.

    Returns a dict with keys:
      - 'row': the reference record as dict (or None)
      - 'match_quality': dict with time_diff_seconds, regime_match, tolerance_used
    """
    if ref_df.empty:
        return None

    ref_df = ref_df.copy()
    ref_df["timestamp"] = pd.to_datetime(ref_df["timestamp"])

    if tolerances is None:
        tolerances = [tolerance]

    event_time = pd.to_datetime(event_time)
    time_diffs = (ref_df["timestamp"] - event_time).abs()

    best_candidate = None
    best_quality = None

    for tol in sorted(tolerances):  # try tighter first
        valid = time_diffs <= tol
        if not valid.any():
            continue

        candidates = ref_df[valid].copy()
        candidates["_time_diff"] = time_diffs[valid]

        if preferred_regime:
            same_regime = candidates["regime"] == preferred_regime
            if same_regime.any():
                candidates = candidates[same_regime]

        if candidates.empty:
            continue

        best_idx = candidates["_time_diff"].idxmin()
        row = ref_df.loc[best_idx].to_dict()
        time_diff_sec = float(candidates.loc[best_idx, "_time_diff"].total_seconds())

        quality = {
            "time_diff_seconds": round(time_diff_sec, 1),
            "regime_match": bool(row.get("regime") == preferred_regime) if preferred_regime else None,
            "tolerance_used_minutes": tol.total_seconds() / 60,
        }

        # Prefer better regime match or tighter time if we have a preferred regime
        if preferred_regime and quality["regime_match"]:
            return {"row": row, "match_quality": quality}

        if best_candidate is None:
            best_candidate = row
            best_quality = quality

    if best_candidate is None:
        return None

    return {"row": best_candidate, "match_quality": best_quality}


def enrich_paper_event_with_reference(
    event: Dict[str, Any],
    ref_df: pd.DataFrame,
    tolerance: timedelta = timedelta(minutes=30),
    preferred_regime: Optional[str] = None,
    tolerances: Optional[list[timedelta]] = None,
) -> Dict[str, Any]:
    """
    Enrich a single paper event with the nearest historical Batch 2 context.

    Strengthened for Instance 4:
    - Passes through regime preference and multi-tolerance search.
    - Includes 'match_quality' in the historical_reference for analysis.
    - Selects a slightly different field set depending on event_type (A vs B).
    """
    enriched = event.copy()
    event_time = pd.to_datetime(event.get("event_time"))
    event_type = event.get("event_type", "")

    # Try to extract a regime from the event if present (helps matching)
    event_regime = event.get("regime") or (event.get("dropped_signals", [{}])[0].get("regime") if event.get("dropped_signals") else None)
    pref_regime = preferred_regime or event_regime

    result = find_nearest_reference(
        ref_df, event_time, tolerance, preferred_regime=pref_regime, tolerances=tolerances
    )

    if result and result.get("row"):
        row = result["row"]
        quality = result["match_quality"]

        # Base fields (common)
        hist_ref = {
            "reference_timestamp": row.get("timestamp"),
            "regime": row.get("regime"),
            "match_quality": quality,
        }

        # Event-type aware field selection
        if "conviction" in event_type or event_type == "conviction_filter_b":
            hist_ref.update({
                "composite_conviction": row.get("composite_conviction"),
                "conviction_components": row.get("conviction_components"),
                "market_liquidation_risk_proxy": row.get("market_liquidation_risk_proxy"),
                "market_atr_vol_state": row.get("market_atr_vol_state"),
                "market_recent_volatility": row.get("market_recent_volatility"),
            })
        elif "exit" in event_type or event_type == "exit_diagnostics_a":
            hist_ref.update({
                "exit_expected_move_1x_atr": row.get("exit_expected_move_1x_atr"),
                "exit_expected_move_2x_atr": row.get("exit_expected_move_2x_atr"),
                "exit_risk_reward_ratio": row.get("exit_risk_reward_ratio"),
                "exit_atr_based": row.get("exit_atr_based"),
                "market_liquidation_risk_proxy": row.get("market_liquidation_risk_proxy"),
            })
        else:
            # Generic fallback
            hist_ref.update({
                "composite_conviction": row.get("composite_conviction"),
                "exit_expected_move_1x_atr": row.get("exit_expected_move_1x_atr"),
                "market_liquidation_risk_proxy": row.get("market_liquidation_risk_proxy"),
            })

        enriched["historical_reference"] = hist_ref
    else:
        enriched["historical_reference"] = None

    return enriched


def main():
    print("=== Instance 4: Analysis Tooling Starter ===\n")

    # Example paths (adjust as real data arrives)
    reference_path = Path("data/shadow_reference/batch2_historical_reference_2026-04-20_to_2026-05-17.parquet")
    logs_dir = Path("logs/experiments")

    if not reference_path.exists():
        print(f"Reference dataset not found at {reference_path}. Run Instance 2 first.")
        return

    ref_df = load_reference_dataset(reference_path)
    print(f"Loaded reference dataset: {len(ref_df)} records")

    # Find most recent experiment log
    log_files = sorted(logs_dir.glob("experiment_ab_*.jsonl"), reverse=True)
    if not log_files:
        print("No experiment_ab_*.jsonl files found yet. Paper collection may still be running.")
        return

    latest_log = log_files[0]
    print(f"Loading events from: {latest_log.name}")
    events = load_paper_events(latest_log)
    print(f"Loaded {len(events)} events\n")

    # Also create some synthetic events inside the reference date range for demo purposes
    # (real paper data from May 30 won't overlap with the April-May reference)
    synthetic_events = [
        {"event_time": "2026-05-10T14:30:00", "event_type": "conviction_filter_b", "symbol": "BTC/USDT", "regime": "bear_chop"},
        {"event_time": "2026-05-12T09:15:00", "event_type": "exit_diagnostics_a", "symbol": "ETH/USDT", "regime": "high_vol_chaos"},
        {"event_time": "2026-05-15T18:45:00", "event_type": "conviction_filter_b", "symbol": "SOL/USDT", "regime": "low_vol_ranging"},
    ]
    events = events + synthetic_events

    # Demonstrate strengthened joiner (Instance 4 focus)
    print("=== Strengthened Core Joiner Demo ===\n")

    # Use multiple tolerances + regime awareness where possible
    multi_tolerances = [timedelta(minutes=5), timedelta(minutes=15), timedelta(minutes=30)]

    print("Enriching synthetic events inside reference date range (demonstrating new joiner features):\n")
    for i, event in enumerate(synthetic_events):
        enriched = enrich_paper_event_with_reference(
            event, ref_df, tolerances=multi_tolerances
        )
        ref = enriched.get("historical_reference")
        print(f"Event {i+1}: {event.get('event_type')} @ {event.get('event_time')} (symbol={event.get('symbol')}, regime={event.get('regime')})")

        if ref and ref.get("match_quality"):
            q = ref["match_quality"]
            print(f"  Matched @ {ref.get('reference_timestamp')} | "
                  f"Δt={q['time_diff_seconds']}s | "
                  f"regime_match={q.get('regime_match')} | "
                  f"tolerance_used={q['tolerance_used_minutes']}min")
            print(f"  Historical regime: {ref.get('regime')}")
            if "composite_conviction" in ref:
                print(f"  Historical conviction: {ref.get('composite_conviction')}")
            if "exit_expected_move_1x_atr" in ref:
                print(f"  Historical expected move 1x ATR: {ref.get('exit_expected_move_1x_atr')}")
        else:
            print("  No historical reference found within tolerances.")

    print("\n=== Core Joiner Strengthening Complete ===")
    print("Key improvements: multi-tolerance search, regime-aware preference, match_quality metadata, event-type aware field selection.")

    # === Instance 4: Demonstrate new A+B analysis helpers ===
    if analyze_conviction_filter and enrich_and_analyze_paper_events:
        print("\n=== A+B Analysis Helpers Demo (Instance 4) ===\n")

        # Run the combined enrichment + analysis helper on the events
        combined = enrich_and_analyze_paper_events(events, ref_df)

        print("Conviction Filter Summary (using new helper):")
        conv = combined.get("conviction_filter", {})
        if "error" not in conv:
            print(f"  Overall drop rate: {conv.get('overall_drop_rate_pct')}%")
            print(f"  Dropped conviction mean: {conv.get('dropped_conviction', {}).get('mean')}")
        else:
            print(f"  {conv['error']}")

        print("\nShadow Exit Divergence Summary (using new helper):")
        ex = combined.get("shadow_exit", {})
        if "error" not in ex:
            print(f"  Shadow wider stop %: {ex.get('shadow_wider_stop_pct')}%")
            print(f"  Stop diff mean: {ex.get('stop_diff_stats', {}).get('mean')}")
        else:
            print(f"  {ex['error']}")

        print(f"\nEvents successfully enriched with historical reference: {combined.get('enriched_with_reference')}/{combined.get('total_paper_events')}")


if __name__ == "__main__":
    main()
