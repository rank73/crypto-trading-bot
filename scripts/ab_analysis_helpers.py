"""
A+B Analysis Helpers (Instance 4 - Analysis Tooling Track)

Reusable functions focused on Experiment 1 (Shadow Exit Diagnostics + Conviction Filter)
from `experiment_ab_*.jsonl` data.

This module is purely additive and non-interfering with live paper collection.
"""

from typing import List, Dict, Any, Optional
from collections import defaultdict
import statistics
import pandas as pd
from datetime import timedelta


def analyze_conviction_filter(events: List[Dict[str, Any]]) -> Dict[str, Any]:
    """
    Analyze Experiment B (conviction_filter_b) events.

    Returns a summary with drop rates, score distributions, and basic regime breakdowns.
    """
    conv_events = [e for e in events if e.get("event_type") == "conviction_filter_b"]

    if not conv_events:
        return {"error": "No conviction_filter_b events found"}

    total_kept = 0
    total_dropped = 0
    dropped_scores = []
    regime_drops = defaultdict(lambda: {"kept": 0, "dropped": 0})

    for e in conv_events:
        kept = e.get("kept_count", 0)
        dropped = e.get("dropped_count", 0)
        total_kept += kept
        total_dropped += dropped

        for dropped_sig in e.get("dropped_signals", []):
            if isinstance(dropped_sig, dict) and "conviction" in dropped_sig:
                dropped_scores.append(dropped_sig["conviction"])

        regime = e.get("regime") or "unknown"
        regime_drops[regime]["kept"] += kept
        regime_drops[regime]["dropped"] += dropped

    total = total_kept + total_dropped
    drop_rate = (total_dropped / total * 100) if total > 0 else 0.0

    result = {
        "total_events": len(conv_events),
        "total_kept": total_kept,
        "total_dropped": total_dropped,
        "overall_drop_rate_pct": round(drop_rate, 2),
        "dropped_conviction": {
            "count": len(dropped_scores),
            "min": min(dropped_scores) if dropped_scores else None,
            "max": max(dropped_scores) if dropped_scores else None,
            "mean": round(statistics.mean(dropped_scores), 3) if dropped_scores else None,
            "median": round(statistics.median(dropped_scores), 3) if dropped_scores else None,
        },
        "regime_breakdown": {
            reg: {
                "kept": data["kept"],
                "dropped": data["dropped"],
                "drop_rate_pct": round(data["dropped"] / (data["kept"] + data["dropped"]) * 100, 2)
                if (data["kept"] + data["dropped"]) > 0 else 0.0,
            }
            for reg, data in regime_drops.items()
        },
    }

    return result


def analyze_shadow_exit_divergence(events: List[Dict[str, Any]]) -> Dict[str, Any]:
    """
    Analyze Experiment A (exit_diagnostics_a) events.

    Focuses on how often and by how much the shadow differs from real exits.
    """
    exit_events = [e for e in events if e.get("event_type") == "exit_diagnostics_a"]

    if not exit_events:
        return {"error": "No exit_diagnostics_a events found"}

    wider_count = 0
    stop_diffs = []
    regime_counts = defaultdict(int)

    for e in exit_events:
        if e.get("shadow_wider_stop"):
            wider_count += 1

        if "stop_diff" in e and e["stop_diff"] is not None:
            stop_diffs.append(e["stop_diff"])

        regime = e.get("regime", "unknown")
        regime_counts[regime] += 1

    total = len(exit_events)
    wider_pct = (wider_count / total * 100) if total > 0 else 0.0

    result = {
        "total_events": total,
        "shadow_wider_stop_count": wider_count,
        "shadow_wider_stop_pct": round(wider_pct, 2),
        "stop_diff_stats": {
            "count": len(stop_diffs),
            "min": min(stop_diffs) if stop_diffs else None,
            "max": max(stop_diffs) if stop_diffs else None,
            "mean": round(statistics.mean(stop_diffs), 2) if stop_diffs else None,
            "median": round(statistics.median(stop_diffs), 2) if stop_diffs else None,
        } if stop_diffs else {},
        "events_by_regime": dict(regime_counts),
    }

    return result


def enrich_and_analyze_paper_events(
    paper_events: List[Dict[str, Any]],
    ref_df: pd.DataFrame,
    tolerance: timedelta = timedelta(minutes=30),
) -> Dict[str, Any]:
    """
    High-level helper for Instance 4.

    Takes raw paper `experiment_ab` events, joins them with historical reference data,
    then runs both conviction filter and shadow exit analysis on the enriched set.

    Returns a combined summary dict.
    """
    from .compare_reference_to_paper import enrich_paper_event_with_reference

    enriched_events = [
        enrich_paper_event_with_reference(event, ref_df, tolerance=tolerance)
        for event in paper_events
    ]

    conviction_summary = analyze_conviction_filter(enriched_events)
    exit_summary = analyze_shadow_exit_divergence(enriched_events)

    return {
        "conviction_filter": conviction_summary,
        "shadow_exit": exit_summary,
        "total_paper_events": len(enriched_events),
        "enriched_with_reference": sum(1 for e in enriched_events if e.get("historical_reference")),
    }
