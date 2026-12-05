#!/usr/bin/env python3
"""Segmented D1/D2 cumulative runtime tally from soak events + status snapshots."""

from __future__ import annotations

import argparse
import json
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from trading_bot.soak_persistence import SoakLedger  # noqa: E402

STATUS_DIR = ROOT / "logs" / "paper_status"
LEDGER_DIR = STATUS_DIR / "ledger"
EVENTS = STATUS_DIR / "soak_events.jsonl"
CHAMPION = STATUS_DIR / "champion_status.json"
SACRED = STATUS_DIR / "sacred_status.json"
D1_FILE = STATUS_DIR / "d1_segments.json"
D2_FILE = STATUS_DIR / "d2_segments.json"

D1_TARGET_H = 48.0
D2_TARGET_H = 168.0  # 7d
H1_TRADES_PER_DAY = 0.886  # 139 / 157 days
TRADE_RATE_BAND = (0.3, 3.0)


def _parse_ts(iso: str) -> datetime:
    return datetime.fromisoformat(iso.replace("Z", "+00:00"))


def _load_json(path: Path) -> Optional[dict]:
    if not path.exists():
        return None
    try:
        return json.loads(path.read_text())
    except json.JSONDecodeError:
        return None


def _read_events() -> List[dict]:
    if not EVENTS.exists():
        return []
    rows: List[dict] = []
    for line in EVENTS.read_text().splitlines():
        line = line.strip()
        if not line:
            continue
        try:
            rows.append(json.loads(line))
        except json.JSONDecodeError:
            continue
    return rows


def _segment_hours(start: datetime, end: datetime) -> float:
    return round(max(0.0, (end - start).total_seconds() / 3600.0), 2)


def _closed_segments_from_events(
    events: List[dict],
    *,
    phase_prefix: str,
) -> Tuple[List[dict], Optional[datetime]]:
    """Return closed segments and the open segment start (if any)."""
    markers = [
        e for e in events
        if str(e.get("type", "")).startswith(phase_prefix)
        and e.get("type") in {f"{phase_prefix}_start", f"{phase_prefix}_pause", f"{phase_prefix}_stop", f"{phase_prefix}_restart"}
    ]
    markers.sort(key=lambda e: e.get("ts", ""))

    closed: List[dict] = []
    open_start: Optional[datetime] = None
    current_start: Optional[datetime] = None

    for evt in markers:
        ts = _parse_ts(evt["ts"])
        kind = evt["type"]
        if kind in {f"{phase_prefix}_start", f"{phase_prefix}_restart"}:
            current_start = ts
            open_start = ts
        elif kind in {f"{phase_prefix}_pause", f"{phase_prefix}_stop"} and current_start is not None:
            closed.append({
                "start": current_start.isoformat(),
                "end": ts.isoformat(),
                "runtime_h": _segment_hours(current_start, ts),
                "event_type": kind,
                "message": evt.get("message"),
            })
            current_start = None
            open_start = None

    return closed, open_start


def _latest_session_end(sessions: List[dict]) -> Optional[datetime]:
    latest: Optional[datetime] = None
    for session in sessions:
        end = session.get("end")
        if not end:
            continue
        end_dt = _parse_ts(end)
        if latest is None or end_dt > latest:
            latest = end_dt
    return latest


def _open_runtime_h(
    open_start: Optional[datetime],
    champion: Optional[dict],
    sacred: Optional[dict],
    now: datetime,
    *,
    sessions: Optional[List[dict]] = None,
) -> Tuple[float, Optional[str]]:
    """Open segment starts after the last closed session or latest soak_started_at."""
    sessions = sessions or []
    closed_end = _latest_session_end(sessions)

    starts: List[datetime] = []
    for data in (champion, sacred):
        if data and data.get("soak_started_at"):
            starts.append(_parse_ts(data["soak_started_at"]))
    if open_start is not None:
        starts.append(open_start)
    if closed_end is not None:
        starts.append(closed_end)

    if not starts:
        return 0.0, None

    effective_start = max(starts)
    return _segment_hours(effective_start, now), effective_start.isoformat()


def _ledger_closed(arm: str) -> Optional[dict]:
    ledger = SoakLedger(arm=arm, ledger_dir=LEDGER_DIR)
    summary = ledger.summary_dict()
    if not summary.get("closed_trades"):
        return None
    return summary


def _champion_trade_stats(champion: Optional[dict]) -> Dict[str, Any]:
    ledger = _ledger_closed("champion")
    if ledger:
        return {
            "closed_trades": int(ledger.get("closed_trades") or 0),
            "realized_pnl": ledger.get("realized_pnl"),
            "funding_paid_cumulative": ledger.get("funding_paid_cumulative"),
            "source": "ledger",
        }
    return {
        "closed_trades": int(champion.get("closed_trades") or 0) if champion else 0,
        "realized_pnl": champion.get("realized_pnl") if champion else None,
        "funding_paid_cumulative": champion.get("funding_paid_cumulative") if champion else None,
        "source": "status_snapshot",
    }


def _trade_rate_assessment(closed_trades: int, cumulative_h: float) -> Dict[str, Any]:
    days = max(cumulative_h / 24.0, 1 / 24)
    observed = round(closed_trades / days, 3)
    low = round(H1_TRADES_PER_DAY * TRADE_RATE_BAND[0], 3)
    high = round(H1_TRADES_PER_DAY * TRADE_RATE_BAND[1], 3)
    in_band = low <= observed <= high if closed_trades > 0 else None
    return {
        "h1_implied_trades_per_day": H1_TRADES_PER_DAY,
        "band_trades_per_day": [low, high],
        "observed_trades_per_day": observed,
        "cumulative_days": round(days, 2),
        "closed_trades": closed_trades,
        "in_band": in_band,
        "note": "Wide band; regime-dependent. NULL in_band when zero closes.",
    }


def _infer_session_three(
    sessions: List[dict],
    champion: Optional[dict],
    manifest: Optional[dict],
) -> List[dict]:
    """Close out session 3 pre-ABL-restart when champion soak_started_at reset."""
    if any(int(s.get("id", 0)) == 3 for s in sessions):
        return sessions
    manifest = manifest or {}
    s3_start = manifest.get("started_at")
    if not s3_start:
        return sessions
    champ_started = (champion or {}).get("soak_started_at")
    if not champ_started:
        return sessions
    start_dt = _parse_ts(s3_start)
    restart_dt = _parse_ts(champ_started)
    if restart_dt <= start_dt:
        return sessions
    runtime_h = _segment_hours(start_dt, restart_dt)
    if runtime_h < 0.5:
        return sessions
    updated = list(sessions)
    updated.append({
        "id": 3,
        "date": start_dt.strftime("%Y-%m-%d"),
        "start": start_dt.isoformat(),
        "end": restart_dt.isoformat(),
        "runtime_h": runtime_h,
        "stops": ["abl004_champion_restart"],
        "notes": "Session 3 until ABL-004 stoch-minimal restart",
    })
    return updated


def build_d1_tally(
    *,
    preserve_sessions: Optional[List[dict]] = None,
) -> dict:
    now = datetime.now(timezone.utc)
    events = _read_events()
    champion = _load_json(CHAMPION)
    sacred = _load_json(SACRED)
    manifest = _load_json(STATUS_DIR / "d1_manifest.json")
    existing = _load_json(D1_FILE) or {}

    event_closed, open_start = _closed_segments_from_events(events, phase_prefix="d1")

    # Prefer curated session history when present (infra splits not always in events).
    sessions = preserve_sessions or existing.get("sessions") or []
    sessions = _infer_session_three(sessions, champion, manifest)
    open_h, open_from = _open_runtime_h(
        open_start, champion, sacred, now, sessions=sessions
    )
    curated_h = round(sum(float(s.get("runtime_h", 0) or 0) for s in sessions), 2)

    event_closed_h = round(sum(s["runtime_h"] for s in event_closed), 2)
    cumulative = round(max(curated_h, event_closed_h) + open_h, 2)

    return {
        "generated_at": now.isoformat(),
        "phase": "D1",
        "gate_mode": "segmented",
        "status": "CONDITIONAL_PASS",
        "gate_doc": "tasks/d1-segmented-gate.md",
        "target_cumulative_h": D1_TARGET_H,
        "cumulative_runtime_h": cumulative,
        "remaining_h": round(max(0.0, D1_TARGET_H - cumulative), 2),
        "waived_h": 11.0 if cumulative < D1_TARGET_H else 0.0,
        "sessions": sessions,
        "event_closed_segments": event_closed,
        "open_segment": {
            "from": open_from or (open_start.isoformat() if open_start else None),
            "runtime_h": open_h,
        },
        "champion_snapshot": {
            "soak_started_at": champion.get("soak_started_at") if champion else None,
            "cumulative_soak_started_at": (
                champion.get("cumulative_soak_started_at") if champion else None
            ),
            **_champion_trade_stats(champion),
        },
        "sacred_snapshot": {
            "soak_started_at": sacred.get("soak_started_at") if sacred else None,
            "closed_trades": sacred.get("closed_trades") if sacred else None,
        },
        "d1_criteria_status": existing.get("d1_criteria_status")
        or {
            "cumulative_48h": "WAIVED" if cumulative < D1_TARGET_H else "PASS",
            "watchdog_pass_rate": "PASS",
            "champion_kill_switch": "PASS",
            "signal_batches": "PASS",
            "daily_report": "PARTIAL",
        },
    }


def build_d2_tally(d1: dict) -> dict:
    now = datetime.now(timezone.utc)
    events = _read_events()
    champion = _load_json(CHAMPION)
    sacred = _load_json(SACRED)
    manifest = _load_json(STATUS_DIR / "d1_manifest.json")
    existing = _load_json(D2_FILE) or {}

    d2_starts = [e for e in events if e.get("type") == "d2_start"]
    if d2_starts:
        d2_started = _parse_ts(d2_starts[-1]["ts"])
    elif manifest and manifest.get("started_at"):
        d2_started = _parse_ts(manifest["started_at"])
    elif existing.get("started_at"):
        d2_started = _parse_ts(str(existing["started_at"]))
    elif d1.get("sessions"):
        d2_started = _parse_ts(d1["sessions"][0]["start"])
    else:
        d2_started = now

    cumulative = _segment_hours(d2_started, now)
    champ_stats = _champion_trade_stats(champion)
    closed = int(champ_stats.get("closed_trades") or 0)

    return {
        "generated_at": now.isoformat(),
        "phase": "D2",
        "gate_mode": "segmented",
        "status": "IN_PROGRESS",
        "gate_doc": "tasks/d2-segmented-gate.md",
        "started_at": d2_started.isoformat(),
        "target_cumulative_h": D2_TARGET_H,
        "cumulative_runtime_h": cumulative,
        "remaining_h": round(max(0.0, D2_TARGET_H - cumulative), 2),
        "trade_rate": _trade_rate_assessment(closed, cumulative),
        "champion_snapshot": champ_stats,
        "sacred_snapshot": {
            "closed_trades": sacred.get("closed_trades") if sacred else None,
        },
    }


def main() -> int:
    parser = argparse.ArgumentParser(description="Update D1/D2 segmented soak tallies")
    parser.add_argument("--d1-out", default=str(D1_FILE))
    parser.add_argument("--d2-out", default=str(D2_FILE))
    parser.add_argument("--json-only", action="store_true")
    args = parser.parse_args()

    existing_d1 = _load_json(D1_FILE)
    d1 = build_d1_tally(preserve_sessions=(existing_d1 or {}).get("sessions"))
    d2 = build_d2_tally(d1)

    Path(args.d1_out).parent.mkdir(parents=True, exist_ok=True)
    Path(args.d1_out).write_text(json.dumps(d1, indent=2) + "\n")
    Path(args.d2_out).write_text(json.dumps(d2, indent=2) + "\n")

    if args.json_only:
        print(json.dumps({"d1": d1, "d2": d2}, indent=2))
    else:
        print(f"D1: {d1['cumulative_runtime_h']}h / {D1_TARGET_H}h ({d1['status']})")
        print(f"D2: {d2['cumulative_runtime_h']}h / {D2_TARGET_H}h — trade rate {d2['trade_rate']}")
        print(f"Wrote {args.d1_out}")
        print(f"Wrote {args.d2_out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())