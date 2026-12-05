"""Grafana JSON builders for Lookout streams and signal watcher health."""

from __future__ import annotations

import json
import os
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from trading_bot.champion_signals_paths import (
    expected_signals_path,
    load_champion_arm,
    load_champion_status,
)
from trading_bot.soak_prometheus import MetricSample

FRESHNESS_WINDOW_S = 30 * 60


def _utc_now() -> datetime:
    return datetime.now(timezone.utc)


def _parse_ts(raw: Optional[str]) -> Optional[datetime]:
    if not raw:
        return None
    try:
        return datetime.fromisoformat(str(raw).replace("Z", "+00:00"))
    except ValueError:
        return None


def _pid_alive(pid: int) -> bool:
    try:
        os.kill(pid, 0)
        return True
    except OSError:
        return False


def _stream_alive(stream: Dict[str, Any]) -> bool:
    if not stream.get("alive"):
        return False
    pid = stream.get("pid")
    if pid is None:
        return False
    try:
        return _pid_alive(int(pid))
    except (TypeError, ValueError):
        return False


def _regime_label(regime: Any) -> str:
    if isinstance(regime, dict):
        return str(regime.get("regime") or regime.get("hmm_label") or "unknown")
    return str(regime or "unknown")


def _tail_jsonl(path: Path, limit: int) -> List[dict]:
    if not path.exists() or limit <= 0:
        return []
    lines = path.read_text().splitlines()
    rows: List[dict] = []
    for line in lines[-limit:]:
        line = line.strip()
        if not line:
            continue
        try:
            rows.append(json.loads(line))
        except json.JSONDecodeError:
            continue
    return rows


def evaluate_signal_watcher_health(project_root: Path) -> Dict[str, Any]:
    pidfile = project_root / "logs/paper_status/champion_signal_watcher.pid"
    meta_path = project_root / "logs/paper_status/champion_signal_watcher.meta.json"
    human_log = project_root / "logs/paper_status/champion_signals_human.log"

    reasons: List[str] = []
    pid: Optional[int] = None
    if pidfile.exists():
        try:
            pid = int(pidfile.read_text().strip())
        except ValueError:
            reasons.append("pidfile_invalid")
    else:
        reasons.append("pidfile_missing")

    pid_alive = pid is not None and _pid_alive(pid)
    if not pid_alive:
        reasons.append("pid_not_alive")

    meta: Dict[str, Any] = {}
    if meta_path.exists():
        try:
            meta = json.loads(meta_path.read_text())
        except json.JSONDecodeError:
            reasons.append("meta_invalid")

    expected = expected_signals_path(project_root)
    watched_raw = meta.get("watched_file")
    watched = Path(watched_raw) if watched_raw else None
    watched_match = watched is not None and watched.resolve() == expected.resolve()
    if watched is None:
        reasons.append("meta_missing_watched_file")
    elif not watched_match:
        reasons.append(
            f"watched_file_mismatch: meta={watched.name} expected={expected.name}"
        )

    last_signal_age_s: Optional[float] = None
    signals_recent = False
    if expected.exists():
        age = _utc_now().timestamp() - expected.stat().st_mtime
        try:
            last_line = ""
            for line in expected.read_text().splitlines():
                if line.strip():
                    last_line = line
            if last_line:
                rec = json.loads(last_line)
                ts = _parse_ts(rec.get("event_time") or rec.get("timestamp"))
                if ts is not None:
                    last_signal_age_s = (_utc_now() - ts).total_seconds()
                    signals_recent = last_signal_age_s <= FRESHNESS_WINDOW_S
        except (json.JSONDecodeError, OSError):
            pass
        if last_signal_age_s is None and age <= FRESHNESS_WINDOW_S:
            signals_recent = True
            last_signal_age_s = age

    human_log_age_s: Optional[float] = None
    if human_log.exists():
        human_log_age_s = _utc_now().timestamp() - human_log.stat().st_mtime

    status = load_champion_status(project_root)
    soak_active = False
    proc_pid = status.get("process_pid")
    written = _parse_ts(status.get("written_at"))
    if proc_pid is not None and _pid_alive(int(proc_pid)) and written is not None:
        soak_active = (_utc_now() - written).total_seconds() < FRESHNESS_WINDOW_S * 2

    healthy = len(reasons) == 0
    return {
        "healthy": healthy,
        "healthy_value": 1 if healthy else 0,
        "pid": pid,
        "pid_alive": pid_alive,
        "watched_file": str(watched) if watched else None,
        "expected_watched_file": str(expected),
        "watched_file_match": watched_match,
        "last_line_ts": meta.get("last_line_ts"),
        "last_signal_age_seconds": last_signal_age_s,
        "signals_recent": signals_recent,
        "human_log_age_seconds": human_log_age_s,
        "soak_active": soak_active,
        "reasons": reasons,
        "checked_at": _utc_now().isoformat(),
    }


def build_watcher_status_rows(project_root: Path) -> List[dict]:
    health = evaluate_signal_watcher_health(project_root)
    return [
        {
            "healthy": health["healthy_value"],
            "pid": health.get("pid"),
            "pid_alive": 1 if health.get("pid_alive") else 0,
            "watched_file_match": 1 if health.get("watched_file_match") else 0,
            "last_signal_age_min": round((health.get("last_signal_age_seconds") or 0) / 60.0, 1),
            "human_log_age_min": round((health.get("human_log_age_seconds") or 0) / 60.0, 1),
            "signals_recent": 1 if health.get("signals_recent") else 0,
            "expected_file": health.get("expected_watched_file"),
            "watched_file": health.get("watched_file"),
            "reasons": "; ".join(health.get("reasons") or []),
            "checked_at": health.get("checked_at"),
        }
    ]


def build_lookout_streams_rows(project_root: Path) -> List[dict]:
    index_path = project_root / "logs/paper_status/lookout/index.json"
    if not index_path.exists():
        return []
    try:
        index = json.loads(index_path.read_text())
    except json.JSONDecodeError:
        return []

    rows: List[dict] = []
    for name, stream in sorted((index.get("streams") or {}).items()):
        summary = stream.get("summary") or {}
        rows.append(
            {
                "stream": name,
                "pid": stream.get("pid"),
                "alive": 1 if _stream_alive(stream) else 0,
                "mode": stream.get("mode"),
                "updated_at": (stream.get("updated_at") or "")[:19],
                "source": stream.get("source"),
                "summary": json.dumps(summary, default=str)[:200],
            }
        )
    return rows


def build_signals_recent_rows(
    project_root: Path,
    *,
    limit: int = 50,
    since_soak: bool = True,
) -> List[dict]:
    from trading_bot.soak_event_scanner import signal_jsonl_paths

    arm = load_champion_arm(project_root)
    since_dt: Optional[datetime] = None
    if since_soak:
        since_dt = _parse_ts(load_champion_status(project_root).get("soak_started_at"))
        if since_dt is not None and since_dt.tzinfo is None:
            since_dt = since_dt.replace(tzinfo=timezone.utc)

    candidates: List[tuple[datetime, dict]] = []
    for path in reversed(signal_jsonl_paths(project_root, soak_arm=arm)):
        for rec in _tail_jsonl(path, limit * 5):
            ts = _parse_ts(rec.get("event_time") or rec.get("timestamp"))
            if ts is not None and ts.tzinfo is None:
                ts = ts.replace(tzinfo=timezone.utc)
            if since_dt is not None and ts is not None and ts < since_dt:
                continue
            sort_ts = ts or datetime.min.replace(tzinfo=timezone.utc)
            candidates.append((sort_ts, rec))
        if len(candidates) >= limit * 3:
            break

    candidates.sort(key=lambda item: item[0])
    rows: List[dict] = []
    for _, rec in candidates[-limit:]:
        rows.append(
            {
                "event_time": (rec.get("event_time") or rec.get("timestamp") or "")[:19],
                "side": str(rec.get("side", "")).upper(),
                "symbol": rec.get("symbol"),
                "price": rec.get("price"),
                "confidence": rec.get("confidence"),
                "regime": _regime_label(rec.get("regime")),
                "size": rec.get("size"),
                "stop_loss": rec.get("stop_loss"),
                "take_profit": rec.get("take_profit"),
                "strategy": rec.get("strategy_name") or rec.get("strategy"),
                "source": rec.get("source"),
            }
        )
    rows.reverse()
    return rows


def build_inconsistencies_recent_rows(project_root: Path, *, limit: int = 50) -> List[dict]:
    path = project_root / "logs/paper_status/champion_inconsistencies.jsonl"
    rows: List[dict] = []
    for rec in reversed(_tail_jsonl(path, limit)):
        rows.append(
            {
                "logged_at": (rec.get("logged_at") or rec.get("signal_ts") or "")[:19],
                "code": rec.get("code"),
                "severity": rec.get("severity"),
                "regime": rec.get("regime"),
                "side": rec.get("side"),
                "strategy": rec.get("strategy"),
                "confidence": rec.get("confidence"),
                "signal_ts": (rec.get("signal_ts") or "")[:19],
            }
        )
    return rows


def count_lookout_streams_alive(project_root: Path) -> Tuple[int, int]:
    index_path = project_root / "logs/paper_status/lookout/index.json"
    if not index_path.exists():
        return 0, 0
    try:
        index = json.loads(index_path.read_text())
    except json.JSONDecodeError:
        return 0, 0

    streams = index.get("streams") or {}
    alive = sum(1 for stream in streams.values() if _stream_alive(stream))
    return alive, len(streams)


def extract_lookout_metric_samples(
    project_root: Path,
    *,
    arm: str,
    config_path: str,
) -> List[MetricSample]:
    health = evaluate_signal_watcher_health(project_root)
    alive, total = count_lookout_streams_alive(project_root)
    base = {"arm": arm, "config_path": config_path}
    age = health.get("last_signal_age_seconds")
    return [
        MetricSample(
            "champion_signal_watcher_healthy",
            base,
            float(health["healthy_value"]),
        ),
        MetricSample(
            "champion_signal_watcher_signals_recent",
            base,
            1.0 if health.get("signals_recent") else 0.0,
        ),
        MetricSample(
            "champion_signal_watcher_last_signal_age_seconds",
            base,
            float(age if age is not None else -1),
        ),
        MetricSample("lookout_streams_alive", base, float(alive)),
        MetricSample("lookout_streams_total", base, float(total)),
    ]