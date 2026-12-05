"""
Lightweight dedicated logger for paper-only diagnostic experiments (A + B and future ones).

This writes to a separate file so we can reliably capture experiment output
even when the main rich observability / paper_rich system has friction or is not fully exercised.
"""

import json
from datetime import datetime, date, timedelta
from pathlib import Path
from typing import Any, Dict, List, Optional

EXPERIMENT_LOG_DIR = Path("logs/experiments")
EXPERIMENT_LOG_DIR.mkdir(parents=True, exist_ok=True)


def _get_daily_log_path(target_date: Optional[date] = None) -> Path:
    """Return the path for a specific day's experiment log file."""
    if target_date is None:
        target_date = date.today()
    filename = f"experiment_ab_{target_date.isoformat()}.jsonl"
    return EXPERIMENT_LOG_DIR / filename


def log_experiment_event(event_type: str, data: Dict[str, Any]) -> None:
    """
    Append a structured event to the dedicated daily experiment log.

    Args:
        event_type: e.g. "exit_diagnostics", "conviction_filter", "decision"
        data: Arbitrary dict of experiment-specific data
    """
    record = {
        "event_time": datetime.utcnow().isoformat(),
        "event_type": event_type,
        **data
    }

    log_path = _get_daily_log_path()

    try:
        with open(log_path, "a") as f:
            f.write(json.dumps(record) + "\n")
    except Exception as e:
        # Never let experiment logging crash the main system
        print(f"[Experiment Logger] Warning: failed to write log: {e}")


def get_experiment_log_path() -> Path:
    """Return the path to today's experiment log file (for backward compatibility)."""
    return _get_daily_log_path()


def read_experiment_logs(
    days: int = 7,
    event_type: Optional[str] = None,
    start_date: Optional[date] = None,
    end_date: Optional[date] = None
) -> List[Dict[str, Any]]:
    """
    Read recent experiment log entries.

    Args:
        days: Number of days back to read (default 7). Ignored if start_date/end_date provided.
        event_type: Optional filter (e.g. "exit_diagnostics_a" or "conviction_filter_b").
        start_date: Optional start date (inclusive).
        end_date: Optional end date (inclusive).

    Returns:
        List of log record dicts (most recent first).
    """
    records: List[Dict[str, Any]] = []

    if start_date is None or end_date is None:
        end = date.today()
        start = end - timedelta(days=days - 1)
    else:
        start = start_date
        end = end_date or date.today()

    current = start
    while current <= end:
        log_path = _get_daily_log_path(current)
        if log_path.exists():
            try:
                with open(log_path, "r") as f:
                    for line in f:
                        line = line.strip()
                        if not line:
                            continue
                        try:
                            record = json.loads(line)
                            if event_type is None or record.get("event_type") == event_type:
                                records.append(record)
                        except json.JSONDecodeError:
                            continue
            except Exception as e:
                print(f"[Experiment Logger] Warning: failed to read {log_path}: {e}")
        current += timedelta(days=1)

    # Sort most recent first
    records.sort(key=lambda r: r.get("event_time", ""), reverse=True)
    return records


def list_experiment_log_files(days: int = 30) -> List[Path]:
    """Return list of existing experiment log files (most recent first)."""
    files = []
    end = date.today()
    start = end - timedelta(days=days - 1)

    current = start
    while current <= end:
        log_path = _get_daily_log_path(current)
        if log_path.exists():
            files.append(log_path)
        current += timedelta(days=1)

    files.sort(reverse=True)
    return files


def summarize_experiment_logs(
    days: int = 7,
    start_date: Optional[date] = None,
    end_date: Optional[date] = None
) -> Dict[str, Any]:
    """
    Produce a quick summary of recent experiment activity.

    Args:
        days: Number of days back to summarize.
        start_date / end_date: Optional explicit date range.

    Returns:
        Dict with overall stats and per-event_type breakdown.
    """
    records = read_experiment_logs(
        days=days,
        start_date=start_date,
        end_date=end_date
    )

    if not records:
        return {
            "total_events": 0,
            "date_range": None,
            "by_event_type": {}
        }

    event_times = [r.get("event_time") for r in records if r.get("event_time")]
    date_range = {
        "earliest": min(event_times) if event_times else None,
        "latest": max(event_times) if event_times else None
    }

    by_type: Dict[str, Dict[str, Any]] = {}

    for record in records:
        etype = record.get("event_type", "unknown")
        if etype not in by_type:
            by_type[etype] = {
                "count": 0,
                "earliest": None,
                "latest": None,
                "extra_stats": {}
            }

        entry = by_type[etype]
        entry["count"] += 1

        etime = record.get("event_time")
        if etime:
            if entry["earliest"] is None or etime < entry["earliest"]:
                entry["earliest"] = etime
            if entry["latest"] is None or etime > entry["latest"]:
                entry["latest"] = etime

        # Type-specific stats
        if etype == "conviction_filter_b":
            dropped = record.get("dropped_count", 0)
            kept = record.get("kept_count", 0)
            entry["extra_stats"]["total_dropped"] = entry["extra_stats"].get("total_dropped", 0) + dropped
            entry["extra_stats"]["total_kept"] = entry["extra_stats"].get("total_kept", 0) + kept

            total = dropped + kept
            if total > 0:
                entry["extra_stats"]["drop_rate"] = round(dropped / total, 3)
                entry["extra_stats"]["keep_rate"] = round(kept / total, 3)

            # Average conviction from samples
            for sample in record.get("dropped_signals", []):
                if "conviction" in sample:
                    if "dropped_convictions" not in entry["extra_stats"]:
                        entry["extra_stats"]["dropped_convictions"] = []
                    entry["extra_stats"]["dropped_convictions"].append(sample["conviction"])

            for sample in record.get("kept_sample", []):
                if "conviction" in sample:
                    if "kept_convictions" not in entry["extra_stats"]:
                        entry["extra_stats"]["kept_convictions"] = []
                    entry["extra_stats"]["kept_convictions"].append(sample["conviction"])

            # Compute averages if we have data
            if entry["extra_stats"].get("dropped_convictions"):
                avg = sum(entry["extra_stats"]["dropped_convictions"]) / len(entry["extra_stats"]["dropped_convictions"])
                entry["extra_stats"]["avg_conviction_dropped"] = round(avg, 3)

            if entry["extra_stats"].get("kept_convictions"):
                avg = sum(entry["extra_stats"]["kept_convictions"]) / len(entry["extra_stats"]["kept_convictions"])
                entry["extra_stats"]["avg_conviction_kept"] = round(avg, 3)

            # Keep samples for reference but limit size
            if "dropped_samples" not in entry["extra_stats"]:
                entry["extra_stats"]["dropped_samples"] = []
            entry["extra_stats"]["dropped_samples"].extend(record.get("dropped_signals", []))

        elif etype == "exit_diagnostics_a":
            real_sl = record.get("real_sl")
            shadow_sl = record.get("shadow_sl")
            real_tp = record.get("real_tp")
            shadow_tp = record.get("shadow_tp")

            if real_sl is not None and shadow_sl is not None:
                diff = shadow_sl - real_sl
                if "stop_differences" not in entry["extra_stats"]:
                    entry["extra_stats"]["stop_differences"] = []
                entry["extra_stats"]["stop_differences"].append(diff)

            if real_tp is not None and shadow_tp is not None:
                diff = shadow_tp - real_tp
                if "tp_differences" not in entry["extra_stats"]:
                    entry["extra_stats"]["tp_differences"] = []
                entry["extra_stats"]["tp_differences"].append(diff)

            # Compute averages
            if entry["extra_stats"].get("stop_differences"):
                diffs = entry["extra_stats"]["stop_differences"]
                avg = sum(diffs) / len(diffs)
                entry["extra_stats"]["avg_stop_difference"] = round(avg, 2)
                entry["extra_stats"]["shadow_wider_stop_count"] = sum(1 for d in diffs if d < 0)  # negative diff = shadow lower = wider for longs
                entry["extra_stats"]["shadow_narrower_stop_count"] = sum(1 for d in diffs if d > 0)

            if entry["extra_stats"].get("tp_differences"):
                diffs = entry["extra_stats"]["tp_differences"]
                avg = sum(diffs) / len(diffs)
                entry["extra_stats"]["avg_tp_difference"] = round(avg, 2)

    # Clean up very large dropped_samples lists
    for etype_data in by_type.values():
        samples = etype_data.get("extra_stats", {}).get("dropped_samples")
        if samples and len(samples) > 50:
            etype_data["extra_stats"]["dropped_samples"] = samples[-50:]

    summary = {
        "total_events": len(records),
        "date_range": date_range,
        "by_event_type": by_type
    }

    return summary
