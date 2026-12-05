#!/usr/bin/env python3
"""Lookout per-stream worker — tails or polls a source and maintains queryable state.

Each stream runs as its own process, writes:
  logs/paper_status/lookout/<name>.json   — rolling live state
  logs/paper_status/lookout/<name>.log    — stream activity log
and updates the central index at logs/paper_status/lookout/index.json.

Modes:
  jsonl_tail  — follow a JSONL file, parse records, track counts + recent events
  json_poll   — poll a JSON status file on an interval
  log_tail    — follow a text log with pattern-based event extraction
  cmd_loop    — run a shell command on an interval, capture stdout
"""

from __future__ import annotations

import argparse
import fcntl
import json
import os
import re
import subprocess
import sys
import time
from collections import Counter, deque
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable, Deque, Dict, List, Optional, Tuple

ROOT = Path(__file__).resolve().parents[1]
LOOKOUT_DIR = ROOT / "logs" / "paper_status" / "lookout"
INDEX_FILE = LOOKOUT_DIR / "index.json"

DEFAULT_RECENT = 30
DEFAULT_POLL_S = 30.0


def _utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _log(msg: str, log_path: Path) -> None:
    line = f"{_utc_now()} {msg}\n"
    log_path.parent.mkdir(parents=True, exist_ok=True)
    with log_path.open("a") as f:
        f.write(line)


def _load_index() -> Dict[str, Any]:
    if not INDEX_FILE.exists():
        return {"updated_at": None, "instance": "Lookout", "streams": {}}
    try:
        data = json.loads(INDEX_FILE.read_text())
    except json.JSONDecodeError:
        return {"updated_at": None, "instance": "Lookout", "streams": {}}
    # migrate legacy key
    if "overseers" in data and "streams" not in data:
        data["streams"] = data.pop("overseers")
    data.setdefault("instance", "Lookout")
    data.setdefault("streams", {})
    return data


def _save_index_locked(index: Dict[str, Any], lock_f) -> None:
    index["updated_at"] = _utc_now()
    index.setdefault("instance", "Lookout")
    tmp = INDEX_FILE.with_suffix(".tmp")
    tmp.write_text(json.dumps(index, indent=2))
    tmp.replace(INDEX_FILE)


def _update_index_entry(name: str, state: Dict[str, Any], pid: int) -> None:
    LOOKOUT_DIR.mkdir(parents=True, exist_ok=True)
    lock_path = LOOKOUT_DIR / "index.lock"
    with lock_path.open("w") as lock_f:
        fcntl.flock(lock_f.fileno(), fcntl.LOCK_EX)
        index = _load_index()
        streams = index.setdefault("streams", {})
        streams[name] = {
            "pid": pid,
            "mode": state.get("mode"),
            "source": state.get("source"),
            "started_at": state.get("started_at"),
            "updated_at": state.get("updated_at"),
            "alive": True,
            "summary": state.get("summary", {}),
            "alerts": state.get("alerts", [])[-5:],
            "state_file": str(LOOKOUT_DIR / f"{name}.json"),
            "log_file": str(LOOKOUT_DIR / f"{name}.log"),
        }
        _save_index_locked(index, lock_f)
        fcntl.flock(lock_f.fileno(), fcntl.LOCK_UN)


def _write_state(name: str, state: Dict[str, Any], pid: int) -> None:
    state["updated_at"] = _utc_now()
    state["pid"] = pid
    LOOKOUT_DIR.mkdir(parents=True, exist_ok=True)
    path = LOOKOUT_DIR / f"{name}.json"
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(state, indent=2))
    tmp.replace(path)
    _update_index_entry(name, state, pid)


SOAK_PATTERNS: List[Tuple[str, str, re.Pattern[str]]] = [
    ("signal", "info", re.compile(r"Aggregated signals after voting: (\d+)")),
    ("selector", "info", re.compile(r"\[SelectorWiring\] HMM label=(\d+) -> regime=(\S+)")),
    ("weights", "info", re.compile(r"bear_chop ens weights: (\{.+?\})")),
    ("error", "error", re.compile(r" - ERROR - (.+)")),
    ("critical", "halt", re.compile(r" - CRITICAL - (.+)")),
    ("daily_loss", "halt", re.compile(r"DAILY LOSS CIRCUIT BREAKER")),
    ("entry", "info", re.compile(r"Entry (?:opened|attempted|filled).+", re.I)),
    ("exit", "info", re.compile(r"Exit (?:triggered|filled|closed).+", re.I)),
    ("reject", "warn", re.compile(r"reject(?:ed|ion).+", re.I)),
    ("heartbeat", "warn", re.compile(r"HEARTBEAT TIMEOUT")),
]

WATCHDOG_PATTERNS: List[Tuple[str, str, re.Pattern[str]]] = [
    ("halt", "halt", re.compile(r"HALT:", re.I)),
    ("alert", "warn", re.compile(r"ALERT:", re.I)),
    ("ok", "info", re.compile(r"OK:|PASS|exit=0")),
    ("fail", "error", re.compile(r"FAIL|exit=[1-9]")),
    ("stale", "warn", re.compile(r"stale|max.age", re.I)),
]


def _match_patterns(
    line: str, patterns: List[Tuple[str, str, re.Pattern[str]]]
) -> List[Dict[str, Any]]:
    hits: List[Dict[str, Any]] = []
    for event_type, severity, pat in patterns:
        m = pat.search(line)
        if m:
            hits.append(
                {
                    "type": event_type,
                    "severity": severity,
                    "line": line.strip()[:500],
                    "groups": list(m.groups()),
                    "ts": _utc_now(),
                }
            )
    return hits


def _tail_from(path: Path, offset: int) -> Tuple[List[str], int]:
    if not path.exists():
        return [], offset
    size = path.stat().st_size
    if size < offset:
        offset = 0
    with path.open("r", errors="replace") as f:
        f.seek(offset)
        lines = f.readlines()
        new_offset = f.tell()
    return lines, new_offset


def _jsonl_handler(
    line: str,
    counters: Counter,
    recent: Deque[Dict[str, Any]],
    *,
    type_key: str = "type",
    severity_key: str = "severity",
) -> None:
    line = line.strip()
    if not line:
        return
    try:
        rec = json.loads(line)
    except json.JSONDecodeError:
        counters["parse_error"] += 1
        return
    etype = str(rec.get(type_key) or rec.get("rule") or "record")
    counters[etype] += 1
    sev = rec.get(severity_key) or rec.get("severity")
    if sev in ("halt", "error", "critical"):
        counters[f"sev_{sev}"] += 1
    recent.append(
        {
            "ts": rec.get("ts") or _utc_now(),
            "type": etype,
            "severity": sev,
            "message": str(rec.get("message") or rec.get("line") or rec)[:300],
            "raw": {k: v for k, v in rec.items() if k not in ("message", "line")},
        }
    )


def _run_jsonl_tail(
    name: str,
    source: Path,
    state: Dict[str, Any],
    log_path: Path,
    pid: int,
    *,
    poll_s: float,
    type_key: str = "type",
) -> None:
    offset = state.get("offset", 0)
    backfill_complete = bool(state.get("backfill_complete", False))
    if source.exists() and offset == 0 and backfill_complete:
        offset = source.stat().st_size

    counters: Counter = Counter(state.get("counters", {}))
    recent: Deque[Dict[str, Any]] = deque(state.get("recent", []), maxlen=DEFAULT_RECENT)

    while True:
        lines, offset = _tail_from(source, offset)
        for line in lines:
            _jsonl_handler(line, counters, recent, type_key=type_key)

        if lines and not backfill_complete:
            backfill_complete = True
            _log(f"backfill complete for {source.name} ({len(lines)} lines)", log_path)

        alerts = [r for r in recent if r.get("severity") in ("halt", "error", "critical")]
        state.update(
            {
                "offset": offset,
                "backfill_complete": backfill_complete,
                "counters": dict(counters),
                "recent": list(recent),
                "alerts": alerts[-10:],
                "summary": {
                    "total_events": sum(counters.values()),
                    "by_type": dict(counters.most_common(10)),
                    "alert_count": len(alerts),
                    "last_event": recent[-1] if recent else None,
                    "backfill_complete": backfill_complete,
                },
            }
        )
        _write_state(name, state, pid)
        if lines:
            _log(f"ingested {len(lines)} lines from {source.name}", log_path)
        time.sleep(poll_s)


def _run_json_poll(
    name: str,
    source: Path,
    state: Dict[str, Any],
    log_path: Path,
    pid: int,
    *,
    poll_s: float,
    extract_fn: Callable[[dict], Dict[str, Any]],
) -> None:
    while True:
        summary: Dict[str, Any] = {"stale": True}
        if source.exists():
            try:
                raw = json.loads(source.read_text())
                summary = extract_fn(raw)
                summary["stale"] = False
                summary["written_at"] = raw.get("written_at")
            except json.JSONDecodeError as exc:
                summary = {"stale": True, "parse_error": str(exc)}

        state.update(
            {
                "raw_snapshot": summary,
                "summary": summary,
                "alerts": _status_alerts(summary),
            }
        )
        _write_state(name, state, pid)
        _log(f"polled {source.name}: {json.dumps(summary, default=str)[:200]}", log_path)
        time.sleep(poll_s)


def _status_alerts(summary: Dict[str, Any]) -> List[Dict[str, Any]]:
    alerts: List[Dict[str, Any]] = []
    if summary.get("stale"):
        alerts.append({"severity": "warn", "message": "status file stale or missing"})
    if summary.get("kill_switch_active"):
        alerts.append({"severity": "halt", "message": "kill switch active"})
    if summary.get("daily_loss_triggered"):
        alerts.append({"severity": "halt", "message": "daily loss triggered"})
    open_pos = summary.get("open_positions") or 0
    if open_pos >= 4:
        alerts.append(
            {"severity": "warn", "message": f"position stack: {open_pos} open"}
        )
    if summary.get("ledger_status_drift"):
        alerts.append({"severity": "warn", "message": "ledger/status drift detected"})
    return alerts


def _extract_champion_status(raw: dict) -> Dict[str, Any]:
    metrics = raw.get("metrics") or {}
    return {
        "arm": raw.get("arm"),
        "process_pid": raw.get("process_pid"),
        "soak_started_at": raw.get("soak_started_at"),
        "iteration_count": raw.get("iteration_count"),
        "open_positions": raw.get("open_positions"),
        "closed_trades": raw.get("closed_trades"),
        "realized_pnl": raw.get("realized_pnl"),
        "unrealized_pnl": raw.get("unrealized_pnl"),
        "total_balance": raw.get("total_balance"),
        "drawdown_pct": raw.get("drawdown_pct"),
        "kill_switch_active": raw.get("kill_switch_active"),
        "daily_loss_triggered": raw.get("daily_loss_triggered"),
        "enable_regime_selector": raw.get("enable_regime_selector"),
        "max_hold_hours": raw.get("max_hold_hours"),
        "regime_max_hold_hours": raw.get("regime_max_hold_hours"),
        "selector_last_config": raw.get("selector_last_config"),
        "open_by_regime": raw.get("open_by_regime"),
        "ledger_status_drift": raw.get("ledger_status_drift"),
        "signals_in": metrics.get("signals_in"),
        "entries_opened": metrics.get("entries_opened"),
        "rejections_total": metrics.get("rejections_total"),
        "loop_errors": metrics.get("loop_errors"),
        "open_positions_detail": raw.get("open_positions_detail"),
    }


def _extract_ledger_summary(raw: dict) -> Dict[str, Any]:
    return {
        "arm": raw.get("arm"),
        "session_closed_trades": raw.get("session_closed_trades"),
        "session_realized_pnl": raw.get("session_realized_pnl"),
        "open_positions": raw.get("open_positions"),
        "funding_paid_cumulative": raw.get("funding_paid_cumulative"),
        "last_updated": raw.get("last_updated"),
    }


def _extract_sacred_status(raw: dict) -> Dict[str, Any]:
    metrics = raw.get("metrics") or {}
    return {
        "arm": raw.get("arm"),
        "process_pid": raw.get("process_pid"),
        "soak_started_at": raw.get("soak_started_at"),
        "iteration_count": raw.get("iteration_count"),
        "open_positions": raw.get("open_positions"),
        "closed_trades": raw.get("closed_trades"),
        "realized_pnl": raw.get("realized_pnl"),
        "unrealized_pnl": raw.get("unrealized_pnl"),
        "total_balance": raw.get("total_balance"),
        "drawdown_pct": raw.get("drawdown_pct"),
        "signals_in": metrics.get("signals_in"),
        "entries_opened": metrics.get("entries_opened"),
        "loop_errors": metrics.get("loop_errors"),
    }


def _run_log_tail(
    name: str,
    source: Path,
    state: Dict[str, Any],
    log_path: Path,
    pid: int,
    *,
    poll_s: float,
    patterns: List[Tuple[str, str, re.Pattern[str]]],
) -> None:
    offset = state.get("offset", 0)
    if source.exists() and offset == 0:
        offset = max(0, source.stat().st_size - 500_000)

    counters: Counter = Counter(state.get("counters", {}))
    recent: Deque[Dict[str, Any]] = deque(state.get("recent", []), maxlen=DEFAULT_RECENT)

    while True:
        lines, offset = _tail_from(source, offset)
        for line in lines:
            hits = _match_patterns(line, patterns)
            for hit in hits:
                counters[hit["type"]] += 1
                recent.append(hit)

        alerts = [r for r in recent if r.get("severity") in ("halt", "error")]
        state.update(
            {
                "offset": offset,
                "counters": dict(counters),
                "recent": list(recent),
                "alerts": alerts[-10:],
                "summary": {
                    "total_events": sum(counters.values()),
                    "by_type": dict(counters.most_common(10)),
                    "alert_count": len(alerts),
                    "last_event": recent[-1] if recent else None,
                    "file_size_mb": round(source.stat().st_size / 1e6, 1) if source.exists() else 0,
                },
            }
        )
        _write_state(name, state, pid)
        if lines:
            _log(f"ingested {len(lines)} lines, {len(recent)} recent events", log_path)
        time.sleep(poll_s)


def _run_cmd_loop(
    name: str,
    cmd: str,
    state: Dict[str, Any],
    log_path: Path,
    pid: int,
    *,
    poll_s: float,
) -> None:
    recent: Deque[Dict[str, Any]] = deque(state.get("recent", []), maxlen=DEFAULT_RECENT)
    while True:
        try:
            proc = subprocess.run(
                cmd,
                shell=True,
                cwd=str(ROOT),
                capture_output=True,
                text=True,
                timeout=max(poll_s * 2, 60),
            )
            stdout = (proc.stdout or "").strip()
            stderr = (proc.stderr or "").strip()
            entry = {
                "ts": _utc_now(),
                "exit_code": proc.returncode,
                "stdout_tail": stdout[-2000:] if stdout else "",
                "stderr_tail": stderr[-500:] if stderr else "",
            }
            recent.append(entry)
            state.update(
                {
                    "recent": list(recent),
                    "summary": {
                        "last_exit_code": proc.returncode,
                        "last_stdout_lines": len(stdout.splitlines()) if stdout else 0,
                        "last_run": entry["ts"],
                    },
                    "alerts": (
                        [{"severity": "error", "message": f"exit={proc.returncode}"}]
                        if proc.returncode != 0
                        else []
                    ),
                }
            )
            _write_state(name, state, pid)
            _log(f"cmd exit={proc.returncode}", log_path)
        except subprocess.TimeoutExpired:
            _log("cmd timeout", log_path)
        except Exception as exc:
            _log(f"cmd error: {exc}", log_path)
        time.sleep(poll_s)


def _register_external(name: str, pid: int, source: str, summary: Dict[str, Any]) -> None:
    state = {
        "mode": "external",
        "source": source,
        "started_at": _utc_now(),
        "summary": summary,
        "alerts": [],
        "recent": [],
    }
    _write_state(name, state, pid)


PRESETS: Dict[str, Dict[str, Any]] = {
    "champion_status": {
        "mode": "json_poll",
        "source": "logs/paper_status/champion_status.json",
        "poll_s": 30,
        "extract": "champion",
    },
    "sacred_status": {
        "mode": "json_poll",
        "source": "logs/paper_status/sacred_status.json",
        "poll_s": 30,
        "extract": "sacred",
    },
    "soak_events": {
        "mode": "jsonl_tail",
        "source": "logs/paper_status/soak_events.jsonl",
        "poll_s": 10,
    },
    "champion_errors": {
        "mode": "jsonl_tail",
        "source": "logs/paper_status/champion_errors.jsonl",
        "poll_s": 15,
    },
    "champion_inconsistencies": {
        "mode": "jsonl_tail",
        "source": "logs/paper_status/champion_inconsistencies.jsonl",
        "poll_s": 10,
        "type_key": "code",
    },
    "champion_soak": {
        "mode": "log_tail",
        "source": "logs/paper_status/champion_soak.log",
        "poll_s": 5,
        "patterns": "soak",
    },
    "sacred_soak": {
        "mode": "log_tail",
        "source": "logs/paper_status/sacred_soak.log",
        "poll_s": 10,
        "patterns": "soak",
    },
    "watchdog_loop": {
        "mode": "log_tail",
        "source": "logs/paper_status/watchdog_loop.log",
        "poll_s": 30,
        "patterns": "watchdog",
    },
    "champion_positions": {
        "mode": "jsonl_tail",
        "source": "logs/paper_status/ledger/champion_open_positions.jsonl",
        "poll_s": 15,
        "type_key": "event",
    },
    "champion_ledger": {
        "mode": "json_poll",
        "source": "logs/paper_status/ledger/champion_ledger_summary.json",
        "poll_s": 60,
        "extract": "ledger",
    },
    "watchdog_tick": {
        "mode": "cmd_loop",
        "cmd": "python3 scripts/paper_soak_watchdog.py --expect-running --champion-only --max-age-seconds 180",
        "poll_s": 300,
    },
}


def main() -> int:
    parser = argparse.ArgumentParser(description="Lookout per-stream worker")
    parser.add_argument("name", help="Stream name (used for state/log files)")
    parser.add_argument("--mode", choices=["jsonl_tail", "json_poll", "log_tail", "cmd_loop", "preset"])
    parser.add_argument("--source", help="File path (relative to repo root) for tail/poll modes")
    parser.add_argument("--cmd", help="Shell command for cmd_loop mode")
    parser.add_argument("--poll-s", type=float, default=DEFAULT_POLL_S)
    parser.add_argument("--preset", help="Use a built-in preset by name")
    parser.add_argument("--register-pid", type=int, help="Register external PID and exit")
    parser.add_argument("--list-presets", action="store_true")
    args = parser.parse_args()

    if args.list_presets:
        for k, v in PRESETS.items():
            print(f"{k}: {v['mode']} -> {v.get('source') or v.get('cmd', '')[:60]}")
        return 0

    if args.register_pid:
        _register_external(
            args.name,
            args.register_pid,
            args.source or "external",
            {"registered": True, "note": "externally managed process"},
        )
        print(f"Registered {args.name} pid={args.register_pid}")
        return 0

    cfg: Dict[str, Any] = {}
    if args.preset or args.name in PRESETS:
        preset_name = args.preset or args.name
        if preset_name not in PRESETS:
            print(f"Unknown preset: {preset_name}", file=sys.stderr)
            return 1
        cfg = dict(PRESETS[preset_name])
    else:
        if not args.mode:
            print("Need --mode or --preset", file=sys.stderr)
            return 1
        cfg = {"mode": args.mode, "source": args.source, "cmd": args.cmd, "poll_s": args.poll_s}

    mode = cfg["mode"]
    source_rel = cfg.get("source", "")
    source = ROOT / source_rel if source_rel else None
    poll_s = float(cfg.get("poll_s", args.poll_s))
    log_path = LOOKOUT_DIR / f"{args.name}.log"

    state_path = LOOKOUT_DIR / f"{args.name}.json"
    state: Dict[str, Any] = {}
    if state_path.exists():
        try:
            state = json.loads(state_path.read_text())
        except json.JSONDecodeError:
            pass

    state.update(
        {
            "mode": mode,
            "source": str(source) if source else cfg.get("cmd"),
            "started_at": state.get("started_at") or _utc_now(),
            "preset": args.preset or args.name,
        }
    )

    pid = os.getpid()
    _log(f"lookout stream start name={args.name} mode={mode} pid={pid}", log_path)
    _write_state(args.name, state, pid)

    try:
        if mode == "jsonl_tail":
            _run_jsonl_tail(
                args.name,
                source,
                state,
                log_path,
                pid,
                poll_s=poll_s,
                type_key=cfg.get("type_key", "type"),
            )
        elif mode == "json_poll":
            extract_name = cfg.get("extract", "champion")
            extract_fn = {
                "sacred": _extract_sacred_status,
                "ledger": _extract_ledger_summary,
            }.get(extract_name, _extract_champion_status)
            _run_json_poll(args.name, source, state, log_path, pid, poll_s=poll_s, extract_fn=extract_fn)
        elif mode == "log_tail":
            pat_key = cfg.get("patterns", "soak")
            patterns = WATCHDOG_PATTERNS if pat_key == "watchdog" else SOAK_PATTERNS
            _run_log_tail(args.name, source, state, log_path, pid, poll_s=poll_s, patterns=patterns)
        elif mode == "cmd_loop":
            _run_cmd_loop(args.name, cfg["cmd"], state, log_path, pid, poll_s=poll_s)
        else:
            print(f"Unknown mode: {mode}", file=sys.stderr)
            return 1
    except KeyboardInterrupt:
        _log("lookout stream stopped (keyboard interrupt)", log_path)
        return 0
    return 0


if __name__ == "__main__":
    raise SystemExit(main())