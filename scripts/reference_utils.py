"""
Instance 2 - Lightweight Reference Data Utilities

Purpose:
- Make the historical Batch 2 reference dataset easy to load and query.
- Provide simple helpers for joining with live paper experiment data.
- Owned and maintained from the Instance 2 (historical reference) perspective.

This is intentionally lightweight and focused on the reference data.
Heavier analysis tooling lives in Instance 4's charter.

Usage:
    from scripts.reference_utils import load_reference, get_context_near_time, enrich_events_with_reference
"""

from pathlib import Path
from typing import Optional, List, Dict, Any
import pandas as pd
import numpy as np
from datetime import datetime, timedelta


REFERENCE_DIR = Path(__file__).resolve().parents[1] / "data" / "shadow_reference"
DEFAULT_REFERENCE_FILE = REFERENCE_DIR / "batch2_historical_reference_2026-04-20_to_2026-05-17.parquet"


def load_reference(path: Optional[Path] = None) -> pd.DataFrame:
    """
    Load the historical Batch 2 reference dataset.

    Args:
        path: Optional path to a specific Parquet or JSONL file.
              Defaults to the main generated reference.

    Returns:
        DataFrame with timestamp as datetime index (sorted).
    """
    if path is None:
        path = DEFAULT_REFERENCE_FILE

    if not path.exists():
        raise FileNotFoundError(f"Reference dataset not found at {path}")

    if path.suffix == ".parquet":
        df = pd.read_parquet(path)
    elif path.suffix in (".jsonl", ".json"):
        df = pd.read_json(path, lines=True)
    else:
        raise ValueError(f"Unsupported file type: {path.suffix}")

    if "timestamp" in df.columns:
        df["timestamp"] = pd.to_datetime(df["timestamp"])
        df = df.set_index("timestamp").sort_index()

    return df


def get_context_near_time(
    ref_df: pd.DataFrame,
    target_time: datetime,
    tolerance: timedelta = timedelta(minutes=30),
    preferred_regime: Optional[str] = None,
) -> Optional[Dict[str, Any]]:
    """
    Find the nearest reference row within a time tolerance.

    Enhanced for better alignment:
    - Supports optional regime preference (prefers same-regime matches when available).
    - Returns match quality metadata.

    Returns the row as a dict (with 'timestamp' as a key) plus '_match_quality',
    or None if no match within tolerance.
    """
    if ref_df.empty:
        return None

    if not isinstance(ref_df.index, pd.DatetimeIndex):
        ref_df = ref_df.set_index("timestamp")

    target = pd.to_datetime(target_time)
    # Robust absolute time difference (works reliably across pandas versions)
    time_diffs = pd.Series(ref_df.index - target).abs().values
    time_diffs = pd.to_timedelta(time_diffs)
    valid = time_diffs <= tolerance

    if not valid.any():
        return None

    candidates = ref_df[valid].copy()
    candidates["_time_diff"] = time_diffs[valid]

    if preferred_regime and "regime" in candidates.columns:
        same_regime = candidates["regime"] == preferred_regime
        if same_regime.any():
            candidates = candidates[same_regime]

    nearest_idx = candidates["_time_diff"].idxmin()
    row = ref_df.loc[nearest_idx].to_dict()
    row["timestamp"] = nearest_idx

    # Attach lightweight match quality info
    row["_match_quality"] = {
        "time_diff_seconds": round(candidates.loc[nearest_idx, "_time_diff"].total_seconds(), 1),
        "regime_match": bool(row.get("regime") == preferred_regime) if preferred_regime else None,
        "tolerance_minutes": tolerance.total_seconds() / 60,
    }

    return row


def enrich_events_with_reference(
    events: List[Dict[str, Any]],
    ref_df: Optional[pd.DataFrame] = None,
    tolerance: timedelta = timedelta(minutes=30),
    preferred_regime_key: str = "regime",
) -> List[Dict[str, Any]]:
    """
    Enrich a list of paper experiment events with the nearest historical reference context.

    Enhanced version with:
    - Regime preference support (uses event's regime if present for better matches)
    - Match quality metadata included in the enriched output

    This is the recommended lightweight enrichment path for analysis.

    Args:
        events: List of dicts from experiment_ab_*.jsonl
        ref_df: Pre-loaded reference DataFrame (optional)
        tolerance: Maximum time difference to consider a match
        preferred_regime_key: Key in the event dict to use for regime preference

    Returns:
        Same list of events, with an added "historical_reference" key on each
        (which now also contains "_match_quality").
    """
    if ref_df is None:
        ref_df = load_reference()

    enriched = []
    for event in events:
        event_time = pd.to_datetime(event.get("event_time"))

        # Try to get a preferred regime from the event for better alignment
        pref_regime = event.get(preferred_regime_key) or event.get("regime")

        ref_row = get_context_near_time(ref_df, event_time, tolerance, preferred_regime=pref_regime)

        new_event = event.copy()
        if ref_row:
            hist_ref = {
                "matched_timestamp": ref_row.get("timestamp"),
                "regime": ref_row.get("regime"),
                "composite_conviction": ref_row.get("composite_conviction"),
                "liquidation_risk_proxy": ref_row.get("market_liquidation_risk_proxy"),
                "expected_move_1x": ref_row.get("exit_expected_move_1x_atr"),
                "atr_vol_state": ref_row.get("market_atr_vol_state"),
                "_match_quality": ref_row.get("_match_quality"),
            }
            new_event["historical_reference"] = hist_ref
        else:
            new_event["historical_reference"] = None

        enriched.append(new_event)

    return enriched


def get_baseline_stats(ref_df: Optional[pd.DataFrame] = None) -> Dict[str, Any]:
    """
    Return a simple dict of baseline statistics from the reference data.
    Useful for quick context during analysis.
    """
    if ref_df is None:
        ref_df = load_reference()

    stats = {
        "total_records": len(ref_df),
        "date_range": [str(ref_df.index.min()), str(ref_df.index.max())],
        "regime_distribution": ref_df["regime"].value_counts().to_dict(),
        "composite_conviction": {
            "mean": float(ref_df["composite_conviction"].mean()),
            "median": float(ref_df["composite_conviction"].median()),
            "std": float(ref_df["composite_conviction"].std()),
            "min": float(ref_df["composite_conviction"].min()),
            "max": float(ref_df["composite_conviction"].max()),
        },
        "liquidation_risk_proxy": {
            "mean": float(ref_df["market_liquidation_risk_proxy"].mean()),
            "median": float(ref_df["market_liquidation_risk_proxy"].median()),
            "max": float(ref_df["market_liquidation_risk_proxy"].max()),
        },
    }
    return stats


def compare_paper_to_baseline(
    enriched_events: List[Dict[str, Any]],
    ref_df: Optional[pd.DataFrame] = None,
) -> Dict[str, Any]:
    """
    Produce lightweight comparisons between enriched paper events and the historical baseline.

    Returns per-regime and overall stats comparing paper conviction / shadow fields
    against the reference dataset distributions.
    """
    if ref_df is None:
        ref_df = load_reference()

    baseline = get_baseline_stats(ref_df)

    paper_convictions = []
    paper_liquidation = []

    for ev in enriched_events:
        hist = ev.get("historical_reference") or {}
        if hist and hist.get("composite_conviction") is not None:
            paper_convictions.append(hist["composite_conviction"])
        if hist and hist.get("liquidation_risk_proxy") is not None:
            paper_liquidation.append(hist["liquidation_risk_proxy"])

    comparison = {
        "paper_event_count": len(enriched_events),
        "paper_with_historical_match": len(paper_convictions),
        "baseline": baseline,
        "paper_composite_conviction": {
            "mean": float(np.mean(paper_convictions)) if paper_convictions else None,
            "median": float(np.median(paper_convictions)) if paper_convictions else None,
            "count": len(paper_convictions),
        },
        "paper_liquidation_risk_proxy": {
            "mean": float(np.mean(paper_liquidation)) if paper_liquidation else None,
            "median": float(np.median(paper_liquidation)) if paper_liquidation else None,
            "count": len(paper_liquidation),
        },
    }

    return comparison


if __name__ == "__main__":
    # Quick self-test / demo
    print("Loading reference data...")
    df = load_reference()
    print(f"Loaded {len(df)} records")
    print("Baseline stats:")
    stats = get_baseline_stats(df)
    print(stats)
