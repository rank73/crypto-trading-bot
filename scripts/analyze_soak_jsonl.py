#!/usr/bin/env python3
"""D2.3 rich observability health check for live paper soak jsonl."""

from __future__ import annotations

import argparse
import json
import re
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_JSONL_DIR = ROOT / "logs" / "paper_rich"
CHAMPION_STATUS = ROOT / "logs" / "paper_status" / "champion_status.json"
VOTE_RE = re.compile(r"long=([0-9.]+).*short=([0-9.]+)")


def _parse_ts(iso: str) -> datetime:
    return datetime.fromisoformat(iso.replace("Z", "+00:00"))


def _load_since_from_status() -> Optional[str]:
    if not CHAMPION_STATUS.exists():
        return None
    try:
        data = json.loads(CHAMPION_STATUS.read_text())
    except json.JSONDecodeError:
        return None
    return data.get("soak_started_at")


def _vote_weights(strategy_name: str) -> Optional[tuple]:
    m = VOTE_RE.search(strategy_name or "")
    if not m:
        return None
    return float(m.group(1)), float(m.group(2))


def analyze_jsonl(
    path: Path,
    *,
    since: Optional[str] = None,
) -> Dict[str, Any]:
    since_dt = _parse_ts(since) if since else None
    total_lines = 0
    kept = 0
    regimes: Counter = Counter()
    sides: Counter = Counter()
    symbols: Counter = Counter()
    long_weights: List[float] = []
    short_weights: List[float] = []
    confidences: List[float] = []
    first_ts: Optional[str] = None
    last_ts: Optional[str] = None

    with path.open() as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            total_lines += 1
            try:
                rec = json.loads(line)
            except json.JSONDecodeError:
                continue
            ts = rec.get("event_time") or rec.get("timestamp")
            if not ts:
                continue
            if since_dt and _parse_ts(ts) < since_dt:
                continue
            kept += 1
            first_ts = first_ts or ts
            last_ts = ts
            regime_raw = rec.get("regime")
            if isinstance(regime_raw, dict):
                regimes[regime_raw.get("regime", "unknown")] += 1
            else:
                regimes[str(regime_raw or "unknown")] += 1
            sides[rec.get("side", "?")] += 1
            symbols[rec.get("symbol", "?")] += 1
            conf = rec.get("confidence")
            if conf is not None:
                confidences.append(float(conf))
            weights = _vote_weights(str(rec.get("strategy_name", "")))
            if weights:
                long_weights.append(weights[0])
                short_weights.append(weights[1])

    hours = 0.0
    if first_ts and last_ts and kept > 1:
        hours = max(
            (_parse_ts(last_ts) - _parse_ts(first_ts)).total_seconds() / 3600.0,
            1 / 60,
        )

    return {
        "path": str(path),
        "since": since,
        "total_lines": total_lines,
        "records_analyzed": kept,
        "window_hours": round(hours, 2),
        "signals_per_hour": round(kept / hours, 2) if hours else 0.0,
        "first_event": first_ts,
        "last_event": last_ts,
        "regimes": dict(regimes.most_common()),
        "sides": dict(sides),
        "symbols": dict(symbols.most_common(10)),
        "confidence_mean": round(sum(confidences) / len(confidences), 3) if confidences else None,
        "vote_long_max": max(long_weights) if long_weights else None,
        "vote_long_mean": round(sum(long_weights) / len(long_weights), 2) if long_weights else None,
        "vote_short_max": max(short_weights) if short_weights else None,
        "abl004_proxy": (
            "LIKELY_STOCH_ONLY"
            if long_weights and max(long_weights) <= 12
            else "LEGACY_MULTI" if long_weights and max(long_weights) >= 13
            else "UNKNOWN"
        ),
    }


def _format_md(report: Dict[str, Any]) -> str:
    lines = [
        f"# Soak JSONL Health — {Path(report['path']).name}",
        "",
        f"Generated: {datetime.now(timezone.utc).isoformat()}",
        f"Since filter: `{report.get('since') or 'none (full file)'}`",
        "",
        "## Volume",
        f"- Total lines in file: {report['total_lines']}",
        f"- Records analyzed: {report['records_analyzed']}",
        f"- Window: {report.get('window_hours')}h",
        f"- Signals/hour: {report.get('signals_per_hour')}",
        f"- First: {report.get('first_event')}",
        f"- Last: {report.get('last_event')}",
        "",
        "## ABL-004 proxy (vote weights)",
        f"- Long vote max: {report.get('vote_long_max')} (legacy 5-strat ~14–15; stoch-only ~≤12)",
        f"- Long vote mean: {report.get('vote_long_mean')}",
        f"- Assessment: **{report.get('abl004_proxy')}**",
        "",
        "## Regime distribution",
    ]
    for regime, count in (report.get("regimes") or {}).items():
        lines.append(f"- {regime}: {count}")
    lines.extend([
        "",
        "## Sides",
    ])
    for side, count in (report.get("sides") or {}).items():
        lines.append(f"- {side}: {count}")
    if report.get("confidence_mean") is not None:
        lines.extend(["", f"## Confidence mean: {report['confidence_mean']}"])
    return "\n".join(lines) + "\n"


def main() -> int:
    parser = argparse.ArgumentParser(description="Soak rich jsonl health check")
    parser.add_argument(
        "--jsonl",
        default=None,
        help="Path to paper_signals_YYYYMMDD.jsonl (default: today)",
    )
    parser.add_argument(
        "--since",
        default=None,
        help="ISO timestamp; default champion soak_started_at",
    )
    parser.add_argument(
        "--out",
        default=str(ROOT / "logs" / "simplification" / "soak_jsonl_health.md"),
    )
    parser.add_argument("--json-only", action="store_true")
    args = parser.parse_args()

    if args.jsonl:
        path = Path(args.jsonl)
    else:
        date_str = datetime.now(timezone.utc).strftime("%Y%m%d")
        path = DEFAULT_JSONL_DIR / f"paper_signals_{date_str}.jsonl"

    if not path.exists():
        print(f"ERROR: jsonl not found: {path}")
        return 1

    since = args.since or _load_since_from_status()
    report = analyze_jsonl(path, since=since)
    md = _format_md(report)

    if args.json_only:
        print(json.dumps(report, indent=2))
    else:
        print(md)

    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(md)
    print(f"Wrote {out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())